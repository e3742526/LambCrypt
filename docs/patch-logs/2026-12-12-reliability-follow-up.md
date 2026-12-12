# Follow-up audit of the macOS reliability patch

12 December 2026, 15:26 EST · Codex · `main` at `0e4114ce` · Initial worktree clean

I reviewed the changes from `6e6650dc` through `0e4114ce`, including the app, service, worker, updater, and the verification fixtures. The [earlier patch log](2026-12-12-macos-reliability.md) maps the original 12 findings. The baseline app linked in an isolated build. The baseline updater, lifecycle preflight and modification notice checks passed. This pass is limited to reliability, usability and compatibility. No live volumes or installed apps are involved.

## Findings and repair order

| ID and original finding | Priority, severity and effort | Evidence in the audited commit | Behavior to preserve |
|---|---|---|---|
| A1 · WFG-MAC-007/008 | P1 high, medium | `ConfirmFSKitMount` used `attachOnly || !volume->MountPoint.IsEmpty()`. An unexpected mounted folder satisfied an attach-only request. | A matching attachment without a folder succeeds. Never repeat the attach. |
| A2 · WFG-MAC-006/007 | P1 high, medium | `UpdateMountedVolumeInfo` trusted a nonempty Disk Images folder and swallowed errors resolving a missing one. A stale directory could reach Finder or favorites. | Keep current device and folder pairs, independent verification on detach, and genuine attach-only rows. |
| B1 · REL-MAC-005 | P1 medium, medium | `MountAllDeviceHostedVolumes` threw on access denial before `ProcessCommandLine` reached the favorites branch. | Preserve the error and a failing exit. Run independent file favorites once. |
| B2 · REL-UNIX-012 | P1 medium, medium | The discovery warning followed `DismountVolumes` in CLI and both GUI callers. An exception, including cancellation, bypassed it. | Keep the cause, busy decision and cleanup details, and only attempt verified mounts. |
| B3 · Adjacent CLI issue | P1 high, low | The existing Finder shortcut dereferenced `*cmdLine.ArgMountOptions.Path` before the missing-argument check. | A pathless command reaches argument validation or interactive selection. Valid paths still support the shortcut. |
| C1 · REL-MAC-001 | P2 medium, low | The lifecycle script used `assert stream.write(payload) == len(payload)` and an assertion for the remount hash. Python optimization removes those operations. | Ordinary runs still verify both passes. Prevent a trial with disabled checks. |

There were five gaps in the earlier repair and one adjacent defect, totaling three high and three medium findings. Four fixes required medium effort and two required low effort. The branch and test-harness defects are confirmed. Effects on a live Mac are conditional. A changes discovery before B consumes it. C checks the independent updater and trial boundary. Codex owns each change and the associated focused verification. Checkpoints below refer to the working diff from `0e4114ce`.

## A · Mount confirmation and discovery

The added assertions failed against the starting code for an unexpected mount on an attach-only request and a missing kernel mount for a reported folder. The repair in `CoreUnix.cpp` requires the requested folder state. `CoreMacOSX.cpp` and its header pair the Disk Images list with a single kernel mount snapshot. A contradiction leaves the row unknown. The destructive lookup still takes fresh evidence separately. The reliability harness and discovery fixture passed after the fixes, including reuse of the folder by another device, the correct synthesized APFS child, FAT routing and unchanged rollback. A test double initially returned the list fixture for unrelated directory probes. Restricting it to the requested directory restored the separate FAT preflight test.

## B · Batch commands and reports

The command fixture first failed because a rejected device scan skipped the requested favorites. The dismount fixture failed because cancellation hid a missing control. The corrections in `UserInterface.cpp`, its header and `GraphicUserInterface.cpp` preserve a specific device access failure until independent favorites have run. Verbose output includes successful favorites before the command reports the device error. If both fail, the access warning precedes the favorite failure. Unmount All now preserves the discovery diagnostic alongside a teardown error or canceled force request. Tests in `test_macos_reliability.py` and `test_fuset_cleanup.py` passed for the combined and separate commands, both failures, partial inventory, busy refusal, uncertain cleanup and successful retries. A also passed again in the shared harness.

Adjacent inspection found a pre-existing missing-path dereference in `ProcessCommandLine` when Open Finder after mount was enabled. The option now checks for a path before querying a mounted volume. The existing missing-argument or interactive selection logic handles its absence.

