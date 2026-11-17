# mtg09-nx — Magic: The Gathering – Duels of the Planeswalkers (2009) for the Nintendo Switch

A **static recompilation** of the Xbox 360 XBLA game *Magic: The Gathering – Duels of the Planeswalkers*
(the 2009 original, title `58410860`) to the Nintendo Switch, built with
[ReXGlue](https://github.com/rexglue/rexglue-sdk): the game's PowerPC code is translated to C++ ahead of time and
compiled into a native Nintendo Switch program (`.nro`). No emulator is involved and the console does not run any Xbox
code.

**This repository does not contain the game.** Not a single byte of its data, art, audio, video, XML screens or
translated code is included. You supply your own legally purchased copy; the installer turns it into the folder that
goes on the console's SD card, on your own machine.

---

## Requirements

A Windows PC (the toolchain is Windows; nothing else is tested):

| What | Why |
|---|---|
| Your own copy of the game | the XBLA package of title `58410860` (`default.xex`, `data.wad`, the art, music and movies next to it) |
| The Title Update #3 (0.0.4.3) | `default.xexp` and `Update001.wad`: the port runs the updated executable |
| Your own copy of the **PC** version of the same game | `Data_Core.wad` and `Data_DLC_0004.wad`: the updated executable reads its decks, campaigns and cards from there |
| Python 3.8 or newer | the installer and the tools, plus `Pillow`, `numpy` and `xxhash` (`py -m pip install Pillow numpy xxhash`) |
| Visual Studio 2022 Build Tools | CMake and Ninja (no MSVC compiler needed) |
| LLVM / clang | to build the ReXGlue code generator and the PC shader tools |
| [devkitPro](https://devkitpro.org) with the `switch-dev` packages | devkitA64, libnx and deko3d: the console toolchain |
| `git` | to fetch the SDK's large third-party libraries (once) |
| `plume`, `uam`, `imgui`, `reblue-XenosRecomp` | `--thirdparty`; see [THIRD_PARTY.md](THIRD_PARTY.md) |

Optional: the 17 downloaded-content packages you own (`--dlc`).

## Install

```bat
py -3 install\install.py --game mtg09 ^
    --data  "C:\ruta\a\los\archivos\del\juego" ^
    --tu    "C:\ruta\al\title\update" ^
    --pc    "C:\ruta\a\la\version\de\pc" ^
    --dlc   "C:\ruta\a\los\paquetes\dlc" ^
    --icon  "C:\ruta\a\tu\icono.jpg" ^
    --thirdparty "C:\ruta\a\thirdparty" ^
    --out   "C:\ruta\a\la\salida"
```

`--dlc` and `--icon` are optional. The SDK is `sdk/` inside this repository, so nothing has to be pointed at it. Its
large third-party libraries (FFmpeg, SDL3, glslang, Vulkan headers…) are **not** copied here: fetch them once, before
the first build, with

```bat
py -3 install\fetch_thirdparty.py --help     :: how it works
py -3 install\fetch_thirdparty.py            :: clone the SDK release and fill sdk\thirdparty\
py -3 install\fetch_thirdparty.py --source <copia de rexglue-sdk>   :: from a local checkout, no network
```

`--data` may be the folder of files that came out of your XBLA copy; if you only have the package, open it first with
`py -3 tools\stfs_extract.py <paquete> <carpeta>` (see `docs/BUILD.md`). Add `--dry-run` to see every step and command
without touching anything. `install\install.py --help` lists the rest.

The NRO's **icon is yours**: `--icon <image>` (256x256 JPEG or PNG). Without it the build makes an NRO with no icon;
nothing of the sort is distributed with this repository — and neither is the drawing that replaces the game's Xbox
button glyphs in the PlayStation and Switch styles: that is generated at install time from *your* textures.

What the installer does, in order:

1. checks Python, CMake, Ninja, clang, devkitPro and the Python modules, and tells you what to install if any is missing;
2. checks the SHA256 of every file you supplied (tables below) and refuses to continue if one does not match;
3. copies the game to a work folder outside the repository;
4. builds the definitive `Update001.wad` from the Title Update and your PC data (`tools/update_wad09.py`): the updated
   executable asks for decks, campaigns and cards that only the PC version has, plus the Xbox art and sound;
5. draws the PlayStation and Switch button icon variants from the game's own textures (`tools/mtg09_iconos.py`);
6. regenerates the six XML screens the port changes from *your* copy of the game (`tools/menus09.py`): the main menu
   without Xbox Live, achievements, the store and the Mentor entry, a campaign screen that takes the list of games,
   the variables and textures the updated executable expects, and Language plus Button icons in Help and Options. No
   screen text and no XML of the game is distributed with this repository;
7. runs the ReXGlue code generator on your `default.xex` and its optimisation passes (`tools/post_codegen.py`);
8. translates the game's shaders for the console's GPU, with the alpha-test discard done early (`--skip-shaders` to
   leave this out);
9. builds the asset pack (`game_root.nxpack` + `.nxidx`);
10. compiles the `.nro` with devkitA64 (with your `--icon`, if given);
11. leaves `switch\mtg09\`, ready for the SD card, next to a `SHA256SUMS.txt` of everything in it.

Then copy **that folder** to `sdmc:/switch/` on the console (Hekate's USB mass storage is the most reliable way for
many files; MTP works for single files but always read back and compare).

### Files you have to provide

| File | Where | SHA256 | Size |
|---|---|---|---|
| `default.xex` | your XBLA copy of `58410860` | `4700b72f9ac597ca783ffdf3abda9eb73854ef498780b3d24c2e0eea1358c1b6` | 12 464 128 |
| `data.wad` | your XBLA copy (menus, cards, art, sound) | `004e60542d4666af9c06865119cb050b8a81b24bc6fd22eec8fcf10f468dc416` | 183 072 624 |
| `default.xexp` | Title Update #3 | `8df5f0ca543ec39c95ba353100c812f4338ea2b30b8019a76a73a45025874f81` | 3 110 912 |
| `Update001.wad` | Title Update #3 (left untouched) | `df1255d4d9d4796a3bc4bd66c54249e1921e720ff2724b56d1fd04c123f9184b` | 958 456 |
| `Data_Core.wad` | the PC version of the game | `095fd86e5537afc61472d0fe7b49430855783b19a816153e1aa75076ffbba14c` | 173 713 532 |
| `Data_DLC_0004.wad` | the PC version (expansion 1) | `0429adc5232109113132bcd3105c8a901d382dbb4853ea90922b7c1f0d26d24b` | 52 700 |

The rest of `--data` (the loading-screen art, the box art, the ratings, the six movies, the twelve music tracks and
`ArcadeInfo.xml`) is checked too; the complete table of the 49 files is
[`install/games/mtg09.toml`](install/games/mtg09.toml), together with the 17 DLC packages.

## Launching on the console

Hold **R** while starting any game from the home menu, then open the Homebrew Menu and start `mtg09`. A title takeover
is required: from the Album the applet does not get enough memory.

At its first start the game writes `sdmc:/switch/mtg09/mtg09.toml` with only your options. Everything else is compiled
in. The DLC packages are installed from `dlc/` next to the NRO.

## What works

- The base game with the Title Update #3 applied: campaign and tutorial, single duels, the deck manager.
- The 17 downloaded-content packages, once they are in `dlc/` (installed from there next to the NRO).
- Languages: the five the game ships (English, Spanish, French, German, Italian), picked in Help and Options instead of
  “My code”, or from the console's own language.
- Button icons: Xbox 360, PlayStation and Nintendo Switch. The installer builds the PlayStation and Switch variants from
  your own textures; the port reads `mtg12_buttons_<style>.bin` instead of `Update001.wad` when the style asks for it,
  so all three live side by side.
- Renders with Renut's Direct3D-level renderer on deko3d, docked and handheld.

## Known limitations

Taken from the port's own notes (not everything here could be tested before publishing):

- **The Challenges are hidden.** The game stores them in a format (`XYL`) the port does not convert yet, so the
  single-player menu does not offer them. Everything else of the campaign is there.
- The main menu keeps the campaign, the deck manager and the settings; Xbox Live, leaderboards, achievements, the store
  and the Mentor entry are hidden, because there is nothing behind them on a Switch.
- The blue background of the menus is fixed but the fix is not confirmed on hardware.
- The DLC's own loading screens are drawn small (about half their size); the rest of the DLC is unaffected.
- The tutorial's text panel overflows in a few steps.
- The HUD's tint is not exactly the original's.
- Changing the button-icon style and the language takes effect on the next start, and the game does not say so.
- The PC test runs were made with the audio muted: the sound has not been verified.
- Not confirmed on hardware when this repository was prepared: a full duel against the computer, the DLC campaigns and
  decks, and the sound. Treat those as untested.

## What is not in this repository

- `app/thirdparty/` — `plume`, `uam`, `imgui` and `reblue-XenosRecomp`: pass it with `--thirdparty`.
- The **large** third-party libraries of the SDK (`sdk/thirdparty/`): each one has a public repository and its own
  license, so they are fetched instead of copied — `install\fetch_thirdparty.py`. The SDK's own source, its CMake and
  the small dependencies **are** here.
- The native PM4-ring Vulkan renderer (`app/src/me/masseffect`, `mtg09_api_*`, `mtg09_port_shaders`): this port draws
  with Renut, so that tree is not part of this repository.
- Any result of running the build: the generated C++ of your game, the asset pack, the shaders, the `.nro`, the button
  icon variants, the patched XML screens and the NRO icon.

`docs/BUILD.md` explains what each one is and how to obtain it. Everything else the build needs is here: the port's
own code (`app/`), its configuration (`app/*.toml`), the CMake glue, the toolchain file and the tools.

## Layout

```
app/                the port's own code (C++), its CMake glue and configuration
install/            install.py, fetch_thirdparty.py and games/mtg09.toml (hashes and steps per game)
sdk/                the ReXGlue fork this port uses (source and CMake; its big libraries are fetched)
tools/              the tools the installer runs (WAD, menus, shaders, icons, asset pack) + check_clean.py
docs/BUILD.md       how the pieces fit, step by step
THIRD_PARTY.md      every dependency, its origin and its license
LICENSE               the license of this repository: GNU GPL v3 or later
```

Another game is installed by adding `install/games/<game>.toml` with its own hashes, file names and screen operations;
the installer is not specific to Magic 2009.

## Credits

This port stands on other people's work: the ReXGlue SDK (Tom Clay, and the Xenia project it derives from), the
Horizon/Switch layer by StevenSND, reNut by masterspike52 and plume by renderbag (the renderer), XenosRecomp by
hedge-dev, uam and deko3d by fincs (devkitPro), and the earlier Magic ports of this saga that share their tools.
See [THIRD_PARTY.md](THIRD_PARTY.md) for the complete list and the licenses.

## Legal notice

This is a **fan project**, made for preservation and personal use on hardware the author owns. It is not affiliated
with, endorsed by or supported by Wizards of the Coast, Hasbro, Stainless Games, Microsoft, Xbox Game Studios or
Nintendo. *Magic: The Gathering* and *Duels of the Planeswalkers* are trademarks of Wizards of the Coast;
*Nintendo Switch* is a trademark of Nintendo; *Xbox 360* is a trademark of Microsoft.

No game data is distributed: you must own the game. Do not redistribute the folder the installer produces, nor any
output of these tools that contains the game's data.
