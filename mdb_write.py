"""Write a NEW Witcher 1 area model (binary MDB v136) from scratch.

Tree (like the official area models): root '<name>' -> walkmesh (aabb, collision + character lightmap),
lightmapped trimeshes, '<name>a' location dummy; plus the Anim24h animation with one plain node per model node.
Bytes we do not understand are taken from official nodes of the same kind (templates, read from the game BIFs):
  model + animation header  gl22 (outdoor area)           trimesh  gl22 'BUD_dworzy' (lightmapped, trn_ texture)
  walkmesh                  gl22 'walkmesh' (lightmap)     root / dummy / anim nodes / texture section start  g25
Layout (offsets relative to byte 32 = model data): node header 164 B (+24 inherit, +28 number, +32 name 64,
+96 parent model/anim header, +100 parent node, +104 children arraydef, +116/+128 controller keys/data arraydefs,
+152/+156 LOD, +160 type); trimesh body 764 B (+8 mesh arrays, +16 bbox, +40 radius, +44 average vertex, +56 id,
+60 surface area, +148 textures 4x64 [lightmap, diffuse], +409 lightmapped, +464 day/night, +465 transition
string, +688 lightmap, +760 texture info in the texture section); aabb adds 8 B; mesh arrays header 160 B
(10 arraydefs from +4, +124 end arraydef, +140 vertex count, +144 face count); face 32 B = normal, plane d,
surface material, 3 indices. File header: model size = texture section offset + size + 12.
usage: from mdb_write import Mesh, build"""
import os, random, struct, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdb
from w1res import ResIndex, T_MDB

BASE = 32
HDR, TRI_BODY, AABB_EXTRA, ARR_HDR = 164, 764, 8, 160
ANIM_HDR = 332                    # animation header offset (right after the model header)
PREFIX = 572                      # model header + Anim24h header; the anim root node follows
ARRAYS = ['verts', 'normals', 'tangents', 'binormals', 'uv0', 'uv1', 'uv2', 'uv3', 'unknown', 'faces']


class Mesh:
    """verts/normals (n,3), uv0 lightmap coords (n,2), uv1 diffuse coords (n,2) or None, faces (m,3) int,
    mats (m,) surface material (walkmesh) or None (0), diffuse texture, lightmap (without !n/!p/...)."""
    def __init__(self, name, verts, normals, uv0, uv1, faces, mats=None, diffuse='', lightmap='', kind='tri',
                 textures=None):
        # kind 'tri' = lightmapped (gl22 template, textures [lightmap, diffuse]); 'unlit' = g06 template, only a
        # diffuse texture on uv0 (textures [diffuse]); textures: explicit 4 names overriding both
        self.name, self.diffuse, self.lightmap, self.kind, self.textures = name, diffuse, lightmap, kind, textures
        self.verts = np.asarray(verts, np.float32)
        self.normals = np.asarray(normals, np.float32)
        self.uv0 = np.asarray(uv0, np.float32)
        self.uv1 = None if uv1 is None else np.asarray(uv1, np.float32)
        self.faces = np.asarray(faces, np.int64)
        self.mats = np.zeros(len(self.faces), np.int64) if mats is None else np.asarray(mats, np.int64)