## C · Activation trial

The optimized interpreter initially ran the lifecycle script with assertions stripped. The preflight regression failed before the fix and now proves that `-O` exits before host interaction. The updater explicitly enables assertions for its child. The lifecycle script rejects optimization on direct invocation. All 13 lifecycle preflight tests and six updater tests passed. Seven build-target tests passed and the signed-bundle case skipped because `VC_TEST_FSKIT_DEV_BUNDLE` was unset. No existing copy was replaced.

## Re-audit of related workflows

| Boundary and original findings | Verification and remaining limits |
|---|---|
| Installer → registration → running process → trial, 01 and 09 | Inspected `local_fskit_update.py`, `test_macos_gui_lifecycle.py` and the FSKit worker's marker and reservation handling. The script runs with assertions enabled or exits before doing work. The updater still separates registration from launch and checks independent cleanup conditions. Process and job records were simulated. |
| Wizard and text interface → formatter → teardown, 02 and 10 | Traced `VolumeCreationWizard.cpp`, `WaitDialog.h`, `MacOSXFormatterDevice.h`, `TextUserInterface.cpp`, `CoreServiceProxy.h`, `Process.cpp`, `OperationDeadline.h`, `FSKitService.mm` and `VolumeProtocol.cpp`. Injected formatter and cleanup errors did not authorize a second format. The nested process deadline passed. Logout wall time and native window behavior remain unmeasured. |
| CLI and GUI → selection → dismount, 03, 04 and 12 | Checked `CommandLineInterface.cpp`, `UserInterface.cpp`, `GraphicUserInterface.cpp`, `MountedFilesystem.h`, `CoreLinux.cpp`, `FuseService.cpp` and the shared Unix core. Empty and ambiguous input remained rejected. Retries kept the named busy set. Incomplete discovery with a canceled force request still surfaced the unreadable control. Linux coverage used simulated mount records. |
| Device and favorite → mount → Finder, 05 through 08 | Checked `CoreServiceRequest.cpp`, `CoreService.cpp`, `CoreBase.cpp`, `CoreFreeBSD.cpp`, both Unix and macOS mount implementations, `VolumeInfo.cpp`, `MainFrame.cpp` and both favorite dialogs. Discovery compares the mounted child device with the kernel entry and retains the parent for APFS teardown. The simulated CLI issued zero volume lookups for missing input and one for a supplied path. |
| Saved settings → XML replacement and reload, 06 and 11 | Inspected `FavoriteVolume.cpp`, `Xml.cpp` and Unix `File.cpp`. The failure, abandonment and reload checks continued to preserve the prior settings. No format or encryption changes were needed. |

The reliability checks for false success, silent degradation, swallowed or misclassified errors, partial results, cleanup and missing feedback produced A1–B2. The command default and test configuration checks produced B3 and C1. No additional defect was established in the reviewed startup, retry, resource use, timeout, interruption, replacement or unbounded-work paths. A formatter with no exit still requires attention. The app deliberately waits for it before teardown. These results apply only to the reviewed patch and its callers.

## Final regression inspection

A fresh Apple silicon macOS build linked using the existing static wxWidgets 3.2.10 build in an isolated source copy. The baseline and repaired builds had the same compiler warning categories. A final pass against the repaired build ran the [focused checks](../../Tests/README-macos-lifecycle.md). All 19 discovery checks, eight cleanup groups, eight reliability groups and the embedded English catalogue check passed. The filesystem identity check, updater and preflight tests, applicable build-target cases, modification notice check and `git diff --check` also passed. The additional cases cover a kernel-only FAT folder, disappearance of that folder, a reused folder, a synthesized APFS device, both failures in a combined command and a missing CLI path. The original review, patch log, bug log, Unix CLI help and macOS test instructions link or describe the changes.

**Status** · `completed_with_partial_verification`. Six fixes are local and uncommitted. No installation, live mount, system setting or service was changed. The signed-development-bundle check was skipped. The remaining acceptance step is the [routed FAT12 trial](../../Tests/README-macos-lifecycle.md#ordinary-fskit-fat-routing) on an isolated provisioned Mac with a build containing these changes. Also verify live APFS and exFAT, Finder, formatter and logout timing, and native Linux FUSE. The broad suite was outside this targeted check.
