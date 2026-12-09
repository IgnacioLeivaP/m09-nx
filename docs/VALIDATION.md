# Validation of the public source release

## v1.1 — complete installation from scratch (2026-12-09)

A fresh clone of this repository, with the original files copied unmodified into `input/`: the
`58410860` folder as it comes from the console (base XBLA package and the 17 DLC packages), the
Title Update #3 package, and `Data_Core.wad` and `Data_DLC_0004.wad` from the PC version. Built
with `install/install.py` (what `build.bat` runs); every dependency was downloaded by
`tools/fetch_thirdparty.py`, nothing came from the development tree.

Toolchain: Windows 11, Visual Studio 2022 Build Tools (its CMake 3.31.6, Ninja and clang
19.1.5), devkitPro (devkitA64, libnx, deko3d, uam), Python 3.9, Git for Windows.

| Check | Result |
|---|---|
| `--check`: packages found in `input/` by size and SHA-256 | Passed: 49 game files, 2 Title Update files, 2 PC files, 17 DLC |
| Final `Update001.wad` and the six interface screens | Byte-identical to the build played on the console |
| Game folder packed for the SD card (59 files) | 57 byte-identical; the two button-icon variants are made by `tools/mtg09_iconos.py` and differ in bytes from the development build |
| Code generation from the user's XEX and Title Update | Passed: the C++ is line-for-line identical to the tested build (split into 167 files instead of 166) |
| Shaders without captures | Passed: 320 shaders, 0 failed |
| Shaders with `input/shader_capture` (95 captured shaders) | Passed: 415 shaders, 0 failed; only shaders, NRO and SD folder remade (about 4 minutes) |
| Switch NRO compile and link with Ninja, SD folder and SHA-256 manifest | Passed (`READY`, first build about 55 minutes) |
| NRO metadata from `settings.ini` | Passed: name "Magic 2009", author Nispero read back from the NRO |
| The resulting `switch/mtg09` folder on the console | Starts and plays on the Switch |
| `tools/check_clean.py` | Passed |

Problems found and fixed by this test: the `input/README.txt` paths contained NUL bytes where
`\000` was meant.

## Known gaps

- **Runtime shaders.** The game builds some shaders while it runs; they are in none of its files,
  so a first build lacks them until `shader_capture` is copied back into `input/` (README step 7).
- The Challenges are hidden (their `XYL` format is not converted yet); the DLC's own loading
  screens are drawn small; the tutorial's text panel overflows in a few steps.
