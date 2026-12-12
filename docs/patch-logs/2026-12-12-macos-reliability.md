# macOS reliability repairs

12 December 2026, 14:59 EST · Codex · VeraCrypt workspace on main at `6e6650dc`

The [follow-up audit](2026-12-12-reliability-follow-up.md) covers the committed patch at `0e4114ce` and subsequent fixes. The results below describe the initial repair session.

The [original review](../../MACOS-RELIABILITY-REVIEW-2026-12-12.md) supplies 12 findings. Its untracked file was the only initial change. This log records local repairs without installation, live media, signing, system changes or commits. The source traces and acceptance cases in that report apply to the same revision. They substitute for reproducing destructive or machine-specific operations.

## Plan and baseline

| Stage and finding | Priority and complexity | Current defect and behavior to preserve |
|---|---|---|
| A · WFG-UNIX-003 | P0 medium | UserInterface retries a mixed group with one force flag. Keep explicit force, order, cleanup warnings and Linux emergency handling. |
| A · WFG-UNIX-004 | P0 medium | CommandLineInterface treats empty as omitted. Preserve all when omitted, slot selection and valid paths. |
| A · REL-UNIX-012 | P1 medium | CoreUnix drops failed Linux controls. Keep foreign mounts out and process readable rows. |
| B · WFG-MAC-002 | P0 high | Both formatters swallow teardown errors. Keep FAT and successful creation, restore ownership first. |
| B · REL-MAC-010 | P1 high | Wizard blocks in native format. Logout starts counting after discovery. Preserve one formatter and ordered cleanup. |
| C · REL-UNIX-011 | P1 medium | XmlWriter truncates at construction. Preserve encoding, literal paths, explicit saves and deletion. |
| C · WFG-MAC-006 | P1 medium | FavoriteVolume saves temporary directories. Preserve explicit paths, blank attach-only imports, slot and protection. |
| D · REL-MAC-005 | P1 medium | CoreServiceRequest forwards inaccessible devices to an incompatible session. Keep accessible paths and file mounts. |
| D · WFG-MAC-007 | P1 high | Missing image evidence reaches mounted feedback. Keep late observation and identity checks. |
| D · WFG-MAC-008 | P2 medium | The macOS backend ignores some destinations and types. Preserve automatic routing, creation and none. |
| E · REL-MAC-001 | P1 high | Registration does not establish launch. Preserve the isolated host requirement for trials. |
| E · REL-MAC-009 | P2 medium | Worker and updater disagree on marker directory. Preserve independent busy checks. |

Five high and seven medium in the review. Six workflow and six reliability findings. Three P0, seven P1 and two P2. Four high-complexity and eight medium-complexity repairs.

A establishes selection and partial discovery before B uses dismount. B shares wizard and text completion paths. C establishes persistence before D checks the resulting user choices. E verifies activation and idle state independently of mount routing. The CLI help, FSKit migration record, reactivation guide, lifecycle tests, XML consumers and Linux FUSE implementation govern these interfaces. The report documents the initial mismatches. Stages share callers, so writes are sequential. Independent baseline checks run concurrently. Each stage below identifies its working-tree diff against the starting revision.

Baseline discovery and updater tests passed. Build-target checks passed with the signed-bundle test skipped. The notice checker flagged an existing missing notice in `src/Main/Unix/Main.cpp`. Native inactivity testing needs a live GUI. The English catalogue test requires a built tree and wx-config. Builds use an isolated source copy and the existing static wxWidgets 3.2.10 build.

## A · Selection, retries and partial discovery

Checkpoint A is the diff in CommandLineInterface, UserInterface, MainFrame, CoreUnix and MountedFilesystem, plus test_fuset_cleanup and test_macos_reliability. The isolated static macOS build linked before and after the edits. The cleanup harness passed with mixed failures, busy-only confirmation, decline, verbose success and unconfirmed cleanup. The new wx parser harness passed empty, omitted, root, trailing slash, ambiguity and partial inventory cases. The candidate test rejects unrelated names and backends. Linux failed-control ownership and live FUSE behavior remain source-traced only. Readable legacy controls still follow the prior read path. Later stages share the UI files but leave the retry set and argument guards intact.

## B · Native format and shutdown

