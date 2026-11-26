"""Witcher 1 collision tree (.oct, resource type 2095) = binary BVH over the area walkmesh faces, world coordinates.
Layout (found on l08_mod):
  u32 version (2), u32 record count N, u32 face list length L,
  root: 6f bbox (min xyz, max xyz) + u32 0          (children = records 0,1)
  N records of 32 bytes: 6f bbox, u32 F, u32 D
      F == 0 -> inner node, children = records D, D+1
      F  > 0 -> leaf, faces = facelist[D:D+F]
  L x u32 face index (into the walkmesh node faces)
usage: oct.py <file.oct> [walkmesh mdb]   (with an mdb: check the bboxes against the faces)"""
import struct, sys


class Oct:
    def __init__(self, data):
        self.version, self.n, self.l = struct.unpack_from('<3I', data, 0)
        self.root = list(struct.unpack_from('<6f', data, 12))
        self.root_flag, = struct.unpack_from('<I', data, 36)
        self.recs = []
        for k in range(self.n):
            o = 40 + 32 * k
            bb = list(struct.unpack_from('<6f', data, o))
            f, dd = struct.unpack_from('<2I', data, o + 24)
            self.recs.append([bb, f, dd])
        o = 40 + 32 * self.n
        self.faces = list(struct.unpack_from(f'<{self.l}I', data, o))
        assert o + 4 * self.l == len(data), 'unexpected size'

    def write(self):
        out = [struct.pack('<3I', self.version, self.n, self.l), struct.pack('<6f', *self.root),
               struct.pack('<I', self.root_flag)]
        for bb, f, dd in self.recs:
            out.append(struct.pack('<6f2I', *bb, f, dd))
        out.append(struct.pack(f'<{self.l}I', *self.faces))
        return b''.join(out)

    def refit(self, face_boxes):
        """Recompute every bbox from face_boxes[i] = (minx,miny,minz,maxx,maxy,maxz) in world coords."""
        def union(a, b):
            return [min(a[0], b[0]), min(a[1], b[1]), min(a[2], b[2]), max(a[3], b[3]), max(a[4], b[4]), max(a[5], b[5])]

        def fit(k):
            bb, f, dd = self.recs[k]
            if f:
                box = face_boxes[self.faces[dd]]
                for fi in self.faces[dd + 1:dd + f]:
                    box = union(box, face_boxes[fi])
            else:
                box = union(fit(dd), fit(dd + 1))
            self.recs[k][0] = list(box)
            return box
        sys.setrecursionlimit(10000)
        self.root = union(fit(0), fit(1))


def face_boxes(model, node, offset):
    """World-space bbox per face of a walkmesh node (vertices + node position + area offset)."""
    v = model.vertices(node)
    px, py, pz = node.pos
    ox, oy, oz = offset
    out = []
    for a, b, c in model.faces(node):
        xs = (v[a][0], v[b][0], v[c][0])
        ys = (v[a][1], v[b][1], v[c][1])
        zs = (v[a][2], v[b][2], v[c][2])
        out.append((min(xs) + px + ox, min(ys) + py + oy, min(zs) + pz + oz,
                    max(xs) + px + ox, max(ys) + py + oy, max(zs) + pz + oz))
    return out


if __name__ == '__main__':
    t = Oct(open(sys.argv[1], 'rb').read())
    leaves = [r for r in t.recs if r[1]]
    print(f'version {t.version} records {t.n} leaves {len(leaves)} facelist {t.l} root {[round(x, 2) for x in t.root]}')
    print('faces per leaf max', max(r[1] for r in leaves), 'unique faces', len(set(t.faces)))
    if len(sys.argv) > 2:
        sys.path.insert(0, __import__('os').path.dirname(__file__))
        import mdb, copy
        m = mdb.Model(open(sys.argv[2], 'rb').read())
        wm = [n for n in m.nodes if n.tname == 'aabb'][0]
        fb = face_boxes(m, wm, (1500.0, 1500.0, 0.0))
        t2 = copy.deepcopy(t)
        t2.refit(fb)
        worst = max(max(abs(a - b) for a, b in zip(r1[0], r2[0])) for r1, r2 in zip(t.recs, t2.recs))
        print('max bbox difference after refit:', worst, 'root diff', max(abs(a - b) for a, b in zip(t.root, t2.root)))
        print('rewrite identical:', t.write() == open(sys.argv[1], 'rb').read())
