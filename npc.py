"""Witcher 1 character models (NPC, monsters, Geralt): read the skeleton and meshes, write a new model.

A character is two resources of type 2070 (.mdb):
  cr_<x>  ASCII 'binarycompositemodel cr_<x> cm_<x>' + animation sets (MBA, type 2094) + event overrides +
          virtual anims; appearance.2da RACE names it, BODY_VERSION / HEAD_VERSION pick textures _c<k> / _g<k>
  cm_<x>  binary MDB v136: node tree (bones = plain nodes, plus dangly/chain physics bones), skin meshes (under the
          root, weighted to bones), rigid trimeshes under bones (eyes, teeth, 'shadowbone' shadow proxies, NULL tex)
Skin node (type 0x61) = trimesh body (764 B) + 16 B (+764 0xDCDCDCDC, +768 bone list offset in the texture
section, +772/+776 bone count twice) + mesh arrays header (+780, 160 B) + two arraydefs: +940 weights (4 f32 per
vertex, unused = 0), +952 bone slots (4 u8 per vertex, index into the bone list, 255 = none); array data follows.
Bone list record 96 B: u32 node number, name 64, 7 f32 = t xyz, q wxyz of inverse(bone world) @ skin world, i.e.
the bind pose = the model's rest pose (true in 165 of 166 cm_ models; cm_golem1 differs by up to 8 cm).
Vertex arrays of character meshes: verts 3 f32, normals / tangents / binormals 3 i16 (unit = 8192), uv 2 f32;
face 32 B = normal, plane d, material, 3 indices (as for area trimeshes).
usage: npc.py <cm_name | file.mdb>   (summary)"""
import os, re, struct, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdb
from w1res import ResIndex, T_MDB

BASE = 32
T_MBA = 2094
UNIT = 8192.0
SKIN_BONES, SKIN_WEIGHTS, SKIN_SLOTS = 768, 940, 952


def qmat(q):
    """(w, x, y, z) -> 3x3"""
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def mat_quat(R):
    """3x3 rotation -> (w, x, y, z), w >= 0"""
    t = np.trace(R)
    if t > 0:
        s = np.sqrt(t + 1.0) * 2
        q = (0.25 * s, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s)
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = np.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2
        q = ((R[2, 1] - R[1, 2]) / s, 0.25 * s, (R[0, 1] + R[1, 0]) / s, (R[0, 2] + R[2, 0]) / s)
    elif R[1, 1] > R[2, 2]:
        s = np.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2
        q = ((R[0, 2] - R[2, 0]) / s, (R[0, 1] + R[1, 0]) / s, 0.25 * s, (R[1, 2] + R[2, 1]) / s)
    else:
        s = np.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2
        q = ((R[1, 0] - R[0, 1]) / s, (R[0, 2] + R[2, 0]) / s, (R[1, 2] + R[2, 1]) / s, 0.25 * s)
    q = np.array(q)
    q /= np.linalg.norm(q)
    return q if q[0] >= 0 else -q


def trs(pos, rot):
    M = np.eye(4)
    M[:3, :3] = qmat(rot)
    M[:3, 3] = pos
    return M


class Bone:
    """a node of the skeleton: number, name, parent (Bone or None), type name, local pos / rot (w,x,y,z), world 4x4"""
    def __init__(self, n, parent):
        self.number, self.name, self.parent, self.tname = n.number, n.name, parent, n.tname
        self.pos, self.rot = np.array(n.pos, float), np.array(n.rot, float)
        self.local = trs(self.pos, self.rot)
        self.world = self.local if parent is None else parent.world @ self.local
        self.off = n.off


class MeshPart:
    """kind 'skin' | 'trimesh'; arrays in the node's local space; weights (n,4) / slots (n,4) u8 / bone_list
    [(node number, name, 4x4 skin->bone)] for skins"""
    pass


def _arr16(d, off, cnt):
    if not cnt:
        return None
    return np.frombuffer(d, '<i2', 3 * cnt, off).reshape(-1, 3) / UNIT