Checkpoint B covers MacOSXFormatterDevice, VolumeCreationWizard, TextUserInterface, WaitDialog, GraphicUserInterface, CoreServiceProxy, CoreMacOSX, FSKitService, VolumeProtocol, Process and OperationDeadline. The initial incremental link reused callers compiled against the older wait method. A fresh isolated build linked successfully. A shared formatter now checks device publication and mount identity, preserves native arguments and waits for actual formatter exit before dismount. The GUI runs that sequence in its existing wait dialog. Injected formatter and cleanup success/failure combinations passed with exactly one dismount. The wizard preserves the file on uncertain cleanup. The non-Mac branches retain their native commands.

The discovery harness passed with the built Platform archive, including mixed identities and a real timed child under a nested deadline. Review caught a deadline applied to the reply instead of the flush client. The corrected waits, including retry sleeps, share the logout budget. The deadline is scoped to the current thread. Kernel calls, token closing and OS scheduling can still add latency. No timer kills a formatter. Rechecked A for all-unreadable Linux snapshots and gated automatic exit on complete discovery. Linux UI and live logout remain unrun.

## C · Favorites and XML

Checkpoint C covers FavoriteVolume, FavoriteVolumesDialog, MountOptionsDialog, MainFrame, UserInterface and Xml. The existing File::WriteDurably replacement path is used only on explicit Close. Every XmlWriter consumer calls Close, including history and hotkeys. The XML regression links real production code with a temporary settings directory. Tests passed for an abandoned save, a failed symlink replacement, trailing backslash and quoted text, migration of an expired FAT directory, custom folder, read-only, slot, attach-only and automatic round trips and intentional deletion. English catalogue loading passed. The automatically chosen folder is stored as an optional mountmode attribute. Old blank entries keep their original meaning. The native build linked and A/B regression checks in the same harness still passed. Rechecking B, the wizard now closes after reporting uncertain teardown to prevent an immediate repeat.

## D · Device routing, confirmation and custom destinations

Checkpoint D covers CoreServiceRequest, CoreUnix, CoreMacOSX, the command parser, mounted feedback, MainFrame, English strings, the GUI formatter error path and Unix help. The isolated native build and discovery checks passed. The simulated exFAT/APFS cases now pass the actual automatic flag and include a user-selected prefix-sharing folder. The prior fixture inferred intent from a folder name, the defect in 08. Real selection logic with simulated file opens confirmed direct read access, denied writes, permitted writes, unchanged file routing and dismount without reopening the device. Injected discovery and real temporary directories passed unknown, absent, wrong disk, changed instance, late publication, attach-only and alias checks. Readiness is checked before returning from the service because the legacy control record omits discovery hints. Pending operations retain their worker and surface an error. The new checks do not change the control format. The combined A–D harness passed. Actual macOS device permissions, native UI and launch are still host checks.

## E · Installed extension and interrupted updates

Checkpoint E covers `check_launch_job`, `check_pending_attachments`, `ensure_idle`, `update` and `publish` in the local updater, the routed FAT lifecycle and the preflight and updater fixtures. Readable stale launch records block replacement. The updater reports registration and enablement separately from launch and lifecycle verification. A smoke trial checks the kernel-reported executable on both active mounts, payload integrity and final cleanup. A resident extension alone can remain after the trial. Replacement still requires it to exit. The pending marker is checked in the original temporary parent even when the App Group path has disappeared. The older location, worker socket, reservation and image checks remain effective. No job, marker or worker is removed by those checks.

All 12 lifecycle preflight cases and six updater cases passed with simulated process, job and attachment results and temporary directories. Cases included a stale job, conflicting or missing process paths, marker without an App Group, independent socket and lock holds, and an extension still resident after dismount. The installed copy, the November host's stale job and recovery through rollback remain unverified.

## Re-audit of affected workflows

