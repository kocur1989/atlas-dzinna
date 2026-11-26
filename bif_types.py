"""For given BIFs, show each resource type with a sample name and the first bytes (magic)."""
import os, struct, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from erf_list import T
sys.stdout.reconfigure(encoding='utf-8')
from sciezki import GRA as GAME

def key_entries():
    d = open(os.path.join(GAME, 'Data', 'main.key'), 'rb').read()
    bifc, keyc = struct.unpack_from('<2I', d, 8)
    off_ft, off_kt = struct.unpack_from('<2I', d, 20)
    bifs = []
    for i in range(bifc):
        size, noff, nlen = struct.unpack_from('<IIH', d, off_ft + i * 12)
        bifs.append(d[noff:noff + nlen].split(b'\0')[0].decode('latin1'))
    esz = (len(d) - off_kt) // keyc
    for i in range(keyc):
        o = off_kt + i * esz
        name = d[o:o + 16].split(b'\0')[0].decode('latin1').lower()
        rtype = struct.unpack_from('<H', d, o + 16)[0]
        idx, bb = struct.unpack_from('<2I', d, o + 18)
        yield bifs[bb >> 20], idx, name, rtype

def bif_table(path):
    with open(path, 'rb') as f:
        hdr = f.read(20)
        varc, fixc, off = struct.unpack_from('<3I', hdr, 8)
        f.seek(off)
        raw = f.read(varc * 20)
    return [struct.unpack_from('<5I', raw, i * 20) for i in range(varc)]

if __name__ == '__main__':
    want = set(sys.argv[1:])
    seen = collections.OrderedDict()
    for bif, idx, name, rtype in key_entries():
        if bif in want and (bif, rtype) not in seen:
            seen[(bif, rtype)] = (idx, name)
    tables = {b: bif_table(os.path.join(GAME, 'Data', b)) for b in want}
    for (bif, rtype), (idx, name) in seen.items():
        rid, flags, off, size, btype = tables[bif][idx]
        with open(os.path.join(GAME, 'Data', bif), 'rb') as f:
            f.seek(off); head = f.read(16)
        print(f'{bif:16} type={rtype:5} ext={T.get(rtype, "?"):5} bif_type={btype:5} {name:18} {head[:8]!r}')
