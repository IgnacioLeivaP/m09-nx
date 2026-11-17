# How the build fits together

For first-time installation, follow the [numbered README steps](../README.md#start-here).
Prepare original files and dependencies first, build next, then copy only the generated
installation to the SD card. Commands with `^` use Windows **cmd.exe**, not PowerShell.
Other years and the separate Android ports are linked in the [series index](../README.md#other-magic--duels-ports-for-nintendo-switch).

`install/install.py` runs these steps for you. This page is the explanation, for when a step fails or when you want to
run them by hand.

```
install/install.py
  |-- 1  herramientas      python, cmake, ninja, clang, devkitPro, Pillow, numpy, xxhash
  |-- 2  SHA256            los 49 archivos de Xbox, el Title Update #3, los dos WAD de PC y los 17 DLC
  |-- 3  arbol             <work>/assets/game_root  +  <work>/app  +  <work>/tools  (+ out/icon.jpg)
  |-- 4  TU                tools/update_wad09.py        -> game_root/Update001.wad (el definitivo)
  |-- 5  iconos            tools/mtg09_iconos.py        -> mtg12_buttons_{ps,switch}.bin
  |-- 6  menus             tools/menus09.py             -> game_root/FrontEnd/*.XML (6)
  |-- 7  codegen           rexglue codegen + tools/post_codegen.py   -> app/generated/, out/default_image.bin
  |-- 8  shaders           tools/renut_shader_dump.py, XenosRecomp (x2), tools/deko3d_*.py
  |-- 9  pack              tools/build_asset_pack.py    -> game_root.nxpack/.nxidx
  |-- 10 NRO               cmake + Ninja (devkitA64)    -> mtg09.nro
  `-- 11 final folder     <out>/switch/mtg09/ + SHA256SUMS.txt
```

The work folder mirrors the layout the CMake files expect (`app/`, `tools/`, `assets/`, `out/` side by side), which is
why the relative paths inside `app/CMakeLists.txt` and `app/cmake/*.cmake` need no changes. Steps 7 and 8 are in that
order because the code generator writes `out/default_image.bin`, the decompressed executable the shader containers are
taken from.

## What you have to supply

### Your copy of the game (Xbox)

`--data` takes the folder of files that came out of your XBLA copy of title `58410860`: `default.xex`, `data.wad`, the
loading-screen art (`0001.png`…`0012.png`), the box art and ratings, `ArcadeInfo.xml`, `Movies/` and `Music/`. If all
you have is the package (`…/58410860/000D0000/…`), open it first with

```bat
py -3 tools\stfs_extract.py <package> <folder>
```

which only reads it (it does not modify anything). The SHA256 table of every file is in
`install/games/mtg09.toml`.

### The Title Update #3 (`--tu`)

`default.xexp` and `Update001.wad`, the two files of the update package (0.0.4.3). The port runs the **updated**
executable: without it the game is the 2009 release, which is not what this port was built against. `default.xexp` is
mounted by the SDK next to `default.xex`, and `Update001.wad` is the base of step 4.

### The PC version of the same game (`--pc`)

`Data_Core.wad` and `Data_DLC_0004.wad`. The updated executable asks for decks with UID and DATASET, campaigns with the
`AvatarAward` column, cards in separate files, and `CONFIGS`/`DATASETS`/`UNLOCKS` folders; the Xbox 2009 WADs do not
have them all. Step 4 copies from the PC version what does not depend on the platform (the game logic) and keeps the
Xbox sound, effects and art.

### The SDK (`sdk/`, or `--sdk <folder>`)

The ReXGlue fork this port builds against. It contains the code generator (`rexglue codegen`), the Xbox 360 kernel and
runtime, the Horizon (Switch) layer, and the third-party sources the runtime links (FFmpeg for XMA audio, glslang,
SPIRV-Tools, fmt, spdlog, xxHash, toml++…). Its own source and CMake are in `sdk/`; the **large** third parties are
not copied there — fetch them once with `py -3 install/fetch_thirdparty.py` (`--help` explains it; `--source` uses a
local checkout and touches no network).

`--sdk` exists for a tree kept somewhere else; when it is left out, `sdk/` of this repository is used. Build the
generator once with (the installer does this when `<work>/out/host/rexglue.exe` is missing):

```bat
cmake -S <sdk> -B <work>\out\host -G Ninja -DCMAKE_BUILD_TYPE=Release ^
      -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ ^
      -DCMAKE_C_FLAGS=-march=x86-64-v2 -DCMAKE_CXX_FLAGS=-march=x86-64-v2
cmake --build <work>\out\host --target rexglue
```

`-march=x86-64-v2` is required (the SDK uses SSSE3 intrinsics).

### `--thirdparty <folder>`

A folder with the four trees `app/thirdparty/` needs: `plume` (MIT), `uam` (zlib/MIT), `imgui` (MIT) and
`reblue-XenosRecomp` (MIT, Renut's version). The installer junction/copies it into `<work>/app/thirdparty`.

### The NRO icon (`--icon <imagen>`)

A 256x256 JPEG or PNG of yours. The installer copies it to `<work>/out/icon.jpg`, which is where `app/CMakeLists.txt`
looks for it before configuring the NRO. Without `--icon` (and with no `app/icon.jpg` in the tree) the NRO is built
with no icon. It is never distributed with this repository.

### The PC-side shader tools (step 8)

Translating the game's shaders for the console needs three host programs, built once:

| Program | Where it goes | How |
|---|---|---|
| `spirv-cross.exe` | `<work>/out/deko3d_tools/spirv-cross-build/` | `bash tools/deko3d_build_tools.sh [fuente de SPIRV-Cross]` (Apache-2.0) |
| `uam.exe` | `<work>/out/deko3d_tools/uam-build/` | same script (uam, from `app/thirdparty/uam`) |
| `XenosRecomp.exe` | `<work>/out/pc/xenos_recomp/build/XenosRecomp/` | a PC configure of `app/`: `cmake --preset win-pc` in `<work>/app`, then `cmake --build <work>\out\pc --target renut_xenos_recomp` (`thirdparty/reblue-XenosRecomp` is an ExternalProject) |

`--xenosrecomp <ruta>` points the installer at a binary kept somewhere else. `--skip-shaders` leaves all of this out:
the NRO then has no translated game shaders, `deko3d_glsl.bin` is not created and the renderer logs a warning; the game
will not draw correctly, so this is only for checking the rest of the pipeline.

## Step details

**Title Update data (4).** `update_wad09.py` starts from the Title Update's own `Update001.wad`, never from a file it
produced, and writes everything into `UPDATE001/DATA_ALL_PLATFORMS/DATA_REQUIRED`. From the PC version it takes the game
logic (`AI_OPPONENTS`, `CAMPAIGN`, `CARDS`, `CHALLENGES`, `CONFIGS`, `DATASETS`, `DECKS`, `FUNCTIONS`, `SPECS`,
`TEXT_DUELTIME`, `TUTORIAL`, `UNLOCKS`, `VERSION`) and from the Xbox copy the sound, the effects and the art, moved
under `Art_Assets/` because that is where the updated executable looks for it. It also adds the port's own two settings
rows (Language, Button icons) to the string tables, moving the game's text tables to `TEXT_PERMANENT` so the port's
rows are read first. Re-running it is safe. The installer warns (and continues) when the result differs from the file
that was tested, which only means your PC copy is another version.

**Icons (5).** `mtg09_iconos.py` reads the per-button textures `DATA/TEXTURES/XBOX_*.TDX` (64x64) and the two 512x512
symbol sheets `DATA/FONTS/SYMBOLS21.TDX` and `SYMBOLS21_FE.TDX` (format 21: linear 32-bit BGRA, 8x8 grid of 64-pixel
cells, with their mip levels) out of the `Update001.wad` that step 4 just made, draws the PlayStation and Switch glyphs
itself (plain geometry and Pillow's built-in bitmap font — no external art and no font file from the system) and writes
that same WAD once per style with those textures replaced: everything else stays byte for byte as it was. The two
resulting files are `mtg12_buttons_ps.bin` and `mtg12_buttons_switch.bin` (the `mtg12_` prefix is the SDK's, shared with
the 2012 port), which the port reads instead of `Update001.wad` when the player picks that style.

**Menus (6).** Magic 2009 has no Lua: its interface is XML inside `data.wad`, and the updated executable expects things
the 2009 XML does not have. `menus09.py` takes the six screens out of *your* `data.wad` and applies the operations —
nothing of the game's XML or text is distributed with this repository:

- `BACKGROUND3D.XML` gains the `Deck_Backing_Second` button the updated executable looks for;
- `CAMPAIGN_PROGRESS_SOLO.XML` gives the campaign-progress screen the list of games it now receives;
- `DATA.XML` declares the variables and textures the updated executable expects (built from the `DATA.XML` of your PC
  `Data_Core.wad`, line by line, so no game text is embedded here);
- `HELP_AND_OPTIONS.XML` puts **Language** and **Button icons** where “My code” was, with their two screens;
- `MAINMENU.XML` hides Xbox Live, leaderboards, achievements, the store and the Mentor entry, moves the quit button
  into place and takes the player's name off the screen;
- `SINGLEPLAYER.XML` hides the Challenges row (their `XYL` format is not converted yet).

Each operation checks the text it expects and stops with the name of what did not match rather than leaving half a
menu. The installer compares the SHA256 of what it produced with the file that was tested on the console, and warns
when it differs. The screens land in `game_root/FrontEnd/`, which the game loads before the WAD.

**Code generation (7).** `rexglue codegen mtg09_manifest.toml` runs inside `<work>/app` with
`REX_MAX_JUMP_TABLE_ENTRIES=4096` and `REXGLUE_DUMP_IMAGE=<work>/out/default_image.bin`; it writes `app/generated/`
(the game translated to C++, never committed) and the CMake glue. `tools/post_codegen.py` then runs the port's
optimisation passes over that code (the same ones the build applies when it has to regenerate), and
`app/generated/codegen_profile.txt` records which profile was used.

**Shaders (8).** `renut_shader_dump.py` takes the shader containers (magic `0x102A11xx`) out of `default_image.bin`
into `out/renut_shader_dump`, named by XXH3 of the container, which is how the renderer looks them up (it also picks up
any the game dumped on a PC run, in `out/pc/shaders` and `out/pc/shader_capture`). Then, in order:

1. XenosRecomp with `BANJO_HLSL_DUMP_ONLY=1` writes the HLSL of every shader;
2. `tools/renut_early_alpha.py` rewrites that HLSL so a pixel that will be discarded by the alpha test fails before the
   texture fetch (one process: `--jobs 1`, as in the build that was tested);
3. XenosRecomp runs again with `BANJO_HLSL_OVERRIDE` (that HLSL) and `BANJO_DEKO3D_SPIRV_DIR`, writing
   `out/pc/renut_gpu/shader_cache.cpp` and the SPIR-V;
4. `deko3d_shaders.py` turns each into uam GLSL and a DKSH, `deko3d_glsl_opt.py --check` optimises it,
   `deko3d_shader_package.py` makes the package, `renut_switch_shader_cache.py` writes the Switch shader table and
   `renut_release_shaders.py` assembles `out/renut_switch_release/` — the file `sd/deko3d_glsl.bin` from there is what
   goes on the SD card.

**NRO (10).** `cmake -S app -B out/nx -G Ninja` with `tools/switch/cmake/switch-devkitA64.cmake` as the toolchain file,
`-DREXSDK_DIR=<sdk>`, `-DMTG09_NATIVE_RENDERER=OFF`, `-DMTG09_RENUT_RENDERER=ON`, `-DMTG09_RENUT_PORT_SHADERS=OFF`.
`--lto` adds `-DMTG09_SWITCH_LTO=ON` for the release link (much slower). The output is `out/nx/mtg09.nro`. The native
PM4-ring Vulkan renderer of the author's other ports (`src/me/masseffect`, `mtg09_api_*`, `mtg09_port_shaders`) is
**not** part of this repository: this port draws with Renut.

**Package (11).** `mtg09.nro`, `game_root.nxpack` + `.nxidx`, `deko3d_glsl.bin`, `LEEME.txt` and (optionally) `dlc/` in
`<out>/switch/mtg09/`, plus `SHA256SUMS.txt` beside them. The game writes its own `mtg09.toml` there on the first
start; there is no settings file to ship. There is no `lua/` folder: 2009 has no Lua.

## Adding another game of the saga

Copy `install/games/mtg09.toml`, change the id, the file names, the SHA256 tables, the manifest name and the `menu`
entries (their file and the operation of `tools/menus09.py`); add the CMake tree of that game under a folder of its
own. `install.py` takes `--game <id>` and reads everything game-specific from that file.

