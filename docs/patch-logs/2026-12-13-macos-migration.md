# macOS migration repairs

13 December 2026 · local patch against `main` at `9e3d88e0`. The only initial working-tree entry was the untracked [migration review](../../MACOS-MIGRATION-REVIEW-2026-12-13.md). The review's four reproductions apply to this revision. Its standard focused tests passed before the changes.

## Plan and baseline

1. **FSR-MAC-002** · P1, medium complexity, storage integrity. Fix File.cpp SyncDescriptor. The protocol harness already injects full-sync faults. Preserve strict failures, interruption retry and the unsupported-filesystem fallback for header maintenance. Test real replacement and default flush.
2. **STT-MAC-001 and STT-MAC-003** · P1 medium and P2 medium, correctness. CoreMacOSX.cpp discovery feeds UserInterface.cpp favorite replay. Establish trustworthy APFS folder state before deciding which existing favorites are satisfied. Exercise test_macos_discovery.py and test_macos_reliability.py. Preserve whole-media detach, independent favorites, explicit attach-only and matching existing mounts.
3. **FSR-MAC-004** · P2, medium complexity, recovery. FSKitService.mm worker marker handling shares the discovery test harness. Preserve attachment ownership across failed marker operations and normal release after confirmed absence. Test marker failures, subsequent recovery and updater preflight.

The reference contracts are the [migration acceptance and sync requirements](../../FSKIT-MIGRATION.md), [compatibility requirements](../../UPSTREAM.md), [recovery runbook](../../fskit-reactivation-runbook.md) and [focused lifecycle tests](../../Tests/README-macos-lifecycle.md). The original gaps concern error propagation, state interpretation and recovery evidence. No change to the volume format, serialized control record, socket protocol, favorite XML or installer identity is needed.

## Stage 1 · FSR-MAC-002

The new check in test_fskit_volume_protocol.py failed on the baseline with `AssertionError: ('replace', 5, 0)`. With the shared macOS barrier fixed, all 14 default-flush and replacement cases passed, including EINTR and the three unsupported-operation codes. The strict worker checks and encrypted reopen also passed. The existing GUI, text restore and password-change call sites propagate the exception before the next header write. That ordering was traced in source. Direct header rewrites and power interruption were not exercised. Checkpoint against baseline consists of Platform/File.h, Platform/Unix/File.cpp and the two protocol test files.

## Stage 2 · STT-MAC-001 and STT-MAC-003

The baseline discovery harness failed with `APFS attach-only result disagreed with child mount evidence`. The batch harness failed the assertion `failed == !satisfied && ui.client.mounts == 1`. Both corrected paths now pass, including an unlisted child of the same container, a similarly numbered unrelated container, raw and partitioned layouts, incomplete evidence, true unmounted multi-volume inspection, hidden and read-only protection requests, matching folder aliases and independent entries. Whole-device lookup for teardown still works when the displayed row is unknown. The reported errors propagate to the CLI and GUI handlers. This checkpoint adds CoreMacOSX.cpp, UserInterface.cpp, Language.xml and their discovery and reliability fixtures to the Stage 1 diff.

## Stage 3 · FSR-MAC-004

The new marker checks in test_macos_discovery.py failed on the baseline with `worker lost a failed marker transition instead of retrying it`. `RecordPendingAttachment` now returns whether the marker is present on disk: it retries interruption, accepts an existing regular marker owned by the same user after `fstatat` verification, and reports a failed recording instead of setting the caller's flag. An unexpected entry such as a symlink is never accepted or removed. The worker retry loop records a failed marker with a two-second bounded backoff while the attachment stays unresolved, and removes it once resolved, treating an absent file as a completed removal and logging persistent failures with the session mount point. A worker that cannot remove its marker now exits with the marker still present, so the update preflight continues to block on truthful evidence. The updater itself is unchanged: with the flag divergence repaired, its fail-closed marker reading is accurate, and its six preflight tests pass.

## Verification

All checks ran against a fresh `git archive HEAD` build tree with the working-tree repairs applied, using the existing static wxWidgets 3.2.10 build, on macOS 27.2.1 arm64 with Xcode 27.2. The bundle, application and extension built successfully twice, once before and once after the Stage 3 change.

- test_macos_discovery.py with `--platform-archive` (Python 3.13): all sections pass, including the APFS attach-only counterexamples, the favorites confirmation checks and the three marker scenarios (failed create and remove retried, existing marker reconciled, unexpected symlink refused).
- test_macos_reliability.py with `--build-dir` and `--wx-config`: all nine sections pass.
- test_fskit_volume_protocol.py with `--build-dir`: all sections pass, including strict header sync, the encrypted reopen and replacement with the previous backup preserved.
- test_macos_local_fskit_update.py: 6 of 6 pass.
- test_fuset_cleanup.py, test_macos_filesystem_check.py, test_macos_build_target.py, test_macos_gui_lifecycle_preflight.py: pass.
- volume_read_test.cpp linked against the fresh Volume and Platform archives with the macOS defines, then test_volume_read.py's `check_volume` with the thread pool required: 5 of 5 fixtures pass.

## Closure

All four review findings are repaired and covered by focused regression tests. No volume format, cipher, installer or preference behavior changed. The signed deployment of this revision, live mount verification, reverse interoperability, Argon2id, hidden-volume and keyfile coverage remain the open gates listed in the review.

## Follow-up · audit of `74677f95`

An audit of the committed repairs found the following gaps. They are fixed in a later working-tree patch.

- **STT-MAC-001.** The check for contradictory kernel mounts covered only APFS images and ignored snapshot device names. A mounted partition of an HFS+ or exFAT image, or a mounted APFS snapshot such as `/dev/disk106s12s1`, still passed attach-only confirmation. Any mount on the image's disks now blocks confirmation when no folder is reported. A mounted APFS volume with a mounted snapshot stays available. An unmounted image with several APFS containers was also rejected in attach-only mode, and is now accepted when every container and volume is listed.
- **FSR-MAC-002.** macOS defines `EOPNOTSUPP` separately from `ENOTSUP`. It now counts as an unsupported operation in the device flush, the parent-directory sync and the writable-mount check. Disk nodes return `ENOTTY`, confirmed on a disposable image, and keep the fallback.
- **STT-MAC-003.** A later mount failure hid favorites already found incomplete, and an incomplete favorite suppressed the verbose list of volumes that did mount. Both are now reported. Discovery errors go to the system log.
- **FSR-MAC-004.** A successfully recorded marker could not be removed for two seconds, so a worker could exit first and leave updates blocked. Only failures are now delayed, the worker makes one more removal attempt on exit, and repeated failures are logged once.

A fresh FSKit build of the patched tree succeeded on macOS 27.2 arm64. The discovery, reliability, protocol, updater, cleanup, filesystem-check, preflight and build-target suites pass, with the signed-bundle check skipped, and all five volume fixtures decrypt correctly. The logging changes and the parent-directory sync change have no dedicated test. No signed build or live mount was tested.
