# LambCrypt macOS migration review

13 December 2026 · Apple silicon · `main` at `9e3d88e02eac7dcf9ec349d22c736325ed341f1a`

> **Repair addendum, 13 December 2026 (later the same day).** All four findings are
> now repaired on top of `9e3d88e0` and covered by regression tests: STT-MAC-001
> (APFS child identity and mount evidence retained, uncertain layouts fail closed),
> FSR-MAC-002 (hard device-sync errors propagate; only documented unsupported-operation
> results fall back), STT-MAC-003 (existing favorites require confirmed folder and
> protection, incomplete rows fail the batch) and FSR-MAC-004 (marker recording and
> removal verified and retried with bounded backoff; the updater stays fail-closed on
> truthful markers). The staged repairs, evidence and open gates are recorded in
> [docs/patch-logs/2026-12-13-macos-migration.md](docs/patch-logs/2026-12-13-macos-migration.md).
> The decision below still holds until a signed build of the repaired revision passes
> the lifecycle and compatibility gates listed at the end of this report.

## Decision

**Hold the switch to the current FSKit build for important writable volumes.** The app and extension build, all five unchanged VeraCrypt fixtures decrypt correctly, and the tested worker rejects stale and read-only writes. Two high-priority defects remain. APFS discovery can confirm an attach-only request while a filesystem is mounted. Header maintenance can hide an I/O error and advance to the next write. Two further defects affect automatic favorites and recovery after an interrupted attach.

The four failures below were reproduced with disposable files or simulated system responses. No live volume corruption, wrong-device operation or loss of cryptographic strength was observed. The tests establish compatibility for the exercised fixtures. They cannot establish that every volume type, hardware failure or signed deployment is safe.

**First action** — preserve the APFS counterexamples as failing regression tests and fix mount confirmation before trusting attach-only results. Address the header sync failure before relying on password changes or restores against irreplaceable data. Keep a separate verified backup and the last known-working installation available.

## What was reviewed

I treated the migration as the move from the upstream macFUSE/FUSE-T path to the required FSKit backend for Apple silicon and macOS 26 or later. [Upstream compatibility](UPSTREAM.md) identifies `f38c8090` as the fork point. I compared relevant changes against that baseline, checked the December reliability changes in `0e4114ce` and `9e3d88e0`, and traced their callers and consumers. The review covers the host, worker, Swift provider, Disk Images, favorites, header persistence, teardown and local update checks. It uses the catalog's state-transition and recovery workflows. It is a focused migration assessment, with no product changes or broad platform audit.

