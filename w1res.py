"""Index of the game's main.key / BIF archives: get(name, type) without rescanning the key every time.
Loose files (Data\\...\\<name>.<ext>) win, like in the game, when ext is given to find_loose().
usage: w1res.py <name> [type id]   (lists matching resources)"""
import os, struct, sys

from sciezki import GRA as GAME
T_DDS, T_MDB, T_SET, T_OCT, T_WOB = 2033, 2070, 2013, 2095, 2107


class ResIndex:
    def __init__(self, game=GAME):
        self.game = game
        d = open(os.path.join(game, 'Data', 'main.key'), 'rb').read()
        bifc, keyc = struct.unpack_from('<2I', d, 8)
        off_ft, off_kt = struct.unpack_from('<2I', d, 20)
        self.bifs = []
        for i in range(bifc):
            size, noff, nlen = struct.unpack_from('<IIH', d, off_ft + i * 12)
            self.bifs.append(d[noff:noff + nlen].split(b'\0')[0].decode('latin1'))
        esz = (len(d) - off_kt) // keyc
        self.idx = {}
        for i in range(keyc):
            o = off_kt + i * esz
            n = d[o:o + 16].split(b'\0')[0].decode('latin1').lower()
            rt = struct.unpack_from('<H', d, o + 16)[0]
            ri, bb = struct.unpack_from('<2I', d, o + 18)
            self.idx[(n, rt)] = (bb >> 20, ri)
        self._tables = {}

    def has(self, name, rtype):
        return (name.lower(), rtype) in self.idx

    def get(self, name, rtype):
        bi, ri = self.idx[(name.lower(), rtype)]
        path = os.path.join(self.game, 'Data', self.bifs[bi])
        with open(path, 'rb') as f:
            if bi not in self._tables:
                varc, fixc, toff = struct.unpack_from('<3I', f.read(20), 8)
                f.seek(toff)
                tab = f.read(20 * varc)
                self._tables[bi] = {struct.unpack_from('<I', tab, 20 * k)[0] & 0xFFFFF: struct.unpack_from('<2I', tab, 20 * k + 8)
                                    for k in range(varc)}
            roff, rsize = self._tables[bi][ri & 0xFFFFF]
            f.seek(roff)
            return f.read(rsize)

    def find_loose(self, name, ext):
        """Path of a loose Data file <name>.<ext> (searched under Data\\Meshes and Data\\Textures), or None."""
        want = f'{name}.{ext}'.lower()
        for sub in ('Meshes', 'Textures'):
            for root, dirs, files in os.walk(os.path.join(self.game, 'Data', sub)):
                for fn in files:
                    if fn.lower() == want:
                        return os.path.join(root, fn)
        return None


if __name__ == '__main__':
    r = ResIndex()
    for (n, t), (b, i) in r.idx.items():
        if n == sys.argv[1].lower() and (len(sys.argv) < 3 or t == int(sys.argv[2])):
            print(n, t, r.bifs[b], i, len(r.get(n, t)))
