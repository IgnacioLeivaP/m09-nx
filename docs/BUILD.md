# Building Magic 2009

For a normal installation follow the [README steps](../README.md#start-here): put your files in
`input\` and double-click `build.bat`. This page explains what happens underneath, for when a step
fails or when you want to run one by hand.

`build.bat` checks Python, installs the Python packages (Pillow, numpy, xxhash, zstandard) and
runs `install/install.py`, which reads the profile `install/games/mtg09.toml`. Its steps
(`--list-steps`); finished steps are recorded in `output/work/.done/` and skipped next time, and
running a step again (`--redo <step>`) also runs again the steps built from its result:

1. **deps** — `tools/fetch_thirdparty.py` downloads, once and pinned to exact versions:
   the ReXGlue SDK v0.10.0 libraries into `sdk/thirdparty` (keeping this fork's files);
   plume, uam, imgui and reblue-XenosRecomp as published with renut-nx 1.0.0, plus the seven
   files this port changes (`install/thirdparty_overlay/`) and Microsoft's DirectX Shader
   Compiler v1.9.2607, into `deps/app-thirdparty`; and SPIRV-Cross `vulkan-sdk-1.3.296.0`
   into `deps/SPIRV-Cross`. `--thirdparty`, `--spirv-cross-source` and `--sdk` use local copies.
2. **verify** — searches `input/` (subfolders included) for the Xbox 360 packages, identified by
   size and SHA-256, or for loose files; extracts the game and Title Update packages with
   `tools/stfs_extract.py` (read only) and checks the 49 game files, the two Title Update files,
   the two PC WADs and the optional 17 DLC packages against the SHA-256 table of the profile.
   `--data`, `--tu`, `--pc` and `--dlc` take folders kept somewhere else.
3. **stage** — creates the work tree `output/work/` with `app/`, `tools/`, the dependencies,
   `assets/game_root/`, `inputs/{tu,pc}` and `out/`. The repository itself is never modified.
4. **update** — builds the final `Update001.wad` (see below).
5. **icons** — makes the PlayStation and Switch button variants of that WAD.
6. **menus** — makes the six interface screens the port changes, from your own `data.wad`.
7. **pack** — builds and verifies `game_root.nxpack` + `.nxidx`.
8. **codegen** — builds the host ReXGlue generator from the SDK, then translates `default.xex`.
9. **shaders** — builds the PC shader tools and `deko3d_glsl.bin` (see below).
10. **nro** — configures the Switch build with devkitA64 and builds the NRO with the name
    and icon from `settings.ini` (or `--name`, `--icon`); the author is always Nispero.
11. **assemble** — writes `output/switch/mtg09/` (NRO, pack, `deko3d_glsl.bin`, `dlc/`) and the
    manifest `output/switch/SHA256_mtg09.txt`.

`--only`, `--skip` and `--redo` take step names; `--dry-run` prints the commands without running
them; `--check` only checks the programs and the game files.

Host tools use LLVM clang (18 or newer) with `-march=x86-64-v2` (the SDK uses SSSE3 intrinsics)
and the Visual Studio C++ libraries; CMake and Ninja must be native Windows builds (the MSYS2 ones
fail with a signal-pipe error and are skipped). The Switch uses Renut/deko3d; the native PM4-ring
Vulkan renderer of the author's other ports is not part of this repository.

## What the game-specific steps do

**Why the PC version.** The port runs the executable of the Title Update #3 (0.0.4.3). It asks for
decks with UID and DATASET, campaigns with the `AvatarAward` column, cards in separate files and
`CONFIGS`/`DATASETS`/`UNLOCKS` folders, which the Xbox 2009 WADs do not all have. The PC version's
`Data_Core.wad` and `Data_DLC_0004.wad` do.

**Title Update data (4).** `tools/update_wad09.py` starts from the Title Update's own
`Update001.wad`, never from a file it produced, and writes everything into
`UPDATE001/DATA_ALL_PLATFORMS/DATA_REQUIRED`. From the PC version it takes the game logic
(`AI_OPPONENTS`, `CAMPAIGN`, `CARDS`, `CHALLENGES`, `CONFIGS`, `DATASETS`, `DECKS`, `FUNCTIONS`,
`SPECS`, `TEXT_DUELTIME`, `TUTORIAL`, `UNLOCKS`, `VERSION`) and from the Xbox copy the sound, the
effects and the art, moved under `Art_Assets/` because that is where the updated executable looks
for it. It also adds the port's two settings rows (Language, Button icons) to the string tables,
moving the game's text tables to `TEXT_PERMANENT` so the port's rows are read first. The installer
warns (and continues) when the result differs from the file that was tested, which only means your
PC copy is another version.

**Icons (5).** `tools/mtg09_iconos.py` reads the per-button textures `DATA/TEXTURES/XBOX_*.TDX` and
the two symbol sheets `DATA/FONTS/SYMBOLS21.TDX` and `SYMBOLS21_FE.TDX` out of the WAD step 4 made,
draws the PlayStation and Switch glyphs itself (plain geometry and Pillow's built-in bitmap font —
no external art) and writes that same WAD once per style with those textures replaced. The results
are `mtg12_buttons_ps.bin` and `mtg12_buttons_switch.bin` (the `mtg12_` prefix is the SDK's, shared
with the 2012 port), read instead of `Update001.wad` when the player picks that style.

**Menus (6).** Magic 2009 has no Lua: its interface is XML inside `data.wad`, and the updated
executable expects things the 2009 XML does not have. `tools/menus09.py` takes six screens out of
*your* `data.wad` and applies the operations — nothing of the game's XML or text is stored here:

- `BACKGROUND3D.XML` gains the `Deck_Backing_Second` button the updated executable looks for;
- `CAMPAIGN_PROGRESS_SOLO.XML` gives the campaign-progress screen the list of games it now receives;
- `DATA.XML` declares the variables and textures the updated executable expects (built from the
  `DATA.XML` of your PC `Data_Core.wad`, line by line);
- `HELP_AND_OPTIONS.XML` puts **Language** and **Button icons** where “My code” was;
- `MAINMENU.XML` hides Xbox Live, leaderboards, achievements, the store and the Mentor entry;
- `SINGLEPLAYER.XML` hides the Challenges row (their `XYL` format is not converted yet).

Each operation checks the text it expects and stops with the name of what did not match rather
than leaving half a menu. The screens land in `game_root/FrontEnd/`, loaded before the WAD.

**Code generation (8).** `rexglue codegen mtg09_manifest.toml` runs inside `output/work/app` with
`REX_MAX_JUMP_TABLE_ENTRIES=4096` and `REXGLUE_DUMP_IMAGE=out/default_image.bin`; it writes
`app/generated/` (the game translated to C++, never committed). The installer builds from that
plain generated code, as the NRO checked on the console was: `tools/post_codegen.py` is not run.

**Shaders (9).** SPIRV-Cross is built with the host compiler and `uam.exe` is taken from devkitPro
(`C:/devkitPro/tools/bin`). A PC configure of `app/` builds only the `renut_xenos_recomp` target
(XenosRecomp). `tools/renut_shader_dump.py` takes the shader containers (magic `0x102A11xx`) out of
`default_image.bin`, the game WADs and `out/pc/shader_capture`, named by XXH3 of the container,
which is how the renderer looks them up. Then, in order:

1. XenosRecomp with `BANJO_HLSL_DUMP_ONLY=1` writes the HLSL of every shader;
2. `tools/renut_early_alpha.py --jobs 1` rewrites that HLSL so a pixel the alpha test will discard
   fails before the texture fetch;
3. XenosRecomp runs again with `BANJO_HLSL_OVERRIDE` and `BANJO_DEKO3D_SPIRV_DIR`, writing
   `out/pc/renut_gpu/shader_cache.cpp` and the SPIR-V;
4. `deko3d_shaders.py`, `deko3d_glsl_opt.py --check`, `deko3d_shader_package.py`,
   `renut_switch_shader_cache.py` and `renut_release_shaders.py` turn that into uam GLSL, DKSH, the
   Switch shader table and `out/renut_switch_release/sd/deko3d_glsl.bin`.

**Captured shaders.** Some shaders are built by the game while it runs and are not in the
executable. The NRO saves the ones it lacks in `shader_capture/` next to itself on the SD card.
Copy that folder into `input/` (or pass `--captures <folder>`) and run `build.bat` again: the
installer adds them to `out/pc/shader_capture` and remakes only the shaders, the NRO and the SD
folder.

**NRO (10).** `cmake -S app -B out/nx -G Ninja` with `tools/switch/cmake/switch-devkitA64.cmake`,
`-DMTG09_NATIVE_RENDERER=OFF -DMTG09_RENUT_RENDERER=ON -DMTG09_RENUT_PORT_SHADERS=OFF
-DMTG09_RENUT_RELEASE_SHADERS=OFF -DMTG09_SWITCH_LTO=OFF -DMTG09_PERF_POST=OFF -DMTG09_PGO=`, the
same configuration as the NRO checked on the console (shader table embedded, `deko3d_glsl.bin`
beside it, no LTO). The name comes from `MTG09_NRO_NAME`; the installer then writes the name and
author into the NRO's NACP in UTF-8.

**SD folder (11).** `mtg09.nro`, `game_root.nxpack` + `.nxidx`, `deko3d_glsl.bin` and (optionally)
`dlc/` in `output/switch/mtg09/`. The game writes its own `mtg09.toml` there on the first start;
there is no settings file to ship and no `lua/` folder.

## Publication checks

```bat
py -3 tools/check_clean.py
py -3 tools/make_release_zip.py --version v1.1.0
```

`check_clean` looks only at what Git would publish (`input/`, `output/`, `deps/` and the downloaded
SDK libraries are ignored) and fails on game data, generated code, personal paths or files that
match the game's. The ZIP goes to `../work/release/`, outside the public tree, and never contains a
prebuilt NRO or game assets. Keep [VALIDATION.md](VALIDATION.md) current.

## Adding another game of the saga

Copy `install/games/mtg09.toml`, change the id, the file names, the SHA-256 tables, the manifest
name and the `menu` entries (their file and the operation of `tools/menus09.py`); add the CMake
tree of that game under a folder of its own. `install.py` takes `--game <id>` and reads everything
game-specific from that file.
