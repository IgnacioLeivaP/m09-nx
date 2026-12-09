#!/usr/bin/env python3
"""Installer for the Nintendo Switch port of Magic: The Gathering - Duels of the Planeswalkers (2009, Xbox 360 XBLA).

The easy way: put your own game files in the input/ folder and double-click build.bat. This script is what
build.bat runs:

    py -3 install/install.py                      everything, with input/ and settings.ini

It finds your files in input/ (the Xbox 360 packages as they are, plus Data_Core.wad and Data_DLC_0004.wad of the PC
version of the same game), checks them against the SHA-256 table in install/games/mtg09.toml, downloads the build
dependencies once (tools/fetch_thirdparty.py), generates everything that is made from your game (the Title Update
data, the button icons, the menu screens, the recompiled code, the shaders, the data pack), compiles the NRO and
writes output/switch/mtg09/, the folder you copy to the SD card.

If it stops (no network, a missing tool, the PC was turned off), fix the problem and run it again: finished steps
are not repeated. Changing the name or icon in settings.ini and running it again only rebuilds the NRO.

Advanced options (see --help): --input, --out, --name, --icon, --data/--tu/--pc/--dlc to give the files folder by
folder, --captures, --thirdparty/--spirv-cross-source/--sdk for local dependency copies, --only/--skip, --redo,
--dry-run, --list-steps, --check.
"""
import argparse
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
GAMES = os.path.join(HERE, "games")
TOOLS = os.path.join(REPO, "tools")
DEFAULT_INPUT = os.path.join(REPO, "input")
DEFAULT_OUT = os.path.join(REPO, "output")
SETTINGS = os.path.join(REPO, "settings.ini")
# Folders of this repository the installer may write to; .gitignore keeps them out of Git.
WRITABLE_IN_REPO = ("input", "output", "deps")

STEP_HELP = [
    ("deps", "download the build dependencies (only the first time)"),
    ("verify", "find your game files in input/ and check their SHA-256"),
    ("stage", "copy the game files and the sources to the work folder"),
    ("update", "build the final Update001.wad from the Title Update and your PC data"),
    ("icons", "make the PlayStation / Switch button icon variants of Update001.wad"),
    ("menus", "make the six interface screens the port changes, from your own data.wad"),
    ("pack", "pack the game folder into game_root.nxpack + game_root.nxidx"),
    ("codegen", "build the ReXGlue code generator and translate default.xex to C++"),
    ("shaders", "make deko3d_glsl.bin and Renut's shader cache from the game's shaders"),
    ("nro", "compile mtg09.nro for the Switch, with your name and icon"),
    ("assemble", "build the SD card folder"),
]
# Steps whose result is kept in the work folder: they are skipped when they already finished.
RESUMABLE = ("stage", "update", "icons", "menus", "pack", "codegen", "shaders")
# Running a step again makes the ones built from its result run again too.
DEPENDENTS = {
    "update": ("icons", "pack"),
    "icons": ("pack",),
    "menus": ("pack",),
    "codegen": ("shaders",),
}

STEP_TOOLS = {
    "deps": ("git",),
    "verify": (), "stage": (), "assemble": (),
    "update": ("pillow",), "icons": ("pillow",), "menus": (), "pack": ("pillow",),
    "codegen": ("cmake", "ninja", "clang", "msvc"),
    "shaders": ("cmake", "ninja", "clang", "msvc", "devkitpro"),
    "nro": ("cmake", "ninja", "devkitpro"),
}

INSTALL_HELP = {
    "python": "Python 3.8 or newer:  winget install Python.Python.3.12",
    "git": "Git for Windows:  winget install Git.Git",
    "pillow": "Python packages:  py -3 -m pip install Pillow numpy xxhash zstandard",
    "msvc": ("Visual Studio 2022 Build Tools with C++ (gives the Windows libraries, CMake and Ninja):\n"
             "      winget install Microsoft.VisualStudio.2022.BuildTools --override \"--wait --passive "
             "--add Microsoft.VisualStudio.Workload.VCTools --add Microsoft.VisualStudio.Component.VC.Llvm.Clang "
             "--includeRecommended\""),
    "cmake": "CMake 3.25+: comes with the Visual Studio Build Tools above (or winget install Kitware.CMake)",
    "ninja": "Ninja: comes with the Visual Studio Build Tools above (or winget install Ninja-build.Ninja)",
    "clang": "clang 18+: the \"C++ Clang tools\" component of the Build Tools above (or winget install LLVM.LLVM)",
    "devkitpro": ("devkitPro with the Switch tools: https://github.com/devkitPro/installer/releases "
                  "(tick \"Switch Development\"); set DEVKITPRO if it is not in C:\\devkitPro"),
}

# Early alpha of the shaders with multiprocessing is not reliable on every machine (that is how the tested NRO was
# made): a single process, even if it takes longer.
EARLY_ALPHA_JOBS = 1


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return "%.1f %s" % (n, unit)
        n = n / 1024.0


def inside(path, folder):
    try:
        return os.path.commonpath([os.path.abspath(path), os.path.abspath(folder)]) == os.path.abspath(folder)
    except ValueError:  # different Windows drives
        return False


def is_msys(path):
    return bool(path) and "/msys2/" in path.replace("\\", "/").lower()


def read_settings(path):
    """settings.ini: `key = value` lines; `;` or `#` start a comment."""
    values = {}
    if not os.path.isfile(path):
        return values
    with open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            line = line.strip()
            if not line or line[0] in ";#[" or "=" not in line:
                continue
            key, value = line.split("=", 1)
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            values[key.strip().lower()] = value
    return values


# ----------------------------------------------------------------------------- install/games/<game>.toml

def _value(text, where):
    """A value of the reduced TOML these games use: string, integer or list of strings (on one line)."""
    t = text.strip()
    if not t:
        raise SystemExit("%s: value is missing" % where)
    if t[0] == '"':
        if len(t) < 2 or t[-1] != '"' or '"' in t[1:-1]:
            raise SystemExit("%s: badly closed string: %s" % (where, t))
        return t[1:-1]
    if t[0] == "[":
        if len(t) < 2 or t[-1] != "]":
            raise SystemExit("%s: badly closed list: %s" % (where, t))
        inner = t[1:-1].strip()
        if not inner:
            return []
        out = []
        for part in inner.split(","):
            part = part.strip()
            if len(part) < 2 or part[0] != '"' or part[-1] != '"':
                raise SystemExit("%s: the list only takes strings: %s" % (where, part))
            out.append(part[1:-1])
        return out
    try:
        return int(t)
    except ValueError:
        raise SystemExit("%s: unrecognized value: %s" % (where, t))


def _uncomment(line):
    """The line without its comment: a '#' inside a string stays ("Title Update #3")."""
    out = []
    quoted = False
    for c in line:
        if c == '"':
            quoted = not quoted
        elif c == "#" and not quoted:
            break
        out.append(c)
    return "".join(out)


def load_game(game_id):
    """install/games/<game>.toml as a dictionary: loose keys and [[required]]/[[tu]]/[[pc]]/... tables."""
    path = os.path.join(GAMES, game_id + ".toml")
    game = {}
    table = None
    with open(path, encoding="utf-8") as fh:
        for number, line in enumerate(fh, 1):
            clean = _uncomment(line).strip()
            if not clean:
                continue
            if clean.startswith("[[") and clean.endswith("]]"):
                table = {}
                game.setdefault(clean[2:-2].strip(), []).append(table)
                continue
            if "=" not in clean:
                raise SystemExit("%s:%d: expected key = value" % (path, number))
            key, value = clean.split("=", 1)
            (game if table is None else table)[key.strip()] = _value(value, "%s:%d" % (path, number))
    for key in ("id", "nro", "sd_folder", "pack_name", "required", "tu", "pc", "menu"):
        if key not in game:
            raise SystemExit('%s does not say "%s"' % (path, key))
    return game


