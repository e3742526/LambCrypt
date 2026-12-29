"""Exercise the real wx argument handling and persistence code without mounting anything."""
import argparse
from pathlib import Path
import shlex
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def section(file, start, end):
    source = (SRC / file).read_text()
    pos = source.index(start)
    return source[pos:source.index(end, pos)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--wx-config", type=Path, required=True)
    args = parser.parse_args()

    def wx(*flags):
        return shlex.split(subprocess.check_output(
            [args.wx_config, "--unicode", "--static", *flags], text=True))

    cli = "Main/CommandLineInterface.cpp"
    program = r"""
#include "Main/Xml.h"
#include "Main/Application.h"
#include "Main/FavoriteVolume.h"
#include "Main/UserInterfaceException.h"
#include <sys/stat.h>
#include "Platform/SystemLog.h"
#include <unistd.h>
#include "Core/VolumeCreator.h"
#include "Main/MacOSXFormatterDevice.h"
#include "Core/CoreException.h"
#include "Volume/VolumeInfo.h"
#include <wx/cmdline.h>
#include <wx/filename.h>
#include <cassert>
#include <fstream>
#include <iostream>
#include <set>
using namespace std;
namespace VeraCrypt {
FilePath Application::GetConfigFilePath(const wxString &, bool) { return FilePath("favorites.xml"); }

void CheckPersistence() {
    const FilePath path("favorites.xml");
    const DirectoryPath custom(L"/Volumes/Café & b \"example\" \\");
    auto favorite = make_shared<FavoriteVolume>(VolumePath("/a"), custom, 3, true, false);
    auto attach = make_shared<FavoriteVolume>(VolumePath("/b"), DirectoryPath(), 4, false, false);
    auto legacy = make_shared<FavoriteVolume>(VolumePath("/c"),
        DirectoryPath("/private/tmp/lambcrypt-fskit.aB1234cd/volume"), 5, false, false);
    FavoriteVolume::SaveList({favorite, attach, legacy});
    {
        XmlWriter interrupted(path);
        interrupted.WriteNode(XmlNode(L"incomplete"));
        assert(FavoriteVolume::LoadList().size() == 3);
    }
    auto list = FavoriteVolume::LoadList();
    assert(list.size() == 3);
    auto i = list.begin();
    MountOptions customOptions, attachOptions, autoOptions;
    (*i++)->ToMountOptions(customOptions);
    assert(customOptions.MountPoint && *customOptions.MountPoint == custom);
    assert(customOptions.Protection == VolumeProtection::ReadOnly && customOptions.SlotNumber == 3);
    (*i++)->ToMountOptions(attachOptions);
    assert(!attachOptions.MountPoint && attachOptions.NoFilesystem);
    (*i)->ToMountOptions(autoOptions);
    assert(!autoOptions.MountPoint && !autoOptions.NoFilesystem && autoOptions.SlotNumber == 5);
    FavoriteVolume::SaveList(list);
    assert(FavoriteVolume::LoadList().back()->Automatic);
    auto refused = [](const char *name) {
        try {
            XmlWriter failed{FilePath(name)};
            failed.WriteNode(XmlNode(L"wrong"));
            failed.Close();
        } catch (const SystemException &) { return true; }
        return false;
    };
    // A dangling link and a link to another owner's file are not followed.
    assert(symlink("missing.xml", "dangling.xml") == 0 && refused("dangling.xml"));
    assert(symlink("/etc/hosts", "foreign.xml") == 0 && refused("foreign.xml"));
    assert(chmod(".", 0500) == 0 && refused("favorites.xml") && chmod(".", 0700) == 0);
    assert(FavoriteVolume::LoadList().size() == 3);
    // A settings file kept elsewhere and linked into place stays linked.
    assert(symlink("favorites.xml", "alias.xml") == 0 && !refused("alias.xml"));
    struct stat link;
    assert(lstat("alias.xml", &link) == 0 && S_ISLNK(link.st_mode));
    ifstream saved("favorites.xml");
    assert(string(istreambuf_iterator<char>(saved), {}).find("wrong") != string::npos);
    FavoriteVolume::SaveList({});
    assert(!path.IsFile());
    cout << "PASS: abandoned XML, failed save, linked settings, custom and legacy paths, attach-only, automatic and deletion\n";
}

namespace FolderTest {
static int answer = wxID_CANCEL, prompts = 0;
static DirectoryPath selected;
static struct { bool NonInteractive = false; } prefs;
static struct { wxString operator[](const char *) const { return {}; } } LangString;
static wxString StringFormatter(const wxString &, const wstring &) { return {}; }
struct wxMessageDialog {
    wxMessageDialog(void *, const wxString &, const wxString &, int) { ++prompts; }
    void SetYesNoLabels(const wxString &, const wxString &) {}
    int ShowModal() { return answer; }
};
struct GraphicUserInterface {
    void *GetActiveWindow() const { return nullptr; }
    const decltype(prefs) &GetPreferences() const { return prefs; }
    DirectoryPath SelectDirectory(void *, const wxString &) const { return selected; }
    bool ResolveFavoriteMountPoint(MountOptions &) const;
};
""" + section("Main/GraphicUserInterface.cpp", "bool GraphicUserInterface::ResolveFavoriteMountPoint", "#endif") + r"""
void Check() {
    GraphicUserInterface gui;
    FavoriteVolume saved(VolumePath("/test"), DirectoryPath("missing"), 7, true, false);
    MountOptions options;
    saved.ToMountOptions(options);
    prefs.NonInteractive = true;
    assert(gui.ResolveFavoriteMountPoint(options) && prompts == 0);
    prefs.NonInteractive = false;
    assert(!gui.ResolveFavoriteMountPoint(options));
    answer = wxID_YES;
    assert(!gui.ResolveFavoriteMountPoint(options));
    selected = DirectoryPath(".");
    assert(gui.ResolveFavoriteMountPoint(options) && *options.MountPoint == selected);
    assert(gui.ResolveFavoriteMountPoint(options) && prompts == 3);
    saved.ToMountOptions(options);
    answer = wxID_NO;
    assert(gui.ResolveFavoriteMountPoint(options) && !options.MountPoint && !options.NoFilesystem);
    assert(saved.MountPoint == DirectoryPath("missing") && options.SlotNumber == 7);
    assert(options.Protection == VolumeProtection::ReadOnly);
    cout << "PASS: missing favorite folder, cancel, locate and automatic without changing saved choice\n";
}
}
""" + section("Core/Unix/CoreUnix.cpp", "template <typename Refresh>\n\tstatic bool ConfirmFSKitMount", "#endif") + r"""
void CheckMountResult() {
    auto v = make_shared<VolumeInfo>();
    v->SlotNumber = 1;
    v->SerialInstanceNumber = 23;
    v->Path = VolumePath("/a");
    auto next = v->Clone();
    const DevicePath disk("/dev/disk42");
    auto refresh = [&] { return next; };
    assert(!ConfirmFSKitMount(v, disk, false, refresh));
    next->Discovery = VolumeInfo::ImageAbsent;
    assert(!ConfirmFSKitMount(v, disk, false, refresh));
    next->Discovery = VolumeInfo::ImageAttached;
    next->VirtualDevice = DevicePath("/dev/disk90s1");
    next->DiskImageDevice = DevicePath("/dev/disk88");
    assert(!ConfirmFSKitMount(v, disk, false, refresh));
    next = v->Clone();
    next->DiskImageDevice = disk;
    ++next->SerialInstanceNumber;
    assert(!ConfirmFSKitMount(v, disk, true, refresh));
    --next->SerialInstanceNumber;
    assert(!ConfirmFSKitMount(v, disk, false, refresh));
    assert(ConfirmFSKitMount(v, disk, true, refresh));
    next = v->Clone();
    next->MountPoint = DirectoryPath("/here");
    assert(ConfirmFSKitMount(v, disk, false, refresh));
    assert(v->MountPoint == DirectoryPath("/here"));
    assert(!ConfirmFSKitMount(v, disk, true, refresh));
    assert(mkdir("custom", 0700) == 0 && symlink("custom", "link") == 0);
    assert(SameMountDirectory(DirectoryPath("custom"), DirectoryPath("link")));
    assert(!SameMountDirectory(DirectoryPath("custom"), DirectoryPath(".")));
    cout << "PASS: pending, stale, mismatched, attach-only, late mount and directory identity\n";
}

namespace DeviceTest {
struct Path {
    bool device = true;
    bool IsDevice() const { return device; }
    operator wstring() const { return L"fixture"; }
};
struct Settings { Path *PathValue; VolumeProtection::Enum Protection; };
static bool writable = false, readable = true;
static int calls = 0;
struct File {
    enum Mode { OpenRead, OpenReadWrite };
    void Open(const Path &, Mode mode) {
        ++calls;
        if (!readable || (mode == OpenReadWrite && !writable)) throw SystemException(SRC_POS, EACCES);
    }
};
struct MountVolumeRequest {
    Settings *Options;
    bool RequiresElevation() const;
};
struct DismountVolumeRequest { bool RequiresElevation() const; };
""" + section("Core/Unix/CoreServiceRequest.cpp", "bool MountVolumeRequest::RequiresElevation", "void MountVolumeRequest::SerializeData").replace("Options->Path", "Options->PathValue") + section("Core/Unix/CoreServiceRequest.cpp", "bool DismountVolumeRequest::RequiresElevation", "void DismountVolumeRequest::SerializeData") + r"""
void Check() {
    Path path;
    Settings options{&path, VolumeProtection::ReadOnly};
    MountVolumeRequest mount{&options};
    assert(!mount.RequiresElevation());
    options.Protection = VolumeProtection::None;
    try { mount.RequiresElevation(); assert(false); } catch (const SystemException &e) { assert(e.GetErrorCode() == EACCES); }
    writable = true;
    assert(!mount.RequiresElevation());
    readable = false;
    assert(!DismountVolumeRequest().RequiresElevation());
    path.device = false;
    assert(!mount.RequiresElevation() && calls == 3);
    cout << "PASS: device access modes, permission change, dismount and file routing\n";
}
}
// Used by the favorites and command-line checks below.
wxString UserInterface::ExceptionToMessage(const exception &) { return "no driver"; }
""" + section("Main/UserInterface.cpp", "static wstring NormalizeVolumePathKey", "void UserInterface::MountAllDeviceHostedVolumes") + r"""
namespace FavoriteBatch {
struct BusyScope { explicit BusyScope(void *) {} };
struct FavoritePasswordCache { static void Clear() {} };
struct CloseSecurityTokenSessionsAfterMountScope { explicit CloseSecurityTokenSessionsAfterMountScope(bool) {} };
struct Token { static void CloseAllSessions() {} };
static struct { wxString operator[](const char *key) const { return key; } } LangString;
static wxString StringFormatter(const wxString &key, const wstring &path) { return key + wxString(path); }
struct UserInterface {
    struct Settings {
        bool NonInteractive = true, CachePasswordDuringMultipleMount = false, CloseSecurityTokenSessionsAfterMount = false;
    } Preferences;
    const Settings &GetPreferences() const { return Preferences; }
    struct Command { bool ArgCacheFavorites = false; } command;
    Command *CmdLine = &command;
    struct MountCore {
        shared_ptr<VolumeInfo> existing = make_shared<VolumeInfo>();
        bool unavailable = false;
        bool mountFails = false;
        bool driverMissing = false;
        int mounts = 0;
        shared_ptr<VolumeInfo> GetMountedVolume(const VolumePath &path) {
            if (unavailable && path == VolumePath("/a")) throw VolumeDiscoveryFailed(SRC_POS, L"/a");
            return path == VolumePath("/a") ? existing : nullptr;
        }
        shared_ptr<VolumeInfo> MountVolume(MountOptions &options) {
            ++mounts;
            if (driverMissing && *options.Path != VolumePath("/b")) throw KernelExfatDriverUnavailable(SRC_POS);
            assert(*options.Path == VolumePath("/b"));
            if (mountFails) throw runtime_error("mount failed");
            auto result = make_shared<VolumeInfo>();
            result->Protection = VolumeProtection::None;
            result->MasterKeyVulnerable = false;
            return result;
        }
    } client;
    MountCore *Core = &client;
    void ShowInfo(const wxString &) {}
    wxString warning;
    void ShowWarning(const wxString &message) { warning = message; }
    bool ResolveFavoriteMountPoint(MountOptions &) { return true; }
    shared_ptr<VolumeInfo> MountBatchVolume(MountOptions &, bool = true) { abort(); }
    shared_ptr<VolumeInfo> MountVolumeWithProtectionRecovery(MountOptions &, const PasswordException &) { abort(); }
    void MountAllFavoriteVolumes(MountOptions &, AutoMountResult &);
};
""" + section("Main/UserInterface.cpp", "#ifdef VC_MACOSX_FSKIT\n\tstatic bool FavoriteMountSatisfied", "shared_ptr <VolumeInfo> UserInterface::MountVolume (") + r"""
// One volume without a kernel driver must not stop the volumes after it, and a
// later pass must not unlock it again unless its filesystem is not needed.
void CheckDriverErrors() {
    assert(mkdir("devices", 0700) == 0 && symlink("devices", "devices-link") == 0);
    auto missing = make_shared<FavoriteVolume>(VolumePath("devices/c"), DirectoryPath(), 1, false, false);
    auto alias = make_shared<FavoriteVolume>(VolumePath("devices-link/c"), DirectoryPath(), 2, false, false);
    auto good = make_shared<FavoriteVolume>(VolumePath("/b"), DirectoryPath(), 3, false, false);
    ofstream("devices/c").put('x');
    for (auto f : {missing, alias, good}) f->Automatic = true;
    for (bool interactive : {false, true}) {
        FavoriteVolume::SaveList({missing, alias, good});
        UserInterface ui;
        ui.Preferences.NonInteractive = !interactive;
        ui.client.driverMissing = true;
        MountOptions options;
        AutoMountResult result;
        ui.MountAllFavoriteVolumes(options, result);
        assert(ui.client.mounts == 2 && result.Volumes.size() == 1);
        assert(result.DriverErrors.size() == 1 && result.DriverErrors.front().Contains("devices/c: no driver"));
        ui.MountAllFavoriteVolumes(options, result);
        assert(ui.client.mounts == 3 && result.Volumes.size() == 2 && result.DriverErrors.size() == 1);
        assert(result.HasDriverError(VolumePath("devices/c")) && !result.HasDriverError(VolumePath("/b")));
        // Attaching without a filesystem needs no driver, so it is still tried.
        missing->Automatic = false;
        FavoriteVolume::SaveList({missing});
        ui.MountAllFavoriteVolumes(options, result);
        assert(ui.client.mounts == 4);
        missing->Automatic = true;
    }
    FavoriteVolume::SaveList({});
    cout << "PASS: missing filesystem driver skips one volume, once, and keeps completed mounts\n";
}
void Check() {
    CheckDriverErrors();
    UserInterface ui;
    auto current = ui.client.existing;
    current->Path = VolumePath("/a");
    current->VirtualDevice = DevicePath("/dev/disk42");
    current->Protection = VolumeProtection::None;
    auto first = make_shared<FavoriteVolume>(current->Path, DirectoryPath(), 1, false, false);
    auto second = make_shared<FavoriteVolume>(VolumePath("/b"), DirectoryPath(), 2, false, false);
    first->Automatic = second->Automatic = true;
    MountOptions options;
    auto check = [&](bool satisfied) {
        FavoriteVolume::SaveList({first, second});
        ui.client.mounts = 0;
        bool failed = false;
        AutoMountResult result;
        try { ui.MountAllFavoriteVolumes(options, result); }
        catch (const ErrorMessage &e) {
            failed = true;
            assert(e.operator wxString().Contains("/a"));
        }
        assert(failed == !satisfied && ui.client.mounts == 1 && result.Volumes.size() == 1);
    };
    current->Discovery = VolumeInfo::ImageAbsent;
    check(false);
    current->Discovery = VolumeInfo::DiscoveryUnknown;
    check(false);
    ui.client.unavailable = true;
    check(false);
    ui.client.mountFails = true;
    AutoMountResult none;
    try { ui.MountAllFavoriteVolumes(options, none); assert(false); }
    catch (const runtime_error &) {}
    assert(none.Volumes.empty() && ui.warning.Contains("/a"));
    ui.client.mountFails = false;
    ui.client.unavailable = false;
    current->Discovery = VolumeInfo::ImageAttached;
    check(false);
    options.NoFilesystem = true;
    check(true);
    options.NoFilesystem = false;
    first->Automatic = false;
    check(true);
    assert(mkdir("saved", 0700) == 0 && symlink("saved", "saved-link") == 0);
    current->MountPoint = DirectoryPath("saved");
    check(false);
    first->Automatic = true;
    check(true);
    options.Protection = VolumeProtection::HiddenVolumeReadOnly;
    check(false);
    current->Protection = VolumeProtection::HiddenVolumeReadOnly;
    check(true);
    options.Protection = VolumeProtection::None;
    first->ReadOnly = true;
    check(false);
    current->Protection = VolumeProtection::ReadOnly;
    check(true);
    first->Automatic = false;
    first->MountPoint = DirectoryPath("different");
    check(false);
    first->MountPoint = DirectoryPath("saved-link");
    check(true);
    check(true);
    FavoriteVolume::SaveList({});
    cout << "PASS: existing favorites require confirmed state, folder and protection while independent entries proceed\n";
}
}
namespace BatchTest {
struct FSKitDeviceAccessDenied {};
struct CommandId { enum Enum { AutoMountDevices, AutoMountFavorites, AutoMountDevicesFavorites, MountVolume }; };
struct Command { CommandId::Enum ArgCommand; MountOptions ArgMountOptions; };
struct MissingArgument { explicit MissingArgument(const string &) {} };
static UserInterfaceType::Enum interfaceType = UserInterfaceType::Text;
struct Application {
    static void SetExitCode(int) { assert(false); }
    static UserInterfaceType::Enum GetUserInterfaceType() { return interfaceType; }
};
static struct { bool StartBackgroundTask; } background, *CmdLine = &background;
static struct { wxString operator[](const char *key) const { return key; } } LangString;
static wxString StringFormatter(const wxString &key, const wstring &) { return key; }
struct UserInterface {
    struct { bool NonInteractive = true; bool Verbose = true; bool OpenExplorerWindowAfterMount = true; } Preferences;
    struct MountCore {
        int lookups = 0;
        shared_ptr<VolumeInfo> GetMountedVolume(const VolumePath &) { ++lookups; return {}; }
        shared_ptr<VolumeInfo> MountVolume(MountOptions &) { return make_shared<VolumeInfo>(); }
    } client;
    MountCore *Core = &client;
    shared_ptr<VolumeInfo> MountVolume(MountOptions &options) { return Core->MountVolume(options); }
    void OpenExplorerWindow(const DirectoryPath &) { assert(false); }
    int devices = 0, favorites = 0;
    mutable int reports = 0;
    bool denied = true, driverMissing = false;
    mutable int errors = 0;
    bool favoriteFailure = false, warned = false;
    void ShowWarning(const char *) { warned = true; }
    void ShowInfo(const wxString &) const { ++reports; }
    void ShowError(const wxString &) const { ++errors; }
    void ReportDriverErrors(const list<wxString> &) const;
    void ReportMountedVolumes(const VolumeInfoList &) const;
    void MountAllDeviceHostedVolumes(MountOptions &, AutoMountResult &result) {
        ++devices;
        if (denied) throw FSKitDeviceAccessDenied();
        if (driverMissing) result.AppendDriverError(VolumePath("/c"), KernelExfatDriverUnavailable(SRC_POS));
        else result.Volumes.push_back(make_shared<VolumeInfo>());
    }
    void MountAllFavoriteVolumes(MountOptions &, AutoMountResult &result) {
        ++favorites;
        result.Volumes.push_back(make_shared<VolumeInfo>());
        if (favoriteFailure) throw runtime_error("favorite failed");
    }
    bool Run(Command &cmdLine) {
        {
""" + section("Main/UserInterface.cpp", "AutoMountResult autoMountResult;", "case CommandId::BackupHeaders:") + r"""
    }
};
""" + section("Main/UserInterface.cpp", "void UserInterface::ReportDriverErrors", "bool UserInterface::ProcessCommandLine ()") + r"""
void Check() {
    for (auto mode : {CommandId::AutoMountDevices, CommandId::AutoMountFavorites, CommandId::AutoMountDevicesFavorites}) {
        for (bool denied : {true, false}) {
            Command cmd;
            cmd.ArgCommand = mode;
            UserInterface ui;
            ui.denied = denied;
            bool failed = false;
            try { assert(ui.Run(cmd)); } catch (const FSKitDeviceAccessDenied &) { failed = true; }
            assert(failed == (denied && mode != CommandId::AutoMountFavorites));
            assert(ui.devices == (mode != CommandId::AutoMountFavorites));
            assert(ui.favorites == (mode != CommandId::AutoMountDevices));
            assert(ui.reports == (!failed || mode == CommandId::AutoMountDevicesFavorites));
        }
    }
    Command cmd;
    cmd.ArgCommand = CommandId::AutoMountDevicesFavorites;
    UserInterface both;
    both.favoriteFailure = true;
    try { both.Run(cmd); assert(false); } catch (const runtime_error &) {}
    assert(both.warned && both.devices == 1 && both.favorites == 1 && both.reports == 1);
    // A missing driver fails the command only after favorites are mounted and
    // reported. A GUI background task keeps running for the volumes that did mount.
    for (auto type : {UserInterfaceType::Text, UserInterfaceType::Graphic}) for (bool task : {false, true}) {
        interfaceType = type;
        background.StartBackgroundTask = task;
        UserInterface partial;
        partial.denied = false;
        partial.driverMissing = true;
        bool aborted = false;
        try { assert(partial.Run(cmd)); } catch (const UserAbort &) { aborted = true; }
        assert(aborted == !(task && type == UserInterfaceType::Graphic));
        assert(partial.favorites == 1 && partial.reports == 1 && partial.errors == 1);
    }
    interfaceType = UserInterfaceType::Text;
    cmd.ArgCommand = CommandId::MountVolume;
    UserInterface missing;
    try { missing.Run(cmd); assert(false); } catch (const MissingArgument &) {}
    assert(missing.client.lookups == 0);
    cmd.ArgMountOptions.Path = make_shared<VolumePath>("/test");
    assert(missing.Run(cmd) && missing.client.lookups == 1);
    cout << "PASS: denied device scan preserves favorites, verbose success and failure status\n";
}
}
struct LinuxMount {
    DirectoryPath MountPoint;
    string Device, Type;
""" + section("Core/Unix/MountedFilesystem.h", "bool IsLinuxAuxiliary", "#endif") + r"""
};
// Exercise the Linux branch over synthetic mount rows, with no /proc access.
namespace LinuxDiscovery {
using MountedFilesystem = LinuxMount;
using MountedFilesystemList = list<shared_ptr<MountedFilesystem>>;
struct CoreUnix {
    MountedFilesystemList rows;
    bool readable = true;
    uid_t requester = getuid();
    uid_t GetRealUserId() const { return requester; }
    string GetFuseMountDirPrefix() const { return ".veracrypt_aux_mnt"; }
    MountedFilesystemList GetMountedFilesystems(const DevicePath & = {}) const { return rows; }
    shared_ptr<VolumeInfo> ReadAuxiliaryVolumeInfo(const DirectoryPath &p) const {
        if (readable && p == rows.front()->MountPoint) return make_shared<VolumeInfo>();
        throw runtime_error("unreadable control");
    }
    void UpdateMountedVolumeInfo(shared_ptr<VolumeInfo>) const {}
    VolumeDiscoveryResult GetMountedVolumesWithStatus(const VolumePath & = {}) const;
};
#undef TC_MACOSX
#define TC_LINUX
""" + section("Core/Unix/CoreUnix.cpp", "VolumeDiscoveryResult CoreUnix::GetMountedVolumesWithStatus",
              "\n#ifdef TC_MACOSX\n\tvoid CoreUnix::UpdateMountedVolumesInfo") + r"""
#undef TC_LINUX
#define TC_MACOSX
void Check() {
    CoreUnix core;
    for (auto name : {".veracrypt_aux_mnt-a", ".veracrypt_aux_mnt-b", "other.veracrypt_aux_mnt-c"}) {
        assert(mkdir(name, 0700) == 0);
        core.rows.push_back(make_shared<LinuxMount>(LinuxMount{DirectoryPath(name), "veracrypt", "fuse.veracrypt"}));
    }
    auto partial = core.GetMountedVolumesWithStatus();
    assert(partial.Volumes.size() == 1 && partial.UnresolvedMounts.size() == 1);
    core.readable = false;
    auto unavailable = core.GetMountedVolumesWithStatus();
    assert(unavailable.Volumes.empty() && unavailable.UnresolvedMounts.size() == 2);
    core.requester = getuid() + 1;
    assert(core.GetMountedVolumesWithStatus().IsComplete());
    core.requester = getuid();
    core.readable = true;
    core.rows.resize(1);
    auto restored = core.GetMountedVolumesWithStatus();
    assert(restored.IsComplete() && restored.Volumes.size() == 1);
    cout << "PASS: Linux mixed, unreadable, unrelated, foreign and recovered mount discovery\n";
}
}
struct FakeCore {
    VolumeDiscoveryResult state;
    VolumeDiscoveryResult GetMountedVolumesWithStatus() const { return state; }
} inventory;
#define CommandLineInterface TestCLI
#undef throw_err
#define Core (&inventory)
#define throw_err(msg) throw runtime_error("rejected")
class CommandLineInterface {
public:
    list<DirectoryPath> ArgUnresolvedMounts;
    VolumeInfoList GetMountedVolumes(const wxString &);
    VolumeInfoList Select(int argc, char **argv) {
        wxCmdLineParser parser;
        parser.SetCmdLine(argc, argv);
        parser.AddSwitch("u", "unmount");
        parser.AddParam("path", wxCMD_LINE_VAL_STRING, wxCMD_LINE_PARAM_OPTIONAL | wxCMD_LINE_PARAM_MULTIPLE);
        if (parser.Parse(false)) throw runtime_error("parse error");
        bool param1IsMountedVolumeSpec = true;
        VolumeInfoList ArgVolumes;
""" + section(cli, "if (param1IsMountedVolumeSpec)\n\t\t{\n\t\t\t// Only omission", "#ifdef TC_LINUX") + r"""
        return ArgVolumes;
    }
};
""" + section(cli, "VolumeInfoList CommandLineInterface::GetMountedVolumes", "shared_ptr<VolumePassword> ToUTF8") + r"""
void CheckFormat() {
    for (bool failed : {false, true}) for (bool pending : {false, true}) {
        int calls = 0;
        try {
            RunMacFormatAndDismount(VolumePath("/test"), [&] {
                assert(++calls == 1);
                if (failed) throw runtime_error("formatter error");
            }, [&] {
                assert(++calls == 2);
                if (pending) throw runtime_error("worker still running");
            });
            assert(!pending && !failed);
        } catch (const DismountServiceCleanupFailed &e) {
            assert(pending && e.GetSubject().find(L"/test") != wstring::npos);
            assert(e.GetSubject().find(L"worker still running") != wstring::npos);
            if (failed) assert(e.GetSubject().find(L"formatter error") != wstring::npos);
        } catch (const runtime_error &) {
            assert(failed && !pending);
        }
        assert(calls == 2);
    }
    cout << "PASS: formatter and teardown outcomes, exactly once and in order\n";
}
void CheckSelection() {
    LinuxMount aux = {DirectoryPath("/tmp/.veracrypt_aux_mnt-123"), "veracrypt", "fuse.veracrypt"};
    assert(aux.IsLinuxAuxiliaryMountCandidate(".veracrypt_aux_mnt"));
    aux.Type = "ext4";
    assert(!aux.IsLinuxAuxiliaryMountCandidate(".veracrypt_aux_mnt"));
    aux.Type = "fuse.veracrypt";
    aux.MountPoint = DirectoryPath("/tmp/unrelated.veracrypt_aux_mnt-123");
    assert(!aux.IsLinuxAuxiliaryMountCandidate(".veracrypt_aux_mnt"));
    for (auto path : {"/a","/b","/c"}) {
        auto v = make_shared<VolumeInfo>();
        v->Path = VolumePath(path);
        inventory.state.Volumes.push_back(v);
    }
    auto c = inventory.state.Volumes.back();
    c->MountPoint = DirectoryPath("/here");
    CommandLineInterface cli;
    char name[] = "test", unmount[] = "-u", empty[] = "", root[] = "/", folder[] = "/here/";
    char *argv[] = {name, unmount, empty, nullptr};
    assert(cli.Select(2, argv).size() == 3);
    for (char *bad : {empty, root}) {
        argv[2] = bad;
        try { cli.Select(3, argv); assert(false); } catch (const runtime_error &) {}
    }
    argv[2] = folder;
    assert(cli.Select(3, argv) == VolumeInfoList{c});
    inventory.state.Volumes.front()->MountPoint = c->MountPoint;
    try { cli.Select(3, argv); assert(false); } catch (const runtime_error &) {}
    inventory.state.UnresolvedMounts.push_back(DirectoryPath("/missing"));
    assert(cli.Select(2, argv).size() == 3 && cli.ArgUnresolvedMounts.size() == 1);
    cout << "PASS: omitted, empty, root, trailing slash, ambiguous and partial selections\n";
}
}
int main() {
    VeraCrypt::CheckSelection();
    VeraCrypt::CheckFormat();
    VeraCrypt::CheckPersistence();
    VeraCrypt::FolderTest::Check();
    VeraCrypt::CheckMountResult();
    VeraCrypt::FavoriteBatch::Check();
    VeraCrypt::DeviceTest::Check();
    VeraCrypt::BatchTest::Check();
    VeraCrypt::LinuxDiscovery::Check();
}
"""
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        unit = work / "test.cpp"
        unit.write_text(program)
        includes = ["-I" + str(SRC / p) for p in
                    ("", "Main", "Common", "Crypto", "Crypto/Argon2/include", "PKCS11")]
        subprocess.run([
            "xcrun", "--sdk", "macosx", "clang++", "-std=c++11", "-mmacosx-version-min=26.0",
            "-DTC_UNIX", "-DVC_MACOSX_FSKIT", "-DTC_BSD", "-DTC_MACOSX", "-DARGON2_NO_THREADS", *includes,
            *wx("--cxxflags"), unit, SRC / "Main/Xml.cpp", SRC / "Main/FavoriteVolume.cpp",
            *(args.build_dir.resolve() / p for p in ("Core/Core.a", "Volume/Volume.a", "Platform/Platform.a")),
            *wx("--libs", "base"), "-Wl,-dead_strip", "-o", work / "checks",
        ], check=True, timeout=60)
        subprocess.run([work / "checks"], check=True, timeout=15, cwd=work)


if __name__ == "__main__":
    main()
