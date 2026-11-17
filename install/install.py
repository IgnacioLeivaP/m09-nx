#!/usr/bin/env python3
"""Installer of the Magic 2009 port (Xbox 360 XBLA, title 58410860) for the Nintendo Switch.

Joins YOUR (purchased) game files with this repository's code and leaves a folder ready to copy to the
console's SD card. It redistributes nothing of the game: the data comes from your copy and is only used on your
own machine. The steps that touch game data (WAD, icons, menus, shaders, package) work on copies in a work
folder outside the repository.

    py -3 install/install.py --game mtg09 --data <game folder> --pc <PC data folder> --out <folder>
        [--tu <Title Update folder>] [--dlc <folder>] [--sdk <folder>] [--thirdparty <folder>]

    py -3 install/install.py --game mtg09 --data ... --out ... --dry-run    # only prints the steps

Steps (each one prints what it does; --dry-run prints the command instead of running it):
     1. check tools               python, cmake, ninja, clang, devkitPro, Pillow, numpy, xxhash
     2. check files               SHA256 of the Xbox data, the Title Update, the PC data and the DLC
     3. prepare the tree          copies the data to <work>/assets/game_root (outside the repository)
     4. Title Update data         the final Update001.wad: TU #3 + the PC logic + the Xbox art
     5. icons                     PlayStation and Switch button variants (tools/mtg09_iconos.py)
     6. menus                     the six XML interface screens (tools/menus09.py)
     7. generated code            ReXGlue over your default.xex and its optimization passes (tools/post_codegen.py)
     8. shaders                   Renut: containers, early alpha, SPIR-V, DKSH, deko3d_glsl.bin
     9. data package              game_root.nxpack + game_root.nxidx (tools/build_asset_pack.py)
    10. NRO                       cmake + Ninja with devkitA64 (icon: --icon; without it the NRO has no icon)
    11. final folder              <out>/switch/mtg09/, ready for sdmc:/switch/

The ReXGlue SDK (the port's branch) lives in sdk/; its large third parties are fetched with
install/fetch_thirdparty.py. The app/thirdparty dependencies are not in this repository (size): pass them with
--thirdparty. See README.md and docs/BUILD.md. The NRO icon is an image of yours: it does not travel in the
repository.

The PC data (--pc: Data_Core.wad and Data_DLC_0004.wad) are the PC version of the same game: the Title Update #3
executable asks there for the decks, the campaigns and the cards. They are only read.
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # publico/
INSTALL_DIR = os.path.dirname(os.path.abspath(__file__))
GAMES_DIR = os.path.join(INSTALL_DIR, 'games')
SDK_DIR = os.path.join(REPO, 'sdk')

# The SDK third parties that do not travel in the repository (sdk/thirdparty/CMakeLists.txt requires them):
# install/fetch_thirdparty.py fetches them. sdl3 is only needed by the PC tree (the generator is a PC program)
# and the rest of the Vulkan block is required by the SDK even though the renderer is deko3d.
TERCEROS_GRANDES = ('cli11', 'libmspack', 'FFmpeg', 'tomlplusplus', 'simde', 'xxHash', 'spdlog', 'fmt', 'utfcpp',
                    'imgui', 'sdl3', 'tracy', 'vulkan-headers', 'vulkan-memory-allocator', 'spirv-headers',
                    'spirv-tools', 'glslang')
# The app/thirdparty dependencies (plume, uam, reblue-XenosRecomp, imgui) are passed with --thirdparty.
TERCEROS_APP = ('plume', 'uam', 'reblue-XenosRecomp', 'imgui')
# Early alpha of the shaders with multiprocessing is not reliable on every machine (that is how the tested NRO was made):
# a single process, even if it takes longer.
EARLY_ALPHA_JOBS = 1


class InstallError(Exception):
    pass


def log(msg):
    print(msg, flush=True)


def head(n, total, title):
    log('')
    log('[%d/%d] %s' % (n, total, title))


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            piece = f.read(1 << 20)
            if not piece:
                break
            h.update(piece)
    return h.hexdigest()


def human(n):
    for unit in ('B', 'KB', 'MB', 'GB'):
        if n < 1024 or unit == 'GB':
            return ('%d %s' % (n, unit)) if unit == 'B' else ('%.1f %s' % (n, unit))
        n /= 1024.0


def run(cmd, cwd=None, env=None, dry=False, what=None):
    """Runs a command (or prints it, with --dry-run)."""
    texto = ' '.join('"%s"' % c if ' ' in c else c for c in cmd)
    log('    $ %s%s' % (texto, ('   (%s)' % cwd) if cwd else ''))
    if dry:
        return 0
    entorno = dict(os.environ)
    if env:
        entorno.update(env)
    p = subprocess.run(cmd, cwd=cwd, env=entorno)
    if p.returncode != 0 and what:
        raise InstallError('%s failed (code %d); see the output above' % (what, p.returncode))
    return p.returncode


def tool(name, extra_paths=()):
    """Path of a tool from the PATH (or from the given folders)."""
    p = shutil.which(name)
    if p:
        return p
    for carpeta in extra_paths:
        for ext in ('', '.exe', '.bat'):
            c = os.path.join(carpeta, name + ext)
            if os.path.isfile(c):
                return c
    return None


# ----------------------------------------------------------------------------- read install/games/<game>.toml

def _valor(texto, donde):
    """A value of the reduced TOML these games use: string, integer or list of strings (on one line)."""
    t = texto.strip()
    if not t:
        raise InstallError('%s: value is missing' % donde)
    if t[0] == '"':
        if len(t) < 2 or t[-1] != '"' or '"' in t[1:-1]:
            raise InstallError('%s: badly closed string: %s' % (donde, t))
        return t[1:-1]
    if t[0] == '[':
        if len(t) < 2 or t[-1] != ']':
            raise InstallError('%s: badly closed list: %s' % (donde, t))
        dentro = t[1:-1].strip()
        if not dentro:
            return []
        salida = []
        for parte in dentro.split(','):
            parte = parte.strip()
            if len(parte) < 2 or parte[0] != '"' or parte[-1] != '"':
                raise InstallError('%s: the list only takes strings: %s' % (donde, parte))
            salida.append(parte[1:-1])
        return salida
    try:
        return int(t)
    except ValueError:
        raise InstallError('%s: unrecognized value: %s' % (donde, t))


def _sin_comentario(linea):
    """The line without its comment: the '#' inside a string stays ("Title Update #3")."""
    fuera = []
    entre = False
    for c in linea:
        if c == '"':
            entre = not entre
        elif c == '#' and not entre:
            break
        fuera.append(c)
    return ''.join(fuera)


def cargar_juego(game_id):
    """The install/games <game>.toml as a dictionary: loose keys and [[required]]/[[tu]]/[[pc]]/... tables."""
    path = os.path.join(GAMES_DIR, game_id + '.toml')
    if not os.path.isfile(path):
        disponibles = [os.path.splitext(f)[0] for f in os.listdir(GAMES_DIR) if f.endswith('.toml')]
        raise InstallError('unknown game "%s"; available: %s' % (game_id, ', '.join(sorted(disponibles))))
    juego = {}
    tabla = None
    with open(path, encoding='utf-8') as f:
        for numero, linea in enumerate(f, 1):
            limpia = _sin_comentario(linea).strip()
            if not limpia:
                continue
            if limpia.startswith('[[') and limpia.endswith(']]'):
                nombre = limpia[2:-2].strip()
                tabla = {}
                juego.setdefault(nombre, []).append(tabla)
                continue
            if limpia.startswith('[') and limpia.endswith(']'):
                raise InstallError('%s:%d: only [[...]] tables are used' % (path, numero))
            if '=' not in limpia:
                raise InstallError('%s:%d: expected key = value' % (path, numero))
            clave, valor = limpia.split('=', 1)
            if tabla is None:
                juego[clave.strip()] = _valor(valor, '%s:%d' % (path, numero))
            else:
                tabla[clave.strip()] = _valor(valor, '%s:%d' % (path, numero))
    for obligatoria in ('id', 'nro', 'sd_folder', 'pack_name', 'required', 'menu'):
        if obligatoria not in juego:
            raise InstallError('%s does not say "%s"' % (path, obligatoria))
    return juego


def devkitpro():
    """The devkitPro root on this machine. The devkitPro installer leaves DEVKITPRO with the MSYS path
    (/opt/devkitpro), which does not work for CMake on Windows: it is ignored and the normal folder is used."""
    for candidato in (os.environ.get('MTG09_DEVKITPRO'), os.environ.get('DEVKITPRO'), r'C:/devkitPro'):
        if candidato and os.path.isdir(candidato):
            return candidato
    return None


# ----------------------------------------------------------------------------- 1. tools

def step_tools(args, juego):
    """Checks what is needed. Returns {name: path or None} and the list of problems."""
    faltan = []
    hay = {}
    hay['python'] = sys.executable
    extra = []
    vs = os.environ.get('MTG09_VSDIR', r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools')
    extra += [os.path.join(vs, 'Common7', 'IDE', 'CommonExtensions', 'Microsoft', 'CMake', 'CMake', 'bin'),
              os.path.join(vs, 'Common7', 'IDE', 'CommonExtensions', 'Microsoft', 'CMake', 'Ninja')]
    devkit = devkitpro()
    for nombre in ('cmake', 'ninja'):
        hay[nombre] = tool(nombre, extra)
        if not hay[nombre]:
            faltan.append('%s: install the "Visual Studio 2022 Build Tools" (they bring CMake and Ninja) and start '
                          'from a console that has them on the PATH' % nombre)
    hay['clang'] = tool('clang', ['C:/Program Files/LLVM/bin'])
    if not hay['clang']:
        faltan.append('clang: the code generator is built with clang; install LLVM on the PATH')
    hay['git'] = tool('git')
    # devkitPro (devkitA64 + libnx + deko3d)
    if os.path.isdir(devkit):
        hay['devkitpro'] = devkit
        for sub in ('devkitA64/bin/aarch64-none-elf-g++.exe', 'libnx/lib'):
            if not os.path.exists(os.path.join(devkit, sub.replace('/', os.sep))):
                faltan.append('devkitPro at %s is missing %s: install devkitA64 and libnx with devkitProUpdater' %
                              (devkit, sub))
    else:
        hay['devkitpro'] = None
        faltan.append('devkitPro: install it from https://devkitpro.org (switch-dev packages: devkitA64, libnx, '
                      'deko3d) or point DEVKITPRO at it')
    # Python modules the tools use
    for modulo, pista in (('PIL', 'Pillow (py -m pip install Pillow)'),
                          ('numpy', 'numpy (py -m pip install numpy)'),
                          ('xxhash', 'xxhash (py -m pip install xxhash)')):
        try:
            __import__(modulo)
            hay[modulo] = True
        except ImportError:
            hay[modulo] = None
            faltan.append('Python module %s: %s' % (modulo, pista))
    if not args.sdk:
        faltan.append('the ReXGlue SDK: there is no sdk/ in the repository; pass it with --sdk <folder> (see README)')
    elif not os.path.isfile(os.path.join(args.sdk, 'CMakeLists.txt')):
        faltan.append('--sdk %s does not look like an SDK tree (CMakeLists.txt is missing)' % args.sdk)
    else:
        hay['sdk'] = args.sdk
        sin_terceros = [n for n in TERCEROS_GRANDES
                        if not os.path.isdir(os.path.join(args.sdk, 'thirdparty', n))]
        if sin_terceros:
            faltan.append('the SDK third parties missing in %s (%s): fetch them with '
                          '"py -3 install/fetch_thirdparty.py"'
                          % (os.path.join(args.sdk, 'thirdparty'), ', '.join(sin_terceros)))
    if not args.thirdparty:
        faltan.append('--thirdparty <folder with %s> (see THIRD_PARTY.md)' % ', '.join(TERCEROS_APP))
    elif not os.path.isdir(args.thirdparty):
        faltan.append('--thirdparty %s does not exist' % args.thirdparty)
    else:
        sin_app = [n for n in TERCEROS_APP if not os.path.isdir(os.path.join(args.thirdparty, n))]
        if sin_app:
            faltan.append('--thirdparty %s does not have %s' % (args.thirdparty, ', '.join(sin_app)))
    return hay, faltan


# ----------------------------------------------------------------------------- 2. files

def step_verify(args, juego):
    """SHA256 of everything that must be supplied. A different or missing file stops the install."""
    problemas = []
    vistos = {}

    def comprueba(entrada, carpeta, tipo):
        nombre = entrada['file']
        ruta = os.path.join(carpeta, nombre)
        if not os.path.isfile(ruta):
            problemas.append('missing %s (%s) in %s' % (nombre, entrada.get('info', ''), carpeta))
            return None
        tam = os.path.getsize(ruta)
        if tam != entrada['size']:
            problemas.append('%s: %s bytes, expected %d (%s)' % (nombre, tam, entrada['size'],
                                                                     entrada.get('info', '')))
            return None
        h = sha256(ruta)
        if h != entrada['sha256']:
            problemas.append('%s: SHA256 %s, expected %s (%s). Is it the %s version?' %
                             (nombre, h[:16] + '...', entrada['sha256'][:16] + '...', entrada.get('info', ''), tipo))
            return None
        log('    OK  %-58s %s' % (nombre, human(tam)))
        vistos[nombre] = ruta
        return ruta

    log('  Xbox game data (--data):')
    for entrada in juego['required']:
        comprueba(entrada, args.data, 'base')
    # --tu may be the folder or one of the two Title Update files (e.g. default.xexp itself).
    if args.tu:
        carpeta_tu = args.tu
        if os.path.isfile(carpeta_tu):
            carpeta_tu = os.path.dirname(os.path.abspath(carpeta_tu))
        log('  Title Update #3 (--tu):')
        for entrada in juego.get('tu', []):
            comprueba(entrada, carpeta_tu, 'Title Update')
        args.tu = carpeta_tu
    else:
        log('    (without --tu there is no Title Update: the game does not start with the unupdated Xbox 2009 executable)')
    log('  PC version data (--pc):')
    for entrada in juego.get('pc', []):
        comprueba(entrada, args.pc, 'PC data')
    if args.dlc:
        log('  downloadable content (--dlc):')
        for entrada in juego.get('dlc', []):
            ruta = comprueba(entrada, args.dlc, 'DLC')
            if ruta:
                vistos[entrada['file']] = ruta
    else:
        log('    (without --dlc: the game starts without the expansions)')
    for p in problemas:
        log('    !! ' + p)
    if problemas:
        raise InstallError('%d file(s) do not match: nothing is installed' % len(problemas))
    return vistos


# ----------------------------------------------------------------------------- 3. work tree

def step_stage(args, juego, archivos):
    """Copies the data to <work>/assets/game_root and the port's code to <work>/app and <work>/tools."""
    work = args.work
    if not os.path.isdir(args.data):
        raise InstallError('--data %s does not exist' % args.data)
    if args.dry_run:
        log('    $ copy %s -> %s (without the mtg09_buttons_* variants or the already-built Update001.wad)'
            % (args.data, os.path.join(work, 'assets', 'game_root')))
        log('    $ copy %s/app and %s/tools -> %s' % (REPO, REPO, work))
        log('    $ link %s -> %s/app/thirdparty' % (args.thirdparty or '<--thirdparty>', work))
        return work
    for sub in ('assets/game_root', 'app', 'tools', 'out'):
        os.makedirs(os.path.join(work, sub), exist_ok=True)
    go = os.path.join(work, 'assets', 'game_root')
    copiados = 0
    for nombre in sorted(os.listdir(args.data)):
        origen = os.path.join(args.data, nombre)
        if os.path.isfile(origen):
            # The icons and Update001.wad are generated here: another install's ones are not copied.
            if nombre.startswith(('mtg09_buttons_', 'mtg12_buttons_')) or nombre == 'Update001.wad':
                continue
            shutil.copy2(origen, os.path.join(go, nombre))
            copiados += 1
        elif os.path.isdir(origen):
            if nombre.lower() in ('cache', 'logs'):
                continue
            shutil.copytree(origen, os.path.join(go, nombre), dirs_exist_ok=True)
            copiados += 1
    log('    %d entries from %s -> %s (%s)' % (copiados, args.data, go,
                                              human(sum(os.path.getsize(os.path.join(r, f))
                                                        for r, _, fs in os.walk(go) for f in fs))))
    # The port's code: the app and the tools (their cmake relative paths: ../assets, ../out).
    for nombre in ('app', 'tools'):
        destino = os.path.join(work, nombre)
        if os.path.isdir(destino):
            shutil.rmtree(destino)
        shutil.copytree(os.path.join(REPO, nombre), destino)
    log('    app/ and tools/ copied into %s' % work)
    # thirdparty (plume, uam, reblue-XenosRecomp, imgui): linked if possible, copied otherwise.
    tp = os.path.join(work, 'app', 'thirdparty')
    if os.path.isdir(tp):
        shutil.rmtree(tp)
    if not enlaza(args.thirdparty, tp):
        log('    copying thirdparty (this can take a while: hundreds of MB)')
        shutil.copytree(args.thirdparty, tp)
    # The NRO icon is the user's: left where CMake looks for it (out/icon.jpg) before configuring.
    if args.icon:
        if not os.path.isfile(args.icon):
            raise InstallError('--icon %s does not exist' % args.icon)
        os.makedirs(os.path.join(work, 'out'), exist_ok=True)
        shutil.copy2(os.path.abspath(args.icon), os.path.join(work, 'out', 'icon.jpg'))
        log('    NRO icon: %s' % args.icon)
    return work


