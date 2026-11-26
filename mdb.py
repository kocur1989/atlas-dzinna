"""Witcher 1 binary model (MDB, version 136) reader — node tree + mesh arrays with file offsets.
Layout after xoreos model_witcher.cpp, offsets checked on l08_mod.
usage: mdb.py <model file> [-v]   (prints the node tree)"""
import struct, sys

T_NODE, T_LIGHT, T_EMITTER, T_CAMERA, T_REF = 0x1, 0x3, 0x5, 0x9, 0x11
T_TRIMESH, T_SKIN, T_AABB, T_TRIGGER = 0x21, 0x61, 0x221, 0x421
T_SECTOR, T_WALKMESH, T_DANGLY, T_TEXPAINT = 0x1001, 0x2001, 0x4001, 0x8001
T_SPEEDTREE, T_CHAIN, T_CLOTH = 0x10001, 0x20001, 0x40001
TYPE_NAMES = {T_NODE: 'node', T_LIGHT: 'light', T_EMITTER: 'emitter', T_CAMERA: 'camera', T_REF: 'reference',
              T_TRIMESH: 'trimesh', T_SKIN: 'skin', T_AABB: 'aabb', T_TRIGGER: 'trigger', T_SECTOR: 'sector',
              T_WALKMESH: 'walkmesh', T_DANGLY: 'dangly', T_TEXPAINT: 'texpaint', T_SPEEDTREE: 'speedtree',
              T_CHAIN: 'chain', T_CLOTH: 'cloth'}
BASE = 32  # offModelData == offRawData for version 136


def cstr(b):
    return b.split(b'\0')[0].decode('latin1')


class Node:
    pass