class Tee:
    """Writes what the installer prints to the console and to output/build.log."""

    def __init__(self, stream, path):
        self.stream = stream
        self.log = open(path, "a", encoding="utf-8", errors="replace")

    def write(self, text):
        try:
            self.stream.write(text)
        except UnicodeEncodeError:
            encoding = getattr(self.stream, "encoding", None) or "ascii"
            self.stream.write(text.encode(encoding, "replace").decode(encoding, "replace"))
        self.log.write(text)

    def flush(self):
        self.stream.flush()
        self.log.flush()


class Installer:
    def __init__(self, args):
        self.args = args
        self.dry = args.dry_run
        self.repo = REPO
        self.sdk = os.path.abspath(args.sdk or os.path.join(REPO, "sdk"))
        self.out = os.path.abspath(args.out)
        self.root = os.path.abspath(args.stage or os.path.join(self.out, "work"))
        for destination in (self.root, self.out):
            if inside(destination, REPO) and not any(inside(destination, os.path.join(REPO, ok))
                                                     for ok in WRITABLE_IN_REPO):
                raise SystemExit("--out and --stage must be outside this repository, or under its output/ folder")
        self.game = load_game(args.game)
        self.gamedata = os.path.join(self.root, "assets", "game_root")
        self.inputs = os.path.join(self.root, "inputs")  # the Title Update's WAD and the PC data, as checked
        self.sd_root = os.path.join(self.out, "switch")
        self.sd = os.path.join(self.sd_root, self.game["sd_folder"])
        self.done_dir = os.path.join(self.root, ".done")
        self.thirdparty = os.path.abspath(args.thirdparty) if args.thirdparty else os.path.join(REPO, "deps",
                                                                                                  "app-thirdparty")
        self.spirv_cross = (os.path.abspath(args.spirv_cross_source) if args.spirv_cross_source
                            else os.path.join(REPO, "deps", "SPIRV-Cross"))
        self.missing = {}
        self.host_env = dict(os.environ)
        self.vs_dir = None
        self.data_dir = self.tu_dir = None
        self.pc_files = {}
        self.dlc = []
        self.captures = None
        self.verified = False

    # --- plumbing ------------------------------------------------------------------------------------------------
    def say(self, msg):
        print(msg, flush=True)

    def step(self, msg):
        print("", flush=True)
        print("== " + msg, flush=True)

    def run(self, cmd, cwd=None, env=None, what=None, host=False):
        printable = " ".join('"%s"' % c if " " in c else c for c in cmd)
        if what:
            self.say("   " + what)
        self.say("   > " + printable)
        if self.dry:
            return 0
        full_env = dict(self.host_env if host else os.environ)
        if env:
            full_env.update(env)
        full_env.setdefault("CMAKE_BUILD_PARALLEL_LEVEL", str(self.args.jobs))
        proc = subprocess.Popen(cmd, cwd=cwd or self.root, env=full_env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)
        for raw in iter(proc.stdout.readline, b""):
            sys.stdout.write(raw.decode("utf-8", "replace").rstrip("\r\n") + "\n")
        proc.stdout.close()
        code = proc.wait()
        if code != 0:
            self.fail("command failed (exit %d): %s" % (code, printable))
        sys.stdout.flush()
        return code

    def fail(self, message):
        print("", flush=True)
        print("ERROR: " + message, flush=True)
        print("Fix it and run the installer again: the steps that already finished are not repeated.", flush=True)
        log = os.path.join(self.out, "build.log")
        if os.path.isfile(log):
            print("The whole log is in " + log + " (attach it if you ask for help).", flush=True)
        raise SystemExit(1)

    def work(self, *parts):
        return os.path.join(self.root, *parts)

    def is_done(self, name):
        return os.path.isfile(os.path.join(self.done_dir, name))

    def mark_done(self, name):
        if self.dry:
            return
        os.makedirs(self.done_dir, exist_ok=True)
        with open(os.path.join(self.done_dir, name), "w") as fh:
            fh.write("ok\n")

    def undo(self, names):
        if self.dry:
            return
        for name in names:
            path = os.path.join(self.done_dir, name)
            if os.path.isfile(path):
                os.remove(path)

    def ask_missing(self, needed):
        missing = [k for k in needed if k in self.missing]
        if not missing:
            return True
        print("")
        print("These programs are missing:")
        for key in missing:
            print("  - " + self.missing[key])
            if key in INSTALL_HELP:
                print("      " + INSTALL_HELP[key])
        print("")
        print("Install them, close this window and run the installer again.")
        if not self.dry:
            raise SystemExit(2)
        return False

    # --- deps ----------------------------------------------------------------------------------------------------
    def do_deps(self):
        self.step("build dependencies (downloaded once, then reused)")
        if self.dry:
            self.say("   would run tools/fetch_thirdparty.py for whatever is missing")
            return
        if TOOLS not in sys.path:
            sys.path.insert(0, TOOLS)
        import fetch_thirdparty
        parts = []
        if not self.args.sdk:
            parts.append("sdk")
        if not self.args.thirdparty:
            parts.append("app")
        if not self.args.spirv_cross_source:
            parts.append("spirv")
        try:
            fetch_thirdparty.fetch(parts)
        except subprocess.CalledProcessError as e:
            self.fail("a download failed (%s). Check the internet connection." % e)
        except OSError as e:
            self.fail("a download failed (%s). Check the internet connection." % e)

    # --- verify --------------------------------------------------------------------------------------------------
    def check_file(self, path, spec, label=None):
        label = label or spec["file"]
        if path is None or not os.path.isfile(path):
            return None, "%s (%s): not found%s" % (label, spec.get("info", ""), (" in " + os.path.dirname(path))
                                                    if path else "")
        size = os.path.getsize(path)
        if size != spec["size"]:
            return None, "\n".join([
                "%s: %s is %d bytes, expected %d" % (label, path, size, spec["size"]),
                "     That is not the file this port was made from: check you picked the right one, or that",
                "     the copy finished."])
        digest = sha256(path)
        if digest != spec["sha256"]:
            return None, "\n".join([
                "%s: %s has SHA-256 %s, expected %s" % (label, path, digest, spec["sha256"]),
                "     A patched or modified copy will not work: use the untouched file."])
        return path, None

    def scan_input(self):
        """Looks through the input folder: Xbox 360 packages (identified by size and SHA-256) and loose files."""
        folder = os.path.abspath(self.args.input)
        found = {"base": None, "tu": None, "dlc": {}, "files": {}, "captures": None, "zips": [], "unknown": []}
        if not os.path.isdir(folder):
            return folder, found
        g = self.game
        dlc_by_size = {}
        for spec in g.get("dlc", []):
            dlc_by_size.setdefault(spec["size"], []).append(spec)
        wanted = {spec["file"].lower() for group in ("required", "tu", "pc") for spec in g[group]}
        for base, dirs, files in os.walk(folder):
            dirs.sort()
            if os.path.basename(base).lower() == "shader_capture":
                found["captures"] = found["captures"] or base
                continue
            for name in sorted(files):
                path = os.path.join(base, name)
                lower = name.lower()
                if lower in wanted:
                    found["files"].setdefault(lower, []).append(path)
                    continue
                if lower.endswith((".zip", ".7z", ".rar")):
                    found["zips"].append(path)
                    continue
                size = os.path.getsize(path)
                with open(path, "rb") as fh:
                    magic = fh.read(4)
                if magic not in (b"LIVE", b"PIRS", b"CON "):
                    continue
                if size == g["base_package_size"] and sha256(path) == g["base_package_sha256"]:
                    found["base"] = path
                elif size == g["tu_package_size"] and sha256(path) == g["tu_package_sha256"]:
                    found["tu"] = path
                elif size in dlc_by_size:
                    digest = sha256(path)
                    match = [s for s in dlc_by_size[size] if s["sha256"] == digest]
                    if match:
                        found["dlc"].setdefault(match[0]["file"], path)
                    else:
                        found["unknown"].append(path)
                else:
                    found["unknown"].append(path)
        return folder, found

    def extract(self, package, name):
        """Extracts a package into the work folder once; the marker records which package it was."""
        target = os.path.join(self.root, "extracted", name)
        marker = os.path.join(target, ".package")
        digest = sha256(package)
        if os.path.isfile(marker) and open(marker).read().strip() == digest:
            self.say("   %s already extracted" % name)
            return target
        if self.dry:
            self.say("   would extract %s into %s" % (os.path.basename(package), target))
            return target
        if os.path.isdir(target):
            shutil.rmtree(target)
        if TOOLS not in sys.path:
            sys.path.insert(0, TOOLS)
        import stfs_extract
        stfs_extract.extract(package, target, log=self.say)
        with open(marker, "w") as fh:
            fh.write(digest + "\n")
        return target

    def pick(self, paths, spec):
        """Of several copies of a file with the same name, the one with the expected SHA-256."""
        for path in paths or []:
            if os.path.getsize(path) == spec["size"] and sha256(path) == spec["sha256"]:
                return path
        return (paths or [None])[0]

    def do_verify(self):
        self.step("find and check your game files")
        a = self.args
        g = self.game
        problems = []
        data_dir = os.path.abspath(a.data) if a.data else None
        tu_dir = os.path.abspath(a.tu) if a.tu else None
        pc_dir = os.path.abspath(a.pc) if a.pc else None
        files = {}
        dlc_paths = {}
        for option, value in (("--data", data_dir), ("--tu", tu_dir), ("--pc", pc_dir)):
            if value and not os.path.isdir(value):
                self.fail("%s is not a folder: %s" % (option, value))
        folder, found = self.scan_input()
        self.say("   looking in " + folder)
        if not os.path.isdir(folder) and not (data_dir and tu_dir and pc_dir):
            self.fail("there is no input folder (%s). Create it and put your game files in it: see README.md."
                      % folder)
        if found["base"] and not data_dir:
            self.say("   game package:         " + os.path.relpath(found["base"], folder))
            data_dir = self.extract(found["base"], "game")
        if found["tu"] and not tu_dir:
            self.say("   Title Update package: " + os.path.relpath(found["tu"], folder))
            tu_dir = self.extract(found["tu"], "title-update")
        files = found["files"]
        dlc_paths = dict(found["dlc"])
        for z in found["zips"]:
            self.say("   ignored (compressed: extract it first): " + os.path.relpath(z, folder))
        for u in found["unknown"]:
            self.say("   ignored (not a package this port knows): " + os.path.relpath(u, folder))
        if a.dlc:
            dlc_dir = os.path.abspath(a.dlc)
            if not os.path.isdir(dlc_dir):
                self.fail("--dlc is not a folder: %s" % dlc_dir)
            for spec in g.get("dlc", []):
                p = os.path.join(dlc_dir, spec["file"])
                if os.path.isfile(p):
                    dlc_paths.setdefault(spec["file"], p)
        self.captures = os.path.abspath(a.captures) if a.captures else found["captures"]
        # Files already extracted: each group is read from the folder of its main file (the copy with the right
        # SHA-256 when there are several), so the Movies/ and Music/ subfolders come along.
        by_spec = {spec["file"]: spec for group in ("required", "tu", "pc") for spec in g[group]}
        def folder_of(anchor):
            paths = files.get(anchor.lower())
            return os.path.dirname(self.pick(paths, by_spec[anchor])) if paths else None

        data_dir = data_dir or folder_of("default.xex")
        tu_dir = tu_dir or folder_of("default.xexp")
        pc_dir = pc_dir or folder_of("Data_Core.wad")

        def locate(spec, folder_given):
            if folder_given:
                return os.path.join(folder_given, spec["file"])
            return self.pick(files.get(os.path.basename(spec["file"]).lower()), spec)

        if self.dry and not (data_dir or files):
            self.say("   (dry run: the files are not checked)")
            return
        checked = {}
        for group, given, label in (("required", data_dir, "the game"), ("tu", tu_dir, "Title Update #3"),
                                    ("pc", pc_dir, "the PC version")):
            missing_here = []
            for spec in g[group]:
                path, err = self.check_file(locate(spec, given), spec)
                if err:
                    missing_here.append(err)
                else:
                    checked[(group, spec["file"])] = path
            ok = len(g[group]) - len(missing_here)
            self.say("   %-16s %2d of %2d files ok" % (label, ok, len(g[group])))
            if missing_here and ok == 0:
                problems.append({
                    "required": "the game: put the Magic 2009 XBLA package (58410860\\000D0000\\B7CD776A...58, "
                                "about 281 MB) or its extracted files (default.xex, data.wad, ...) in " + folder,
                    "tu": "Title Update #3: put its package (TU_1C42230_000010C000000.0000000000103, about 4 MB) "
                          "or its default.xexp and Update001.wad in " + folder,
                    "pc": "the PC version's data: copy Data_Core.wad and Data_DLC_0004.wad from the PC game's "
                          "folder (Magic The Gathering - Duels of the Planeswalkers) to " + folder,
                }[group])
            else:
                problems += missing_here
        self.data_files = {f: p for (grp, f), p in checked.items() if grp == "required"}
        self.tu_files = {f: p for (grp, f), p in checked.items() if grp == "tu"}
        self.pc_files = {f: p for (grp, f), p in checked.items() if grp == "pc"}

        self.dlc = []
        for spec in g.get("dlc", []):
            p = dlc_paths.get(spec["file"])
            if p:
                p, err = self.check_file(p, spec)
                if not err:
                    self.dlc.append((spec, p))
        self.say("   %-16s %2d of %2d packages" % ("DLC", len(self.dlc), len(g.get("dlc", []))))
        if not self.dlc:
            self.say("   (no DLC found: the game works without it)")
        if self.captures:
            count = len([n for n in os.listdir(self.captures) if re.fullmatch(r"(vs|ps)_[0-9a-f]{16}\.bin", n)])
            self.say("   captured shaders: %d in %s" % (count, self.captures))
        if problems:
            self.report(problems)
        self.say("   all files match")
        self.verified = True
        self.check_inputs_changed()

    def report(self, problems):
        print("")
        print("Your game files are not complete or do not match:")
        for p in problems:
            print("  * " + p)
        print("")
        print("Put the right files in the input folder (see README.md) and run the installer again.")
        raise SystemExit(3)

    def check_inputs_changed(self):
        """A different game file than last time invalidates everything made from it."""
        fingerprint = "\n".join(sorted(spec["sha256"] for group in ("required", "tu", "pc")
                                       for spec in self.game[group]))
        stamp = os.path.join(self.done_dir, "inputs")
        if self.dry:
            return
        if os.path.isfile(stamp) and open(stamp).read() != fingerprint:
            self.say("   the game files changed since the last run: everything is rebuilt")
            self.undo(RESUMABLE)
        os.makedirs(self.done_dir, exist_ok=True)
        with open(stamp, "w") as fh:
            fh.write(fingerprint)

    # --- stage ---------------------------------------------------------------------------------------------------
    def do_stage(self):
        self.step("work folder " + self.root)
        if self.dry:
            self.say("   (would copy app/, tools/, the dependencies and the game files there)")
            return
        if not os.path.isdir(self.thirdparty):
            self.fail("the dependencies are not there (%s): run the installer without --skip deps" %
                      self.thirdparty)
        for folder in ("plume", "uam", "imgui", "reblue-XenosRecomp"):
            if not os.path.isdir(os.path.join(self.thirdparty, folder)):
                self.fail("dependency missing in %s: %s" % (self.thirdparty, folder))
        dxc = os.path.join(self.thirdparty, "reblue-XenosRecomp", "thirdparty", "dxc-bin", "bin", "x64", "dxc.exe")
        if os.name == "nt" and not os.path.isfile(dxc):
            self.fail("the DirectX Shader Compiler is missing: " + dxc)
        # A stage that did not finish is started over; the extracted packages are kept.
        for folder in ("app", "tools", "assets", "inputs", "out"):
            target = self.work(folder)
            if os.path.isdir(target):
                shutil.rmtree(target)
        self.undo(RESUMABLE)
        os.makedirs(self.gamedata, exist_ok=True)
        for folder in ("app", "tools"):
            shutil.copytree(os.path.join(self.repo, folder), self.work(folder),
                            ignore=shutil.ignore_patterns("__pycache__", ".git"))
        self.say("   copying the dependencies")
        shutil.copytree(self.thirdparty, self.work("app", "thirdparty"),
                        ignore=shutil.ignore_patterns(".fetched", ".git"))
        self.say("   copying your game files")
        # The checked files of the game (with the movies and the music); Update001.wad, the icon variants and the
        # FrontEnd screens are made by the next steps, from the Title Update and the PC data.
        for name, path in sorted(self.data_files.items()):
            target = os.path.join(self.gamedata, name)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(path, target)
        shutil.copy2(self.tu_files["default.xexp"], os.path.join(self.gamedata, "default.xexp"))
        for sub, group in (("tu", self.tu_files), ("pc", self.pc_files)):
            os.makedirs(os.path.join(self.inputs, sub), exist_ok=True)
            for name, path in group.items():
                if name != "default.xexp":
                    shutil.copy2(path, os.path.join(self.inputs, sub, name))
        total = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(self.gamedata) for f in fs)
        self.say("   game folder: %s" % human(total))
        self.mark_done("stage")

    def sync_sources(self):
        """Brings the work tree's app/ and tools/ up to date with this repository (a newer download of it, say).
        Only files whose content changed are copied, so the compilers rebuild only what really changed."""
        if self.dry or not self.is_done("stage"):
            return
        changed = 0
        for folder in ("app", "tools"):
            source_root = os.path.join(self.repo, folder)
            for base, dirs, files in os.walk(source_root):
                dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git")]
                for name in files:
                    src = os.path.join(base, name)
                    dst = os.path.join(self.root, folder, os.path.relpath(src, source_root))
                    with open(src, "rb") as fh:
                        data = fh.read()
                    if os.path.isfile(dst):
                        with open(dst, "rb") as fh:
                            if fh.read() == data:
                                continue
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copy2(src, dst)
                    changed += 1
        if changed:
            self.say("")
            self.say("== %d source files changed since the last run: updated in the work folder" % changed)

    # --- update --------------------------------------------------------------------------------------------------
    def do_update(self):
        self.step("Title Update data (Update001.wad from the Title Update #3 and your PC data)")
        target = os.path.join(self.gamedata, "Update001.wad")
        self.run([sys.executable, self.work("tools", "update_wad09.py"),
                  "--tu-wad", os.path.join(self.inputs, "tu", "Update001.wad"),
                  "--data", os.path.join(self.gamedata, "data.wad"),
                  "--pc-core", os.path.join(self.inputs, "pc", "Data_Core.wad"),
                  "--pc-dlc", os.path.join(self.inputs, "pc", "Data_DLC_0004.wad"),
                  "--out", target],
                 what="the updated executable asks for decks, campaigns and cards that only the PC version has")
        if not self.dry:
            if not os.path.isfile(target):
                self.fail("Update001.wad was not written: " + target)
            self.say("   Update001.wad: %s" % human(os.path.getsize(target)))
            if sha256(target) != self.game.get("update001_sha256"):
                self.say("   (note) it is not byte for byte the one tested on the console; the game uses your data.")
        self.mark_done("update")

    # --- icons ---------------------------------------------------------------------------------------------------
    def do_icons(self):
        self.step("button icons generated from your own textures")
        self.run([sys.executable, self.work("tools", "mtg09_iconos.py"), "--game", self.gamedata,
                  "--out", self.gamedata])
        # The SDK reads mtg12_buttons_<style>.bin instead of Update001.wad (the name is the 2012 port's: same engine).
        for style in ("ps", "switch"):
            p = os.path.join(self.gamedata, "mtg12_buttons_%s.bin" % style)
            if not self.dry and not os.path.isfile(p):
                self.fail("%s was not created" % p)
        self.mark_done("icons")

    # --- menus ---------------------------------------------------------------------------------------------------
    def do_menus(self):
        self.step("interface screens (operations on your own XML)")
        target = os.path.join(self.gamedata, "FrontEnd")
        if self.dry:
            for entry in self.game["menu"]:
                self.say("   would take %s from data.wad and apply \"%s\" to it" % (entry["file"], entry["clase"]))
            return
        tools = self.work("tools")
        if tools not in sys.path:
            sys.path.insert(0, tools)
        import menus09
        if os.path.isdir(target):
            shutil.rmtree(target)
        try:
            made = menus09.generar(self.gamedata, os.path.join(self.inputs, "pc"), target)
        except menus09.ErrorMenus as e:
            self.fail("the menus: %s" % e)
        by_name = {entry["file"]: entry for entry in self.game["menu"]}
        for name, size in made:
            entry = by_name.get(name, {})
            note = ""
            if entry.get("sha256") and sha256(os.path.join(target, name)) != entry["sha256"]:
                note = "  (not byte for byte the tested one)"
            self.say("   %-34s %10s%s" % (name, human(size), note))
        self.mark_done("menus")

    # --- pack ----------------------------------------------------------------------------------------------------
    def pack_outputs(self):
        return [os.path.join(self.sd, self.game["pack_name"] + ext) for ext in (".nxpack", ".nxidx")]

    def do_pack(self):
        self.step("data pack (game_root.nxpack + .nxidx)")
        out_dir = self.work("out", "pack")
        self.run([sys.executable, self.work("tools", "build_asset_pack.py"), self.gamedata,
                  "--out-dir", out_dir, "--verify"],
                 what="one file the console keeps open instead of hundreds of small ones")
        if not self.dry:
            os.makedirs(self.sd, exist_ok=True)
            base = os.path.join(out_dir, os.path.basename(self.gamedata))
            for ext in (".nxpack", ".nxidx"):
                shutil.copy2(base + ext, os.path.join(self.sd, self.game["pack_name"] + ext))
        self.mark_done("pack")

    # --- codegen -------------------------------------------------------------------------------------------------
    def fresh_build_dir(self, build):
        """A CMake build folder configured with another compiler cannot be reused: start it over."""
        cache = os.path.join(build, "CMakeCache.txt")
        if self.dry or not os.path.isfile(cache):
            return
        with open(cache, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        m = re.search(r"^CMAKE_CXX_COMPILER:\w+=(.*)$", text, re.M)
        if m and os.path.normcase(os.path.abspath(m.group(1).strip())) != os.path.normcase(
                os.path.abspath(self.clang_pp)):
            self.say("   the compiler changed since the last run: " + build + " is configured again")
            shutil.rmtree(build)

    def host_cmake_args(self):
        return ["-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
                "-DCMAKE_C_COMPILER=" + self.clang, "-DCMAKE_CXX_COMPILER=" + self.clang_pp,
                "-DCMAKE_C_FLAGS=-march=x86-64-v2", "-DCMAKE_CXX_FLAGS=-march=x86-64-v2",
                "-DCMAKE_MAKE_PROGRAM=" + self.ninja, "-DPython3_EXECUTABLE=" + sys.executable]

    def do_codegen(self):
        self.step("recompiled game code (ReXGlue code generator; this takes a while)")
        needed = ("FFmpeg", "sdl3", "glslang", "fmt", "tomlplusplus", "spirv-tools")
        missing = [name for name in needed if not os.path.isdir(os.path.join(self.sdk, "thirdparty", name))]
        if missing and not self.dry:
            self.fail("SDK dependencies missing: " + ", ".join(missing) + ". Run the installer without --skip deps.")
        host = self.work("out", "host")
        self.fresh_build_dir(host)
        self.run([self.cmake, "-S", self.sdk, "-B", host] + self.host_cmake_args(),
                 what="configure the code generator (host build)", host=True)
        self.run([self.cmake, "--build", host, "--target", "rexglue", "-j", str(self.args.jobs)],
                 what="build rexglue", host=True)
        rexglue = self.find_rexglue(host)
        app = self.work("app")
        generated = os.path.join(app, "generated")
        if os.path.isdir(generated) and not self.dry:
            shutil.rmtree(generated)  # an interrupted run: generate again from scratch
        env = {"REXGLUE_DUMP_IMAGE": self.work("out", "default_image.bin")}
        for pair in self.game.get("codegen_env", []):
            key, value = pair.split("=", 1)
            env[key] = value
        self.run([rexglue, "codegen", self.game["codegen_manifest"]], cwd=app, env=env,
                 what="default.xex (with the Title Update) -> C++ (app/generated)", host=True)
        # The NRO checked on the console was built from the plain generated code: tools/post_codegen.py's
        # optimisation passes are not applied (and the NRO build is configured with MTG09_PERF_POST=OFF).
        if not self.dry:
            with open(os.path.join(generated, "codegen_profile.txt"), "w") as fh:
                fh.write(self.game["codegen_profile"])
        self.mark_done("codegen")

    def find_rexglue(self, host):
        best = None
        # The SDK's CMake writes its programs to sdk/out/<platform> (ignored by Git), not to the build folder.
        for base, _, files in [w for root in (host, os.path.join(self.sdk, "out")) for w in os.walk(root)]:
            for name in files:
                if name in ("rexglue.exe", "rexglue", "rexgluerd.exe", "rexgluerd"):
                    p = os.path.join(base, name)
                    if best is None or os.path.getmtime(p) > os.path.getmtime(best):
                        best = p
        if best is None and not self.dry:
            self.fail("the code generator was not built (no rexglue under %s)" % host)
        return best or os.path.join(host, "rexglue")

    # --- shaders -------------------------------------------------------------------------------------------------
    def build_shader_tools(self):
        """SPIRV-Cross (built here with the same compiler) and uam (devkitPro's) for the deko3d shader chain."""
        tools = self.work("out", "deko3d_tools")
        spirv_exe = os.path.join(tools, "spirv-cross-build", "spirv-cross.exe")
        uam_exe = os.path.join(tools, "uam-build", "uam.exe")
        if not os.path.isfile(os.path.join(self.spirv_cross, "CMakeLists.txt")) and not self.dry:
            self.fail("SPIRV-Cross is missing (%s): run the installer without --skip deps" % self.spirv_cross)
        build = os.path.join(tools, "spirv-cross-build")
        self.fresh_build_dir(build)
        self.run([self.cmake, "-S", self.spirv_cross, "-B", build] + self.host_cmake_args() +
                 ["-DSPIRV_CROSS_ENABLE_TESTS=OFF", "-DSPIRV_CROSS_SHARED=OFF", "-DSPIRV_CROSS_ENABLE_C_API=OFF",
                  "-DSPIRV_CROSS_CLI=ON"], what="configure SPIRV-Cross", host=True)
        self.run([self.cmake, "--build", build, "--target", "spirv-cross", "-j", str(self.args.jobs)],
                 what="build SPIRV-Cross", host=True)
        if not self.dry:
            if not os.path.isfile(spirv_exe):
                self.fail("SPIRV-Cross did not build: no " + spirv_exe)
            os.makedirs(os.path.dirname(uam_exe), exist_ok=True)
            shutil.copy2(self.uam, uam_exe)
        self.run([uam_exe, "--version"], what="uam (devkitPro's deko3d shader compiler)", host=True)

    def add_captures(self):
        """Shaders the game builds while it runs (the NRO saves the ones it lacks in shader_capture/ next to
        itself): copied to out/pc/shader_capture, one of the folders the shader containers are taken from."""
        target = self.work("out", "pc", "shader_capture")
        if not self.dry:
            os.makedirs(target, exist_ok=True)
        if not self.captures:
            return
        new = seen = 0
        for name in sorted(os.listdir(self.captures)):
            if not re.fullmatch(r"(vs|ps)_[0-9a-f]{16}\.bin", name):
                continue
            seen += 1
            dst = os.path.join(target, name)
            if not os.path.exists(dst):
                if not self.dry:
                    shutil.copy2(os.path.join(self.captures, name), dst)
                new += 1
        self.say("   %d captured shaders in %s, %d new" % (seen, self.captures, new))

    def captures_changed(self):
        """True when input/shader_capture brings shaders the last shader step did not have."""
        if not self.captures or not self.is_done("shaders"):
            return False
        have = self.work("out", "pc", "shader_capture")
        return any(re.fullmatch(r"(vs|ps)_[0-9a-f]{16}\.bin", n) and not os.path.exists(os.path.join(have, n))
                   for n in os.listdir(self.captures))

    def do_shaders(self):
        self.step("shaders (deko3d_glsl.bin and Renut's shader cache; this takes a while)")
        py = sys.executable
        image = self.work("out", "default_image.bin")
        if not self.dry and not os.path.isfile(image):
            self.fail("the executable image (out/default_image.bin) is missing: run again with --redo codegen")
        self.build_shader_tools()
        self.add_captures()
        dump = self.work("out", "renut_shader_dump")
        if os.path.isdir(dump) and not self.dry:
            shutil.rmtree(dump)
        self.run([py, self.work("tools", "renut_shader_dump.py"), "--image", image, "--wads", self.gamedata,
                  "--dumps", self.work("out", "pc", "shader_capture"), "--out", dump],
                 what="the shader containers of the executable, the game WADs and the captures", host=True)
        app = self.work("app")
        pc = self.work("out", "pc")
        # The PC tree only for XenosRecomp (an ExternalProject), not the complete PC game.
        self.fresh_build_dir(pc)
        self.run([self.cmake, "-S", app, "-B", pc] + self.host_cmake_args() +
                 ["-DREXSDK_DIR=" + self.sdk, "-DREXGLUE_ENABLE_TRACY=OFF", "-DMTG09_NATIVE_RENDERER=OFF",
                  "-DMTG09_RENUT_RENDERER=ON", "-DMTG09_RENUT_PORT_SHADERS=OFF", "-DMTG09_PERF_POST=OFF",
                  "-DPYTHON_EXECUTABLE=" + py],
                 what="configure the PC shader toolchain", host=True)
        self.run([self.cmake, "--build", pc, "--target", "renut_xenos_recomp", "-j", str(self.args.jobs)],
                 what="build XenosRecomp", host=True)
        xenos = os.path.join(pc, "xenos_recomp", "build", "XenosRecomp", "XenosRecomp.exe")
        common = self.work("app", "thirdparty", "reblue-XenosRecomp", "XenosRecomp", "shader_common.h")
        gpu = os.path.join(pc, "renut_gpu")
        shaders = self.work("out", "deko3d_shaders")
        spirv = os.path.join(shaders, "spirv")
        glsl_opt = os.path.join(shaders, "glsl_opt")
        hlsl = os.path.join(gpu, "early_alpha_hlsl")
        for folder in (spirv, os.path.join(shaders, "glsl"), glsl_opt, hlsl):
            if os.path.isdir(folder) and not self.dry:
                shutil.rmtree(folder)
        if not self.dry:
            os.makedirs(gpu, exist_ok=True)
        # As the tested NRO was made: the HLSL first, the alpha-test discard moved early in it, then the SPIR-V
        # from that HLSL.
        self.run([xenos, dump, os.path.join(gpu, "early_alpha_pass1.cpp"), common, hlsl],
                 env={"BANJO_HLSL_DUMP_ONLY": "1"}, what="the game's shaders -> HLSL", host=True)
        self.run([py, self.work("tools", "renut_early_alpha.py"), hlsl, "--jobs", str(EARLY_ALPHA_JOBS)],
                 what="the early alpha discard", host=True)
        self.run([xenos, dump, os.path.join(gpu, "shader_cache.cpp"), common],
                 env={"BANJO_HLSL_OVERRIDE": hlsl, "BANJO_DEKO3D_SPIRV_DIR": spirv},
                 what="the shader cache and SPIR-V", host=True)
        self.run([py, self.work("tools", "deko3d_shaders.py"), "--spirv", spirv, "--out", shaders,
                  "--jobs", str(self.args.jobs)], what="SPIR-V -> GLSL", host=True)
        self.run([py, self.work("tools", "deko3d_glsl_opt.py"), "--in", os.path.join(shaders, "glsl"),
                  "--out", glsl_opt, "--check"], what="the GLSL clean-up", host=True)
        self.run([py, self.work("tools", "deko3d_shader_package.py"), "--glsl", glsl_opt,
                  "--out", self.work("out", "renut_switch")],
                 what="the GLSL package's source (deko3d_glsl_switch.cpp)", host=True)
        self.run([py, self.work("tools", "renut_switch_shader_cache.py"), "--pc", pc],
                 what="Renut's shader cache for the Switch, from the PC tree", host=True)
        self.run([py, self.work("tools", "renut_release_shaders.py"), "--glsl", glsl_opt,
                  "--cache", self.work("out", "renut_switch", "shader_cache_switch.cpp"),
                  "--out", self.work("out", "renut_switch_release")],
                 what="sd/deko3d_glsl.bin", host=True)
        self.mark_done("shaders")

    # --- nro -----------------------------------------------------------------------------------------------------
    def nro_identity(self):
        """Name and icon of the homebrew menu entry (command line, then settings.ini, then defaults) and its
        author, which is always Nispero."""
        settings = read_settings(self.args.settings)
        name = self.args.name or settings.get("name") or "Magic 2009"
        author = "Nispero"
        icon = self.args.icon or settings.get("icon") or ""
        if icon and not os.path.isabs(icon):
            icon = os.path.join(os.path.dirname(os.path.abspath(self.args.settings)), icon)
        if not icon:
            folder = os.path.abspath(self.args.input)
            for ext in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
                candidate = os.path.join(folder, "icon" + ext)
                if os.path.isfile(candidate):
                    icon = candidate
                    break
        for label, value, limit in (("name", name, 0x1FF), ("author", author, 0xFF)):
            if len(value.encode("utf-8")) > limit:
                self.fail("the %s in settings.ini is too long (at most %d bytes)" % (label, limit))
            if '"' in value or "\\" in value:
                self.fail("the %s in settings.ini cannot contain \" or \\" % label)
        if icon and not os.path.isfile(icon):
            self.fail("the icon file does not exist: " + icon)
        return name, author, icon

    def prepare_icon(self, icon):
        """Your icon, cropped to a square and saved as the 256x256 JPEG the homebrew menu shows."""
        target = self.work("out", "icon.jpg")
        if self.dry:
            return
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if not icon:
            if os.path.isfile(target):
                os.remove(target)
            return
        from PIL import Image, ImageOps
        with Image.open(icon) as image:
            image = ImageOps.exif_transpose(image)
            if image.mode in ("RGBA", "LA", "P"):
                image = image.convert("RGBA")
                background = Image.new("RGBA", image.size, (0, 0, 0, 255))
                background.alpha_composite(image)
                image = background
            square = ImageOps.fit(image.convert("RGB"), (256, 256), Image.LANCZOS)
            data_path = target + ".new"
            square.save(data_path, "JPEG", quality=92)
        # Replaced only when it changed, so an unchanged icon does not relink the NRO.
        if os.path.isfile(target) and open(target, "rb").read() == open(data_path, "rb").read():
            os.remove(data_path)
        else:
            os.replace(data_path, target)

    def do_nro(self):
        name, author, icon = self.nro_identity()
        self.step("the NRO (devkitA64; the first time this takes a long while)")
        self.say("   name: %s   author: %s   icon: %s" % (name, author, icon or "(devkitPro's default icon)"))
        self.prepare_icon(icon)
        build = self.work("out", "nx")
        # As the NRO checked on the console: Renut's renderer, the game shaders built in (and deko3d_glsl.bin next
        # to it), no LTO, no PGO, the plain generated code.
        defines = ["-DMTG09_NATIVE_RENDERER=OFF", "-DMTG09_RENUT_RENDERER=ON", "-DMTG09_RENUT_PORT_SHADERS=OFF",
                   "-DMTG09_RENUT_RELEASE_SHADERS=OFF", "-DMTG09_SWITCH_LTO=OFF", "-DMTG09_PERF_POST=OFF",
                   "-DMTG09_PGO=", "-DREXSDK_DIR=" + self.sdk, "-DREXGLUE_SWITCH_NVK_SDK=" + (self.nvk or ""),
                   "-DMTG09_NRO_NAME=" + name]
        cmd = [self.cmake, "-S", self.work("app"), "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
               "-DCMAKE_TOOLCHAIN_FILE=" + self.work("tools", "switch", "cmake", "switch-devkitA64.cmake"),
               "-DCMAKE_MAKE_PROGRAM=" + self.ninja,
               "-DPython3_EXECUTABLE=" + sys.executable, "-DPYTHON_EXECUTABLE=" + sys.executable] + defines
        self.run(cmd, what="configure for the console")
        self.run([self.cmake, "--build", build, "-j", str(self.args.jobs)], what="compile mtg09.nro")

    def write_nacp_title(self, nro, name, author):
        """Writes name and author into every language entry of the NRO's NACP as UTF-8, which is what the Homebrew
        Menu reads. (The command line of the build tools on Windows is not UTF-8, so letters like n-tilde or accents
        would come out garbled.)"""
        with open(nro, "r+b") as fh:
            data = fh.read()
            size = struct.unpack_from("<I", data, 0x18)[0]
            if data[size:size + 4] != b"ASET":
                self.fail("the NRO has no asset section: " + nro)
            nacp_off, nacp_size = struct.unpack_from("<QQ", data, size + 0x18)
            if nacp_size < 0x3000:
                self.fail("the NRO has no NACP: " + nro)
            raw_name = name.encode("utf-8")[:0x1FF]
            raw_author = author.encode("utf-8")[:0xFF]
            for lang in range(16):
                entry = size + nacp_off + lang * 0x300
                fh.seek(entry)
                fh.write(raw_name + b"\0" * (0x200 - len(raw_name)))
                fh.write(raw_author + b"\0" * (0x100 - len(raw_author)))

    # --- assemble ------------------------------------------------------------------------------------------------
    def do_assemble(self):
        self.step("the SD card folder: " + self.sd)
        nro = self.work("out", "nx", self.game["nro"])
        if not self.dry:
            if not os.path.isfile(nro):
                self.fail("the NRO was not built: " + nro)
            if [p for p in self.pack_outputs() if not os.path.isfile(p)]:
                self.fail("the data pack is missing from the SD folder; run again with --redo pack")
            glsl = self.work("out", "renut_switch_release", "sd", "deko3d_glsl.bin")
            if not os.path.isfile(glsl):
                self.fail("the shader package is missing: " + glsl)
            os.makedirs(self.sd, exist_ok=True)
            shutil.copy2(nro, os.path.join(self.sd, self.game["nro"]))
            name, author, _ = self.nro_identity()
            self.write_nacp_title(os.path.join(self.sd, self.game["nro"]), name, author)
            shutil.copy2(glsl, os.path.join(self.sd, "deko3d_glsl.bin"))
            dlc_dir = os.path.join(self.sd, "dlc")
            if os.path.isdir(dlc_dir):
                shutil.rmtree(dlc_dir)
            if self.dlc:
                os.makedirs(dlc_dir, exist_ok=True)
                for spec, path in self.dlc:
                    shutil.copy2(path, os.path.join(dlc_dir, spec["file"]))
            manifest = os.path.join(self.sd_root, "SHA256_" + self.game["sd_folder"] + ".txt")
            with open(manifest, "w", encoding="ascii") as stream:
                for base, dirs, files in os.walk(self.sd):
                    dirs.sort()
                    for file_name in sorted(files):
                        file_path = os.path.join(base, file_name)
                        rel = os.path.relpath(file_path, self.sd).replace(os.sep, "/")
                        stream.write(sha256(file_path) + " *./" + rel + "\n")
        self.show_sd_folder()

    def show_sd_folder(self):
        self.say("")
        if os.path.isdir(self.sd):
            total = 0
            for base, dirs, files in os.walk(self.sd):
                dirs.sort()
                rel = os.path.relpath(base, self.sd).replace(os.sep, "/")
                if rel == ".":
                    rel = ""
                for name in sorted(files):
                    p = os.path.join(base, name)
                    size = os.path.getsize(p)
                    total += size
                    self.say("   %-58s %10s" % ((rel + "/" if rel else "") + name, human(size)))
            self.say("")
            self.say("   %-58s %10s" % ("total", human(total)))
        self.say("")
        self.say("READY. Copy the folder")
        self.say("    " + self.sd)
        self.say("to the SD card as  sdmc:/switch/" + self.game["sd_folder"] + "/")
        self.say("(or copy the whole 'switch' folder to the root of the SD card).")
        self.say("")
        self.say("Start it with a title takeover: hold R while you open any installed game, then pick it in the")
        self.say("Homebrew Menu. From the Album it does not get enough memory. When you update, copy the new files")
        self.say("over the old ones; do not delete the folder on the SD card: your saves and settings live in it.")

    # --- toolchain -----------------------------------------------------------------------------------------------
    def vs_installs(self):
        vswhere = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                               "Microsoft Visual Studio", "Installer", "vswhere.exe")
        if not os.path.isfile(vswhere):
            return []
        try:
            out = subprocess.run([vswhere, "-all", "-products", "*", "-sort", "-requires",
                                  "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                                  "-property", "installationPath"], capture_output=True, text=True).stdout
        except OSError:
            return []
        return [line.strip() for line in out.splitlines() if line.strip()]

    def load_vs_environment(self, installs):
        """The environment of a Visual Studio x64 developer prompt (INCLUDE, LIB, PATH): the PC-side builds need
        the Windows headers and libraries, which clang only finds reliably there."""
        self.host_env = dict(os.environ)
        for vs in installs:
            vcvars = os.path.join(vs, "VC", "Auxiliary", "Build", "vcvars64.bat")
            if not os.path.isfile(vcvars):
                continue
            try:
                out = subprocess.run('cmd /s /c ""%s" >nul 2>&1 && set"' % vcvars, capture_output=True,
                                     text=True, errors="replace", shell=False).stdout
            except OSError:
                continue
            env = {}
            for line in out.splitlines():
                if "=" in line and not line.startswith("="):
                    key, value = line.split("=", 1)
                    env[key] = value
            if env.get("INCLUDE") and env.get("LIB"):
                self.host_env = env
                self.vs_dir = vs
                return True
        return False

    def clang_version(self, clang):
        """The major version, or None if it is not a usable clang: on Windows it must target the Visual Studio
        libraries (official LLVM or Visual Studio's own clang), not MinGW."""
        try:
            out = subprocess.run([clang, "--version"], capture_output=True, text=True).stdout
        except OSError:
            return None
        m = re.search(r"clang version (\d+)", out)
        target = re.search(r"Target:\s*(\S+)", out)
        if os.name == "nt" and target and "msvc" not in target.group(1):
            return None
        return int(m.group(1)) if m else None

    def find_toolchain(self):
        env = os.environ.get
        vs = self.vs_installs() if os.name == "nt" else []
        self.vs_dir = None
        if not (os.name == "nt" and self.load_vs_environment(vs)):
            self.host_env = dict(os.environ)
        vs_cmake = [os.path.join(v, "Common7", "IDE", "CommonExtensions", "Microsoft", "CMake") for v in vs]

        def first(candidates):
            for c in candidates:
                if c and os.path.isfile(c) and not is_msys(c):
                    return c
            return None

        exe = ".exe" if os.name == "nt" else ""
        self.cmake = first([env("CMAKE"), shutil.which("cmake")] +
                           [os.path.join(c, "CMake", "bin", "cmake.exe") for c in vs_cmake] +
                           [r"C:\Program Files\CMake\bin\cmake.exe"])
        self.ninja = first([env("NINJA"), shutil.which("ninja")] +
                           [os.path.join(c, "Ninja", "ninja.exe") for c in vs_cmake])
        clang_dirs = [None, r"C:\Program Files\LLVM\bin"] + [os.path.join(v, "VC", "Tools", "Llvm", "x64", "bin")
                                                             for v in vs]
        self.clang = self.clang_pp = None
        for d in clang_dirs:
            if d is None:
                c, cpp = env("MTG09_CLANG") or shutil.which("clang"), env("MTG09_CLANGXX") or shutil.which("clang++")
            else:
                c, cpp = os.path.join(d, "clang" + exe), os.path.join(d, "clang++" + exe)
            if first([c]) and first([cpp]) and (self.clang_version(c) or 0) >= 18:
                self.clang, self.clang_pp = c, cpp
                break
        self.git = shutil.which("git")
        self.nvk = env("MTG09_NVK_SDK") or ""
        # devkitPro's installer sets DEVKITPRO to its MSYS path (/opt/devkitpro), which CMake on Windows cannot
        # use (and Git Bash turns into a path under Git's folder): take the first candidate that really has it.
        candidates = [env("DEVKITPRO"), "C:/devkitPro", "/opt/devkitpro"]
        if os.name == "nt":
            candidates = [c for c in candidates if c and not c.startswith("/")]
        devkit = "C:/devkitPro"
        for c in candidates:
            if c and os.path.isdir(os.path.join(c, "devkitA64")):
                devkit = c.replace("\\", "/")
                break
        self.devkitpro = devkit
        if os.path.isdir(devkit):
            os.environ["DEVKITPRO"] = devkit
        if self.clang:
            os.environ["MTG09_CLANG"] = self.clang  # tools/build_asset_pack.py compiles its hash helper with it
        self.uam = os.path.join(devkit, "tools", "bin", "uam" + exe)
        # PC-side builds: the chosen CMake and Ninja first, and no MSYS2 folder (devkitPro's MSYS2 puts its own
        # ninja/cmake/sh on the PATH, and subprojects that look them up there break).
        key = next((k for k in self.host_env if k.upper() == "PATH"), "PATH")
        parts = [p for p in self.host_env.get(key, "").split(os.pathsep)
                 if p and not is_msys(p + "/") and "/msys64/" not in p.replace("\\", "/").lower()]
        first_dirs = [os.path.dirname(x) for x in (self.ninja, self.cmake, self.clang) if x]
        self.host_env[key] = os.pathsep.join(first_dirs + parts)

        if sys.version_info < (3, 8):
            self.missing["python"] = "Python 3.8 or newer (this is %d.%d)" % sys.version_info[:2]
        if not self.git:
            self.missing["git"] = "git"
        if not self.vs_dir and os.name == "nt":
            self.missing["msvc"] = "Visual Studio Build Tools with the C++ workload"
        if not self.cmake:
            self.missing["cmake"] = "CMake (not the one of MSYS2/devkitPro)"
        if not self.ninja:
            self.missing["ninja"] = "Ninja (not the one of MSYS2/devkitPro)"
        if not self.clang:
            self.missing["clang"] = "LLVM clang 18 or newer"
        gcc = os.path.join(devkit, "devkitA64", "bin", "aarch64-none-elf-gcc" + exe)
        parts = [gcc, os.path.join(devkit, "libnx", "lib", "libnx.a"),
                 os.path.join(devkit, "libnx", "lib", "libdeko3d.a"), self.uam,
                 os.path.join(devkit, "tools", "bin", "elf2nro" + exe)]
        if not all(os.path.isfile(p) for p in parts):
            self.missing["devkitpro"] = ("devkitPro with devkitA64, libnx, deko3d and uam (found: %s)"
                                         % (devkit if os.path.isdir(devkit) else "nothing"))
        try:
            import PIL  # noqa: F401
            import numpy  # noqa: F401
            import xxhash  # noqa: F401
            import zstandard  # noqa: F401
        except ImportError:
            self.missing["pillow"] = "the Python packages Pillow, numpy, xxhash and zstandard"

    def show_toolchain(self):
        for label, value in (("vs", self.vs_dir), ("cmake", self.cmake), ("ninja", self.ninja), ("clang", self.clang),
                             ("git", self.git), ("devkitPro", self.devkitpro), ("python", sys.executable)):
            self.say("   %-10s %s" % (label, value or "(missing)"))


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="install.py", description="Build the Nintendo Switch folder of Magic 2009 from your own game files. "
                                      "Nothing of the game is part of this repository.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Usually you only double-click build.bat. See README.md.")
    ap.add_argument("--game", default="mtg09", help=argparse.SUPPRESS)
    ap.add_argument("--input", default=DEFAULT_INPUT, help="folder with your game files (default: input/)")
    ap.add_argument("--out", default=DEFAULT_OUT, help="output folder (default: output/)")
    ap.add_argument("--settings", default=SETTINGS, help="name/icon settings file (default: settings.ini)")
    ap.add_argument("--name", help="name shown in the Homebrew Menu (overrides settings.ini)")
    ap.add_argument("--icon", help="icon image, any size (PNG/JPG); default: input/icon.png or .jpg")
    ap.add_argument("--data", help="folder with your extracted Xbox game files (default.xex, data.wad, ...)")
    ap.add_argument("--tu", help="folder with the Title Update's default.xexp and Update001.wad")
    ap.add_argument("--pc", help="folder with Data_Core.wad and Data_DLC_0004.wad of the PC version")
    ap.add_argument("--dlc", help="folder with the DLC packages")
    ap.add_argument("--captures", help="the shader_capture folder the game wrote next to the NRO on the SD card "
                                       "(default: input/shader_capture if there is one)")
    ap.add_argument("--stage", help="work folder (default: <out>/work)")
    ap.add_argument("--sdk", help="SDK source tree (default: sdk/ in this repository)")
    ap.add_argument("--thirdparty", help="local folder with plume, uam, imgui and reblue-XenosRecomp "
                                         "(default: downloaded to deps/)")
    ap.add_argument("--spirv-cross-source", help="local SPIRV-Cross sources (default: downloaded to deps/)")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 4) - 1),
                    help="parallel compile jobs (default: number of CPU threads - 1)")
    ap.add_argument("--dry-run", action="store_true", help="print the steps and their commands, run nothing")
    ap.add_argument("--only", help="run only these steps (comma separated)")
    ap.add_argument("--skip", help="run every step but these")
    ap.add_argument("--redo", help="run these steps again even if they finished (comma separated, or 'all')")
    ap.add_argument("--list-steps", action="store_true", help="print the steps and exit")
    ap.add_argument("--check", action="store_true", help="only check the programs and the game files")
    args = ap.parse_args(argv)

    if args.list_steps:
        print("Steps of this installer:")
        for name, text in STEP_HELP:
            print("  %-10s %s" % (name, text))
        return 0
    if not os.path.isfile(os.path.join(GAMES, args.game + ".toml")):
        ap.error("no install/games/%s.toml (the games this installer knows)" % args.game)
    names = [name for name, _ in STEP_HELP]
    for option in ("only", "skip", "redo"):
        values = {s.strip() for s in (getattr(args, option) or "").split(",") if s.strip()} - {"all"}
        if values - set(names):
            ap.error("unknown steps in --%s: %s" % (option, ", ".join(sorted(values - set(names)))))

    work = os.path.abspath(args.stage or os.path.join(args.out, "work"))
    if os.name == "nt" and not args.dry_run:
        # The compilers write object files whose names repeat the whole source path: past ~260 characters
        # devkitA64's GCC cannot open them, and it does not handle non-English letters in paths either.
        if len(work) > 75:
            raise SystemExit("This folder's path is too long for the compilers (%d characters):\n  %s\n"
                             "Move the whole folder somewhere short, for example C:\\m09-nx, and run it again."
                             % (len(work), work))
        if any(ord(c) > 127 for c in work):
            raise SystemExit("This folder's path has letters the compilers cannot handle:\n  %s\n"
                             "Move the whole folder somewhere with a plain path, for example C:\\m09-nx, "
                             "and run it again." % work)
    inst = Installer(args)
    if not args.dry_run:
        os.makedirs(inst.out, exist_ok=True)
        sys.stdout = Tee(sys.stdout, os.path.join(inst.out, "build.log"))
    print("")
    print("=" * 78)
    print(inst.game["name"] + " (2009)  ->  " + inst.sd)
    inst.find_toolchain()
    inst.show_toolchain()
    if args.dry_run:
        print("(dry run: nothing is written)")

    steps = names
    if args.only:
        wanted = {s.strip() for s in args.only.split(",")}
        steps = [s for s in steps if s in wanted]
    if args.skip:
        skip = {s.strip() for s in args.skip.split(",")}
        steps = [s for s in steps if s not in skip]
    if args.check:
        needed = ["python"] + sorted(set(k for s in names for k in STEP_TOOLS.get(s, ())))
        ok = inst.ask_missing(needed)
        inst.do_verify()
        print("")
        print("everything is ready" if ok else "programs are missing (see above)")
        return 0
    needed = ["python"] + sorted(set(k for s in steps for k in STEP_TOOLS.get(s, ())))
    inst.ask_missing(needed)

    redo = {s.strip() for s in (args.redo or "").split(",") if s.strip()}
    if "all" in redo:
        redo = set(names)
    handlers = {"deps": inst.do_deps, "verify": inst.do_verify, "stage": inst.do_stage, "update": inst.do_update,
                "icons": inst.do_icons, "menus": inst.do_menus, "pack": inst.do_pack, "codegen": inst.do_codegen,
                "shaders": inst.do_shaders, "nro": inst.do_nro, "assemble": inst.do_assemble}
    needs_files = {"stage", "update", "icons", "menus", "shaders", "assemble"}
    if any(s in steps for s in needs_files) and "verify" not in steps:
        inst.do_verify()
    inst.sync_sources()
    for name in steps:
        if name == "shaders" and inst.captures_changed():
            print("")
            print("== new captured shaders: the shaders are made again")
            redo.add("shaders")
        if name in RESUMABLE and name not in redo and inst.is_done(name):
            if name != "pack" or all(os.path.isfile(p) for p in inst.pack_outputs()):
                print("")
                print("== %s: already done (use --redo %s to repeat it)" % (name, name))
                continue
        if name in RESUMABLE:
            inst.undo(DEPENDENTS.get(name, ()))
        handlers[name]()
    print("")
    print("done" if not args.dry_run else "dry run finished: nothing was written")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nstopped. Run the installer again to continue where it stopped.")
        sys.exit(130)
