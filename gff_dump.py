"""Dump a GFF resource (from a file, or from inside an ERF/MOD/ADV archive) as indented text.
usage: gff_dump.py <file.gff>            |  gff_dump.py <archive.adv> <resname.ext> [maxdepth]
"""
import struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from erf_list import entries

def parse(data):
    (ftype, ver, so, sc, fo, fc, lo, lc, fdo, fdc, fio, fic, lio, lic) = struct.unpack_from('<4s4s12I', data, 0)
    labels = [data[lo + i*16: lo + i*16 + 16].split(b'\0')[0].decode('latin1') for i in range(lc)]

    def field(idx):
        t, li, v = struct.unpack_from('<3I', data, fo + idx*12)
        lab = labels[li]
        raw = struct.pack('<I', v)
        if t == 0: val = v & 0xff
        elif t == 1: val = struct.unpack('<b', raw[:1])[0]
        elif t == 2: val = v & 0xffff
        elif t == 3: val = struct.unpack('<h', raw[:2])[0]
        elif t == 4: val = v
        elif t == 5: val = struct.unpack('<i', raw)[0]
        elif t == 8: val = struct.unpack('<f', raw)[0]
        elif t in (6, 7, 9):
            val = struct.unpack_from('<Q' if t == 6 else '<q' if t == 7 else '<d', data, fdo + v)[0]
        elif t == 10:
            n = struct.unpack_from('<I', data, fdo + v)[0]
            val = data[fdo+v+4: fdo+v+4+n].decode('utf-8', 'replace')
        elif t == 11:
            n = data[fdo + v]
            val = 'resref:' + data[fdo+v+1: fdo+v+1+n].decode('latin1')
        elif t == 12:
            total, strref, cnt = struct.unpack_from('<IiI', data, fdo + v)
            p = fdo + v + 12; subs = {}
            for _ in range(cnt):
                sid, n = struct.unpack_from('<iI', data, p)
                subs[sid] = data[p+8: p+8+n].decode('utf-8', 'replace'); p += 8 + n
            val = {'strref': strref, **subs}
        elif t == 13:
            n = struct.unpack_from('<I', data, fdo + v)[0]
            val = f'<void {n} bytes>'
        elif t == 14: val = ('struct', v)
        elif t == 15:
            n = struct.unpack_from('<I', data, lio + v)[0]
            val = ('list', list(struct.unpack_from(f'<{n}I', data, lio + v + 4)))
        elif t == 16: val = struct.unpack_from('<4f', data, fdo + v)
        elif t == 17: val = struct.unpack_from('<3f', data, fdo + v)
        elif t == 18: val = ('strref', v)
        else: val = f'<type {t} raw {v}>'
        return t, lab, val

    def struct_(i):
        stype, di, n = struct.unpack_from('<iII', data, so + i*12)
        if n == 1: idxs = [di]
        else: idxs = list(struct.unpack_from(f'<{n}I', data, fio + di)) if n else []
        return stype, [field(x) for x in idxs]

    return ftype.decode(), struct_

def dump(data, maxdepth=99, out=sys.stdout):
    ftype, struct_ = parse(data)
    print(f'[{ftype}]', file=out)
    def rec(si, ind, d):
        stype, fields = struct_(si)
        for t, lab, val in fields:
            if isinstance(val, tuple) and val and val[0] == 'struct':
                print(f'{ind}{lab}: <struct id={struct_(val[1])[0]}>', file=out)
                if d < maxdepth: rec(val[1], ind + '  ', d + 1)
            elif isinstance(val, tuple) and val and val[0] == 'list':
                print(f'{ind}{lab}: <list {len(val[1])}>', file=out)
                if d < maxdepth:
                    for k, s in enumerate(val[1]):
                        print(f'{ind}  [{k}] <struct id={struct_(s)[0]}>', file=out)
                        rec(s, ind + '    ', d + 1)
            else:
                print(f'{ind}{lab} ({t}): {val!r}', file=out)
    rec(0, '', 0)

def read_from_archive(arc, name):
    want = name.lower()
    with open(arc, 'rb') as f:
        for n, t, o, s in entries(arc):
            if f'{n}.{t}'.lower() == want:
                f.seek(o); return f.read(s)
    raise SystemExit(f'{name} not found in {arc}')

if __name__ == '__main__':
    if len(sys.argv) >= 3:
        data = read_from_archive(sys.argv[1], sys.argv[2])
        md = int(sys.argv[3]) if len(sys.argv) > 3 else 99
    else:
        data = open(sys.argv[1], 'rb').read(); md = 99
    sys.stdout.reconfigure(encoding='utf-8')
    dump(data, md)