class Model:
    def __init__(self, data):
        self.d = d = data
        if d[0] != 0:
            raise ValueError('not a binary MDB')
        self.version = struct.unpack_from('<I', d, 4)[0] & 0x0FFFFFFF
        if self.version != 136:
            raise ValueError(f'MDB version {self.version} not supported')
        self.model_size, = struct.unpack_from('<I', d, 16)
        self.off_tex, self.tex_size = struct.unpack_from('<2I', d, 24)
        self.off_tex += BASE
        self.name = cstr(d[40:104])
        root, = struct.unpack_from('<I', d, 104)
        self.nodes = []
        self.root = self._node(BASE + root, None)

    def parse_tree(self, offset):
        """Parse another node tree (e.g. an animation's) without touching self.nodes -> list of nodes."""
        saved = self.nodes
        self.nodes = []
        try:
            self._node(offset, None)
            return self.nodes
        finally:
            self.nodes = saved

    def u32(self, o):
        return struct.unpack_from('<I', self.d, o)[0]

    def arr(self, o):
        """array def (offset, used, allocated) -> (absolute offset, count)"""
        off, cnt, _ = struct.unpack_from('<3I', self.d, o)
        return self.base + off, cnt

    base = BASE

    def render_copies(self, n):
        """Texpaint nodes are drawn from compiled trimesh copies (one per shader pass, e.g. _default_ts4 and
        _default_ts2) stored in the texture-data section; the texpaint body holds their offsets (relative to
        that section) from +456 on. -> list of parsed trimesh nodes (offsets inside are absolute)."""
        out = []
        b = n.off + 164
        k = 456
        while k < 600:
            v, = struct.unpack_from('<I', self.d, b + k)
            o = self.off_tex + v
            if not (0 < v < self.tex_size and o + 164 < len(self.d)):
                break
            if struct.unpack_from('<I', self.d, o + 160)[0] != T_TRIMESH or cstr(self.d[o + 32:o + 96]) != n.name:
                break
            saved_nodes, saved_base = self.nodes, self.base
            self.nodes, self.base = [], self.off_tex
            try:
                rn = Node()
                rn.off, rn.parent, rn.name, rn.tname, rn.type = o, n.parent, n.name, 'trimesh', T_TRIMESH
                rn.mesh = self._trimesh(o + 164)
                rn.pos, rn.rot, rn.min_lod, rn.max_lod, rn.children = n.pos, n.rot, n.min_lod, n.max_lod, []
            finally:
                self.nodes, self.base = saved_nodes, saved_base
            out.append(rn)
            k += 4
        return out

    def _node(self, o, parent):
        d = self.d
        n = Node()
        n.off, n.parent = o, parent
        n.number = self.u32(o + 28)
        n.name = cstr(d[o + 32:o + 96])
        ch_off, ch_cnt = self.arr(o + 104)
        n.ctrl_keys = self.arr(o + 116)
        n.ctrl_data = self.arr(o + 128)
        n.min_lod, n.max_lod = struct.unpack_from('<2i', d, o + 152)
        n.type = self.u32(o + 160)
        n.tname = TYPE_NAMES.get(n.type, hex(n.type))
        n.pos, n.rot = self._controllers(n)
        n.mesh = None
        b = o + 164
        if n.type & T_TRIMESH == T_TRIMESH:
            n.mesh = self._trimesh(b)
        elif n.type == T_TEXPAINT:
            n.mesh = self._texpaint(b)
        self.nodes.append(n)
        n.children = [self._node(BASE + self.u32(ch_off + 4 * i), n) for i in range(ch_cnt)]
        return n

    def _controllers(self, n):
        pos, rot = (0.0, 0.0, 0.0), (1.0, 0.0, 0.0, 0.0)
        koff, kcnt = n.ctrl_keys
        doff, dcnt = n.ctrl_data
        for i in range(kcnt):
            ctype, rows, tidx, didx, cols = struct.unpack_from('<IHHHB', self.d, koff + 12 * i)
            if rows == 0xFFFF:
                continue
            vals = struct.unpack_from(f'<{cols}f', self.d, doff + 4 * didx)
            if ctype == 84 and cols == 3:
                pos = vals
            elif ctype == 96 and cols == 4:
                rot = (vals[3], vals[0], vals[1], vals[2])  # stored x,y,z,w -> w,x,y,z
        return pos, rot

    def _mesh_arrays(self, mo, m, face_size):
        names = ['verts', 'normals', 'tangents', 'binormals', 'uv0', 'uv1', 'uv2', 'uv3', 'unknown', 'faces']
        for i, nm in enumerate(names):
            m[nm] = self.arr(mo + 4 + 12 * i)
        m['face_size'] = face_size

    def _trimesh(self, b):
        d = self.d
        m = {'kind': 'trimesh'}
        m['arrays_off'] = self.base + self.u32(b + 8)
        m['bbox'] = struct.unpack_from('<6f', d, b + 16)
        m['textures'] = [cstr(d[b + 148 + 64 * i:b + 212 + 64 * i]) for i in range(4)]
        m['render'] = self.u32(b + 136)
        m['lightmapped'] = d[b + 409]
        m['daynight'] = d[b + 464]
        m['lightmap'] = cstr(d[b + 688:b + 752])
        m['tex_info'] = self.u32(b + 760)
        self._mesh_arrays(m['arrays_off'], m, 32)
        return m

    def _texpaint(self, b):
        # face record 80 B: three identical index triples (all three must change together — the game draws
        # with the third one), 9 u32 (0), u32 smoothing/material, u32 0
        m = {'kind': 'texpaint'}
        m['layers'] = self.arr(b)
        m['arrays_off'] = BASE + self.u32(b + 40)
        self._mesh_arrays(m['arrays_off'], m, 12 + 68)
        return m

    def vertices(self, n):
        off, cnt = n.mesh['verts']
        return [struct.unpack_from('<3f', self.d, off + 12 * i) for i in range(cnt)]

    def uvs(self, n, k):
        """UV set k: 0 = lightmap (0..1, -1 = none), 1 = diffuse / terrain tiling. [] when absent."""
        off, cnt = n.mesh[f'uv{k}']
        return [struct.unpack_from('<2f', self.d, off + 8 * i) for i in range(cnt)]

    def texpaint_layers(self, n):
        """[(texture name, per-vertex weights)] of a texpaint node (layer record 52 B: has, pad, material ptr,
        name 32, weights arraydef)."""
        off, cnt = n.mesh['layers']
        out = []
        for l in range(cnt):
            b = off + 52 * l
            if not self.d[b]:
                continue
            woff, wcnt = self.arr(b + 40)
            out.append((cstr(self.d[b + 8:b + 40]), list(struct.unpack_from(f'<{wcnt}f', self.d, woff))))
        return out

    def tex_strings(self, n):
        """Shader lines of a trimesh ('shader specular', 'texture texture0 <name>', ...): u32 count, u32 ptr,
        then count NUL-terminated lines."""
        o = self.off_tex + n.mesh['tex_info']
        cnt, = struct.unpack_from('<I', self.d, o)
        out, p = [], o + 8
        for _ in range(cnt if cnt < 64 else 0):
            e = self.d.find(b'\0', p)
            out.append(self.d[p:e].decode('latin1').strip())
            p = e + 1
        return out

    def diffuse_name(self, n):
        t = n.mesh['textures'][1]
        if t:
            return t
        for line in self.tex_strings(n):
            parts = line.split()
            if len(parts) == 3 and parts[0] == 'texture' and parts[1] in ('texture0', 'tex'):
                return parts[2]
        return ''

    def lightmap_name(self, n):
        if n.mesh['kind'] == 'texpaint':
            return cstr(self.d[n.off + 164 + 389:n.off + 164 + 453])
        return n.mesh['lightmap']

    def faces(self, n):
        off, cnt = n.mesh['faces']
        fs = n.mesh['face_size']
        skip = 20 if n.mesh['kind'] == 'trimesh' else 0
        return [struct.unpack_from('<3I', self.d, off + fs * i + skip) for i in range(cnt)]


def tree(m, n=None, depth=0, verbose=False):
    n = n or m.root
    s = f"{'  ' * depth}{n.name} [{n.tname}]"
    if n.mesh:
        s += f" v={n.mesh['verts'][1]} f={n.mesh['faces'][1]}"
        if verbose and n.mesh['kind'] == 'trimesh':
            s += f" tex={[t for t in n.mesh['textures'] if t]} lm={n.mesh['lightmap']!r}"
    print(s)
    for c in n.children:
        tree(m, c, depth + 1, verbose)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    m = Model(open(sys.argv[1], 'rb').read())
    print(f'{m.name} v{m.version} nodes={len(m.nodes)}')
    tree(m, verbose='-v' in sys.argv)
