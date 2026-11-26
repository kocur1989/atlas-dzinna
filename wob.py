"""Witcher 1 binary surfacemesh (.wob, resource type 2107) = navigation mesh + a copy of the collision walkmesh, world coords.
Layout (found on l08_mod):
  u32 4, u32 1, u32 0,
  u32 NV, NV x 3f              navigation vertices
  u32 NF, NF x 36 B            navigation faces: 3 u32 vertex idx, u32 room, u32 flag, f plane d, 3f plane normal
  u32 CV, CV x 3f              collision vertices (welded copy of the mdb walkmesh)
  u32 CF, CF x 16 B            collision faces: 3 u32 vertex idx, u32 surface material — same order as the mdb walkmesh faces
  tail (decoded 2026-10-21 on all 58 game .wob files, every one parses to the last byte):
    NF x 3 i32   nav adjacency: neighbour face across edge k (verts k, k+1), -3 = border
    NF x u8      per-face flag (almost always 1)
    1024 x u16   room table: table[room id] = room id, 0xFFFF = no such room
    one record per room (ascending id):
      u16 id, 6f bbox (minx, miny, 0, maxx, maxy, 0), u32 n + n x u32 nav faces,
      u32 a (a face of the room, its representative), u32 b, u32 c (0; c=1 only in the sewers),
      u32 nconn + connections:
        u16 target room, u32 n + n x u32 nav vertices of the shared border (polyline),
        f32 width (XY length of that polyline), u32 k (~0.46 x area of both rooms: path search budget),
        16 bytes (0; last u32 = 1 only in the sewers), 3f midpoint of the border
usage: wob.py <file.wob>"""
import struct, sys


class Room:
    __slots__ = ('id', 'bbox', 'faces', 'a', 'b', 'c', 'conns')

    def __init__(self, rid, bbox, faces, a, b, c, conns):
        self.id, self.bbox, self.faces, self.a, self.b, self.c, self.conns = rid, bbox, faces, a, b, c, conns


class Conn:
    __slots__ = ('target', 'verts', 'width', 'k', 'extra', 'mid')

    def __init__(self, target, verts, width, k, extra, mid):
        self.target, self.verts, self.width, self.k, self.extra, self.mid = target, verts, width, k, extra, mid


def parse_tail(tail, nf):
    o = 0
    adj = list(struct.unpack_from(f'<{nf * 3}i', tail, o)); o += 12 * nf
    flags = bytearray(tail[o:o + nf]); o += nf
    table = struct.unpack_from('<1024H', tail, o); o += 2048
    rooms = []
    for _ in (i for i, v in enumerate(table) if v != 0xFFFF):
        rid, = struct.unpack_from('<H', tail, o); o += 2
        bbox = list(struct.unpack_from('<6f', tail, o)); o += 24
        n, = struct.unpack_from('<I', tail, o); o += 4
        faces = list(struct.unpack_from(f'<{n}I', tail, o)); o += 4 * n
        a, b, c, nc = struct.unpack_from('<4I', tail, o); o += 16
        conns = []
        for _ in range(nc):
            tgt, nv = struct.unpack_from('<HI', tail, o); o += 6
            verts = list(struct.unpack_from(f'<{nv}I', tail, o)); o += 4 * nv
            width, k = struct.unpack_from('<fI', tail, o); o += 8
            extra = tail[o:o + 16]; o += 16
            mid = list(struct.unpack_from('<3f', tail, o)); o += 12
            conns.append(Conn(tgt, verts, width, k, extra, mid))
        rooms.append(Room(rid, bbox, faces, a, b, c, conns))
    assert o == len(tail), f'room section: {len(tail) - o} bytes left'
    return adj, flags, table, rooms


def write_tail(adj, flags, table, rooms):
    out = [struct.pack(f'<{len(adj)}i', *adj), bytes(flags), struct.pack('<1024H', *table)]
    for rm in rooms:
        out.append(struct.pack('<H6fI', rm.id, *rm.bbox, len(rm.faces)))
        out.append(struct.pack(f'<{len(rm.faces)}I', *rm.faces))
        out.append(struct.pack('<4I', rm.a, rm.b, rm.c, len(rm.conns)))
        for cn in rm.conns:
            out.append(struct.pack('<HI', cn.target, len(cn.verts)))
            out.append(struct.pack(f'<{len(cn.verts)}I', *cn.verts))
            out.append(struct.pack('<fI', cn.width, cn.k) + cn.extra + struct.pack('<3f', *cn.mid))
    return b''.join(out)