class _Templates:
    def __init__(self, res=None):
        r = res or ResIndex()
        g22, g25 = r.get('gl22', T_MDB), r.get('g25', T_MDB)
        m22, m25 = mdb.Model(g22), mdb.Model(g25)
        self.prefix = bytearray(g22[BASE:BASE + PREFIX])
        self.tex_start = g25[m25.off_tex:m25.off_tex + 48]
        n25 = {n.name: n for n in m25.nodes}
        self.root = g25[n25['g25'].off:n25['g25'].off + HDR]
        a = n25['g25a']
        self.dummy = g25[a.off:a.off + HDR]
        self.dummy_ctrl = self._ctrl(g25, a)
        anim = m25.parse_tree(BASE + struct.unpack_from('<I', g25, BASE + ANIM_HDR + 72)[0])
        self.anim_root = g25[anim[0].off:anim[0].off + HDR]
        # a plain 'node' (type 1): g25's first anim child is a LIGHT (type 3, 92-byte body follows its header);
        # copying only its header made D'jinni read light data out of the next node and crash (2026-10-21)
        plain = [n for n in anim[1:] if n.type == mdb.T_NODE and n.ctrl_keys[1] == 0 and not n.children]
        self.anim_node = g25[plain[0].off:plain[0].off + HDR]
        tri = [n for n in m22.nodes if n.name == 'BUD_dworzy' and n.mesh['textures'][1] == 'trn_klepisko_03'][0]
        walk = [n for n in m22.nodes if n.tname == 'aabb'][0]
        self.tri, self.tri_ctrl, self.tri_arr = self._mesh(g22, tri, 0)
        self.walk, self.walk_ctrl, self.walk_arr = self._mesh(g22, walk, AABB_EXTRA)
        g06 = r.get('g06', T_MDB)
        unlit = [n for n in mdb.Model(g06).nodes if n.name == 'C00033'][0]
        self.unlit, self.unlit_ctrl, self.unlit_arr = self._mesh(g06, unlit, 0)
        for tpl, want in ((self.root, mdb.T_NODE), (self.dummy, mdb.T_NODE), (self.anim_root, mdb.T_NODE),
                          (self.anim_node, mdb.T_NODE), (self.tri, mdb.T_TRIMESH), (self.walk, mdb.T_AABB),
                          (self.unlit, mdb.T_TRIMESH)):
            assert struct.unpack_from('<I', tpl, 160)[0] == want, 'wzorzec węzła ma zły typ'

    @staticmethod
    def _ctrl(d, n):
        (ko, kc), (do, dc) = n.ctrl_keys, n.ctrl_data
        return (kc, dc, d[ko:ko + 12 * kc] + d[do:do + 4 * dc])

    def _mesh(self, d, n, extra):
        size = HDR + TRI_BODY + extra
        assert n.mesh['arrays_off'] == n.off + size, (n.name, n.mesh['arrays_off'] - n.off)
        return d[n.off:n.off + size], self._ctrl(d, n), d[n.off + size:n.off + size + ARR_HDR]


def _name(buf, o, name, size=64):
    b = name.encode('latin1')
    assert len(b) < size, name
    buf[o:o + size] = b + b'\0' + b'\xdc' * (size - len(b) - 1)


def _header(buf, o, number, name, parent_geom, parent, children, keys, data, radius=None):
    struct.pack_into('<I', buf, o + 28, number)
    _name(buf, o + 32, name)
    struct.pack_into('<2I', buf, o + 96, parent_geom, parent)
    struct.pack_into('<3I', buf, o + 104, children[0], children[1], children[1])
    struct.pack_into('<3I', buf, o + 116, keys[0], keys[1], keys[1])
    struct.pack_into('<3I', buf, o + 128, data[0], data[1], data[1])
    if radius is not None:
        struct.pack_into('<f', buf, o + 140, radius)


def _dummy_ctrl(cb, pos, rot_xyzw):
    """g25a controller block (keys: position 84 data[1:4], orientation 96 data[5:9] x,y,z,w) with new values"""
    b = bytearray(cb)
    struct.pack_into('<3f', b, 24 + 4, *pos)
    struct.pack_into('<4f', b, 24 + 20, *rot_xyzw)
    return bytes(b)


def _geometry(m):
    v = m.verts.astype(np.float64)
    a, b, c = v[m.faces[:, 0]], v[m.faces[:, 1]], v[m.faces[:, 2]]
    cr = np.cross(b - a, c - a)
    ln = np.linalg.norm(cr, axis=1)
    n = cr / np.where(ln > 0, ln, 1)[:, None]
    d = -(n * a).sum(1)
    avg = v.mean(0)
    return dict(bmin=v.min(0), bmax=v.max(0), avg=avg, radius=float(np.linalg.norm(v - avg, axis=1).max()),
                area=float(ln.sum() / 2), fn=n, fd=d)


