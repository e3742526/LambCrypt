/* Modified for LambCrypt by the LambCrypt contributors. Changes from VeraCrypt are in the git history; see UPSTREAM.md. */
/*
 VeraCrypt source code
 Copyright (c) 2026 AM Crypto

 This file is part of VeraCrypt and is governed by the Apache License 2.0
 the full text of which is contained in the file License.txt included in
 VeraCrypt binary and source code distribution packages.
*/

#ifndef VC_HEADER_Main_MacOSXFormatterDevice
#define VC_HEADER_Main_MacOSXFormatterDevice

#include "Main/Main.h"

#ifdef TC_MACOSX
#include <unistd.h>
#include <atomic>
#include <exception>
#include <chrono>
#include "Core/Unix/CoreService.h"
#include "Platform/Unix/Process.h"

namespace VeraCrypt
{
	inline bool IsMacOSXDiskDevicePath (const string &deviceIdentifier, const string &prefix)
	{
		return deviceIdentifier.find (prefix) == 0
			&& deviceIdentifier.size() > prefix.size()
			&& deviceIdentifier[prefix.size()] >= '0'
			&& deviceIdentifier[prefix.size()] <= '9';
	}

	inline string GetMacOSXRawDevicePath (const string &deviceIdentifier)
	{
		if (IsMacOSXDiskDevicePath (deviceIdentifier, "/dev/rdisk"))
			return deviceIdentifier;

		if (IsMacOSXDiskDevicePath (deviceIdentifier, "/dev/disk"))
			return string ("/dev/rdisk") + deviceIdentifier.substr (9);

		if (IsMacOSXDiskDevicePath (deviceIdentifier, "rdisk"))
			return string ("/dev/") + deviceIdentifier;

		if (IsMacOSXDiskDevicePath (deviceIdentifier, "disk"))
			return string ("/dev/r") + deviceIdentifier;

		return deviceIdentifier;
	}

	inline string GetMacOSXBlockDevicePath (const string &deviceIdentifier)
	{
		if (IsMacOSXDiskDevicePath (deviceIdentifier, "/dev/disk"))
			return deviceIdentifier;

		if (IsMacOSXDiskDevicePath (deviceIdentifier, "/dev/rdisk"))
			return string ("/dev/disk") + deviceIdentifier.substr (10);

		if (IsMacOSXDiskDevicePath (deviceIdentifier, "disk"))
			return string ("/dev/") + deviceIdentifier;

		if (IsMacOSXDiskDevicePath (deviceIdentifier, "rdisk"))
			return string ("/dev/disk") + deviceIdentifier.substr (5);

		return deviceIdentifier;
	}

	inline bool IsSameMacOSXDevicePath (const string &firstDeviceIdentifier, const string &secondDeviceIdentifier)
	{
		return GetMacOSXRawDevicePath (firstDeviceIdentifier) == GetMacOSXRawDevicePath (secondDeviceIdentifier);
	}

	inline string GetMacOSXFormatterName (const string &fsFormatter)
	{
		size_t namePos = fsFormatter.find_last_of ('/');
		return namePos == string::npos ? fsFormatter : fsFormatter.substr (namePos + 1);
	}

	inline bool IsMacOSXAPFSFormatter (const string &fsFormatter)
	{
		return GetMacOSXFormatterName (fsFormatter) == "newfs_apfs";
	}

	inline bool IsMacOSXExFATFormatter (const string &fsFormatter)
	{
		return GetMacOSXFormatterName (fsFormatter) == "newfs_exfat";
	}

	inline bool UseElevatedMacOSXAPFSFormatter (const string &fsFormatter)
	{
		return IsMacOSXAPFSFormatter (fsFormatter) && !Core->HasAdminPrivileges();
	}

	inline void AddMacOSXAPFSFormatterUserArgs (list <string> &args)
	{
		stringstream uid;
		stringstream gid;

		// The APFS formatter may run elevated, so preserve the invoking user's ownership.
		uid << getuid();
		gid << getgid();

		args.push_back ("-U");
		args.push_back (uid.str());
		args.push_back ("-G");
		args.push_back (gid.str());
	}

	inline void AddMacOSXExFATFormatterArgs (list <string> &args)
	{
		// Match Disk Utility/Finder erase behavior by deriving a fresh exFAT layout.
		args.push_back ("-R");
	}

	struct MacOSXFormatterDeviceOwnerRestore
	{
		MacOSXFormatterDeviceOwnerRestore (const FilesystemPath &path, const UserId &owner)
			: Path (path), Owner (owner) { }

		FilesystemPath Path;
		UserId Owner;
	};

	typedef list <MacOSXFormatterDeviceOwnerRestore> MacOSXFormatterDeviceOwnerRestoreList;

	inline void AddUniqueMacOSXDevicePath (list <FilesystemPath> &paths, const string &path)
	{
		if (path.empty())
			return;

		foreach (const FilesystemPath &existingPath, paths)
		{
			if (string (existingPath) == path)
				return;
		}

		paths.push_back (FilesystemPath (path));
	}