class Wob:
    def __init__(self, data):
        self.head = data[:12]
        o = 12
        nv, = struct.unpack_from('<I', data, o)
        self.nav_v = [list(struct.unpack_from('<3f', data, o + 4 + 12 * i)) for i in range(nv)]
        o += 4 + 12 * nv
        nf, = struct.unpack_from('<I', data, o)
        self.nav_f = []
        for i in range(nf):
            p = o + 4 + 36 * i
            a, b, c, room, flag = struct.unpack_from('<5I', data, p)
            dist, nx, ny, nz = struct.unpack_from('<4f', data, p + 20)
            self.nav_f.append([a, b, c, room, flag, dist, nx, ny, nz])
        o += 4 + 36 * nf
        cv, = struct.unpack_from('<I', data, o)
        self.col_v = [list(struct.unpack_from('<3f', data, o + 4 + 12 * i)) for i in range(cv)]
        o += 4 + 12 * cv
        cf, = struct.unpack_from('<I', data, o)
        self.col_f = [list(struct.unpack_from('<4I', data, o + 4 + 16 * i)) for i in range(cf)]
        o += 4 + 16 * cf
        self.tail = data[o:]
        self.adj, self.flags, self.table, self.rooms = parse_tail(self.tail, nf)

    def write_navtail(self):
        """Tail rebuilt from adj/flags/table/rooms (use after editing the navigation)."""
        self.tail = write_tail(self.adj, self.flags, self.table, self.rooms)

    def write(self):
        out = [self.head, struct.pack('<I', len(self.nav_v))]
        out += [struct.pack('<3f', *v) for v in self.nav_v]
        out.append(struct.pack('<I', len(self.nav_f)))
        out += [struct.pack('<5I4f', *f) for f in self.nav_f]
        out.append(struct.pack('<I', len(self.col_v)))
        out += [struct.pack('<3f', *v) for v in self.col_v]
        out.append(struct.pack('<I', len(self.col_f)))
        out += [struct.pack('<4I', *f) for f in self.col_f]
        out.append(self.tail)
        return b''.join(out)

    def nav_planes(self, faces=None):
        """Recompute plane normal + d (n.p + d = 0) of navigation faces."""
        for i in (range(len(self.nav_f)) if faces is None else faces):
            f = self.nav_f[i]
            n, d = plane(self.nav_v[f[0]], self.nav_v[f[1]], self.nav_v[f[2]])
            if n is not None:
                f[5], f[6], f[7], f[8] = d, n[0], n[1], n[2]


def plane(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    ln = (nx * nx + ny * ny + nz * nz) ** 0.5
    if ln == 0:
        return None, None
    nx, ny, nz = nx / ln, ny / ln, nz / ln
    return (nx, ny, nz), -(nx * a[0] + ny * a[1] + nz * a[2])


if __name__ == '__main__':
    if sys.argv[1] == '--all':
        sys.path.insert(0, __import__('os').path.dirname(__file__))
        import w1res
        r = w1res.ResIndex()
        bad = 0
        for (n, t) in sorted(r.idx):
            if t == 2107:
                raw = r.get(n, t)
                w = Wob(raw)
                old = w.tail
                w.write_navtail()
                ok = w.tail == old and w.write() == raw
                bad += not ok
                print(f'{n:16} rooms {len(w.rooms):4} identical {ok}')
        print('NOT identical:', bad)
        sys.exit()
    raw = open(sys.argv[1], 'rb').read()
    w = Wob(raw)
    print(f'nav verts {len(w.nav_v)} faces {len(w.nav_f)}  collision verts {len(w.col_v)} faces {len(w.col_f)}  rooms {len(w.rooms)}')
    print('rewrite identical:', w.write() == raw)
    worst = 0.0
    for f in w.nav_f:
        n, d = plane(w.nav_v[f[0]], w.nav_v[f[1]], w.nav_v[f[2]])
        if n:
            worst = max(worst, abs(n[0] - f[6]) + abs(n[1] - f[7]) + abs(n[2] - f[8]), abs(d - f[5]) / 100)
    print('nav plane check (0 = same convention):', round(worst, 5))
