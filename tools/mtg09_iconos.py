#!/usr/bin/env python3
"""Draws the PlayStation and Switch button icons of Magic 2009 (Update001.wad variants).

The game ships the Xbox button icons in two places: one texture per button (DATA/TEXTURES/XBOX_*.TDX,
64x64) and the symbol sheet of the texts (DATA/FONTS/SYMBOLS21.TDX and SYMBOLS21_FE.TDX, 512x512, 8x8 grid of
64-pixel cells). Here they are replaced with own drawings: plain geometry and letters made with Pillow, with no
third-party art and no system fonts (nothing that cannot be redistributed).

    py -3 tools/mtg09_iconos.py --game <already prepared game folder>

Input: the installer's game folder, with data.wad and the already-built Update001.wad (previous step). Output:
<game>/mtg12_buttons_ps.bin and <game>/mtg12_buttons_switch.bin: that same Update001.wad with the icons changed.
The SDK opens the variant the player picks (Options > Button icons) instead of Update001.wad; the mtg12_ name comes
from the SDK, which is the same as the 2012 port's.

TDX (Xbox 360): 16-byte little-endian header (u16 0x0200, width, height, levels, u32 flags, u32 format) and
then the pixels; format 21 = linear 32-bit BGRA. The symbol sheet carries its mipmap levels in a row: they are all
rebuilt from the new largest level.
"""
import argparse
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wad12  # noqa: E402

BASE = 'UPDATE001/DATA_ALL_PLATFORMS/DATA_REQUIRED/'
# (row, column) of each button in SYMBOLS21.TDX.
CASILLAS = {'RS': (2, 6), 'LS': (2, 7), 'BACK': (4, 2), 'START': (4, 3), 'LB': (6, 5), 'RB': (6, 6), 'LT': (6, 7),
            'RT': (7, 0), 'A': (7, 1), 'B': (7, 2), 'X': (7, 3), 'Y': (7, 4)}

BGRA = 21

# Colors of the drawings (own shapes and letters, not a copy of any glyph).
AZUL = (58, 106, 200, 255)
ROJO = (206, 60, 60, 255)
ROSA = (216, 96, 176, 255)
VERDE = (66, 172, 96, 255)
GRIS = (86, 92, 104, 255)
CLARO = (240, 242, 246, 255)


def _fuente():
    """La fuente de mapa de bits de Pillow: sin ficheros de fuente del sistema."""
    return ImageFont.load_default()


