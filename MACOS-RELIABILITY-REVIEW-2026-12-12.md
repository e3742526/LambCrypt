# LambCrypt reliability, usability and compatibility review

**12 December 2026 · Recommendations only · `main` at `6e6650dc`**

**Repair update, 12 December 2026.** All twelve findings now have local changes. The [repair log](docs/patch-logs/2026-12-12-macos-reliability.md) maps each finding to the changes, focused tests and remaining live checks. The original assessment below describes the pre-repair revision. Its line numbers and test results refer to `6e6650dc`. The November host's launch state still needs verification on a dedicated Mac.

The [follow-up audit](docs/patch-logs/2026-12-12-reliability-follow-up.md) records additional fixes for mount confirmation, combined commands, partial discovery and the installed-app trial.

## Decision

**Keep the working installation available. Treat the FSKit replacement as a trial until the installed copy completes a write, dismount and read-only remount on the intended Mac.** The latest recorded installation passed registration and enablement checks, then failed its first mount. That result is specific to the November test host. The code has useful protections against stale disks and incomplete teardown, and the focused checks below passed on a newer SDK. They cannot establish whether the installed extension launches today.

The most consequential source findings affect **what happens after a successful format, which volumes a command selects, and when a retry becomes a forced unmount**. For everyday use, I would also prioritize reopening FAT favorites and explaining why an attached volume cannot open in Finder.

## Priorities

The order reflects potential harm and how early a failure blocks a user. **High** means a core operation can fail, act on an unintended volume or report misleading completion. **Medium** means a contained but material failure. No critical defect was established in the reviewed paths. Each finding links to its evidence, recommendation and acceptance checks.

