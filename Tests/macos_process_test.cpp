/* Modified for LambCrypt by the LambCrypt contributors. Changes from VeraCrypt are in the git history; see UPSTREAM.md. */
// Read-only subprocess tests. Every child is this test executable; no mounts,
// privilege changes, or installed VeraCrypt services are involved.
#include "Platform/Platform.h"
#include "Platform/Unix/Process.h"
#include "Platform/Unix/OperationDeadline.h"
#include <cerrno>
#include <chrono>
#include <fcntl.h>
#include <iostream>
#include <signal.h>
#include <sys/wait.h>
#include <unistd.h>

using namespace VeraCrypt;

static void Require (bool condition, const char *message)
{
	if (!condition) throw std::runtime_error (message);
}

static int DescriptorCount ()
{
	int count = 0;
	for (int fd = 0; fd < 256; ++fd)
		if (fcntl (fd, F_GETFD) != -1) ++count;
	return count;
}

int main (int argc, char **argv)
{
	if (argc > 1)
	{
		std::string mode = argv[1];
		if (mode == "success")
		{
			char byte;
			if (read (STDIN_FILENO, &byte, 1) != 0 || fcntl (80, F_GETFD) != -1) return 9;
			write (STDOUT_FILENO, "complete", 8);
			return 0;
		}
		if (mode == "failure") { write (STDERR_FILENO, "expected", 8); return 7; }
		if (mode == "signal") { raise (SIGKILL); return 10; }
		if (mode == "closed") { close (STDOUT_FILENO); close (STDERR_FILENO); sleep (5); return 0; }
		if (mode == "stream")
		{
			for (;;) { write (STDOUT_FILENO, ".", 1); usleep (100); }
		}
		if (mode == "large")
		{
			char data[8192] = {};
			for (;;) write (STDOUT_FILENO, data, sizeof (data));
		}
		sleep (5);
		return 0;
	}
	try
	{
		uint64 startTime = Process::GetProcessStartTime (getpid());
		Require (startTime != 0 && Process::IsProcessRunning (getpid(), startTime), "own process instance not recognized");
		Require (!Process::IsProcessRunning (getpid(), startTime + 1), "different process instance accepted");
		Require (Process::IsProcessRunning (getpid()), "unknown birth time discarded a live process");
		int nullFd = open ("/dev/null", O_RDONLY);
		Require (nullFd >= 0 && dup2 (nullFd, 80) == 80, "test descriptor setup");
		close (nullFd);
		int before = DescriptorCount();
		bool completionUnconfirmed = true;
		{
			OperationDeadline outer (OperationDeadline::Clock::now() + std::chrono::milliseconds (150));
			OperationDeadline nested (OperationDeadline::Clock::now() + std::chrono::seconds (30));
			try { Process::ExecuteBounded (argv[0], { "silent" }, 30000); throw std::runtime_error ("missing shared deadline"); }
			catch (TimeOut &) { }
			Require (outer.Expired(), "outer budget did not govern child wait");
			try { Process::ExecuteBounded (argv[0], { "success" }, 1000, completionUnconfirmed); throw std::runtime_error ("started after deadline"); }
			catch (TimeOut &) { Require (!completionUnconfirmed, "expired budget started a second child"); }
		}
		Require (!OperationDeadline::Active(), "deadline leaked to later operations");
		std::cout << "process: success" << std::endl;
		Require (Process::ExecuteBounded (argv[0], { "success" }, 1000, completionUnconfirmed) == "complete"
			&& !completionUnconfirmed, "output/descriptor isolation or normal exit not reported");
		std::cout << "process: failure" << std::endl;
		try { Process::ExecuteBounded (argv[0], { "failure" }, 1000, completionUnconfirmed); throw std::runtime_error ("missing child error"); }
		catch (ExecutedProcessFailed &e)
		{
			Require (e.GetExitCode() == 7 && e.GetErrorOutput() == "expected" && !completionUnconfirmed, "normal child error details");
		}
		try { Process::ExecuteBounded (argv[0], { "signal" }, 1000, completionUnconfirmed); throw std::runtime_error ("missing signal error"); }
		catch (ExecutedProcessFailed &) { Require (completionUnconfirmed, "signal was mistaken for a normal exit"); }
		try { Process::ExecuteBounded (std::string (argv[0]) + ".absent", {}, 1000, completionUnconfirmed); throw std::runtime_error ("missing launch error"); }
		catch (SystemException &) { Require (!completionUnconfirmed, "failed launch was marked as started"); }
		std::cout << "process: closed parent standard descriptors" << std::endl;
		const pid_t detached = fork();
		Require (detached >= 0, "could not start descriptor test");
		if (detached == 0)
		{
			close (STDIN_FILENO);
			close (STDOUT_FILENO);
			close (STDERR_FILENO);
			try
			{
				if (Process::ExecuteBounded (argv[0], { "success" }, 1000) != "complete")
					_exit (1);
				Process::ExecuteBounded (argv[0], { "failure" }, 1000);
			}
			catch (ExecutedProcessFailed &e) { _exit (e.GetExitCode() == 7 && e.GetErrorOutput() == "expected" ? 0 : 1); }
			catch (...) { _exit (1); }
			_exit (1);
		}
		int detachedStatus;
		pid_t reaped;
		do { reaped = waitpid (detached, &detachedStatus, 0); }
		while (reaped < 0 && errno == EINTR);
		Require (reaped == detached && WIFEXITED (detachedStatus) && WEXITSTATUS (detachedStatus) == 0,
			"bounded child lost output with standard descriptors closed in the parent");
		for (const auto &mode : { "silent", "closed", "stream" })
		{
			std::cout << "process: " << mode << std::endl;
			auto start = std::chrono::steady_clock::now();
			try { Process::ExecuteBounded (argv[0], { mode }, 150, completionUnconfirmed); throw std::runtime_error ("missing timeout"); }
			catch (TimeOut &) { Require (completionUnconfirmed, "timed-out child was marked complete"); }
			Require (std::chrono::steady_clock::now() - start < std::chrono::seconds (2), "deadline overrun");
			int status;
			Require (waitpid (-1, &status, WNOHANG) == -1 && errno == ECHILD, "timed-out child not reaped");
		}
		std::cout << "process: output cap" << std::endl;
		try { Process::ExecuteBounded (argv[0], { "large" }, 1000, completionUnconfirmed, 64); throw std::runtime_error ("missing output cap"); }
		catch (ParameterTooLarge &) { Require (completionUnconfirmed, "incomplete output was marked complete"); }
		int status;
		Require (waitpid (-1, &status, WNOHANG) == -1 && errno == ECHILD, "output-limited child not reaped");
		Require (DescriptorCount() == before, "descriptor leak");
		close (80);
		std::cout << "process: trusted lookup" << std::endl;
		{
			// Privileged helpers must come from the sealed system volume, never from
			// a user-writable /usr/local/bin (Homebrew on Intel Macs).
			std::string error;
			Require (Process::FindSystemBinary ("sudo", error) == "/usr/bin/sudo", "sudo not resolved to /usr/bin/sudo");
			Require (Process::FindSystemBinary ("mount", error) == "/sbin/mount", "mount not resolved to /sbin/mount");
			Require (Process::FindSystemBinary ("veracrypt-no-such-tool", error).empty() && !error.empty(), "missing tool resolved");
		}
		std::cout << "PASS: output, errors, descriptor isolation, silent/closed/stream deadlines, output cap, reaping, trusted lookup\n";
	}
	catch (std::exception &e) { std::cerr << e.what() << '\n'; return 1; }
	return 0;
}