- Rechecked single, batch and automatic unmount, CLI argument selection, Linux list and exit, and the cleanup warning path. Only explicitly confirmed busy entries acquire force on retry. Unresolved controls prevent a verified-empty result. The final harness compiles the Linux discovery branch with simulated ownership and filesystems, supplementing the initial source review.
- Traced both creation flows through mount, formatter, ownership restoration, dismount and completion. An unfinished format stays on the worker and the wizard reports a slow formatter after 30 seconds. The logout deadline starts before discovery and applies to nested waits. Unfinished slots go to the system log.
- Rechecked menu, tray and Mount All Favorites against mount options, saved XML, the service reply and discovery. An unavailable custom folder now offers another folder or Automatic for that mount. Cancel leaves the saved choice intact. Legacy FAT migration now requires an absent path, preserving inaccessible paths. A fresh attach-only or detached row explains its state on Open. The organizer distinguishes Automatic and Attach only.
- The independent review identified batch error paths. Mount All Favorites now propagates an uncertain mount or cleanup instead of prompting a second time. The device scan distinguishes access denial from incorrect credentials when nothing mounts. The running extension check and the marker test target the actual process and directory layout. Rechecked that the updater still requires an isolated host for its disposable trial.

## Final regression inspection

The final source copy built from scratch with `make -j8 WXSTATIC=FULL WX_BUILD_DIR="$WX_BUILD" all` in its `src` directory on Apple silicon, macOS 27.2.1, using the macOS 27.2 SDK and static wxWidgets 3.2.10. The standalone Swift extension linked for arm64 macOS 26 and the activation probe compiled. The builds used private scratch directories. The C++ build retains existing typeid, unused value, variable length array and deprecation warnings. The Swift protocol fixture reports existing macOS 27 protocol deprecations.

| Focused verification | Result |
|---|---|
| [Reliability harness](../../Tests/test_macos_reliability.py) | Seven groups passed, including native wx parsing, error injection, XML with Unicode and literal backslashes, simulated folder choices, device access, mount confirmation and Linux discovery |
| [Discovery](../../Tests/test_macos_discovery.py) and [cleanup](../../Tests/test_fuset_cleanup.py) | 19 and seven checks passed respectively, including Finder identity and feedback, nested deadlines and mixed retries |
| [Native and Swift protocol](../../Tests/test_fskit_volume_protocol.py) | Passed all 13 groups after rerunning the local socket fixture with permission to bind its test socket |
| [Updater](../../Tests/test_macos_local_fskit_update.py), [lifecycle preflight](../../Tests/test_macos_gui_lifecycle_preflight.py) and [build targets](../../Tests/test_macos_build_target.py) | Six, 12 and seven cases passed respectively. The signed-bundle check skipped because `VC_TEST_FSKIT_DEV_BUNDLE` was unset |
| Filesystem-check identity, embedded English catalogue, translation formatting and modification notices | Passed, including 38 translation cases. The repository notice fixer also supplied a previously missing notice in `src/Main/Unix/Main.cpp`. Its behavior is unchanged |

The last pass checked the new folder recovery choices, fresh and stale Finder rows, a resident extension after a trial, the selection and deadline changes together and the shared XML callers. No further regression surfaced in these checks. The [review](../../MACOS-RELIABILITY-REVIEW-2026-12-12.md), [bug log](../../BUGLOG.md), [README](../../README.md), bundled installation, FAQ and Unix command help, [recovery guide](../../fskit-reactivation-runbook.md) and [test instructions](../../Tests/README-macos-lifecycle.md) now describe the relevant changes. Historical migration records are preserved. The extension architecture, control format and volume format are unchanged.

## Remaining verification

1. Keep the working installation until the [isolated FAT12 trial](../../Tests/README-macos-lifecycle.md#ordinary-fskit-fat-routing) passes on the intended Mac through install, update and rollback. The updater reads a Git commit. Local working-tree edits must be included in the chosen revision before that test. No installation or system registration was changed here.
2. Exercise GUI and text creation, delayed devices and formatter exit, direct device permissions, custom exFAT and APFS destinations, FAT favorite relaunch, Finder and a two-volume logout on disposable media. The deadline bounds the covered waits. Kernel operations and OS scheduling can still add time. The formatter is allowed to exit before any cleanup.
3. Verify native Linux FUSE ownership, CLI exit and GUI partial results with a service unavailable and recovered. Test a real full disk and interrupted save in disposable storage. The XML fixtures simulate failed publication and abandonment. No other platform build or broad suite was run.

**Status** · `completed_with_partial_verification`. All 12 findings have local changes across stages A–E. Live host acceptance is outstanding. No commit, installation or change to encryption was made.
