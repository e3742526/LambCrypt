#!/usr/bin/env python3
# Copyright (c) 2026 LambCrypt contributors
# Governed by the Apache License 2.0, the full text of which is contained in
# the file License.txt included in LambCrypt binary and source code
# distribution packages.
"""Check that --export-token-keyfile never replaces a file without consent.

Run after building LambCrypt: python3 Tests/test_token_export_overwrite.py
Compiles the production method with a scripted token and terminal, and links the
real file code from --build-dir. No token, GUI or mounted volume is needed.
"""

import argparse
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r'''
#include "Platform/Platform.h"
#include "Common/Tcdefs.h"
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <sys/stat.h>
#include <unistd.h>

namespace VeraCrypt {
struct wxString : std::wstring {
    wxString (const wchar_t *text) : std::wstring (text) {}
    static wxString Format (const wchar_t *format, const wchar_t *) { return wxString (format); }
};
struct Refused {};
#define throw_err(message) do { (void) (message); throw Refused(); } while (false)
#define _(s) L##s

static struct { bool ArgForce; } CommandLine, *CmdLine = &CommandLine;
static struct { bool Consent; int Prompts; wstring Output; } Terminal;
static const string TokenData (64, 'k');

struct TokenKeyfile {
    void GetKeyfileData (vector <uint8> &data) const { data.assign (TokenData.begin(), TokenData.end()); }
};
struct Token {
    static shared_ptr <TokenKeyfile> getTokenKeyfile (const wstring &) { return make_shared <TokenKeyfile> (); }
};
class TextUserInterface {
public:
    struct { bool NonInteractive; } Preferences;
    wstring AskString (const wxString &) const { return L"token://slot/1/file/key"; }
    FilePath AskFilePath () const { return FilePath (Terminal.Output); }
    bool AskYesNo (const wxString &, bool, bool) const { ++Terminal.Prompts; return Terminal.Consent; }
    void ExportTokenKeyfile () const;
};
// PRODUCTION_METHOD

enum Result { Exported, Aborted, RefusedOverwrite, Failed };
static Result Export (const string &path, bool force, bool consent, bool nonInteractive) {
    CommandLine.ArgForce = force;
    Terminal.Consent = consent;
    Terminal.Prompts = 0;
    Terminal.Output = StringConverter::ToWide (path);
    TextUserInterface ui;
    ui.Preferences.NonInteractive = nonInteractive;
    try { ui.ExportTokenKeyfile(); return Exported; }
    catch (const UserAbort &) { return Aborted; }
    catch (const Refused &) { return RefusedOverwrite; }
    catch (const SystemException &) { return Failed; }
}
static string Read (const string &path) {
    std::ifstream file (path.c_str(), std::ios::binary);
    return string (std::istreambuf_iterator <char> (file), std::istreambuf_iterator <char> ());
}
static void Save (const string &path) { std::ofstream (path.c_str(), std::ios::binary) << "another volume's keyfile"; }
static void Require (bool condition, const char *message) {
    if (!condition) throw std::runtime_error (message);
}
static void Run (const string &directory) {
    const string path = directory + "/keyfile", saved = "another volume's keyfile";
    Require (Export (path, false, false, false) == Exported && Terminal.Prompts == 0 && Read (path) == TokenData,
        "a new file was not exported directly");
    struct stat info;
    Require (stat (path.c_str(), &info) == 0 && (info.st_mode & 0777) == 0600, "an exported keyfile is readable by others");

    Save (path);
    Require (Export (path, false, false, false) == Aborted && Terminal.Prompts == 1 && Read (path) == saved,
        "a declined export replaced an existing file");
    Require (Export (path, false, false, true) == RefusedOverwrite && Terminal.Prompts == 0 && Read (path) == saved,
        "a non-interactive export replaced an existing file");
    Require (Export (path, false, true, false) == Exported && Terminal.Prompts == 1 && Read (path) == TokenData,
        "a confirmed export did not replace the file");
    Save (path);
    Require (Export (path, true, false, true) == Exported && Terminal.Prompts == 0 && Read (path) == TokenData,
        "--force did not replace the file");

    const string link = directory + "/link";
    Save (path);
    Require (symlink (path.c_str(), link.c_str()) == 0, "could not create a link fixture");
    Require (Export (link, true, false, false) == Failed && Read (path) == saved, "an export wrote through a symbolic link");
}
}

int main (int argc, char **argv) {
    if (argc != 2) return 2;
    try { VeraCrypt::Run (argv[1]); }
    catch (const std::exception &e) { std::cerr << "FAIL: " << e.what() << '\n'; return 1; }
    std::cout << "PASS: token export creates, confirms, refuses and forces replacement as documented\n";
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, default=ROOT / "src")
    args = parser.parse_args()
    source = (ROOT / "src/Main/TextUserInterface.cpp").read_text(encoding="utf-8")
    start = source.index("\tvoid TextUserInterface::ExportTokenKeyfile")
    method = source[start:source.index("\tshared_ptr <GetStringFunctor> TextUserInterface::", start)]
    darwin = sys.platform == "darwin"
    with tempfile.TemporaryDirectory(prefix="vc-token-export-") as temporary:
        work = Path(temporary)
        unit = work / "token_export.cpp"
        unit.write_text(HARNESS.replace("// PRODUCTION_METHOD", method), encoding="utf-8")
        command = shlex.split(os.environ.get("CXX", "c++")) + ["-std=c++11", "-DTC_UNIX"]
        command += ["-DTC_MACOSX"] if darwin else ["-DTC_LINUX"]
        command += ["-I" + str(ROOT / "src"), str(unit), str(args.build_dir.resolve() / "Platform/Platform.a")]
        command += ["-Wl,-dead_strip"] if darwin else ["-Wl,--gc-sections", "-pthread", "-ldl"]
        command += ["-o", str(work / "token_export")]
        subprocess.run(command, check=True, timeout=120)
        outputs = work / "outputs"
        outputs.mkdir()
        subprocess.run([str(work / "token_export"), str(outputs)], check=True, timeout=20)


if __name__ == "__main__":
    main()