The redesign removes third-party FUSE dependencies for this target. It also removes the old backend choice, Intel and older macOS support from this build. Device-hosted volumes require direct login-user access. Preferences are separate, and a copied favorite can retain legacy attach-only semantics. These are real compatibility costs documented in [README.md](README.md#how-lambcrypt-differs-from-veracrypt) and [UPSTREAM.md](UPSTREAM.md#what-the-rename-changed). At the reviewed revision, the introduction at `README.md:17` said `LambCrypt.app`, while the build and installation instructions used `LambCrypt-FSKit.app`. The introduction now uses the installed name.

### Deployment evidence

| Object | Observed on this Mac | What it proves |
|---|---|---|
| Current source | Two separate builds succeeded on macOS 27.2.1 arm64, Xcode 27.2, SDK 27.2. Both final executables target macOS 26.0. | Buildability. The first static wxWidgets 3.2.10 configuration pulled in Homebrew PCRE2. A clean build with the runbook's built-in regex configuration had only system dependencies in both binaries. |
| Installed app | Version 1.29.10. Host and extension executables each matched the cached candidate for `704e98d2` byte for byte. Deep strict signature check and the repository's `--local` verifier passed. | This is an earlier signed build. It predates the December fixes. No installed binary was replaced. |
| Extension | PlugInKit listed one canonical extension. The existing signed probe from the matching build, with identical probe source, returned 0 and `enabled=true` for that path. Interpreted and locally compiled probes without the development signature returned 2. | The initial absence result did not hold under the documented signed check. Use the signed result. No registration or settings were changed. |
| Actual mount | No launch, filesystem mount or eject was attempted on the user's machine. | [Apple's FSClient](https://developer.apple.com/documentation/fskit/fsclient) provides discovery. Successful discovery alone cannot verify which executable launches. The [prior launch problem](fskit-reactivation-runbook.md#diagnose-or-recover-activation) remains unverified on this revision. |

The [previous review](MACOS-RELIABILITY-REVIEW-2026-12-12.md) and [follow-up](docs/patch-logs/2026-12-12-reliability-follow-up.md) were available during review. I checked their claims against the current tree. The prior attach-only fix rejects a visible folder correctly. The new counterexample occurs earlier, when discovery loses the folder. The historical [acceptance matrix](FSKIT-MIGRATION.md#personal-use-verification-november-23-2026) mixes revisions and levels of testing. I did not count those trials as tests of this commit.

## Findings and repair order

| ID | Priority | Severity | Confidence and evidence | Scope | Repair estimate |
|---|---|---|---|---|---|
| STT-MAC-001 | P1 | High | Confirmed in simulation | APFS mount confirmation and downstream consumers | M · workflow protocol |
| FSR-MAC-002 | P1 | High | Confirmed by injected I/O error | Header changes, restore and atomic replacement | M · persistence and recovery |
| STT-MAC-003 | P2 | Medium | Confirmed in command harness | Favorites batch outcome | S · local guard |
| FSR-MAC-004 | P2 | Medium | Confirmed by injected filesystem errors | Worker recovery and update preflight | M · cross-process coordination |

Severity reflects the consequence if the trigger occurs. Frequency in the field is unknown. All four have a test-reproduced mechanism. No critical finding was established. The first two should block acceptance even if the usual mount cycle passes.

### STT-MAC-001 — A mounted APFS child can disappear from attach-only validation

**Evidence and failure mechanism.** The parser introduced for APFS in `34340fb8` counts mounted entities. For an unsupported, incomplete or apparently unmounted layout it returns `device = layout->WholeDevice` without publishing a folder ([CoreMacOSX.cpp, lines 185–222](src/Core/Unix/MacOSX/CoreMacOSX.cpp#L185-L222)). Batch discovery then skips kernel entries whose `entry->Device != device` and publishes `ImageAttached` ([lines 708–741](src/Core/Unix/MacOSX/CoreMacOSX.cpp#L708-L741)). A synthesized child has a different name from the physical disk. The December check accepts `attachOnly == volume->MountPoint.IsEmpty()` on that row ([CoreUnix.cpp, lines 1468–1484](src/Core/Unix/CoreUnix.cpp#L1468-L1484)).

**Reproduction.** In a scratch copy of [the discovery harness](Tests/test_macos_discovery.py#L1703-L1711), retain kernel child `/dev/disk106s12` mounted at `/Volumes/unit-apfs`. Run the production batch refresh, then the production `ConfirmFSKitMount` with disk `/dev/disk84`, attach-only true, and a refresh returning the same row. I repeated the check in both build trees.

| Disk Images fixture | Published folder | Attach-only accepted | Refreshes |
|---|---|---|---|
| `apfs` positive control with reported mount | /Volumes/unit-apfs | No | 1 |
| `apfs-unmounted` with contradictory kernel evidence | Empty | **Yes** | 0 |
| `apfs-multiple` with a reported mounted child | Empty | **Yes** | 0 |
| `apfs-raw-multiple` with a reported mounted child | Empty | **Yes** | 0 |

**Expected boundary and impact.** A user asking for attachment without a filesystem must be warned if a child is mounted or its status cannot be established. The caller can otherwise receive a successful result and the CLI can report `FSKIT_ATTACHED_ONLY` ([UserInterface.cpp, lines 1592–1599](src/Main/UserInterface.cpp#L1592-L1599)). An empty folder is also part of the [formatter precondition](src/Main/MacOSXFormatterDevice.h#L235-L246). A live formatter reaching a mounted disk was **not** demonstrated. Normal APFS mounting independently rejects unsupported layouts [before return](src/Core/Unix/MacOSX/CoreMacOSX.cpp#L1176-L1211).

**Repair and validation.** Preserve physical identity for detach separately from all child identities and reported mount evidence. Require agreement that no relevant child is mounted before confirming attach-only. Keep contradictory or incomplete rows unresolved and report why. Verify the four cases above, genuinely unmounted single and multi-volume images, reordered entities, an unrelated disk and a delayed child. Assert zero extra attach calls and zero formatter invocations on contradictory evidence. Preserve the existing whole-device teardown checks.

### FSR-MAC-002 — A hard device-sync error can be hidden during header maintenance

**Evidence and failure mechanism.** [File.h, line 92](src/Platform/File.h#L92) defaults `requireDeviceFlush = false`. After retrying interruption, [SyncDescriptor](src/Platform/Unix/File.cpp#L143-L172) throws only for strict callers. Every other full-sync failure proceeds to ordinary `fsync`, including `EIO`. The fallback appears in `92b908cb`. The later strict worker path in `5f597495` protects FSKit image flushes. Header callers retain the earlier behavior. This is a fork-wide macOS durability gap, with no evidence of a new cipher regression or weaker behavior than upstream's original ordinary sync.

**Reproduction.** Following [the protocol fixture's interception pattern](Tests/fskit_volume_protocol_test.cpp#L26-L45), I compiled the actual Unix File.cpp with `-Dfcntl=TestFileControl` and linked the current Platform archive. The shim failed one `F_FULLFSYNC` call and delegated other operations to the OS. A real scratch file initially contained `before`. Replacement requested `after`.

| First full-sync outcome | Default flush | Strict flush | WriteDurably with replacement |
|---|---|---|---|
| Success | Success | Success | Replaced |
| EINTR | Retried, succeeded | Retried, succeeded | Retried, replaced |
| EIO | **Returned success** | Reported EIO | **Replaced and returned success** |
| ENOTSUP | Fell back | Reported ENOTSUP | Fell back and replaced |

**Expected boundary and impact.** A hard writeback error should stop a multi-copy update. Apple's [fsync manual](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man2/fsync.2.html) explains the distinction between ordinary sync and device-cache flushing. The [password-change loop](src/Core/CoreBase.cpp#L60-L81), [CLI restore](src/Main/TextUserInterface.cpp#L2047-L2069) and [GUI restore](src/Main/GraphicUserInterface.cpp#L2067-L2092) can proceed to the second copy despite the first error. [Backup replacement](src/Platform/Unix/File.cpp#L267-L293) can rename over the good copy. The probe confirmed error masking and publication, not actual header damage or power-loss behavior.

**Repair and validation.** Propagate hard I/O errors. Limit any compatibility fallback to documented unsupported-operation results and disclose the weaker guarantee. Retain strict worker behavior and EINTR retries. Inject failures before the first and second header barriers and before rename. Assert that the second header remains untouched after a first-barrier failure, a previous backup survives failed publication, a second-barrier failure yields an explicit partial result, and a fresh reader can open the retained copy. Exercise both interfaces and XML replacement, which shares [the writer](src/Main/Xml.cpp#L170).

### STT-MAC-003 — Automatic favorites can silently skip a missing filesystem

**Evidence and failure mechanism.** [CoreBase.cpp, lines 235–240](src/Core/CoreBase.cpp#L235-L240) returns the first matching control row, which can describe an absent or unknown image. [MountAllFavoriteVolumes](src/Main/UserInterface.cpp#L1019-L1036) executes `continue` for every non-null row. The `!favorite.Automatic` condition added in `0e4114ce` suppresses even the location mismatch notice for automatic favorites. That mode normally expects a fresh folder [on replay](src/Main/FavoriteVolume.cpp#L114-L124). The skip predates the change, while the automatic mode and its silent behavior are migration-specific.

**Reproduction and impact.** I extended the [batch fixture](Tests/test_macos_reliability.py#L201-L240) in scratch with the production existing-row branch and an automatic favorite. For a folderless `ImageAttached`, `ImageAbsent` and `DiscoveryUnknown`, each run returned true with one lookup, zero reports and zero warnings. The normal [command handler](src/Main/UserInterface.cpp#L1527-L1545) [returns true](src/Main/UserInterface.cpp#L1585-L1606), which the [text UI maps to exit 0](src/Main/TextUserInterface.cpp#L1789-L1805). That exit mapping is source evidence. The probe did not invoke a live CLI mount. Automation could proceed without the requested filesystem.

**Repair and validation.** Compare existing state with the effective request, including an explicit no-filesystem override, custom destination and required protection. Allow an already satisfied favorite to succeed without remounting. Report incomplete rows and return a batch failure after attempting independent entries. Test one unresolved and one successful favorite together, a valid automatic folder, a true legacy attach-only favorite and repeated invocation. Count exactly one new mount for the independent entry and none for the uncertain one.

### FSR-MAC-004 — Recovery marker state can diverge from disk

**Evidence and failure mechanism.** After an incomplete attachment handoff, [RecordPendingAttachment](src/Driver/FSKit/FSKitService.mm#L289-L297) ignores a failed `openat`. The [caller](src/Driver/FSKit/FSKitService.mm#L533-L538) still sets `pendingRecorded = true`. [Cleanup](src/Driver/FSKit/FSKitService.mm#L412-L416) clears the flag regardless of the result of `unlinkat`. The [local updater](src/Setup/MacOSX/local_fskit_update.py#L107-L122) treats a remaining marker as an unresolved attachment even after other resources disappear.

**Reproduction and impact.** I extracted the three production blocks into a temporary C++ harness, using a private directory and stubbed logging. Normal create and removal matched their flags. With `ENOSPC` on creation, the flag was true and the file absent. With `EIO` on removal, the flag was false and the file remained. This can lose a recovery clue or block a later update. The worker's independent `attachmentPending` state, reservations and the updater's [other inventory checks](src/Setup/MacOSX/local_fskit_update.py#L144-L184) still apply. No premature release or unsafe install was demonstrated.

**Repair and validation.** Distinguish pending work from successful recording. Check both filesystem results, verify an existing marker before accepting it and treat an already absent file as a completed removal. Surface persistent errors with the session path and retry transient failures with bounded backoff. Test create failure, removal failure, successful retry, duplicate notification, and an independent worker. Verify updater behavior against the resulting directory. Never delete markers merely because they are old.

## Operational impact and repair ownership

Each row summarizes the failure mode, its effects and how to detect or contain it. Estimates cover code and focused tests. Codex can implement each bounded change. A Mac owner should verify the signed deployment and any controlled interruption drills.

| Finding | Phase and cause | Scope, effect and reversibility | Detection and compensation | Safe outcome and implementation |
|---|---|---|---|---|
| 001 | Mount • child identity lost | Workflow • misleading state and possible unintended filesystem visibility. Compensatable by verified dismount. | Silent until cross-checked. Reconcile both inventories before retry. | Withstand • constrain • fail closed. M for parser, confirmation and native layout tests. |
| 002 | Persistence • accepted weaker barrier after error | File • possible loss of a recovery copy. Potentially irreversible. | Silent if fallback succeeds. Preserve independent copies and stop further writes on error. | Withstand • preserve • stop before the next copy. M for shared writer, callers and injected failures. |
| 003 | Replay • control row treated as completion | Workflow • missing destination. Reversible. | Silent success. Verify each requested result. Repeating the command can repeat the omission. | Recover • reconstitute • safe retry. S for the batch predicate, diagnostics and CLI tests. |
| 004 | Recovery • unchecked marker operations | Process and file • missing evidence or stale update block. Usually compensatable. | Generic pending log or delayed update refusal. Reconcile worker, image and lock evidence. | Recover • reconstitute • retain uncertainty. M for worker and updater fault tests. |

## Lifecycle, recovery and interruption analysis

The following walks are source-based unless a test is identified above. A hard stop skips cleanup handlers. A handled exception still runs local cleanup. Timeouts can leave OS work in progress. Each sequence starts clean before its first side effect.

| Operation and authority | Steps and possible residue after interruption | Replay, compensation and required end state |
|---|---|---|
| Reserve and attach · host to worker to Disk Images | 1. Slot and file locks held. 2. Worker and auxiliary mount published. 3. Attach submitted, outcome may be unknown. 4. Media reported, folder confirmation can still be wrong under 001. | Keyed by slot and opened file identity, then by session and media. Reconcile the original worker, never submit a second attach on uncertainty. Preserve pending status through 004. |
| Write and sync · Swift provider to C++ worker | 1. Partial request buffered, no write yet. 2. In-place write may leave a prefix. 3. Reply can be lost. 4. Separate strict flush acknowledges earlier writes. | A fixed range overwrite with identical bytes converges only on the same unchanged image. No transaction or request deduplication. A failed multi-step filesystem operation is unsafe to replay blindly. Verify offline on a copy. |
| Detach · host or eject helper | 1. Lock and validate media. 2. Detach may complete after timeout. 3. Image absent but flush still pending. 4. Auxiliary unmount. 5. Worker closes and releases locks. | Keyed by instance and media. Requery before retry. Keep the worker for uncertain detach or flush. Abrupt worker loss requires [controlled recovery](fskit-reactivation-runbook.md#recover-an-interrupted-mount-or-teardown). |
| Restore or replace · shared file layer | 1. In-place primary rewrite can tear. 2. Barrier error may be masked. 3. Second rewrite can leave mixed copies. 4. Last sync precedes success. For replacement, stage then sync, close, rename and sync the parent. | Multi-copy rewrite is non-idempotent and uses fresh salt. Reopen and validate copies separately. A failed pre-rename operation normally retains the old file, subject to 002. A hard stop can leave a temporary file. |
| Local update · updater and OS | 1. Allocate version. 2. Build privately. 3. Archive old app. 4. Swap. 5. Register. 6. Optional smoke trial. | Serialized by update lock. A retry allocates a newer version. It does not recreate an identical bundle. Before swap the prior install remains. After swap a failed trial preserves the candidate and archive. Rebuild a known-good ref at a higher version using the [runbook](fskit-reactivation-runbook.md#roll-back-to-a-working-fskit-revision). |

A first-time CLI backup without overwrite permission uses exclusive creation [directly at the destination](src/Platform/Unix/File.cpp#L221-L243). Exceptions attempt to remove partial output. A hard stop can leave a short file. [Restore checks size](src/Main/TextUserInterface.cpp#L1963-L1978), so a wrong-length artifact is rejected. Size alone cannot establish recoverability. Test fresh-process restore before counting a backup as valid. The pending marker is an existence flag, not a durable journal. The updater's [counter and source record](src/Setup/MacOSX/local_fskit_update.py#L239-L250) and [same-volume swap](src/Setup/MacOSX/local_fskit_update.py#L207-L229) do not establish power-loss survival.

## Checks that held

- **Volume compatibility.** No changes to the five fixture files, the volume header and layout implementation, or the principal cipher and XTS implementations in the inspected diff. The [Argon2 memory calculation](src/Common/Pkcs5.c#L1453-L1464) tests the existing cap before multiplication. The [KDF wrapper](src/Volume/Pkcs5Kdf.cpp#L49-L60) checks PIM range. The five reader cases verified FAT metadata, `DUMMY.TXT`, the full plaintext SHA-256 and threaded reads. Four fixtures use AES and the Streebog fixture uses Kuznyechik. These are not Argon2id, hidden-volume or all-cascade coverage.
- **Write protection.** The [worker](src/Driver/FSKit/VolumeProtocol.cpp#L261-L325) checks generation, read-only mode and bounds. [Volume.cpp](src/Volume/Volume.cpp#L433-L494) checks the whole aligned span before partial-sector modification. The protocol suite exercised stale requests, read-only refusal, interrupted reads, short writes, reopen, buffer clearing and strict sync failures. Hidden-volume behavior was inspected in source only.
- **Ownership and teardown.** [File and slot reservations](src/Driver/FSKit/FSKitService.mm#L184-L234), [fresh identity validation](src/Core/Unix/MacOSX/CoreMacOSX.cpp#L394-L446), [detach confirmation and flush](src/Core/Unix/MacOSX/CoreMacOSX.cpp#L474-L550) and [eject cleanup](src/Driver/FSKit/FSKitService.mm#L252-L266) remain separate from the displayed folder. Busy retry, independent volumes, stale media, failure reporting and formatter teardown passed their focused fixtures.
- **Coverage reconciliation.** State-transition checks for legal edges, gates, ambiguous status and derived authority led to 001 and 003. Partial or non-durable transitions led to 002 and 004. No additional cross-instance mutation was demonstrated in the identity tests. Human approval and archived-record workflows do not apply. Recovery checks covered interrupted writes, residue, checkpoints, locks, retry, duplicate requests, rollback, version provenance and acknowledgment semantics above. No database transaction or external job queue is involved in these paths.

## Test record and remaining gates

The initial worktree was clean. I used private `git archive HEAD` copies for builds and temporary probes. Build and test checks ran concurrently where independent. Archive-dependent tests followed compilation. The custom probes used copied harnesses or extracted functions. They are described above and were not installed as permanent tests.

| Commands or fixtures | Outcome |
|---|---|
| `make -j8 -C src WXSTATIC=FULL WX_BUILD_DIR="$WX_BUILD" bundle`, then `file`, `otool -L` and `xcrun vtool -show-build` | Passed with built-in regex. Compiler warnings remain, including deprecated GUI APIs. The native-SDK protocol harness also warned about deprecated FSKit conformances at FileSystem.swift lines 82–83. |
| `python3 -B` on Tests/test_macos_build_target.py with the installed development bundle, test_macos_local_fskit_update.py and test_macos_gui_lifecycle_preflight.py | 8 + 6 + 13 passed. The signed test initially skipped without a bundle, then passed with the installed one. Preflight uses simulated conditions. |
| Tests/test_macos_discovery.py with `--platform-archive`, test_fuset_cleanup.py with `--build-dir`, test_macos_filesystem_check.py | Passed. Includes process and state checks, mocked mount operations, simulated repair target checks and failure handling. |
| Tests/test_macos_reliability.py with `--build-dir` and `--wx-config`, test_fskit_volume_protocol.py with `--build-dir` | Passed twice. These exercise selected C++ production sections, Swift provider code and real temporary file I/O. The protocol harness substitutes the system packer and omits the extension entry point. |
| Tests/volume_read_test.cpp linked to the fresh Volume and Platform archives with macOS/BSD defines, CoreFoundation and IOKit, then Tests/test_volume_read.py's `check_volume` with thread pool required | 5 of 5 passed twice. Used the macOS compile flags from the protocol test in place of the Linux-only build helper. |
| `codesign --verify --deep --strict`, `verify_fskit_bundle.sh --local`, PlugInKit and signed `check_fskit_activation` without registration | Passed for installed 1.29.10 only. No signed build of HEAD, installation, rollback or host configuration change. |

### Skill escalation and residual risk

| Follow-up | What remains open | Owner and deadline | Required evidence |
|---|---|---|---|
| Storage integrity · 001 and 002 | APFS publication timing, lost writes and irreversible header damage remain unmeasured. | Core maintainer before writable acceptance | Add the failing cases first. Verify corrected behavior, including strict flush and recovery of each header copy. |
| Workflow and recovery · 003 and 004 | Live batch exit codes and recovery through restart remain open. | UI and worker maintainers before local rollout | Fresh-process mixed favorites, worker loss, failed marker operations and a reconciled updater preflight. |
| Platform integration | Current signed launch, GUI creation, external storage, sleep, reboot and actual rollback remain untested. | Mac owner on isolated hardware before switching | Run the [signed lifecycle checks](Tests/README-macos-lifecycle.md) on the exact candidate. Verify both launch paths, FAT12/16/32, HFS+, exFAT, raw and GPT single-volume APFS, busy retry, Finder eject, read-only remount hashes, no residual worker or locks, and a newer-build rollback. |
| Compatibility | Reverse interoperability, Argon2id, hidden-volume protection, keyfiles and tokens lack fresh end-to-end evidence. | Compatibility maintainer before broad claims | Open newly created disposable volumes in independent VeraCrypt and compare plaintext. Repeat in the opposite direction with protected-volume cases. |

**Final confidence is high for the four demonstrated code paths and moderate for the migration overall.** The isolated checks are repeatable, but the most important deployment evidence still belongs to an older binary. No broad suite, destructive drill, live-device operation, distribution signing or notarization was performed.