class Character:
    def __init__(self, data, name=None):
        self.data = data
        self.m = m = mdb.Model(data)
        self.name = name or m.name
        self.bones = []
        self.by_number = {}
        self.by_name = {}

        def walk(n, parent):
            b = Bone(n, parent)
            self.bones.append(b)
            self.by_number[b.number] = b
            self.by_name[b.name] = b
            for c in n.children:
                walk(c, b)
        walk(m.root, None)
        self.parts = [self._part(n) for n in m.nodes if n.mesh and n.mesh['kind'] == 'trimesh'
                      and n.mesh['verts'][1] and n.mesh['faces'][1]]

    def _part(self, n):
        d, m = self.data, self.m
        ms = n.mesh
        p = MeshPart()
        p.name, p.number, p.off = n.name, n.number, n.off
        p.kind = 'skin' if n.type == mdb.T_SKIN else 'trimesh'
        p.bone = self.by_number[n.number]
        nv = ms['verts'][1]
        p.verts = np.array(m.vertices(n), float)
        p.normals = _arr16(d, *ms['normals'])
        p.tangents = _arr16(d, *ms['tangents'])
        p.binormals = _arr16(d, *ms['binormals'])
        p.uvs = [np.array(m.uvs(n, k), float) for k in range(4) if ms[f'uv{k}'][1] == nv]
        p.faces = np.array(m.faces(n), np.int64)
        fo, fc = ms['faces']
        p.face_mats = np.frombuffer(d, '<u4', fc * 8, fo).reshape(-1, 8)[:, 4].copy()
        p.shader = m.tex_strings(n)
        p.textures = [t for t in ms['textures'] if t]
        p.render = ms['render']
        if p.kind == 'skin':
            b = n.off + 164
            lo, cnt, cnt2 = struct.unpack_from('<3I', d, b + SKIN_BONES)
            p.bone_list = []
            for k in range(cnt):
                o = m.off_tex + lo + 96 * k
                num, = struct.unpack_from('<I', d, o)
                f = struct.unpack_from('<7f', d, o + 68)
                p.bone_list.append((num, mdb.cstr(d[o + 4:o + 68]), trs(f[:3], f[3:])))
            wo, wc = m.arr(b + SKIN_WEIGHTS)
            so, sc = m.arr(b + SKIN_SLOTS)
            p.weights = np.frombuffer(d, '<f4', wc, wo).reshape(-1, 4).astype(float)
            p.slots = np.frombuffer(d, 'u1', sc, so).reshape(-1, 4).copy()
        return p

    def texture(self, p, slot='tex'):
        """texture name from the shader lines ('texture tex X', 'bumpmap normalmap X', 'texture ambOcclMap X')"""
        names = (slot, 'texture0') if slot == 'tex' else (slot,)     # transparency shaders call it texture0
        for line in p.shader:
            parts = line.split()
            if len(parts) == 3 and parts[1] in names:
                return parts[2]
        if slot == 'tex' and p.textures:
            return p.textures[0] if p.textures[0] != 'NULL' else ''
        return ''

    def rest_vertices(self, p):
        """vertices in model space in the bind pose (weighted sum over the bone list), normals likewise"""
        if p.kind != 'skin':
            W = p.bone.world
            v = p.verts @ W[:3, :3].T + W[:3, 3]
            nrm = None if p.normals is None else p.normals @ W[:3, :3].T
            return v, nrm
        v = np.zeros_like(p.verts)
        nrm = np.zeros_like(p.verts)
        for j in range(4):
            for k, (num, _, S) in enumerate(p.bone_list):
                sel = (p.slots[:, j] == k) & (p.weights[:, j] > 0)
                if not sel.any():
                    continue
                M = self.by_number[num].world @ S
                w = p.weights[sel, j][:, None]
                v[sel] += w * (p.verts[sel] @ M[:3, :3].T + M[:3, 3])
                if p.normals is not None:
                    nrm[sel] += w * (p.normals[sel] @ M[:3, :3].T)
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1), 1e-9)[:, None]
        return v, (nrm if p.normals is not None else None)

    def vertex_groups(self, p):
        """{bone name: (vertex ids, weights)} for a skin; whole mesh on its own node for a trimesh"""
        if p.kind != 'skin':
            return {p.bone.name: (np.arange(len(p.verts)), np.ones(len(p.verts)))}
        out = {}
        for k, (num, nm, _) in enumerate(p.bone_list):
            ids, ws = [], []
            for j in range(4):
                sel = np.nonzero((p.slots[:, j] == k) & (p.weights[:, j] > 0))[0]
                ids.append(sel)
                ws.append(p.weights[sel, j])
            ids, ws = np.concatenate(ids), np.concatenate(ws)
            if len(ids):
                out[self.by_number[num].name] = (ids, ws)
        return out


def composite(res, cr_name):
    """cr_<x> text -> (binary model name, [animation sets], whole text)"""
    t = res.get(cr_name, T_MDB)
    if t[:1] == b'\0':
        return cr_name, [], ''
    text = t.decode('latin1')
    mt = re.search(r'binarycompositemodel\s+(\S+)\s+(\S+)', text)
    sets = re.findall(r'^\s*animationset\s+(\S+)', text, re.M)
    return (mt.group(2) if mt else cr_name), sets, text


T_2DA = 2017


def read_2da(text):
    """2DA V2.0 text -> (columns, [(row id, {column: value})])"""
    lines = [l for l in text.splitlines() if l.strip()]
    cols = lines[1].split()
    rows = []
    for l in lines[2:]:
        p = re.findall(r'"[^"]*"|\S+', l)
        if p and p[0].isdigit():
            rows.append((int(p[0]), dict(zip(cols, p[1:]))))
    return cols, rows


def appearance(res):
    return read_2da(res.get('appearance', T_2DA).decode('latin1'))


def characters(res):
    """[(row id, label, cr name, body version, head version)] for appearance rows with a model"""
    out = []
    for i, row in appearance(res)[1]:
        cr = row.get('RACE', '****').lower()
        if cr != '****' and res.has(cr, T_MDB):
            out.append((i, row.get('LABEL', '****'), cr, row.get('BODY_VERSION', '****'), row.get('HEAD_VERSION', '****')))
    return out


def load(res, name):
    """cm_<x>, cr_<x> or a file path -> Character (cr_ resolves through the composite)"""
    if os.path.exists(name):
        return Character(open(name, 'rb').read(), os.path.splitext(os.path.basename(name))[0])
    nm = name.lower()
    if res.has(nm, T_MDB) and res.get(nm, T_MDB)[:1] != b'\0':
        nm = composite(res, nm)[0]
    return Character(res.get(nm, T_MDB), nm)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    r = ResIndex()
    c = load(r, sys.argv[1])
    print(f'{c.name}: {len(c.bones)} nodes, {len(c.parts)} meshes')
    for p in c.parts:
        extra = f' bones={len(p.bone_list)}' if p.kind == 'skin' else f' on {p.bone.parent.name if p.bone.parent else "-"}'
        print(f'  {p.kind:7} {p.name:24} v={len(p.verts):5} f={len(p.faces):5} tex={c.texture(p)!r}{extra}')
