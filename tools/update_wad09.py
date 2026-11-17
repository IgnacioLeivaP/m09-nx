#!/usr/bin/env python3
"""Builds the final Magic 2009 Update001.wad from the original Title Update one and your game data.

The Title Update executable (0.0.4.3) is newer than data.wad: it asks for decks with UID and DATASET, campaigns
with an AvatarAward column, cards split per file, CONFIGS, DATASETS and UNLOCKS folders, and the art under
Art_Assets. The PC version of the game brings that data in its all-platforms common folder. This step leaves
everything in the highest-priority data path, UPDATE001/DATA_ALL_PLATFORMS/DATA_REQUIRED:
  - from PC: the game logic (FROM_PC), which does not depend on the platform;
  - from Xbox: sounds and effects (CONTENT000/CONTENT001) and the art (ART), which do.

    py -3 tools/update_wad09.py --tu-wad <Title Update Update001.wad> --data <game_root/data.wad> \\
        --pc-core <Data_Core.wad> --pc-dlc <Data_DLC_0004.wad> --out <game_root/Update001.wad>

It always starts from the Title Update's original WAD (never from the one already built) and can be repeated.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import menus09  # noqa: E402
import wad12  # noqa: E402

EXP1_BASE = 'DATA_DLC_0004/DATA_ALL_PLATFORMS/DATA_REQUIRED/'
PC_BASE = 'DATA_CORE/DATA_ALL_PLATFORMS/DATA_REQUIRED/'
BASE = 'UPDATE001/DATA_ALL_PLATFORMS/DATA_REQUIRED/'
# TEXT_PERMANENT no va: ya viene en el Title Update de Xbox. FRONTEND tampoco: depende de arte solo de PC.
DESDE_PC = ('AI_OPPONENTS', 'CAMPAIGN', 'CARDS', 'CHALLENGES', 'CONFIGS', 'DATASETS', 'DECKS', 'FUNCTIONS', 'SPECS',
            'TEXT_DUELTIME', 'TUTORIAL', 'UNLOCKS', 'VERSION')
DESDE_CONTENT = ('SOUNDS', 'SPECIALFX')
# El ejecutable pide modelos, fuentes y texturas bajo Art_Assets; en data.wad estan directamente en Data.
ARTE = {'CARD': 'ART_ASSETS/MODELS/CARD', 'BADGES': 'ART_ASSETS/MODELS/BADGES', 'COUNTERS': 'ART_ASSETS/MODELS/COUNTERS',
        'TARGET': 'ART_ASSETS/MODELS/TARGET', 'RETICULE': 'ART_ASSETS/MODELS/RETICULE',
        'LIBRARY': 'ART_ASSETS/MODELS/LIBRARY', 'ACTIVATOR': 'ART_ASSETS/MODELS/ACTIVATOR',
        'ENVIRONMENT': 'ART_ASSETS/MODELS/ENVIRONMENT', 'PLAYFIELDS': 'ART_ASSETS/MODELS/PLAYFIELDS',
        'HUD': 'ART_ASSETS/HUD', 'FONTS': 'ART_ASSETS/FONTS', 'ILLUSTRATIONS': 'ART_ASSETS/ILLUSTRATIONS',
        'TEXTURES': 'ART_ASSETS/TEXTURES'}
SUSTITUTOS = {'WINNER_PLATE': 'ART_ASSETS/HUD/RESIZE_BOX00', 'NOTEPAPER': 'ART_ASSETS/HUD/RESIZE_BOX00',
              'AVATAR_MULLIGAN': 'ART_ASSETS/TEXTURES/AVATAR_01'}


def materiales_sin_simbolos(fs, datos):
    """El ejecutable no encuentra los materiales cuyo nombre tiene # o corchetes: salen grises (suelo y columnas del menu).

    Se dejan copias con esos simbolos cambiados por _, y los modelos pasan a nombrarlas (mismo largo, asi el MDL no cambia)."""
    carpeta = 'DATA/FRONTEND/SKINS/SKIN0_0/UI_BACKGROUND/'
    destino = BASE + 'FRONTEND/SKINS/SKIN0_0/UI_BACKGROUND/'
    n = 0
    for material, modelo, texturas in (
            ('Material #5274 [walls_domes]', 'WALLS_DOMES.MDL', ('BANT_BORDERS', 'DOME_LIGHTMAP', 'BANT_GOLD2')),
            ('Material #5254 [Box02]', 'PILLS.MDL', ('BANT_BORDERS', 'PIL_LIGHTMAP', 'PIL'))):
        nuevo = re.sub('[#\\[\\]]', '_', material)
        mdl = datos[carpeta + modelo]
        viejo = material.encode('latin1')
        i = mdl.lower().find(viejo.lower())
        assert i >= 0, material
        original = mdl[i:i + len(viejo)]
        limpio = bytes(95 if c in b'#[]' else c for c in original)
        assert len(limpio) == len(viejo)
        fs[destino + modelo] = mdl.replace(original, limpio)
        fs[destino + nuevo.upper() + '.MTL'] = datos[carpeta + material.upper() + '.MTL']
        for textura in texturas:
            fs[destino + textura + '.TDX'] = datos[carpeta + textura + '.TDX']
        n += 1
    # El modelo se busca en la carpeta desde donde se cargo la escena: toda la escena debe salir de esta ruta de datos.
    for ruta, contenido in datos.items():
        if ruta.startswith(carpeta):
            fs.setdefault(destino + ruta[len(carpeta):], contenido)
    return n


def textos(fs, datos, pc):
    """Tablas de cadenas que el ejecutable del TU no encuentra donde las deja data.wad.

    El juego de Xbox trae en DATA/CONTENT000 y CONTENT001 las del tutorial, textos generales, desafios y cartas
    (TUTORIAL_TEXT_00N.BSF...); el ejecutable del TU solo busca tablas en TEXT_PERMANENT (sin esto el tutorial dice
    "Undefined string ***TUT1_INTRO_1***"). Se copian ahi, las de CONTENT001 con prefijo EXP1_. Ademas, las cadenas que
    solo estan en la tabla de PC (PERMANENT_DATA_CORE, que usan los datos de PC copiados) van en MTG09_PC_TEXT, sin pisar
    ninguna de Xbox."""
    import bsf09
    dest = BASE + 'TEXT_PERMANENT/'
    n = 0
    for ruta, contenido in datos.items():
        partes = ruta.split('/')
        if len(partes) != 3 or partes[1] not in ('CONTENT000', 'CONTENT001'):
            continue
        nombre = partes[2]
        if not re.fullmatch(r'[A-Z0-9_]+(_00\d\.BSF|\.XML)', nombre) or 'TEXT' not in nombre:
            continue
        if partes[1] == 'CONTENT001':
            nombre = 'EXP1_' + nombre
        if fs.setdefault(dest + nombre, contenido) is contenido:
            n += 1
    # Etiquetas que ya existen en alguna tabla de Xbox (en ingles: todas las tablas traen las mismas en cada idioma).
    xbox = set()
    for ruta, contenido in list(datos.items()) + list(fs.items()):
        if ruta.upper().endswith('_001.BSF'):
            xbox.update(tag for tag, _ in bsf09.leer(contenido))
    base_pc = PC_BASE + 'TEXT_PERMANENT/PERMANENT_DATA_CORE'
    nuevas = []
    for codigo in bsf09.IDIOMAS.values():
        nuevas = [(tag, txt) for tag, txt in bsf09.leer(pc['%s_%s.BSF' % (base_pc, codigo)]) if tag not in xbox]
        fs[dest + 'MTG09_PC_TEXT_%s.BSF' % codigo] = bsf09.escribir(nuevas)
        n += 1
    fs[dest + 'MTG09_PC_TEXT.XML'] = pc[base_pc + '.XML']
    print('cadenas solo de PC: %d' % len(nuevas))
    return n


def filas_excel(t):
    """Las filas (listas de textos) de una hoja XML de Excel 2003."""
    return [[re.sub(rb'<[^>]+>', b'', c) for c in re.findall(rb'<Data[^>]*>(.*?)</Data>', fila, re.S)]
            for fila in re.findall(rb'<Row[^>]*>(.*?)</Row>', t, re.S)]


def desafios_xbox(fs, datos):
    """Desafios: la mesa inicial (.XYL) y los textos de Xbox en las tablas de PC.

    Con los .XYL de PC el juego se caia al empezar un desafio (el ejecutable lee un campo de una fase nula). Los de
    Xbox son los que este ejecutable leia en la consola. Las filas se emparejan por su Id (10..110: mismo rival y mazos
    en las dos versiones; los numeros de archivo y de texto no coinciden: la fila 10 es challenge_1 en PC y
    challenge_3 en Xbox)."""
    xbox = {}
    for tabla in ('DATA/CONTENT000/CHALLENGES/CHALLENGES_00.XML', 'DATA/CONTENT001/CHALLENGES/CHALLENGES_01.XML'):
        for f in filas_excel(datos[tabla])[1:]:
            xyl = 'DATA/' + f[3].decode('latin1').replace(chr(92), '/').split('/', 1)[1].upper()
            xbox[f[0]] = (f[1], f[2], datos[xyl])
    n = 0

    def fila(m):
        nonlocal n
        texto = m.group(0)
        f = filas_excel(texto)[0]
        if not f or f[0] not in xbox:
            return texto
        nombre, descripcion, xyl = xbox[f[0]]
        texto = texto.replace(b'>' + f[1] + b'<', b'>' + nombre + b'<', 1)
        texto = texto.replace(b'>' + f[2] + b'<', b'>' + descripcion + b'<', 1)
        fs[BASE + 'CHALLENGES/' + f[3].decode('latin1').replace(chr(92), '/').split('/')[-1].upper()] = xyl
        n += 1
        return texto

    for ruta in [r for r in fs if r.startswith(BASE + 'CHALLENGES/CHALLENGES_') and r.endswith('.XML')]:
        fs[ruta] = re.sub(rb'<Row[^>]*>.*?</Row>', fila, fs[ruta], flags=re.S)
    return n


def tierras_xbox(fs, datos):
    """Tierras basicas con el nombre de Xbox para los desafios.

    Los .XYL de Xbox nombran las tierras de Alara FOREST, PLAINS...; en PC esas cartas se llaman FOREST_0249... Una
    carta que no esta cargada se busca en el archivo CARDS/<nombre>.XML, asi que cada tierra va en su propio archivo con
    la definicion de Xbox. Devuelve ademas los nombres de los .XYL de Xbox que siguen sin carta (para revisar)."""
    xbox = re.sub(rb'<!--.*?-->', b'', datos['DATA/CONTENT000/CARDS/ALA_LAND.XML'], flags=re.S)
    cabecera = xbox[:xbox.index(b'<CARD>')]
    n = 0
    for nombre in (b'PLAINS', b'ISLAND', b'SWAMP', b'MOUNTAIN', b'FOREST'):
        cartas = [c for c in re.findall(rb'<CARD>.*?</CARD>', xbox, flags=re.S)
                  if b'<FILENAME text="' + nombre + b'"/>' in c]
        fs[BASE + 'CARDS/' + nombre.decode() + '.XML'] = cabecera + b'\t' + cartas[-1] + b'\n</MULTICARDS>\n'
        n += 1
    cartas = set()
    for ruta in [r for r in fs if r.startswith(BASE + 'CARDS/') and r.endswith('.XML')]:
        cartas.add(ruta.rsplit('/', 1)[1][:-4])
        sin = re.sub(rb'<!--.*?-->', b'', fs[ruta], flags=re.S)
        cartas.update(m.decode('latin1').upper() for m in re.findall(rb'<FILENAME text="([^"]+)"', sin))
    faltan = set()
    for ruta in [r for r in fs if r.startswith(BASE + 'CHALLENGES/') and r.endswith('.XYL')]:
        texto = fs[ruta].decode('utf-16-le', 'ignore')
        for m in re.findall(r'[A-Za-z][A-Za-z0-9_]{3,}', texto):
            if m.upper() not in cartas and not m.startswith(('CORE_', '_')) and '_' in m:
                faltan.add(m)
    return n, sorted(faltan)


def ajustar_cuadros(fs):
    """Los cuadros de PC recortan bordes de 60 pixeles, pero las RESIZE_BOX02-04 de Xbox miden 64x64 y usan bordes de 27.

    SOLO 02-04. RESIZE_BOX00/01 miden 512x512 y son identicas en PC y Xbox: sus cuadros (tutorial, elegir
    color/criatura/jugador, intro de desafio) se quedan con los valores de PC (bordes 252, margenes 75/90). Con 27/7/20
    el cuadro del tutorial salia como un ovalo chico y el texto se salia."""
    n = 0
    for ruta in [r for r in fs if '/CONFIGS/MBCONFIGS/' in r]:
        t = fs[ruta]
        if not re.search(rb'(?i)MB_BG_IMAGE\s+string="[^"]*resize_box0[2-4]', t):
            continue
        t = re.sub(rb'(MB_BG_BORDER_(?:LEFT|TOP|RIGHT|BOTTOM)\s+float=")[^"]*"', rb'\g<1>27.0"', t)
        t = re.sub(rb'(MB_BG_IMAGE_(?:HOR|VERT)_PADDING\s+float=")[^"]*"', rb'\g<1>7.0"', t)
        t = re.sub(rb'(MB_BG_(?:HOR|VERT)_PADDING\s+float=")[^"]*"', rb'\g<1>20.0"', t)
        fs[ruta] = t
        n += 1
    return n


def completar_arte(fs):
    """Las configuraciones de PC nombran arte que Xbox no trae, y un solo archivo ausente anula el cuadro entero.

    Cada textura que falte se cubre con una parecida de Xbox (SUSTITUTOS) o con un punto pequeno."""
    tiene = {r[len(BASE):].rsplit('.', 1)[0].upper() for r in fs if r.startswith(BASE)}
    n = 0
    for ruta in [r for r in fs if '/CONFIGS/' in r and r.endswith('.XML')]:
        texto = fs[ruta].decode('latin1').replace('dataArt_Assets', 'Art_Assets').replace('DataArt_Assets', 'Art_Assets')
        fs[ruta] = texto.encode('latin1')
        for m in re.finditer(r'"([^"]*[Aa]rt_[Aa]ssets[^"]*)"', texto):
            arte = m.group(1).replace(chr(92), '/').strip('/').upper().rsplit('.', 1)[0]
            if arte in tiene or not arte.startswith('ART_ASSETS/'):
                continue
            nombre = arte.rsplit('/', 1)[1]
            avatar = re.fullmatch(r'AVATAR_(\d+)', nombre)
            if avatar:
                fuente = 'ART_ASSETS/TEXTURES/AVATAR_%02d' % (((int(avatar.group(1)) - 1) % 10) + 1)
            else:
                fuente = SUSTITUTOS.get(nombre, 'ART_ASSETS/TEXTURES/DOT')
            if fuente not in tiene:
                fuente = 'ART_ASSETS/TEXTURES/DOT'
            fs[BASE + arte + '.TDX'] = fs[BASE + fuente + '.TDX']
            tiene.add(arte)
            n += 1
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--tu-wad', required=True, help='Update001.wad original, tal como viene en el Title Update')
    ap.add_argument('--data', required=True, help='data.wad del juego base')
    ap.add_argument('--pc-core', required=True, help='Data_Core.wad de la version de PC')
    ap.add_argument('--pc-dlc', required=True, help='Data_DLC_0004.wad de la version de PC (expansion 1)')
    ap.add_argument('--out', required=True, help='Update001.wad que se escribe')
    ap.add_argument('--challenges-pc', action='store_true',
                    help='deja los .XYL de PC (solo para pruebas: los desafios se caen con ellos)')
    a = ap.parse_args()

    fs, fecha = wad12.leer(a.tu_wad)
    original, _ = wad12.leer(a.tu_wad)
    datos, _ = wad12.leer(a.data)
    pc, _ = wad12.leer(a.pc_core)

    n_pc = 0
    for ruta, contenido in pc.items():
        if ruta.startswith(PC_BASE) and ruta[len(PC_BASE):].split('/')[0] in DESDE_PC:
            if '/CONFIGS/' in ruta:
                # Los cuadros de PC usan iconos de teclado/raton (PC_A...); en Xbox se llaman XBOX_A...
                contenido = re.sub(rb'(?i)(textures[\\/])pc_(a|b|x|y|lb|rb|lt|rt)\b', rb'\1XBOX_\2', contenido)
            fs[BASE + ruta[len(PC_BASE):]] = contenido
            n_pc += 1

    # Expansion 1: en Xbox viene dentro de data.wad (CONTENT001), asi que va sin paquete aparte. En PC es Data_DLC_0004.
    exp1, _ = wad12.leer(a.pc_dlc)
    n_exp1 = 0
    for ruta, contenido in exp1.items():
        if not ruta.startswith(EXP1_BASE):
            continue
        destino = BASE + ruta[len(EXP1_BASE):]
        if ruta.endswith('DATASETS/GENERAL.XML'):
            # Mismo nombre que el del juego base: se unen sus definiciones.
            fin = b'</DATASETS>'
            bloque = contenido[contenido.index(b'<DATASETS>') + len(b'<DATASETS>'):contenido.rindex(fin)]
            fs[destino] = fs[destino].replace(fin, bloque + fin)
        elif destino not in fs:
            fs[destino] = contenido
            n_exp1 += 1
    print('expansion 1: %d ficheros' % n_exp1)

    n_xbox = n_arte = 0
    # CONTENT000 al final: si un archivo esta en los dos, manda el del juego base.
    for ruta, contenido in sorted(datos.items(), key=lambda par: 'CONTENT000' in par[0]):
        partes = ruta.split('/')
        if len(partes) > 3 and partes[1] in ('CONTENT000', 'CONTENT001') and partes[2] in DESDE_CONTENT:
            fs[BASE + '/'.join(partes[2:])] = contenido
            n_xbox += 1
        elif len(partes) > 2 and partes[1] in ARTE:
            fs[BASE + ARTE[partes[1]] + '/' + '/'.join(partes[2:])] = contenido
            n_arte += 1

    # Efectos que solo existen en PC, sin pisar los de Xbox.
    fx = PC_BASE + 'SPECIALFX/'
    for ruta, contenido in pc.items():
        if ruta.startswith(fx):
            fs.setdefault(BASE + ruta[len(PC_BASE):], contenido)

    # Tierras de arte completo: el ejecutable carga estos modelos y Xbox no los trae; usan la carta normal.
    for alias in ('CARD_FLAND.CNT', 'CARD_FULL.CNT'):
        fs[BASE + 'ART_ASSETS/MODELS/CARD/' + alias] = datos['DATA/CARD/CARD.CNT']

    print('textos de las opciones del port: %d' % menus09.textos(fs, original))
    print('tablas de texto movidas a TEXT_PERMANENT: %d' % textos(fs, datos, pc))
    if not a.challenges_pc:  # prueba: dejar los .XYL de PC
        print('desafios con la mesa y el texto de Xbox: %d' % desafios_xbox(fs, datos))
    print('tierras con nombre de Xbox: %d; nombres de los desafios sin carta: %s' % tierras_xbox(fs, datos))
    print('materiales corregidos: %d' % materiales_sin_simbolos(fs, datos))
    print('cuadros ajustados: %d' % ajustar_cuadros(fs))
    print('sustitutos de arte: %d' % completar_arte(fs))
    print('de PC: %d, sonidos y efectos Xbox: %d, arte Xbox: %d' % (n_pc, n_xbox, n_arte))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    n = wad12.escribir(fs, a.out, fecha or 0x3F099984, version=0x0200)
    print('%s: %d ficheros, %d bytes' % (a.out, n, os.path.getsize(a.out)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
