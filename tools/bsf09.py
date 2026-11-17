#!/usr/bin/env python3
""".BSF string tables of Magic 2009 (TEXT_PERMANENT/<NAME>_<language>.BSF).

Format (measured on the Title Update BSF files): 16-byte header 'BZBT' 01 00 02 00 10 00 00 00 00 00 00 00 and then
entries one after another to the end: u8 0, u8 label length, u16 LE text length, the label and the text in
UTF-16LE (lengths in characters, no terminator). Languages: 001 English, 004 French, 005 German, 006 Spanish,
007 Italian (see IDIOMAS; checked with the ABORT_GAME_QUESTION text).

    py -3 -I tools/bsf09.py check     (reads all the Title Update BSF files and verifies they rewrite identically)
"""
import struct
import sys

CABECERA = b'BZBT\x01\x00\x02\x00\x10\x00\x00\x00\x00\x00\x00\x00'
IDIOMAS = {'en': '001', 'fr': '004', 'de': '005', 'es': '006', 'it': '007'}


def leer(datos):
    assert datos[:4] == b'BZBT', datos[:16]
    p, out = 16, []
    while p < len(datos):
        cero, nt = datos[p], datos[p + 1]
        nx, = struct.unpack_from('<H', datos, p + 2)
        assert cero == 0, (p, cero)
        p += 4
        tag = datos[p:p + 2 * nt].decode('utf-16-le')
        p += 2 * nt
        txt = datos[p:p + 2 * nx].decode('utf-16-le')
        p += 2 * nx
        out.append((tag, txt))
    assert p == len(datos)
    return out


def escribir(entradas):
    b = bytearray(CABECERA)
    for tag, txt in entradas:
        assert len(tag) < 256 and len(txt) < 65536
        b += bytes([0, len(tag)]) + struct.pack('<H', len(txt)) + tag.encode('utf-16-le') + txt.encode('utf-16-le')
    return bytes(b)


def comprobar():
    sys.path.insert(0, 'tools')
    import wad12
    fs, _ = wad12.leer('work/Update001.wad.orig')
    n = 0
    for r, c in fs.items():
        if r.upper().endswith('.BSF'):
            e = leer(c)
            assert escribir(e) == c, r
            n += 1
            if r.endswith('/TEXT_001.BSF') or 'TEXT_00' in r and r.rsplit('/', 1)[1].startswith('TEXT_'):
                d = dict(e)
                print(r.rsplit('/', 1)[1], d.get('ABORT_GAME_QUESTION', '')[:40].encode('ascii', 'replace'), len(e))
    print('BSF verificados:', n, 'cabeceras', {fs[r][:16] for r in fs if r.upper().endswith('.BSF')} == {CABECERA})


if __name__ == '__main__':
    if sys.argv[1:] == ['comprobar']:
        comprobar()