	inline void PrepareMacOSXFormatterDevice (const DevicePath &devicePath, MacOSXFormatterDeviceOwnerRestoreList &changedDeviceOwners)
	{
		if (Core->HasAdminPrivileges())
			return;

		const string devicePathStr = devicePath;
		list <FilesystemPath> paths;
		// APFS formatters may resolve /dev/rdiskN back to /dev/diskN internally.
		AddUniqueMacOSXDevicePath (paths, devicePathStr);
		AddUniqueMacOSXDevicePath (paths, GetMacOSXRawDevicePath (devicePathStr));
		AddUniqueMacOSXDevicePath (paths, GetMacOSXBlockDevicePath (devicePathStr));

		foreach (const FilesystemPath &path, paths)
		{
			try
			{
				File file;
				file.Open (path, File::OpenReadWrite);
			}
			catch (...)
			{
				UserId origDeviceOwner = path.GetOwner();
				// Register before chown so service-side success followed by
				// an IPC failure can still be restored.
				changedDeviceOwners.push_back (MacOSXFormatterDeviceOwnerRestore (path, origDeviceOwner));
				Core->SetFileOwner (path, UserId (getuid()));
			}
		}
	}

	inline void RestoreMacOSXFormatterDeviceOwners (const MacOSXFormatterDeviceOwnerRestoreList &changedDeviceOwners)
	{
		foreach (const MacOSXFormatterDeviceOwnerRestore &restore, changedDeviceOwners)
		{
			try
			{
				Core->SetFileOwner (restore.Path, restore.Owner);
			}
			catch (...) { }
		}
	}

	inline void ExecuteMacOSXFilesystemFormatter (const string &fsFormatter, const list <string> &args)
	{
		if (UseElevatedMacOSXAPFSFormatter (fsFormatter))
		{
			if (args.empty())
				throw ParameterIncorrect (SRC_POS);

			CoreService::RequestExecuteMacOSXAPFSFormatter (DevicePath (args.back()), getuid(), getgid());
			return;
		}

		Process::Execute (IsMacOSXAPFSFormatter (fsFormatter) ? CoreService::GetMacOSXAPFSFormatterPath() : fsFormatter, args);
	}

	enum class MacFormatStep { Mounting, Preparing, Formatting, Dismounting, Finished };

	// Never detach underneath a running formatter. The caller waits for actual
	// completion, including the elevated APFS response, before checking teardown.
	template <typename Format, typename Dismount>
	void RunMacFormatAndDismount (const VolumePath &path, Format format, Dismount dismount)
	{
		std::exception_ptr failure;
		try { format(); }
		catch (...) { failure = std::current_exception(); }

		try { dismount(); }
		catch (...)
		{
			wstring details = wstring (path) + L"\n";
			if (failure)
			{
				try { std::rethrow_exception (failure); }
				catch (const exception &e) { details += StringConverter::ToExceptionString (e) + L"\n"; }
				catch (...) { details += L"Formatting failed.\n"; }
			}
			else
				details += L"Formatting finished.\n";
			details += L"Cleanup could not be confirmed. Keep the drive connected and check the volume list before retrying.\n";
			try { throw; }
			catch (const exception &e) { details += StringConverter::ToExceptionString (e); }
			catch (...) { details += L"Unknown dismount error."; }
			throw DismountServiceCleanupFailed (SRC_POS, details);
		}
		if (failure)
			std::rethrow_exception (failure);
	}

	inline void FormatMacOSXVolume (MountOptions &options, const string &formatter, uint64 size, std::atomic<MacFormatStep> &step)
	{
		const auto volume = Core->MountVolume (options);
		RunMacFormatAndDismount (volume->Path, [&] {
			step = MacFormatStep::Preparing;
			const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds (5);
			// Device publication may lag attach. Never substitute a replacement
			// volume, a different BSD disk, or a device with a mounted filesystem.
			auto verify = [&] () -> bool {
				const auto current = Core->GetMountedVolume (volume->Path);
				if (!current || !current->IsSameMountInstance (*volume) || !current->MountPoint.IsEmpty())
					throw MountServiceUnavailable (SRC_POS, wstring (volume->Path));
				if (current->Discovery != VolumeInfo::ImageAttached || current->VirtualDevice.IsEmpty())
					return false;
				if (!volume->VirtualDevice.IsEmpty() && current->VirtualDevice != volume->VirtualDevice)
					throw MountServiceUnavailable (SRC_POS, wstring (volume->Path));
				volume->VirtualDevice = current->VirtualDevice;
				return volume->VirtualDevice.IsBlockDevice();
			};
			while (!verify())
			{
				if (std::chrono::steady_clock::now() >= deadline)
					throw TimeOut (SRC_POS, wstring (volume->Path));
				Thread::Sleep (100);
			}

			const DevicePath raw (GetMacOSXRawDevicePath (volume->VirtualDevice));
			MacOSXFormatterDeviceOwnerRestoreList owners;
			finally_do_arg (MacOSXFormatterDeviceOwnerRestoreList *, &owners, { RestoreMacOSXFormatterDeviceOwners (*finally_arg); });
			const bool elevated = UseElevatedMacOSXAPFSFormatter (formatter);
			if (!elevated)
				PrepareMacOSXFormatterDevice (raw, owners);

			list <string> args;
			if (GetMacOSXFormatterName (formatter) == "newfs_hfs" && size >= 10 * BYTES_PER_MB)
				args.push_back ("-J");
			if (IsMacOSXExFATFormatter (formatter))
				AddMacOSXExFATFormatterArgs (args);
			if (IsMacOSXAPFSFormatter (formatter) && !elevated)
				AddMacOSXAPFSFormatterUserArgs (args);
			args.push_back (string (raw));
			if (!verify())
				throw MountServiceUnavailable (SRC_POS, wstring (volume->Path));
			step = MacFormatStep::Formatting;
			ExecuteMacOSXFilesystemFormatter (formatter, args);
		}, [&] {
			step = MacFormatStep::Dismounting;
			Core->DismountVolume (volume, true);
		});
		step = MacFormatStep::Finished;
	}
}
#endif // TC_MACOSX

#endif // VC_HEADER_Main_MacOSXFormatterDevice