def enlaza(origen, destino):
    """A directory link if the system allows it (Windows: junction). True if it was made."""
    try:
        subprocess.run(['cmd', '/c', 'mklink', '/J', destino, origen], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        try:
            os.symlink(origen, destino, target_is_directory=True)
            return True
        except Exception:
            return False


# ----------------------------------------------------------------------------- 4. Title Update data

def step_update_wad(args, juego, work):
    """The final Update001.wad: the Title Update #3 one plus what the new executable asks from the PC version."""
    go = os.path.join(work, 'assets', 'game_root')
    destino = os.path.join(go, 'Update001.wad')
    cmd = [sys.executable, os.path.join('tools', 'update_wad09.py'),
           '--tu-wad', os.path.join(args.tu, 'Update001.wad'),
           '--data', os.path.join(go, 'data.wad'),
           '--pc-core', os.path.join(args.pc, 'Data_Core.wad'),
           '--pc-dlc', os.path.join(args.pc, 'Data_DLC_0004.wad'),
           '--out', destino]
    if args.challenges_pc:
        cmd.append('--challenges-pc')
    run(cmd, cwd=work, dry=args.dry_run, what='the Title Update data')
    if args.dry_run:
        return
    if not os.path.isfile(destino):
        raise InstallError('%s was not written' % destino)
    tam = os.path.getsize(destino)
    log('    Update001.wad: %s' % human(tam))
    esperado = juego.get('update001_sha256')
    if esperado and sha256(destino) != esperado:
        log('    (warning) your Update001.wad is not the one of the copy tested on the console: your PC version may be a different one.')
        log('            The game uses your data; if something in the campaigns fails, try the same PC version.')


# ----------------------------------------------------------------------------- 5. icons

def step_icons(args, juego, work):
    go = os.path.join(work, 'assets', 'game_root')
    if args.skip_icons:
        log('    (skipped by --skip-icons: the game will use the Xbox icons)')
        return
    run([sys.executable, os.path.join('tools', 'mtg09_iconos.py'), '--game', go, '--out', go],
        cwd=work, dry=args.dry_run, what='the icons')
    # The SDK reads mtg12_buttons_<style>.bin instead of Update001.wad (rex::cvar update_wad_variant): the name is
    # from the 2012 port, which shares the engine.
    for estilo in ('ps', 'switch'):
        p = os.path.join(go, 'mtg12_buttons_%s.bin' % estilo)
        if not args.dry_run and not os.path.isfile(p):
            raise InstallError('%s was not created' % p)


# ----------------------------------------------------------------------------- 6. menus

def step_menus(args, juego, work):
    """The six XML interface screens, pulled from data.wad and patched here.

    Each `menu` entry in the TOML says its name and the SHA256 of the file tested on the console. None of this
    travels in the repository: the XML is the user's and the operations are ours.
    """
    go = os.path.join(work, 'assets', 'game_root')
    destino = os.path.join(go, 'FrontEnd')
    if args.dry_run:
        for entrada in juego['menu']:
            log('    $ pull %s from data.wad and apply "%s" to it -> assets/game_root/FrontEnd/%s'
                % (entrada['file'], entrada['clase'], entrada['file']))
        return
    sys.path.insert(0, INSTALL_DIR)
    sys.path.insert(0, os.path.join(work, 'tools'))
    import menus09  # noqa: E402
    try:
        hechos = menus09.generar(go, args.pc, destino)
    except menus09.ErrorMenus as e:
        raise InstallError('the menus: %s' % e)
    por_nombre = {entrada['file']: entrada for entrada in juego['menu']}
    for nombre, tam in hechos:
        entrada = por_nombre.get(nombre, {})
        log('    %-38s %s  %s' % (nombre, human(tam), entrada.get('info', '')))
        if entrada.get('sha256'):
            h = sha256(os.path.join(destino, nombre))
            if h != entrada['sha256']:
                log('    (warning) the SHA256 is not the one of the file tested on the console (%s... instead of %s...): your '
                    'copy of the game may be another version' % (h[:12], entrada['sha256'][:12]))
    log('    %d screens in %s (the game loads that folder before the WAD)' % (len(hechos), destino))


# ----------------------------------------------------------------------------- 7. generated code

def step_codegen(args, juego, work):
    if not args.sdk and not args.dry_run:
        raise InstallError('--sdk is missing (the port\'s ReXGlue SDK tree)')
    sdk = os.path.abspath(args.sdk) if args.sdk else '<--sdk>'
    host = os.path.join(work, 'out', 'host')
    rexglue = os.path.join(host, 'rexglue.exe')
    if args.dry_run or not os.path.isfile(rexglue):
        cmake = shutil.which('cmake') or 'cmake'
        run([cmake, '-S', sdk, '-B', host, '-G', 'Ninja', '-DCMAKE_BUILD_TYPE=Release',
             '-DCMAKE_C_COMPILER=clang', '-DCMAKE_CXX_COMPILER=clang++',
             '-DCMAKE_C_FLAGS=-march=x86-64-v2', '-DCMAKE_CXX_FLAGS=-march=x86-64-v2'],
            dry=args.dry_run, what='the generator configuration')
        run([cmake, '--build', host, '--target', 'rexglue', '-j', str(args.jobs)],
            dry=args.dry_run, what='the generator build')
        log('    (the generator stays in %s)' % host)
    env = {}
    for par in juego.get('codegen_env', []):
        clave, valor = par.split('=', 1)
        env[clave] = valor
    # The decompressed image of the updated executable: the shaders come from here (step 8).
    env['REXGLUE_DUMP_IMAGE'] = os.path.join(work, 'out', 'default_image.bin')
    app = os.path.join(work, 'app')
    run([rexglue, 'codegen', juego['codegen_manifest']], cwd=app, env=env, dry=args.dry_run,
        what='the code generator')
    # The generated-code optimization passes (the build also applies them when it regenerates).
    run([sys.executable, os.path.join('tools', 'post_codegen.py'), '--gen', os.path.join(app, 'generated')],
        cwd=work, env={'REXSDK_DIR': sdk}, dry=args.dry_run, what='the generated-code optimizations')
    if not args.dry_run:
        perfil = os.path.join(app, 'generated', 'codegen_profile.txt')
        os.makedirs(os.path.dirname(perfil), exist_ok=True)
        with open(perfil, 'w', encoding='ascii') as f:
            f.write(juego['codegen_profile'])


# ----------------------------------------------------------------------------- 8. shaders

def xenosrecomp(args, work):
    """The PC tool that translates the Xenos shaders (the Renut PC tree, or --xenosrecomp)."""
    if args.xenosrecomp:
        return os.path.abspath(args.xenosrecomp)
    return os.path.join(work, 'out', 'pc', 'xenos_recomp', 'build', 'XenosRecomp', 'XenosRecomp.exe')


def step_shaders(args, juego, work):
    """The game's shaders up to deko3d_glsl.bin, as the tested NRO was made.

    1. the executable's containers (the image from step 7) and any from a PC match;
    2. XenosRecomp only the HLSL, and tools/renut_early_alpha.py over that HLSL (early alpha discard);
    3. XenosRecomp again with that HLSL (BANJO_HLSL_OVERRIDE) and Renut's SPIR-V (BANJO_DEKO3D_SPIRV_DIR);
    4. tools/deko3d_shaders.py (SPIR-V -> GLSL and DKSH with uam), deko3d_glsl_opt.py, deko3d_shader_package.py,
       renut_switch_shader_cache.py (the NRO cache) and renut_release_shaders.py (deko3d_glsl.bin).
    """
    go = os.path.join(work, 'assets', 'game_root')
    dump = os.path.join(work, 'out', 'renut_shader_dump')
    gpu = os.path.join(work, 'out', 'pc', 'renut_gpu')
    spirv = os.path.join(work, 'out', 'deko3d_shaders', 'spirv')
    glsl = os.path.join(work, 'out', 'deko3d_shaders', 'glsl')
    glsl_opt = os.path.join(work, 'out', 'deko3d_shaders', 'glsl_opt')
    common = os.path.join(work, 'app', 'thirdparty', 'reblue-XenosRecomp', 'XenosRecomp', 'shader_common.h')
    xenos = xenosrecomp(args, work)
    image = os.path.join(work, 'out', 'default_image.bin')
    if args.skip_shaders:
        log('    (--skip-shaders: the NRO is left without the game shaders and warns at startup)')
        return
    if not args.dry_run:
        faltan = [n for n, p in (('XenosRecomp', xenos),
                                 ('shader_common.h', common),
                                 ('spirv-cross', os.path.join(work, 'out', 'deko3d_tools', 'spirv-cross-build',
                                                              'spirv-cross.exe')),
                                 ('uam', os.path.join(work, 'out', 'deko3d_tools', 'uam-build', 'uam.exe')))
                  if not os.path.isfile(p)]
        if not os.path.isfile(image):
            faltan.insert(0, 'the executable image (out/default_image.bin, written by step 7)')
        if faltan:
            raise InstallError(
                'the PC shader tools are missing: %s. Build them once with '
                'tools/deko3d_build_tools.sh (spirv-cross and uam) and the Renut PC tree (XenosRecomp); '
                'see docs/BUILD.md, step 3. If you do not want them now: --skip-shaders.' % ', '.join(faltan))
    dumps = [os.path.join(work, 'out', 'pc', 'shaders'), os.path.join(work, 'out', 'pc', 'shader_capture')]
    run([sys.executable, os.path.join('tools', 'renut_shader_dump.py'), '--image', image, '--dumps'] + dumps +
        ['--out', dump], cwd=work, dry=args.dry_run, what='the shader containers')
    hlsl = os.path.join(gpu, 'early_alpha_hlsl')
    run([xenos, dump, os.path.join(gpu, 'early_alpha_pass1.cpp'), common, hlsl], cwd=work, dry=args.dry_run,
        what='XenosRecomp (HLSL)', env={'BANJO_HLSL_DUMP_ONLY': '1'})
    run([sys.executable, os.path.join('tools', 'renut_early_alpha.py'), hlsl, '--jobs', str(EARLY_ALPHA_JOBS)],
        cwd=work, dry=args.dry_run, what='the shaders early alpha')
    run([xenos, dump, os.path.join(gpu, 'shader_cache.cpp'), common], cwd=work, dry=args.dry_run,
        what='XenosRecomp (cache and SPIR-V)',
        env={'BANJO_HLSL_OVERRIDE': hlsl, 'BANJO_DEKO3D_SPIRV_DIR': spirv})
    run([sys.executable, os.path.join('tools', 'deko3d_shaders.py'), '--spirv', spirv, '--out',
         os.path.join(work, 'out', 'deko3d_shaders'), '--jobs', str(args.jobs)],
        cwd=work, dry=args.dry_run, what='deko3d_shaders.py')
    run([sys.executable, os.path.join('tools', 'deko3d_glsl_opt.py'), '--in', glsl, '--out', glsl_opt, '--check'],
        cwd=work, dry=args.dry_run, what='deko3d_glsl_opt.py')
    run([sys.executable, os.path.join('tools', 'deko3d_shader_package.py'), '--glsl', glsl_opt, '--out',
         os.path.join(work, 'out', 'renut_switch')], cwd=work, dry=args.dry_run, what='deko3d_shader_package.py')
    run([sys.executable, os.path.join('tools', 'renut_switch_shader_cache.py'), '--pc',
         os.path.join(work, 'out', 'pc')], cwd=work, dry=args.dry_run, what='renut_switch_shader_cache.py')
    run([sys.executable, os.path.join('tools', 'renut_release_shaders.py'), '--glsl', glsl_opt, '--cache',
         os.path.join(work, 'out', 'renut_switch', 'shader_cache_switch.cpp'), '--out',
         os.path.join(work, 'out', 'renut_switch_release')], cwd=work, dry=args.dry_run,
        what='renut_release_shaders.py')
    log('    (the shader data is the game\'s: it does not leave your machine)')


# ----------------------------------------------------------------------------- 9. package

def step_pack(args, juego, work):
    go = os.path.join(work, 'assets', 'game_root')
    run([sys.executable, os.path.join('tools', 'build_asset_pack.py'), go, '--out-dir',
         os.path.join(work, 'out', 'pack'), '--verify'], cwd=work, dry=args.dry_run, what='the data package')


# ----------------------------------------------------------------------------- 10. NRO

def step_build(args, juego, work):
    devkit = devkitpro() or 'C:/devkitPro'
    cmake = shutil.which('cmake') or 'cmake'
    sdk = os.path.abspath(args.sdk) if args.sdk else '<--sdk>'
    toolchain = os.path.join(work, 'tools', 'switch', 'cmake', 'switch-devkitA64.cmake')
    bdir = os.path.join(work, 'out', 'nx')
    cmd = [cmake, '-S', os.path.join(work, 'app'), '-B', bdir, '-G', 'Ninja',
           '-DCMAKE_BUILD_TYPE=Release',
           '-DCMAKE_TOOLCHAIN_FILE=%s' % toolchain,
           '-DREXSDK_DIR=%s' % sdk,
           '-DMTG09_NATIVE_RENDERER=OFF',
           '-DMTG09_RENUT_RENDERER=ON',
           '-DMTG09_RENUT_PORT_SHADERS=OFF',
           '-DMTG09_SWITCH_LTO=%s' % ('ON' if args.lto else 'OFF'),
           '-DPython3_EXECUTABLE=%s' % sys.executable]
    if args.nvk_sdk:
        cmd.append('-DREXGLUE_SWITCH_NVK_SDK=%s' % os.path.abspath(args.nvk_sdk))
    run(cmd, cwd=work, env={'DEVKITPRO': devkit}, dry=args.dry_run, what='the NRO configuration')
    run([cmake, '--build', bdir, '-j', str(args.jobs)], cwd=work, env={'DEVKITPRO': devkit}, dry=args.dry_run,
        what='the NRO build')


# ----------------------------------------------------------------------------- 11. final folder

LEEME = """MAGIC 2009 - Nintendo Switch (ReXGlue)
Copy the whole switch folder to the root of the SD and open mtg09 from hbmenu in app mode (title takeover).
It includes Title Update #3, the DLC you added and the data in game_root.nxpack/.nxidx: keep them together.
Help and options: language and Xbox/PlayStation/Switch icons; you must restart to apply them.
Sound not validated on PC. When updating, keep mtg09.toml and mtg09_opciones.txt from the SD (settings and saves).
"""


def step_package(args, juego, work):
    final = os.path.join(args.out, 'switch', juego['sd_folder'])
    if not args.dry_run:
        os.makedirs(final, exist_ok=True)
    copiado = []

    def pon(origen, nombre, obligatorio=True):
        if args.dry_run:
            log('    $ %s -> %s' % (origen, nombre))
            return
        if not os.path.isfile(origen):
            if obligatorio:
                raise InstallError('%s does not exist (a previous step did not finish)' % origen)
            log('    (warning) %s is missing: %s is not copied' % (origen, nombre))
            return
        shutil.copy2(origen, os.path.join(final, nombre))
        copiado.append((nombre, os.path.getsize(origen)))

    pon(os.path.join(work, 'out', 'nx', juego['nro']), juego['nro'])
    pon(os.path.join(work, 'out', 'pack', juego['pack_name'] + '.nxpack'), juego['pack_name'] + '.nxpack')
    pon(os.path.join(work, 'out', 'pack', juego['pack_name'] + '.nxidx'), juego['pack_name'] + '.nxidx')
    pon(os.path.join(work, 'out', 'renut_switch_release', 'sd', 'deko3d_glsl.bin'), 'deko3d_glsl.bin',
        obligatorio=not args.skip_shaders)
    if not args.dry_run:
        with open(os.path.join(final, 'LEEME.txt'), 'w', encoding='utf-8', newline='\r\n') as f:
            f.write(LEEME)
        copiado.append(('LEEME.txt', os.path.getsize(os.path.join(final, 'LEEME.txt'))))
    # The expansions go as-is: they are the purchased packages, untouched.
    if args.dlc:
        if not args.dry_run:
            os.makedirs(os.path.join(final, 'dlc'), exist_ok=True)
        for entrada in juego.get('dlc', []):
            origen = os.path.join(args.dlc, entrada['file'])
            if args.dry_run:
                log('    $ %s -> dlc/%s' % (origen, entrada['file']))
            elif os.path.isfile(origen):
                shutil.copy2(origen, os.path.join(final, 'dlc', entrada['file']))
                copiado.append(('dlc/' + entrada['file'], os.path.getsize(origen)))
    log('')
    log('  SD card folder: %s' % final)
    if copiado:
        for nombre, tam in copiado:
            log('    %-52s %s' % (nombre, human(tam)))
    if not args.dry_run:
        # The SHA256 table, to check the copy to the console without computing it again.
        tabla = os.path.join(final, 'SHA256SUMS.txt')
        with open(tabla, 'w', encoding='ascii', newline='\n') as f:
            for base, _, ficheros in os.walk(final):
                for nombre in sorted(ficheros):
                    if nombre == 'SHA256SUMS.txt':
                        continue
                    ruta = os.path.join(base, nombre)
                    rel = './' + os.path.relpath(ruta, final).replace(os.sep, '/')
                    f.write('%s *%s\n' % (sha256(ruta), rel))
        log('')
        log('  SHA256 of the folder: %s' % tabla)


# ----------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--game', default='mtg09', help='game to install (install/games/<game>.toml); default mtg09')
    ap.add_argument('--data', required=True,
                    help='folder with the Xbox game data (default.xex, data.wad, ...); the XBLA package itself '
                         'also works, opened with tools/stfs_extract.py (see docs/BUILD.md)')
    ap.add_argument('--tu', help='Title Update #3 folder (default.xexp and Update001.wad); without it nothing is installed')
    ap.add_argument('--pc', required=True, help='folder with Data_Core.wad and Data_DLC_0004.wad of the PC version')
    ap.add_argument('--dlc', help='folder with the purchased DLC packages (optional)')
    ap.add_argument('--icon', help='NRO image (a 256x256 JPEG/PNG of yours); without it the NRO has no icon')
    ap.add_argument('--out', required=True, help='folder where switch/<game>/ goes')
    ap.add_argument('--work', help='work folder (default <out>/../<game>_build); outside the repository')
    ap.add_argument('--sdk', help='the ReXGlue SDK tree (default: sdk/ of the repository)')
    ap.add_argument('--thirdparty', help='folder with plume, uam, reblue-XenosRecomp and imgui')
    ap.add_argument('--xenosrecomp', help='already-built XenosRecomp.exe (default <work>/out/pc/.../XenosRecomp.exe)')
    ap.add_argument('--nvk-sdk', help='Mesa portlibs/switch (only if linking NVK; not needed)')
    ap.add_argument('--jobs', type=int, default=os.cpu_count() or 8, help='parallel jobs (default: CPUs)')
    ap.add_argument('--lto', action='store_true', help='link with LTO (slower; the final NRO uses it)')
    ap.add_argument('--challenges-pc', action='store_true',
                    help='also include the PC-version Challenges (unconverted XYL format: not used)')
    ap.add_argument('--skip-icons', action='store_true', help='do not create the icon variants')
    ap.add_argument('--skip-shaders', action='store_true', help='do not translate the game shaders')
    ap.add_argument('--dry-run', action='store_true', help='print the steps without running anything')
    args = ap.parse_args()

    args.data = os.path.abspath(args.data)
    args.tu = os.path.abspath(args.tu) if args.tu else None
    args.pc = os.path.abspath(args.pc)
    args.dlc = os.path.abspath(args.dlc) if args.dlc else None
    args.out = os.path.abspath(args.out)
    args.work = os.path.abspath(args.work or os.path.join(os.path.dirname(args.out), args.game + '_build'))
    args.sdk = os.path.abspath(args.sdk) if args.sdk else (SDK_DIR if os.path.isdir(SDK_DIR) else None)
    args.thirdparty = os.path.abspath(args.thirdparty) if args.thirdparty else None
    t0 = time.time()
    log('installer for %s (%s)' % (args.game, 'simulation, nothing runs' if args.dry_run else 'for real'))
    log('  data:   %s' % args.data)
    log('  PC:     %s' % args.pc)
    log('  output: %s' % args.out)
    log('  work:   %s' % args.work)

    try:
        juego = cargar_juego(args.game)
        total = 11
        head(1, total, 'tools')
        hay, faltan = step_tools(args, juego)
        for nombre, p in sorted(hay.items()):
            if p:
                log('    OK  %s' % nombre)
        if faltan:
            log('')
            log('  Missing to be able to install:')
            for f in faltan:
                log('    - %s' % f)
            if not args.dry_run:
                raise InstallError('tools are missing (above); nothing is touched')
            log('  (--dry-run: the steps are printed anyway)')
        head(2, total, 'game files')
        archivos = step_verify(args, juego)
        head(3, total, 'work tree')
        step_stage(args, juego, archivos)
        head(4, total, 'Title Update data')
        step_update_wad(args, juego, args.work)
        head(5, total, 'button icons')
        step_icons(args, juego, args.work)
        head(6, total, 'menus')
        step_menus(args, juego, args.work)
        head(7, total, 'generated code (ReXGlue)')
        step_codegen(args, juego, args.work)
        head(8, total, 'shaders')
        step_shaders(args, juego, args.work)
        head(9, total, 'data package')
        step_pack(args, juego, args.work)
        head(10, total, 'NRO')
        step_build(args, juego, args.work)
        head(11, total, 'final folder')
        step_package(args, juego, args.work)
    except InstallError as e:
        log('')
        log('ERROR: %s' % e)
        return 1
    except KeyboardInterrupt:
        log('')
        log('interrupted')
        return 130
    log('')
    log('done in %d s (SD folder: switch/%s)' % (time.time() - t0, juego['sd_folder']))
    log('Copy THAT folder to sdmc:/switch/ on the console (dragging from the PC, or with Hekate/MTP),')
    log('and on the console start the NRO with a takeover (hold R while opening a game, then the Homebrew Menu):')
    log('from the Album it does not get enough memory. The first time the game writes its settings')
    log('(mtg09.toml) next to the NRO.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
