#!/usr/bin/env python3
"""Reads and writes the Magic 2012 .WAD files (version 0x0201), to build Update001.wad variants.

    py -3 -I tools/wad12.py list    file.wad
    py -3 -I tools/wad12.py rewrite file.wad output.wad [extra_folder ...]

`rewrite` writes the WAD back with the same files and adds (or replaces) the ones from each extra folder: the
path inside the folder is the WAD one (e.g. UPDATE001/DATA_ALL_PLATFORMS/.../XBOX_A.TDX).

Format (2026-11-09, measured on the TU #3 Update001.wad and on Data_Core.wad):
    u16 0x1234, u16 0x0201, u32 578 (same in all)
    u32 names_len, names separated by \\0 (no repeats)
    u32 n, n * (u32 0x01000000 + i, u32 date)
    u32 n, u32 folder count, u32 n, n * u32 position of each file
    tree in pre-order, 16-byte records: folder (name, n_files, n_folders, 0) with its folders and then
    its files (name, 4 + compressed length, 0x01000000 + index, 0); children in DESCENDING alphabetical order.
    at each position (4-aligned): u32 uncompressed length + zlib block.
"""
import struct
import sys
import zlib


def leer(ruta):
    """{ruta dentro del WAD: contenido}, la fecha de los ficheros y el valor de +4."""
    h = open(ruta, 'rb').read()
    assert struct.unpack_from('<H', h, 0)[0] == 0x1234 and struct.unpack_from('<H', h, 2)[0] in (0x0200, 0x0201), 'no es un WAD 0x0200/0x0201'
    o = 8
    largo = struct.unpack_from('<I', h, o)[0]
    tabla = h[o + 4:o + 4 + largo]
    o += 4 + largo
    n = struct.unpack_from('<I', h, o)[0]
    fecha = struct.unpack_from('<I', h, o + 8)[0] if n else 0
    o += 4 + 8 * n
    _, _, c = struct.unpack_from('<3I', h, o)
    pos = struct.unpack_from('<%dI' % c, h, o + 12)
    o += 12 + 4 * c
    primero = min(pos) if pos else len(h)

    def nombre(x):
        return tabla[x:tabla.index(b'\0', x)].decode('latin1')

    out = {}

    def carpeta(o, padre):
        nm, nf, nc, _ = struct.unpack_from('<4I', h, o)
        aqui = padre + nombre(nm) + '/'
        o += 16
        for _ in range(nc):
            o = carpeta(o, aqui)
        for _ in range(nf):
            nm, tam, ix, _ = struct.unpack_from('<4I', h, o)
            p = pos[ix & 0xFFFFFF]
            u = struct.unpack_from('<I', h, p)[0]
            datos = h[p + 4:p + tam]
            if datos[:1] == b'\x78':
                try:
                    datos = zlib.decompress(datos)
                except zlib.error:
                    pass
            assert u == 0xFFFFFFFF or len(datos) == u, (aqui + nombre(nm), len(datos), u)
            out[aqui + nombre(nm)] = datos
            o += 16
        return o

    while o + 16 <= primero:
        o = carpeta(o, '')
    return out, fecha


def escribir(ficheros, salida, fecha=0x3F099984, version=0x0201):
    # Arbol: {nombre: subarbol} para carpetas, {nombre: bytes} para ficheros.
    raiz = {}
    for ruta, datos in ficheros.items():
        partes = ruta.split('/')
        d = raiz
        for p in partes[:-1]:
            d = d.setdefault(p, {})
        d[partes[-1]] = datos
    nombres, off = bytearray(), {}

    def nid(s):
        if s not in off:
            off[s] = len(nombres)
            nombres.extend(s.encode('latin1') + b'\0')
        return off[s]

    registros, datos_en_orden, carpetas = [], [], [0]

    def recorrer(nombre, d):
        subs = sorted((k for k in d if isinstance(d[k], dict)), reverse=True)
        fs = sorted((k for k in d if not isinstance(d[k], dict)), reverse=True)
        carpetas[0] += 1
        registros.append(['c', nid(nombre), len(fs), len(subs)])
        for k in subs:
            recorrer(k, d[k])
        for k in fs:
            comp = zlib.compress(d[k], 9)
            registros.append(['f', nid(k), len(datos_en_orden), 4 + len(comp)])
            datos_en_orden.append((len(d[k]), comp))

    for k in sorted(raiz, reverse=True):
        recorrer(k, raiz[k])
    n = len(datos_en_orden)
    cab = struct.pack('<HHI', 0x1234, version, 578) + struct.pack('<I', len(nombres)) + bytes(nombres)
    cab += struct.pack('<I', n) + b''.join(struct.pack('<II', 0x01000000 + i, fecha) for i in range(n))
    largo_pos = 12 + 4 * n
    inicio = len(cab) + largo_pos + 16 * len(registros)
    inicio = (inicio + 3) & ~3
    posiciones, cuerpo = [], bytearray()
    for u, comp in datos_en_orden:
        posiciones.append(inicio + len(cuerpo))
        cuerpo += struct.pack('<I', u) + comp
        cuerpo += bytes((-len(cuerpo)) % 4)
    cab += struct.pack('<3I', n, carpetas[0], n) + b''.join(struct.pack('<I', p) for p in posiciones)
    for r in registros:
        if r[0] == 'c':
            cab += struct.pack('<4I', r[1], r[2], r[3], 0)
        else:
            cab += struct.pack('<4I', r[1], r[3], 0x01000000 + r[2], 0)
    cab += bytes(inicio - len(cab))
    open(salida, 'wb').write(bytes(cab) + bytes(cuerpo))
    return n


def main():
    orden = sys.argv[1]
    if orden == 'lista':
        fs, _ = leer(sys.argv[2])
        for r in sorted(fs):
            print('%9d  %s' % (len(fs[r]), r))
    elif orden == 'rehace':
        import os
        fs, fecha = leer(sys.argv[2])
        extra = 0
        for carpeta in sys.argv[4:]:
            for base, _, archivos in os.walk(carpeta):
                for a in archivos:
                    p = os.path.join(base, a)
                    r = os.path.relpath(p, carpeta).replace(os.sep, '/').upper()
                    fs[r] = open(p, 'rb').read()
                    extra += 1
        n = escribir(fs, sys.argv[3], fecha or 0x3F099984)
        print('%s: %d ficheros (%d de las carpetas extra)' % (sys.argv[3], n, extra))


if __name__ == '__main__':
    main()