| Order | Finding | Severity | Evidence and confidence | Recommended outcome |
|---|---|---|---|---|
| First | [01 · Installed extension](#rel-mac-001-verify-the-copy-that-actually-launches) | High on the recorded host | Historical failure confirmed, current status unknown | Verify the running copy and two mounts before switching |
| Next | [02 · Creation finishes despite cleanup errors](#wfg-mac-002-a-successful-format-can-hide-a-failed-dismount) | High | Confirmed in source | Separate format success from safe removal |
| Next | [03 · Force applies to mixed retries](#wfg-unix-003-force-can-reach-more-volumes-than-the-prompt-describes) | High | Confirmed in source | Default to cancel and confirm only named busy volumes |
| Next | [04 · Ambiguous CLI target](#wfg-unix-004-an-empty-selector-can-widen-an-unmount-request) | High | Confirmed resolver behavior, native input unverified | Reject supplied empty or unmatched targets |
| Next | [05 · Device access](#rel-mac-005-some-device-mounts-cannot-complete-after-elevation) | High for devices requiring elevation | Confirmed conditional path | Explain limitations before requesting administrator access |
| Daily use | [06 · FAT favorites](#wfg-mac-006-a-fat-favorite-remembers-a-folder-that-disappears) | Medium | Confirmed persistence mismatch | Preserve the user's mount choice across sessions |
| Daily use | [07 · Mount status and Finder](#wfg-mac-007-an-accepted-mount-can-still-have-no-usable-finder-location) | Medium | Confirmed reporting gap | Identify pending, attach-only and detached states consistently |
| Daily use | [08 · Custom mount requests](#wfg-mac-008-two-explicit-mount-choices-can-be-ignored) | Medium | Confirmed in source | Honor explicit choices or explain why they cannot apply |
| Recovery | [09 · Interrupted attachment marker](#rel-mac-009-recovery-instructions-and-the-updater-look-in-the-wrong-place-for-a-marker) | Medium | Confirmed location mismatch | Check the same marker the worker writes |
| Recovery | [10 · Slow formatting and logout](#rel-mac-010-slow-storage-can-occupy-the-wizard-or-logout-callback) | Medium | Likely, timing unmeasured | Keep the interface responsive and track unfinished operations |
| Shared paths | [11 · Preferences and favorites XML](#rel-unix-011-saving-preferences-can-erase-the-previous-good-copy) | Medium | Confirmed in source | Preserve the previous file during save |
| Shared paths | [12 · Linux volume discovery](#rel-unix-012-linux-can-omit-an-unreadable-volume-from-unmount-all) | Medium | Confirmed in source | Surface unreadable controls in list and unmount results |

## Findings and acceptance checks

### REL-MAC-001 Verify the copy that actually launches

**Recorded result.** On 23 November, the team-signed probe reported the correct enabled extension on arm64 macOS 26.6.2. The login session still referenced an old 1.29.3 scratch executable. Build 1.29.10 created a FAT12 container and failed to mount it. The test recorded clean teardown. See [the host record](FSKIT-MIGRATION.md#personal-use-verification-november-23-2026) at `FSKIT-MIGRATION.md:1182-1219` and the [recovery procedure](fskit-reactivation-runbook.md#diagnose-or-recover-activation). The diff from its source revision `704e98d2` to HEAD contains no changes under `src/`. Session state could still have changed.

**Why this matters.** The probe exits on the matching path and `isEnabled` in `Tests/check_fskit_activation.swift:63-74`. The updater accurately prints “Disposable mount testing was skipped” unless smoke testing was selected in `src/Setup/MacOSX/local_fskit_update.py:250-263`. It is possible to finish installation with launch still unverified. A higher build number alone did not resolve this incident.

**Recommendation.** Show separate results for installed, enabled, launched and tested. Put the [local updater procedure](fskit-reactivation-runbook.md#build-sign-and-install) first for personal use. Present the Homebrew build as a separate development option. The README currently links twice to a missing `#integrator-checklist` and recommends a Homebrew-linked build, whereas local verification requires system-only linkage. The bundled FAQ still suggests launching an older app with elevated privileges, incompatible with the FSKit session check.

- **Evidence** — `README.md:169-192`, `README.md:295-299`, `src/Setup/MacOSX/verify_fskit_bundle.sh:60-76`, `doc/html/en/Installing LambCrypt.html:44-55`, `doc/html/en/FAQ.html:718-741`, `src/Driver/FSKit/FSKitService.mm:97-110`. The help ships via `src/Main/Main.make:265`.
- **Acceptance** — Start from one installed copy on a dedicated test Mac. Confirm the launched executable belongs to that copy. Run the [routed FAT12 trial](Tests/README-macos-lifecycle.md#ordinary-fskit-fat-routing), compare the saved payload on read-only remount and confirm no image, mount, worker or reservation remains. Repeat after an update and a rollback. Show a distinct incomplete result when only enablement succeeds. Keep unrelated installations and system services untouched.

### WFG-MAC-002 A successful format can hide a failed dismount

**Observed in source.** For HFS+, exFAT and APFS creation, the wizard and text interface attach a temporary volume and schedule `Core->DismountVolume (finally_arg, true)` through `finally_do_arg`. That guard catches every exception with `catch (...) { }`. If formatting succeeds and detach, flush or worker exit fails, the normal path can still reach `FORMAT_FINISHED_INFO`. A user could unplug a drive or retry creation while cleanup remains unresolved. No loss of data was observed.

**Evidence** — `src/Core/VolumeCreator.h:79-93`, `src/Main/Forms/VolumeCreationWizard.cpp:837-854` and `src/Main/Forms/VolumeCreationWizard.cpp:944-968`, `src/Main/TextUserInterface.cpp:1192-1210` and `src/Main/TextUserInterface.cpp:1294-1306`, `src/Platform/Finally.h:27-36`. The FSKit error paths are explicit in `src/Core/Unix/MacOSX/CoreMacOSX.cpp:487-494` and `src/Core/Unix/MacOSX/CoreMacOSX.cpp:531-543`.

**Recommendation.** Make normal teardown a checked part of creation. Reserve best-effort cleanup for exceptional exits. Report “Formatted. Cleanup could not be confirmed. Keep the drive connected.” Identify the volume and the failed step, and return a nonzero CLI result. Preserve both causes if formatting also failed. Avoid changing the shared cleanup macro globally.

**Acceptance** — After a successful formatter exit, simulate a detach timeout, a flush error and a worker that stays alive, separately. Neither interface should report unconditional success or repeat the format. Verify normal completion once and keep the built-in FAT path independent.

### WFG-UNIX-003 Force can reach more volumes than the prompt describes

**Observed in source.** A busy volume and a volume with an unrelated retryable exception can both enter `volumesLeft`. Accepting the busy-volume question sets one `ignoreOpenFiles = true` for the next pass. If the other error clears, its retry also receives force. Explicit cleanup failures are excluded from this list. Even with just one volume the prompt defaults to Yes. An empty text line accepts it. EOF aborts, and the GUI implementation requires an affirmative result. Native Return-key focus was not tested.

**Evidence** — `src/Main/UserInterface.cpp:220-269` and `src/Main/UserInterface.cpp:310-356`, `src/Main/TextUserInterface.cpp:307-319` and `src/Main/TextUserInterface.cpp:1840-1848`, `src/Main/GraphicUserInterface.cpp:249-253` and `src/Main/GraphicUserInterface.cpp:2345-2347`. The setting reaches `-force` at `src/Core/Unix/MacOSX/CoreMacOSX.cpp:463-468` and auxiliary unmount at `src/Core/Unix/MacOSX/CoreMacOSX.cpp:581-600`.

**Recommendation.** Default the interactive prompt to Cancel. Name each busy volume and offer “Retry normally” and “Force unmount”. Track retry reasons per mount instance. Only pass force to volumes explicitly confirmed. Preserve deliberate noninteractive force requests.

**Acceptance** — Simulate A busy, B temporarily unavailable and C already detached with cleanup pending. Verify blank input and dismissal authorize no force. Confirming A must retry B normally and preserve C's warning. Test the same choices for a single volume.

### WFG-UNIX-004 An empty selector can widen an unmount request

**Observed in source.** The resolver uses an empty string for an omitted target and returns the whole list for `mountedVolumeSpec.empty()`. A supplied empty value reaching it has the same meaning. Separately, the trailing-separator comparison adds `GetPathSeparator()` to even an empty mount directory. On Unix that yields `/`, which can match multiple attach-only or unresolved-image rows. Those rows go straight to the dismount loop. The native shell and wx parser were not exercised, so this finding concerns the resolver's inputs. The separate slot lookup avoids this branch.

**Evidence** — `src/Main/CommandLineInterface.cpp:258-263`, `src/Main/CommandLineInterface.cpp:639-655`, `src/Main/CommandLineInterface.cpp:783-784` and `src/Main/CommandLineInterface.cpp:855-896`. Compare execution at `src/Main/UserInterface.cpp:1552-1559` with the documented scope at `src/Main/UserInterface.cpp:1615-1617` and `src/Main/UserInterface.cpp:1665-1669`.

**Recommendation.** Carry argument presence separately. Keep the documented all-volumes behavior when omitted. Reject a supplied blank target, ignore empty directory fields during path matching and refuse an ambiguous single target. Use identical selection rules for list, properties and unmount.

**Acceptance** — With a synthetic inventory of two attach-only volumes and one mounted folder, inspect selected IDs before any side effect. Blank and root selectors should select none. An omitted selector should select all three. A valid path, trailing slash or slot should select only its intended volume.

### REL-MAC-005 Some device mounts cannot complete after elevation

**Observed in source.** Select Device and Mount accepts a device path. When a read/write open fails, `MountVolumeRequest::RequiresElevation` routes the whole request to the elevated core, even for a requested read-only mount. Slot reservation calls `ApplicationGroupDirectory()`, which rejects `getuid() == 0` or differing user IDs with “FSKit requires an unprivileged macOS login session.” A successful administrator prompt cannot make that route work. This is conditional on access to the device. Directly accessible devices and ordinary file containers on external drives are distinct cases.

**Evidence** — `src/Main/Forms/MainFrame.cpp:1504-1513`, `src/Core/Unix/CoreServiceRequest.cpp:282-299`, `src/Core/Unix/CoreService.cpp:1518-1523`, `src/Core/Unix/CoreService.cpp:1246-1265` and `src/Core/Unix/CoreService.cpp:1363-1374`, `src/Core/Unix/CoreUnix.cpp:1336-1355` and `src/Core/Unix/CoreUnix.cpp:1446-1455`, `src/Driver/FSKit/FSKitService.mm:618-621` and `src/Driver/FSKit/FSKitService.mm:97-100`. Dismount repeats the read/write probe in `src/Core/Unix/CoreServiceRequest.cpp:100-115`.

**Recommendation.** Check the requested access mode before prompting. Until the complete device lifecycle is supported, explain the limitation at device selection and in the CLI. For full support, keep FSKit session work in the login context and separate it from device access. Avoid promising that running the application as administrator fixes the problem.

**Acceptance** — Use simulated direct, read-only and denied access, then a disposable virtual device. Verify selection, mount, list and dismount, including a read-only request and a permissions change before dismount. A subsequent file-container operation must still work.

### WFG-MAC-006 A FAT favorite remembers a folder that disappears

**Observed in source.** Default FAT mounts use a session directory like `/private/tmp/lambcrypt-fskit.XXXXXXXX/volume`. Add to Favorites copies `volume.MountPoint` into XML. Clean teardown removes that directory. Reopening the favorite passes the old path to `realpath` as an explicit destination. Clearing the text box does not reset an existing option. Saving an empty path instead means `NoFilesystem = true`, which would attach the image without opening a filesystem.

**Evidence** — `src/Driver/FSKit/FSKitService.mm:571-584` and `src/Driver/FSKit/FSKitService.mm:606-615`, `src/Core/Unix/MacOSX/CoreMacOSX.cpp:1033-1055` and `src/Core/Unix/MacOSX/CoreMacOSX.cpp:107-112`, `src/Main/Forms/MainFrame.cpp:242-249` and `src/Main/Forms/MainFrame.cpp:1145-1165`, `src/Main/Forms/FavoriteVolumesDialog.cpp:86-97`, `src/Main/FavoriteVolume.cpp:66-98`, `src/Main/Forms/MountOptionsDialog.cpp:260-262`.

**Recommendation.** Save the user's intent as Automatic, Custom folder or Attach only. Show that choice in the organizer. Recreate automatic paths per mount. Offer to repair old favorites with recognizable session paths while preserving valid custom paths, imported blank entries, slots and read-only settings. Do not overwrite a working favorite from a stale or unknown row.

**Acceptance** — Mount FAT16 with defaults, save it, dismount, relaunch and reopen from both the menu and Mount All Favorites. Expect a new folder with the original files. Repeat with a custom path containing spaces, an imported attach-only entry and an unavailable external folder. For the last case, offer to locate the folder or choose Automatic.

### WFG-MAC-007 An accepted mount can still have no usable Finder location

**Observed in source.** A failed image inventory clears the device and directory and leaves `DiscoveryUnknown`. A readable worker can still produce a volume result. If the fresh image evidence is absent or disagrees, the core asks the worker to observe later, then raises the mounted event. Verbose CLI output can say “Volume {0} has been mounted.” The main list can show “Status unavailable” or “Image detached”, while its Open command silently returns for an empty directory. The menu bar already hides that action. An intentionally attach-only request also lacks a folder.

**Evidence** — `src/Core/Unix/MacOSX/CoreMacOSX.cpp:643-669`, `src/Core/CoreBase.cpp:235-240`, `src/Core/Unix/CoreUnix.cpp:1755-1783`, `src/Main/UserInterface.cpp:820-841` and `src/Main/UserInterface.cpp:1496-1508`, `src/Main/Forms/MainFrame.cpp:1328-1336`, `src/Main/Forms/MainFrame.cpp:1748-1771` and `src/Main/Forms/MainFrame.cpp:2015-2021`. The passing test at `Tests/test_macos_discovery.py:838-848` verifies the handoff to the worker. It does not assert what the user sees.

**Recommendation.** Keep late observation and the existing identity checks. For an ordinary mount, briefly recheck the same image before reporting ready. If still uncertain, say “Waiting for macOS to confirm the mount” and offer Refresh. Distinguish attach-only, detached with cleanup remaining, and unavailable status in the list, context menu and verbose CLI. Keep the existing compact list columns stable for scripts. Suppress Open when it cannot work and explain why on double-click.

**Acceptance** — Feed unknown, absent, mismatched, late-valid and intentional attach-only observations into the full command and window handlers. Assert the messages, exit result, enabled actions and Finder target. Only a verified, current directory should open. A late success must never start a second attach.

### WFG-MAC-008 Two explicit mount choices can be ignored

**Observed in source.** The non-FAT path suppresses `-mountpoint` whenever a directory starts with `/Volumes/veracrypt`. This also catches an explicit folder such as `/Volumes/veracrypt-archive`. The FAT path already uses the captured `useDefaultMountPoint` decision. Separately, CLI help promises a filesystem type passed to the mount command. The Mac route accepts and carries that selection but auto-detects FAT or delegates to Disk Images. The special `none` option does work.

**Evidence** — `src/Core/Unix/CoreUnix.cpp:1446-1454` and `src/Core/Unix/CoreUnix.cpp:1668-1673`, `src/Core/Unix/MacOSX/CoreMacOSX.h:30`, `src/Core/Unix/MacOSX/CoreMacOSX.cpp:1024-1072`, `src/Main/CommandLineInterface.cpp:354-366`, `src/Core/MountOptions.cpp:142-152`, `src/Main/UserInterface.cpp:1696-1700` and `doc/html/en/Command Line Usage for Unix.html:172`.

**Recommendation.** Honor explicit paths independently of their spelling. Compare the final directory with the requested directory, accounting for valid aliases. Tell Mac users when type selection is automatic. Reject unsupported overrides before attaching, or enforce them and report mismatches. Preserve filesystem selection during creation.

**Acceptance** — For exFAT and single-volume APFS, compare omitted, normal custom and prefix-sharing custom destinations. Test a requested type that disagrees with the image, plus `none` and normal creation. Verify destination and user-visible outcome.

### REL-MAC-009 Recovery instructions and the updater look in the wrong place for a marker

**Observed in source.** A caller can disconnect before reporting the result of an attachment. The worker writes `attachment-pending` using the descriptor for the temporary mount **parent**. Its `io` socket lives in a separate **App Group** directory. The updater and its passing test look for the marker beside that socket. The recovery instructions direct attention to the App Group. Live sockets, locks, processes and images still independently block updates. The mismatch alone does not prove an unsafe installation.

**Evidence** — `src/Driver/FSKit/FSKitService.mm:92-95`, `src/Driver/FSKit/FSKitService.mm:288-295`, `src/Driver/FSKit/FSKitService.mm:627-628`, `src/Driver/FSKit/FSKitService.mm:647-648` and `src/Driver/FSKit/FSKitService.mm:695-696`, `src/Setup/MacOSX/local_fskit_update.py:123-142`, `Tests/test_macos_local_fskit_update.py:36-52`, `fskit-reactivation-runbook.md:140-146`.

**Recommendation.** Give the worker, updater, recovery guide and tests one agreed location and a way to identify the corresponding session. Recognize markers from existing builds. Explain the reason for a hold and the next diagnostic step. Never treat age alone as grounds to release a worker or delete its marker.

**Acceptance** — Recreate the real two-directory layout with only the marker present, then independently with a socket, a reservation and late media publication. Verify the appropriate hold and release after confirmed cleanup. An unrelated directory must not block updating.

### REL-MAC-010 Slow storage can occupy the wizard or logout callback

**Observed in source.** The wizard disables Abort, sleeps for two seconds, then invokes the native formatter synchronously. The direct and service routes use `Process::Execute` with default `timeOut = -1`. The wait does not recheck a missing virtual device. During logout, a separate four-second timer starts **after** discovery and controls retries between passes. A single dismount can spend up to 30 seconds in its detach helper alone. These are source-level timing limits. I did not measure a freeze or a failed logout.

**Evidence** — `src/Main/Forms/VolumeCreationWizard.cpp:815-824`, `src/Main/Forms/VolumeCreationWizard.cpp:853-868` and `src/Main/Forms/VolumeCreationWizard.cpp:944-953`, `src/Main/MacOSXFormatterDevice.h:178-189`, `src/Core/Unix/CoreService.cpp:1340-1347`, `src/Platform/Unix/Process.h:45` and `src/Platform/Unix/Process.cpp:615-624`. Compare `src/Main/GraphicUserInterface.cpp:1444-1467` and `src/Main/GraphicUserInterface.cpp:2441-2455` with `src/Core/Unix/MacOSX/CoreMacOSX.cpp:472-494`.

**Recommendation.** Recheck the intended device before formatting, move slow work off the window event loop and show the current step. Track the actual formatter until it finishes. A wait timeout alone must never authorize a second format or teardown underneath a running formatter. For logout, count discovery and each attempt against one overall budget and retain an actionable record of unfinished work.

**Acceptance** — Delay device publication and formatter exit independently. Confirm the window still processes events, only one formatter starts and no success appears early. Simulate a slow first volume and a healthy second volume on logout. Measure total callback time and verify both outcomes remain accounted for.

### REL-UNIX-011 Saving preferences can erase the previous good copy

**Observed in source.** The migration guide suggests copying XML settings and favorites. On the next save, `XmlWriter` opens the destination with `File::CreateWrite`, which includes `O_TRUNC`. It writes the in-memory document later in `Close()`. A failed write or interruption in between can leave an empty or incomplete file. This affects settings and favorites, independently of the contents of a volume.

**Evidence** — `README.md:239-253`, `src/Main/UserPreferences.cpp:262-265`, `src/Main/FavoriteVolume.cpp:53-79`, `src/Main/Xml.cpp:154-176` and `src/Platform/Unix/File.cpp:492-494` with `src/Platform/Unix/File.cpp:524`. An additional compatibility edge is that the reader treats a backslash before a closing attribute quote as an escape, while the writer emits backslashes literally. See `src/Main/Xml.cpp:116-131` and `src/Main/Xml.cpp:179-186`.

**Recommendation.** Validate a complete temporary sibling file, sync and close it, then replace the destination atomically. Report failed saves and retain the prior file. Preview imported settings before replacing existing favorites. Keep intentional deletion of an empty favorites list distinct from a failed save.

**Acceptance** — With disposable preferences, interrupt before publication and simulate a full disk. A fresh process must load the complete previous or new list. Include Unicode, spaces, ampersands, a trailing literal backslash, unknown preferences and intentional deletion in round trips.

### REL-UNIX-012 Linux can omit an unreadable volume from Unmount All

**Observed in source.** If a candidate's control read throws, only the Mac branch appends to `UnresolvedMounts`. Linux continues with the readable subset, which passes `IsComplete()`. With no readable entries the shared GUI can announce no mounted volumes. With some readable entries the unmount loop never receives the missing one. This is a discovery and reporting issue. No duplicate mount or data loss was demonstrated.

**Evidence** — `src/Core/Unix/CoreUnix.cpp:715-727`, `src/Core/Unix/CoreUnix.cpp:747-764` and `src/Core/Unix/CoreUnix.cpp:779-796`, `src/Volume/VolumeInfo.h:30-35`, `src/Main/UserInterface.cpp:167-182` and `src/Main/CommandLineInterface.cpp:855-871`. The Mac GUI already processes known volumes and reports an incomplete result at `src/Main/GraphicUserInterface.cpp:2471-2489`.

**Recommendation.** Identify genuine current-user candidates first. Retain unresolved entries, process verified ones, then report the partial result with a retry action. A broad substring match alone is insufficient grounds to block unrelated mounts.

**Acceptance** — On Linux, simulate one good control and one unreadable control, then all unreadable. Assert the exact attempted set, a visible partial result, a nonzero CLI outcome and successful recovery after the next readable sample. Include an unrelated mount whose name contains the prefix.

## Recommended verification order

1. **Prove the installed path first.** Follow 01 on an isolated Apple silicon Mac. Repeat on the oldest supported macOS 26 configuration and a current 27.x configuration. Record OS build, app build, actual extension path and outcome. Stop at the first unexplained attachment or leftover reservation.
2. **Exercise failure paths before routine use.** Test 02–05 with simulated failures and disposable targets. For the selector and force cases, capture intended calls without executing a real forced dismount. Verify GUI and CLI results separately.
3. **Run a normal working day.** From a fresh profile and then a copy of an older profile, create and reopen a favorite, mount a custom directory, open in Finder, keep one file busy, retry normally and eject. Check FAT12/16/32, HFS+, exFAT, GPT-backed APFS and unpartitioned APFS separately. Verify a second APFS volume causes an explained refusal and clean rollback. Compare payloads after read-only remount. Use [the filesystem trials](Tests/README-macos-lifecycle.md#signed-exfat-and-apfs-integration) for the relevant cases.
4. **Test interruption and upgrades.** Include unavailable external storage, sleep/wake, logout with two volumes, late attachment, update, rollback and restart. Record both the on-screen result and remaining worker, image, mount and reservation state. Use copies throughout. Historical worker-only results do not cover this sequence.
5. **Protect the checks that run without mounting.** Add the five focused checks below and Swift type-checking to a Mac CI job. Keep signed lifecycle runs on an isolated test host. The checked-in workflows currently select Ubuntu runners in `.github/workflows/build-linux.yml:105-106`, `.github/workflows/build-linux-big-endian.yml:82`, `.github/workflows/test-wxbuild.yml:32-33` and `.github/workflows/xmlvalidate.yml:36`.

## Review record

The source pass covered the clean `main` checkout at `6e6650dc5205e4bebdfaa523493565b2a899d060`. I reviewed the current macOS FSKit route, shared Unix actions, bundled help, build files and tests before reading past audit conclusions. The two tables below record the initial evidence and controls that worked as intended. I did not install or launch a bundle, attach media, or test security or encryption.

### Workflow evidence from the initial source pass

| User action and test case | What the code actually does | Source location and limit |
|---|---|---|
| Create an exFAT, HFS+ or APFS volume, then fail final dismount | Both completion paths rely on a scope guard that discards exceptions. The formatter itself has no deadline. | `src/Main/Forms/VolumeCreationWizard.cpp:853-854`, `src/Main/TextUserInterface.cpp:1209-1210`, `src/Platform/Finally.h:28-33`, `src/Main/MacOSXFormatterDevice.h:178-189`. No actual failure induced. |
| Select a device that needs administrator access | The mount request moves to a service whose identity FSKit rejects during reservation. | `src/Core/Unix/CoreServiceRequest.cpp:282-299`, `src/Driver/FSKit/FSKitService.mm:97-100`. Device access varies. |
| Save a default FAT mount as a favorite, dismount and reopen | The session directory is removed. The favorite treats it as an explicit destination. A blank directory has attach-only meaning. | `src/Driver/FSKit/FSKitService.mm:606-615`, `src/Main/Forms/MainFrame.cpp:242-249`, `src/Main/FavoriteVolume.cpp:83-98`. No interactive replay. |
| Request an explicit directory or filesystem | A path prefix can override the user's choice. The Mac mount route uses detection despite the CLI type option. | `src/Core/Unix/MacOSX/CoreMacOSX.cpp:1024-1072`, `src/Main/CommandLineInterface.cpp:354-366`. |
| Lose image inventory while the control channel works | An unknown result can reach the mounted event and CLI success. The list view distinguishes unknown from absent, while the Open menu can still do nothing. | `src/Core/Unix/CoreUnix.cpp:1755-1783`, `src/Main/Forms/MainFrame.cpp:1748-1771`, `src/Main/UserInterface.cpp:1496-1508`. No live timing measurement. |
| Supply an empty or root directory selector to a command | Empty input and an omitted selector converge. Adding a separator to an empty mount directory can match root. | `src/Main/CommandLineInterface.cpp:783-784` and `src/Main/CommandLineInterface.cpp:855-896`. Native parser behavior untested. |
| Retry busy and mixed-error dismounts | Force is configured as the affirmative default and can reach unrelated retries in the same batch. | `src/Main/UserInterface.cpp:250-269` and `src/Main/UserInterface.cpp:316-356`. Native focus untested. |
| Log out with several slow volumes | The retry clock starts after discovery. Synchronous calls have separate timeouts. | `src/Main/GraphicUserInterface.cpp:1448-1467`. No live logout. |
| Update after interrupted attachment or follow the FAQ | The pending marker and the updater check use different directories. The FAQ still offers an old bundle and launch method. | `src/Driver/FSKit/FSKitService.mm:288-295`, `src/Setup/MacOSX/local_fskit_update.py:123-130`, `doc/html/en/FAQ.html:718-741`. Live endpoints and locks also block updates. |

### Controls checked in the initial pass

| Attempted failure | Result |
|---|---|
| Reuse a stale Finder selection or replace its mount | Identity and freshness are checked again before opening. See `src/Main/Forms/MainFrame.cpp:1751-1766`. |
| Detach when inventory conflicts or a disk number changes | The active route checks identity and verifies absence after detach. See `src/Core/Unix/MacOSX/CoreMacOSX.cpp:378-389` and `src/Core/Unix/MacOSX/CoreMacOSX.cpp:513-527`. |
| Retry a rejected attach option indefinitely | The rejected option is removed before another attempt. See `src/Core/Unix/MacOSX/CoreMacOSX.cpp:1093-1107`. |
| Send oversized requests or leave control discovery waiting | The worker checks the transfer size and discovery shares a one-second socket deadline. See `src/Driver/FSKit/VolumeProtocol.cpp:201-207` and `src/Driver/FSKit/VolumeProtocol.cpp:260-269`. |
| Update with active media or a reserved slot | The updater checks both before publishing. See `src/Setup/MacOSX/local_fskit_update.py:105-142` and `src/Setup/MacOSX/local_fskit_update.py:174-184`. |

### Tests and limits

I used `git status --short`, `git rev-parse HEAD`, `git ls-files`, `git log`, `git diff 704e98d2 HEAD -- src`, targeted searches and line-by-line caller and consumer checks. The initial review covered the nine workflow scenarios above, with additional checks of installation, XML saves and Linux discovery during reconciliation. Both reviews used this same sample. I ran five focused Python test programs and two Swift type checks in fresh processes on arm64 macOS 27.2.1.

| Check run with `python3 -B` | Result | What it establishes |
|---|---|---|
| `Tests/test_macos_discovery.py` | Passed, 17 reported groups | Extracted production methods with simulated inventories, helpers and view state. Includes FAT routing, APFS layouts, identity checks, startup rollback and late observation. |
| `Tests/test_macos_filesystem_check.py` | Passed | Synthetic registry and command substitutes reject recycled disk numbers, changed boot sessions and uncertain media. |
| `Tests/test_macos_gui_lifecycle_preflight.py` | 11 passed | Simulated preflight, teardown and disposable media selection. No real GUI input. |
| `Tests/test_macos_local_fskit_update.py` | 3 passed | Version ordering and simulated busy states. The marker fixture differs from production as described in 09. |
| `Tests/test_macos_build_target.py` | 7 passed, 1 skipped | Wrapper settings and bundle metadata. The signed development bundle check lacked `VC_TEST_FSKIT_DEV_BUNDLE`. |

Both `xcrun --sdk macosx swiftc -typecheck` checks passed with SDK 27.2, Swift 6.4.2 and target `arm64-apple-macos26.0`. The extension check covered `FileSystem.swift` and `VolumeConnection.swift` together in application-extension mode. The second checked `Tests/check_fskit_activation.swift` without running it. No full app build, signing, registration, mount, restart or host diagnostics occurred.

**Confidence.** High for the cited branch logic, configuration and documentation. Runtime effects on other Macs remain estimates. Native timing, GUI keyboard behavior, power interruption, service relaunch and the present installed state remain unverified. No end-to-end persistence claim relies on a passing simulation. The optional platform archive, broad suite, native Linux and BSD testing, inherited Windows code, security and encryption were outside this review. The project identifies Apple silicon macOS 26+ as primary in `README.md:95-100` and explicitly excludes Windows builds at `README.md:143-151`.

### Comparison with earlier evidence

The initial source review was recorded before opening prior conclusions. A second reviewer checked the conditional device, favorite, selector, force and marker paths. Historical claims below were checked against the current source. The scope was the current checkout, so a finding here does not automatically establish a regression introduced by the latest merge.

| Evidence | Current disposition |
|---|---|
| [November installation matrix](FSKIT-MIGRATION.md#personal-use-verification-november-23-2026), especially `FSKIT-MIGRATION.md:1234-1260` | 01 combines the first-pass documentation gap with historical launch evidence. Earlier working HFS+, FAT, exFAT and GPT APFS trials remain useful. Installed activation, unpartitioned APFS creation, GUI creation, sleep, external storage and runnable rollback still need current evidence. |
| [November repair record](codex-audit-aggregation-23NOV2026.md), F1–F6 at `codex-audit-aggregation-23NOV2026.md:15-20` and `codex-audit-aggregation-23NOV2026.md:55-56` | Poll backoff, late observation, strict identity checks and local file exclusion are present at `src/Driver/FSKit/FSKitService.mm:335-342`, `src/Driver/FSKit/FSKitService.mm:395-408`, `src/Core/Unix/MacOSX/CoreMacOSX.cpp:358-365` and `src/Core/Unix/CoreUnix.cpp:1423-1443`. F4 added a marker. Finding 09 concerns its reader. F6's hypothetical device reuse after validation remains unproven. |
| [Earlier Unix review](mistral-audit-all-23NOV2026.md), ARC-VC-002, CAS-006/008 and NEG-008 at `mistral-audit-all-23NOV2026.md:157-172` and `mistral-audit-all-23NOV2026.md:235-236` | 05 independently identifies a narrower failure. Only requests flagged for elevation take the elevated path. The Mac GUI handles partial discovery. Linux omission 12 was rechecked during reconciliation. Mac CI coverage is still missing, but the wrapper now selects FSKit by default at `src/Makefile:317-323`. |
| [Earlier settings review](gem-hydrogen--audit-all-23NOV2026.md), DAT-XML-001 and REC-PREF-001 at `gem-hydrogen--audit-all-23NOV2026.md:141-142` | 11 was added during reconciliation. Both the truncation and parsing mechanisms remain in current source. Other findings 02–04, 06–08 and 10 came from the initial pass. |

### Operational impact and estimated effort

Estimates cover implementation and validation. S indicates a local change with focused tests, M spans several handlers or workflows, and L needs coordination across processes or native hardware checks. A Mac maintainer should own the installed-path and device decisions. The remaining work can be assigned to a developer with the indicated test environment. These are suggested responsibilities only.

| Finding | Scope, side effect and visibility | Recovery and retry | Estimate and main cost |
|---|---|---|---|
| 01 | Host, app installation, visible at first mount | Preserve working copy. Recheck actual launch before another install. | M · installation guide, host verification and rollback |
| 02 | Creation, file and worker, silent after apparent success | Check cleanup first. Repeating format is unsafe. | M · two interfaces and injected errors |
| 03 | Batch, open files and processes, prompt hides the affected set | A remount cannot restore all open handles. Avoid blind retry. | M · per-volume state and prompt tests |
| 04 | Command, selected volumes, impact visible after unmount | Reopen after checking state. Repeating an ambiguous command is unsafe. | S · argument handling and selection tests |
| 05 | Device workflow, visible refusal | Repeating the same elevation cannot resolve it. | S for early explanation, L for full device support |
| 06 | Local favorite, file, visible next session | Repair the saved choice. Repeating the same path fails. | M · persistence, import and organizer |
| 07 | Mount workflow, process and display, misleading result | Refresh before retrying. Do not start a duplicate attach. | M · discovery and UI/CLI feedback |
| 08 | Mount workflow, location and type, visible after attach | Verify destination and unmount before another attempt. | S · option handling and help |
| 09 | Updater, session marker, silent mismatch | Inspect existing state. Recheck after verified release. | M · worker, updater, fixture and runbook |
| 10 | Application, process wait, visible delay | Check operation state before a retry. | L · scheduling, cancellation and native measurements |
| 11 | Local settings, file, possibly visible only on restart | A prior copy may be required. Avoid saving over a partial file. | M · atomic replacement and fault tests |
| 12 | Linux session, missing row, silent omission | Rediscover first. Retry only identified mounts. | M · candidate filtering and Linux tests |

### Coverage and follow-up

The catalog reviews used Reliability 3.1 and Workflow/GUI 3.3. The following index ties their checks to the findings and controls above. A negative result applies only to the named path.

| Checks | Result |
|---|---|
| REL-001–003, 009–011, 014–015 | Startup, degradation, classification, defaults, missing signals and partial success are covered by 01–03, 05–08 and 12. The module query itself distinguishes a missing, disabled or differently registered copy in `src/Driver/FSKit/FSKitService.mm:52-88`. |
| REL-004, 005, 013 | No retry storm established in the attach-option retry or late-media backoff. Request size is bounded. Retention after an inconclusive handoff is deliberate. See 09 and the controls above. Exhaustion under load remains unmeasured. |
| REL-006–008, 012 | Deadlines, interruption, non-atomic persistence and cleanup are covered by 02 and 09–11. |
| WFG-001–005, 008–009, 011–013, 015 | Completion, CLI/UI differences, stale persisted state, missing steps, diagnosis and scope are covered by 02–09 and 12. The list rejects superseded discovery generations at `src/Main/Forms/MainFrame.cpp:1945-1971`. |
| WFG-006–007 | 03 covers affirmative defaults and excess force scope. The GUI requires an affirmative return. No dismissal bypass was identified in that dialog. |
| WFG-010, 014 | No disabled Finder action bypass was established. The handler rechecks freshness and identity. The primary list labels unknown image state at `src/Main/Forms/MainFrame.cpp:2016-2020`. See 07 for the separate CLI and empty-folder issue. |

#### Skill escalation

| Findings | Primary review | Suggested follow-up and reason |
|---|---|---|
| 01, 05, 09, 10 | Reliability | Resource lifecycle and recovery for actual extension launch, retained workers and measured deadlines |
| 02–04, 06–08 | Workflow/GUI | State transitions and input/output handling for per-volume completion, selection and replay |
| 11, 12 | Reliability | Persistence recovery and operator feedback for interrupted saves and incomplete discovery |