def build(name, walkmesh, meshes, res=None, seed=None, day_night=None, north_pos=(0.0, 10.0, 62.68)):
    """walkmesh / meshes: Mesh objects (positions in model space; world = model + (1500, 1500, 0)).
    -> bytes of the .mdb"""
    T = _Templates(res)
    rnd = random.Random(seed if seed is not None else name)
    buf = bytearray(T.prefix)
    order = [('walk', walkmesh)] + [('tri', m) for m in meshes] + [('dummy', None)]
    names = [m.name if m is not None else name + 'a' for _, m in order]
    numbers = list(range(2, 2 + len(order)))
    ROOT_NO = 1
    NORTH_NO = numbers[-1] + 1
    # '<name>a' carries the 'North' dummy (skybox orientation; D'jinni: "Invalid area model. Cannot find dummy:
    # 'North'"), as in gl22 / l08_mod / g35
    north = (NORTH_NO, 'North', north_pos, (0.0, 0.0, 0.0, 1.0))

    # ---- Anim24h: plain node per model node (no controllers); North under the '<name>a' node
    ar = len(buf)
    assert ar == PREFIX
    buf += T.anim_root + bytes(4 * len(order))
    kids = []
    for (kind, _), nm, no in zip(order, names, numbers):
        o = len(buf)
        buf += T.anim_node
        kids.append(o)
        if kind == 'dummy':
            buf += bytes(4)
            c = len(buf)
            buf += T.anim_node
            _header(buf, c, north[0], north[1], ANIM_HDR, o, (c + HDR, 0), (0, 0), (0, 0))
            struct.pack_into('<I', buf, o + HDR, c)
            _header(buf, o, no, nm, ANIM_HDR, ar, (o + HDR, 1), (0, 0), (0, 0))
        else:
            _header(buf, o, no, nm, ANIM_HDR, ar, (o + HDR, 0), (0, 0), (0, 0))
    _header(buf, ar, ROOT_NO, name, ANIM_HDR, 0, (ar + HDR, len(kids)), (0, 0), (0, 0))
    struct.pack_into(f'<{len(kids)}I', buf, ar + HDR, *kids)

    # ---- model nodes
    root = len(buf)
    buf += T.root + bytes(4 * len(order))
    kids, tex_nodes = [], []
    allv = []
    for (kind, m), nm, no in zip(order, names, numbers):
        o = len(buf)
        kids.append(o)
        if kind == 'dummy':
            kc, dc, cb = T.dummy_ctrl
            buf += T.dummy + bytes(4)
            n_off = len(buf)
            buf += T.dummy
            c = len(buf)
            buf += _dummy_ctrl(cb, north[2], north[3])
            _header(buf, n_off, north[0], north[1], 0, o, (c, 0), (c, kc), (c + 12 * kc, dc))
            struct.pack_into('<I', buf, o + HDR, n_off)
            c = len(buf)
            buf += _dummy_ctrl(cb, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
            _header(buf, o, no, nm, 0, root, (o + HDR, 1), (c, kc), (c + 12 * kc, dc))
            continue
        if kind == 'walk':
            tpl, (kc, dc, cb), arr = T.walk, T.walk_ctrl, T.walk_arr
        elif m.kind == 'unlit':
            tpl, (kc, dc, cb), arr = T.unlit, T.unlit_ctrl, T.unlit_arr
        else:
            tpl, (kc, dc, cb), arr = T.tri, T.tri_ctrl, T.tri_arr
        g = _geometry(m)
        allv.append(m.verts)
        buf += tpl
        a = len(buf)
        buf += arr
        nv, nf = len(m.verts), len(m.faces)
        off = {}
        off['verts'] = len(buf); buf += m.verts.astype('<f4').tobytes()
        off['normals'] = len(buf); buf += m.normals.astype('<f4').tobytes()
        off['uv0'] = len(buf); buf += m.uv0.astype('<f4').tobytes()
        if m.uv1 is not None:
            off['uv1'] = len(buf); buf += m.uv1.astype('<f4').tobytes()
        off['faces'] = len(buf)
        rec = np.zeros(nf, dtype=[('n', '<f4', 3), ('d', '<f4'), ('mat', '<u4'), ('idx', '<u4', 3)])
        rec['n'], rec['d'], rec['mat'], rec['idx'] = g['fn'], g['fd'], m.mats, m.faces
        buf += rec.tobytes()
        end = len(buf)
        counts = {'verts': nv, 'normals': nv, 'uv0': nv, 'uv1': nv if m.uv1 is not None else 0, 'faces': nf}
        for i, k in enumerate(ARRAYS):
            ofs = off.get(k, off['uv0'] if k == 'unknown' else off['faces'])
            cnt = counts.get(k, 0)
            struct.pack_into('<3I', buf, a + 4 + 12 * i, ofs, cnt, cnt)
        struct.pack_into('<3I', buf, a + 124, end, 0, 0)
        struct.pack_into('<2I', buf, a + 140, nv, nf)
        c = len(buf)
        buf += cb
        half = float(np.linalg.norm(g['bmax'] - g['bmin']) / 2)
        _header(buf, o, no, nm, 0, root, (c, 0), (c, kc), (c + 12 * kc, dc), half)
        b = o + HDR
        struct.pack_into('<I', buf, b + 8, a)
        struct.pack_into('<6f', buf, b + 16, *g['bmin'], *g['bmax'])
        struct.pack_into('<4f', buf, b + 40, g['radius'], *g['avg'])
        struct.pack_into('<If', buf, b + 56, rnd.getrandbits(32), g['area'])
        if kind == 'tri':
            texs = m.textures or ([m.diffuse, '', '', ''] if m.kind == 'unlit' else [m.lightmap, m.diffuse, '', ''])
            for t, tex in enumerate(texs):
                _name(buf, b + 148 + 64 * t, tex)
        _name(buf, b + 688, m.lightmap)
        if day_night is not None:
            _name(buf, b + 465, day_night, 200)
        tex_nodes.append(b + 760)
    _header(buf, root, ROOT_NO, name, 0, 0, (root + HDR, len(kids)), (0, 0), (0, 0))
    struct.pack_into(f'<{len(kids)}I', buf, root + HDR, *kids)

    # ---- model + animation header
    _name(buf, 8, name)
    struct.pack_into('<I', buf, 72, root)
    struct.pack_into('<I', buf, 120, root)
    struct.pack_into('<2I', buf, 148, 32, 20)       # texture-section structures (as in g25, no texpaint)
    _name(buf, 452, name)
    v = np.concatenate(allv).astype(np.float64)
    lo, hi = v.min(0), v.max(0)
    struct.pack_into('<10f', buf, 528, *lo, *hi, *((lo + hi) / 2), float(np.linalg.norm(hi - lo) / 2))

    # ---- texture section: g25 start (animation list = [Anim24h]) + one empty texture-info entry per mesh
    tex = bytearray(T.tex_start)
    for p in tex_nodes:
        e = len(tex)
        tex += struct.pack('<2I', 0, e + 8)
        struct.pack_into('<I', buf, p, e)
    off_tex = len(buf)
    head = struct.pack('<8I', 0, 0xF0000088, 1, 0, off_tex + len(tex) + 12, 0xF0000088, off_tex, len(tex))
    return head + bytes(buf) + bytes(tex)


def check(data, walkmesh, meshes):
    """Parse the written model back with mdb.py and compare geometry -> list of problems."""
    m = mdb.Model(data)
    out = []
    nodes = [n for n in m.root.children]
    want = [walkmesh] + list(meshes)
    for n, w in zip(nodes, want):
        if n.name != w.name:
            out.append(f'name {n.name} != {w.name}')
        v = np.array(m.vertices(n), np.float32)
        f = np.array(m.faces(n))
        if v.shape != w.verts.shape or not np.array_equal(v, w.verts):
            out.append(f'{n.name}: vertices differ')
        if f.shape != w.faces.shape or not np.array_equal(f, w.faces):
            out.append(f'{n.name}: faces differ')
        if n.mesh['lightmap'] != w.lightmap:
            out.append(f'{n.name}: lightmap {n.mesh["lightmap"]!r}')
        if n is not nodes[0] and w.kind == 'tri' and not w.textures and m.diffuse_name(n) != w.diffuse:
            out.append(f'{n.name}: diffuse {m.diffuse_name(n)!r}')
    anim_off = BASE + struct.unpack_from('<I', data, BASE + ANIM_HDR + 72)[0]
    an = m.parse_tree(anim_off)
    if [a.name for a in an[1:] if a.name != 'North'] != [c.name for c in m.root.children]:
        out.append('Anim24h nodes do not match the model nodes')
    if not any(n.name == 'North' and n.parent.name == m.name + 'a' for n in m.nodes):
        out.append("no 'North' dummy under the '<name>a' node")
    return out
