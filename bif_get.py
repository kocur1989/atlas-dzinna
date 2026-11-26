"""Extract a resource from the game's KEY/BIF archives.
usage: bif_get.py <gamedir> <name.ext> [outfile]   (without outfile: GFF dump to stdout)"""
import struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from erf_list import T

REV = {v: k for k, v in T.items()}

def find(game, fname):
    name, ext = fname.lower().rsplit('.', 1)
    want = REV[ext]
    d = open(os.path.join(game, 'Data', 'main.key'), 'rb').read()
    bifc, keyc = struct.unpack_from('<2I', d, 8)
    off_ft, off_kt = struct.unpack_from('<2I', d, 20)
    bifs = []
    for i in range(bifc):
        size, noff, nlen = struct.unpack_from('<IIH', d, off_ft + i * 12)
        bifs.append(d[noff:noff + nlen].split(b'\0')[0].decode('latin1'))
    esz = (len(d) - off_kt) // keyc
    for i in range(keyc):
        o = off_kt + i * esz
        n = d[o:o + 16].split(b'\0')[0].decode('latin1').lower()
        if n != name:
            continue
        rtype = struct.unpack_from('<H', d, o + 16)[0]
        if rtype != want:
            continue
        idx, bb = struct.unpack_from('<2I', d, o + 18)
        return bifs[bb >> 20], idx
    raise SystemExit(f'{fname} not in main.key')

def get(game, fname):
    bif, idx = find(game, fname)
    with open(os.path.join(game, 'Data', bif), 'rb') as f:
        hdr = f.read(20)
        varc, fixc, off = struct.unpack_from('<3I', hdr, 8)
        f.seek(off + idx * 20)
        rid, flags, roff, rsize, rtype = struct.unpack('<5I', f.read(20))
        f.seek(roff)
        return f.read(rsize)

if __name__ == '__main__':
    data = get(sys.argv[1], sys.argv[2])
    if len(sys.argv) > 3:
        open(sys.argv[3], 'wb').write(data)
    else:
        from gff_dump import dump
        sys.stdout.reconfigure(encoding='utf-8')
        dump(data, int(os.environ.get('DEPTH', '99')))