def texto(txt, ancho, alto, color):
    """El texto, lo mayor que entra en ancho x alto, centrado en un lienzo de ese tamano."""
    f = _fuente()
    lienzo = Image.new('RGBA', (max(1, ancho), max(1, alto)), (0, 0, 0, 0))
    caja_txt = f.getbbox(txt)
    tw, th = caja_txt[2] - caja_txt[0], caja_txt[3] - caja_txt[1]
    if tw <= 0 or th <= 0:
        return lienzo
    base = Image.new('RGBA', (tw + 2, th + 2), (0, 0, 0, 0))
    ImageDraw.Draw(base).text((1 - caja_txt[0], 1 - caja_txt[1]), txt, font=f, fill=color)
    f2 = min(ancho / base.width, alto / base.height)
    nuevo = base.resize((max(1, round(base.width * f2)), max(1, round(base.height * f2))), Image.LANCZOS)
    lienzo.alpha_composite(nuevo, ((ancho - nuevo.width) // 2, (alto - nuevo.height) // 2))
    return lienzo


def forma(tipo, ancho, alto, color):
    """Un dibujo propio de la forma pedida, lo mayor que entra en ancho x alto."""
    esc = 4  # se dibuja grande y se reduce: bordes suaves
    W, H = max(1, ancho) * esc, max(1, alto) * esc
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    g = max(2, min(W, H) // 10)
    if tipo == 'cruz':
        w = max(2, (W - 2 * g) // 3)
        d.rectangle((W // 2 - w // 2, g, W // 2 + w // 2, H - g), fill=color)
        d.rectangle((g, H // 2 - w // 2, W - g, H // 2 + w // 2), fill=color)
    elif tipo == 'circulo':
        d.ellipse((g, g, W - g, H - g), outline=color, width=max(2, (W - 2 * g) // 6))
    elif tipo == 'cuadrado':
        d.rectangle((g, g, W - g, H - g), outline=color, width=max(2, (W - 2 * g) // 6))
    elif tipo == 'triangulo':
        d.polygon([(W // 2, g), (W - g, H - g), (g, H - g)], outline=color, width=max(2, (W - 2 * g) // 6))
    elif tipo == 'redondo':
        d.ellipse((0, 0, W - 1, H - 1), fill=color)
    elif tipo == 'pastilla':
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=max(2, H // 3), fill=color)
    return im.resize((max(1, ancho), max(1, alto)), Image.LANCZOS)


def tecla(txt, ancho, alto, letra=CLARO, fondo=GRIS, forma_fondo='redondo'):
    im = forma(forma_fondo, ancho, alto, fondo)
    im.alpha_composite(texto(txt, int(ancho * 0.72), int(alto * 0.72), letra),
                       (int(ancho * 0.14), int(alto * 0.14)))
    return im


def tecla_forma(tipo, ancho, alto, color, fondo=GRIS):
    """Una tecla con una forma dentro (la cruz, el circulo, el cuadrado o el triangulo de PlayStation)."""
    im = forma('redondo', ancho, alto, fondo)
    dentro = int(ancho * 0.60)
    im.alpha_composite(forma(tipo, dentro, dentro, color), ((ancho - dentro) // 2, (alto - dentro) // 2))
    return im


def dibujos():
    """{style: {button: image}} with each style's shapes and letters."""
    ps = {
        'A': tecla_forma('cruz', 64, 64, AZUL), 'B': tecla_forma('circulo', 64, 64, ROJO),
        'X': tecla_forma('cuadrado', 64, 64, ROSA), 'Y': tecla_forma('triangulo', 64, 64, VERDE),
        'LB': tecla('L1', 64, 64), 'RB': tecla('R1', 64, 64),
        'LT': tecla('L2', 64, 64, forma_fondo='pastilla'), 'RT': tecla('R2', 64, 64, forma_fondo='pastilla'),
        'BACK': tecla('SEL', 64, 64, forma_fondo='pastilla'), 'START': tecla('STA', 64, 64, forma_fondo='pastilla'),
        'LS': tecla('L3', 64, 64), 'RS': tecla('R3', 64, 64),
    }
    switch = {
        'A': tecla('A', 64, 64), 'B': tecla('B', 64, 64),
        'X': tecla('X', 64, 64), 'Y': tecla('Y', 64, 64),
        'LB': tecla('L', 64, 64), 'RB': tecla('R', 64, 64),
        'LT': tecla('ZL', 64, 64, forma_fondo='pastilla'), 'RT': tecla('ZR', 64, 64, forma_fondo='pastilla'),
        'BACK': tecla('-', 64, 64, forma_fondo='pastilla'), 'START': tecla('+', 64, 64, forma_fondo='pastilla'),
        'LS': tecla('LS', 64, 64), 'RS': tecla('RS', 64, 64),
    }
    return {'ps': ps, 'switch': switch}


def caja(im):
    """(x0, y0, x1, y1) de lo que no es transparente."""
    a = np.array(im)[:, :, 3]
    ys, xs = np.nonzero(a > 40)
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1) if len(xs) else (4, 4, 60, 60)


def encajar(icono, w, h):
    """The icon at the largest size that fits in w x h without distortion, centered on a w x h canvas."""
    f = min(w / icono.width, h / icono.height)
    nuevo = icono.resize((max(1, round(icono.width * f)), max(1, round(icono.height * f))), Image.LANCZOS)
    lienzo = Image.new('RGBA', (max(1, w), max(1, h)), (0, 0, 0, 0))
    lienzo.alpha_composite(nuevo, ((w - nuevo.width) // 2, (h - nuevo.height) // 2))
    return lienzo


def imagen_tdx(datos):
    """La imagen del nivel mayor de un TDX, o None si no es formato 21 (BGRA sin comprimir)."""
    _, w, h, niveles, _, fmt = struct.unpack_from('<HHHHII', datos, 0)
    if fmt != BGRA:
        return None
    off = 20 + struct.unpack_from('<I', datos, 16)[0] if niveles > 1 else 16
    return Image.frombuffer('RGBA', (w, h), datos[off:off + w * h * 4], 'raw', 'BGRA', 0, 1).copy()


def tdx_simple(im, banderas=0x5C8):
    im = im.convert('RGBA')
    return struct.pack('<HHHHII', 0x0200, im.width, im.height, 1, banderas, BGRA) + im.tobytes('raw', 'BGRA')


def hoja_simbolos(original, d):
    """The SYMBOLS21 sheet with the buttons changed, same header bytes, metrics and tail."""
    _, w, h, niveles, _, _ = struct.unpack_from('<HHHHII', original, 0)
    off = 20 + struct.unpack_from('<I', original, 16)[0]
    hoja = Image.frombuffer('RGBA', (w, h), original[off:off + w * h * 4], 'raw', 'BGRA', 0, 1).copy()
    for boton, (fila, col) in CASILLAS.items():
        x, y = col * 64, fila * 64
        celda = hoja.crop((x, y, x + 64, y + 64))
        # The new icon occupies the same box as the original drawing (so it fits the font metrics).
        # Sin los bordes de la casilla: ahi asoman trozos de los dibujos vecinos.
        x0, y0, x1, y1 = caja(celda.crop((3, 3, 61, 61)))
        x0, y0, x1, y1 = x0 + 3, y0 + 3, x1 + 3, y1 + 3
        hoja.paste((0, 0, 0, 0), (x, y, x + 64, y + 64))
        if boton in ('RS', 'LS'):  # the Xbox R pill stuck out 3 pixels into the left cell
            hoja.paste((0, 0, 0, 0), (x - 3, y, x, y + 64))
        hoja.alpha_composite(encajar(d[boton], x1 - x0, y1 - y0), (x + x0, y + y0))
    salida = bytearray(original)
    nivel, p = hoja, off
    for _ in range(niveles):
        px = nivel.tobytes('raw', 'BGRA')
        salida[p:p + len(px)] = px
        p += len(px)
        nivel = nivel.resize((max(1, nivel.width // 2), max(1, nivel.height // 2)), Image.LANCZOS)
    if p > len(original):
        raise SystemExit('la hoja de simbolos no tiene sitio para los niveles nuevos')
    return bytes(salida), hoja


def variante(estilo, d, fs, datos, fecha, salida, muestra_dir=None):
    """El Update001.wad con las texturas de ese estilo cambiadas."""
    nuevo = dict(fs)
    n = 0
    for ruta, contenido in datos.items():
        nombre = ruta.rsplit('/', 1)[1]
        if not (ruta.startswith('DATA/TEXTURES/XBOX_') and nombre[5:-4] in d):
            continue
        orig = imagen_tdx(contenido)
        if orig is None:
            continue
        x0, y0, x1, y1 = caja(orig)
        im = Image.new('RGBA', orig.size, (0, 0, 0, 0))
        im.alpha_composite(encajar(d[nombre[5:-4]], x1 - x0, y1 - y0), (x0, y0))
        for carpeta in ('TEXTURES/', 'ART_ASSETS/TEXTURES/'):
            nuevo[BASE + carpeta + nombre] = tdx_simple(im)
        n += 1
    for fuente in ('SYMBOLS21.TDX', 'SYMBOLS21_FE.TDX'):
        hoja, muestra = hoja_simbolos(datos['DATA/FONTS/' + fuente], d)
        for carpeta in ('FONTS/', 'ART_ASSETS/FONTS/'):
            nuevo[BASE + carpeta + fuente] = hoja
        n += 1
        if muestra_dir:
            fondo = Image.new('RGBA', muestra.size, (60, 60, 110, 255))
            fondo.alpha_composite(muestra)
            fondo.save(os.path.join(muestra_dir, 'muestra_iconos_%s_%s.png' % (estilo, fuente[:-4])))
    wad12.escribir(nuevo, salida, fecha or 0x3F099984, version=0x0200)
    print('  %-7s %s: %d textures changed, %d bytes' % (estilo, os.path.basename(salida), n,
                                                          os.path.getsize(salida)))
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--game', required=True, help='prepared game folder (data.wad and Update001.wad)')
    ap.add_argument('--out', help='folder where the variants go (default: the same one)')
    ap.add_argument('--sample', help='folder where a sample image of the symbol sheet goes')
    a = ap.parse_args()
    update = os.path.join(a.game, 'Update001.wad')
    for p in (update, os.path.join(a.game, 'data.wad')):
        if not os.path.isfile(p):
            sys.exit('missing %s' % p)
    fs, fecha = wad12.leer(update)
    datos, _ = wad12.leer(os.path.join(a.game, 'data.wad'))
    salida = a.out or a.game
    os.makedirs(salida, exist_ok=True)
    if a.sample:
        os.makedirs(a.sample, exist_ok=True)
    for estilo, d in dibujos().items():
        variante(estilo, d, fs, datos, fecha, os.path.join(salida, 'mtg12_buttons_%s.bin' % estilo), a.sample)
    print('done: 2 variants in %s' % salida)
    return 0


if __name__ == '__main__':
    sys.exit(main())
