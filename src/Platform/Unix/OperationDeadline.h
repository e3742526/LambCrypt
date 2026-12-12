// Copyright (c) 2026 LambCrypt contributors. Licensed under Apache License 2.0.
#ifndef TC_HEADER_Platform_Unix_OperationDeadline
#define TC_HEADER_Platform_Unix_OperationDeadline

#include <algorithm>
#include <chrono>

namespace VeraCrypt
{
	// One calling thread can impose an earlier deadline on nested process and
	// socket waits. Other threads (in particular background discovery) keep
	// their own limits. No detached thread may retain a reference to the UI.
	class OperationDeadline
	{
	public:
		using Clock = std::chrono::steady_clock;
		explicit OperationDeadline (Clock::time_point end) : Previous (Current()) { Current() = Limit (end); }
		~OperationDeadline () { Current() = Previous; }
		static Clock::time_point Limit (Clock::time_point end) { return std::min (Current(), end); }
		static bool Active () { return Current() != Clock::time_point::max(); }
		static bool Expired () { return Clock::now() >= Current(); }

		static int LimitSleep (int milliseconds)
		{
			const auto now = Clock::now();
			const auto end = Limit (now + std::chrono::milliseconds (milliseconds));
			return end <= now ? 0 : static_cast <int> (std::chrono::duration_cast <std::chrono::milliseconds> (end - now).count());
		}

	private:
		static Clock::time_point &Current ()
		{
			static thread_local auto deadline = Clock::time_point::max();
			return deadline;
		}
		const Clock::time_point Previous;
		OperationDeadline (const OperationDeadline &) = delete;
		OperationDeadline &operator= (const OperationDeadline &) = delete;
	};
}

#endif
