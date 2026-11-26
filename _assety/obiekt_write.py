"""Write a static object model (one rigid mesh) on the SKELETON of an official one (2026-10-28).

Models written from scratch are loaded but never drawn (mdb_transplant.py), so the new mesh takes over the single
trimesh node of a small official model (default fx_gem_002: root + 'it_gem_002mesh', shader normalmap_glow, the
crystal of fx_krysztal01). As in npc_write.py: new arrays appended after the model data (the texture section moves
back), bbox / radius / average / area rewritten, a new shader record appended to the texture section; object models
keep normals / tangents / binormals as int16 * 8192 (npc.UNIT), not floats as area models do.
The node is put at position 0 / identity so the mesh is in model space; model bounds (+528) = our mesh.
Part = dict(verts (n,3), normals (n,3), uv (n,2) game convention (v down), faces (m,3), shader [lines]).
build_wiele(name, [part, ...]): MANY meshes in one model (2026-10-31, buildings from the game's areas: one part per
texture): part 0 takes over the host node, every next part is a COPY of the host node (header + trimesh body + mesh
arrays header, its controllers shared with the host = identity) appended after the model data, with its own name /
number / arrays / shader record; the root's children array is rewritten (old children + the copies). Each copy is
also added to every animation of the base like the host (clone of the host's animation node; without it the game
drew the copies late or not at all, 2026-11-03).
usage: from obiekt_write import build;  obiekt_write.py <model z gry> -> prints its mesh nodes and shader lines"""
import os, re, struct, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import mdb
from mdb_transplant import rename, _identity
from npc_write import _i16, _faces, tangents
from w1res import ResIndex, T_MDB

BASE = 32
HDR, TRI_BODY, ARR_HDR = 164, 764, 160
ARRAYS = ['verts', 'normals', 'tangents', 'binormals', 'uv0', 'uv1', 'uv2', 'uv3', 'unknown', 'faces']


def _granice_animacji(d, tex, lo, hi, radius):
    """bounds (lo, hi, centre, radius) at +196 of EVERY animation header (list = first array of the texture
    section). The game culls the placeable by the bounds of the animation it plays: only 'off' (the block at
    +528 of the model data, written before 2026-11-03) had ours, off2on / on / on2off kept fx_gem_002's 8 cm
    crystal at the object's point -> houses appeared only once that point came into view"""
    a_off, a_cnt = struct.unpack_from('<2I', tex, 4)
    for ah in struct.unpack_from(f'<{a_cnt}I', tex, a_off):
        struct.pack_into('<10f', d, BASE + ah + 196, *lo, *hi, *((lo + hi) / 2), radius)


def build(new_name, part, base='fx_gem_002', res=None):
    r = res or ResIndex()
    src = r.get(base, T_MDB)
    m = mdb.Model(src)
    hosts = [n for n in m.nodes if n.tname == 'trimesh']
    assert len(hosts) == 1, f'{base}: {len(hosts)} siatek, potrzebna dokładnie jedna'
    n = hosts[0]
    model_end = m.off_tex
    d = bytearray(src[:model_end])
    tex = bytearray(src[m.off_tex:m.off_tex + m.tex_size])
    blob = bytearray()

    def rel(p):
        return model_end + p - BASE

    V = np.asarray(part['verts'], float)
    N = np.asarray(part['normals'], float)
    UV = np.asarray(part['uv'], float)
    F = np.asarray(part['faces'], np.int64)
    nv, nf = len(V), len(F)
    assert nv < 65536 and F.max() < nv, f'{nv} wierzchołków / złe indeksy'
    T, B = tangents(V, N, UV, F)
    off = {}
    off['verts'] = len(blob); blob.extend(V.astype('<f4').tobytes())
    off['normals'] = len(blob); blob.extend(_i16(N).tobytes())
    off['uv0'] = len(blob); blob.extend(UV.astype('<f4').tobytes())
    off['tangents'] = len(blob); blob.extend(_i16(T).tobytes())
    off['binormals'] = len(blob); blob.extend(_i16(B).tobytes())
    off['faces'] = len(blob)
    frec, area = _faces(V, F, np.zeros(nf, np.uint32))
    blob.extend(frec.tobytes())
    end = len(blob)
    counts = {'verts': nv, 'normals': nv, 'uv0': nv, 'tangents': nv, 'binormals': nv, 'faces': nf}
    a = n.mesh['arrays_off']
    for i, k in enumerate(ARRAYS):
        p = off.get(k, off['uv0'] if k == 'unknown' else off['tangents'])
        c = counts.get(k, 0)
        struct.pack_into('<3I', d, a + 4 + 12 * i, rel(p), c, c)
    struct.pack_into('<3I', d, a + 124, rel(end), 0, 0)
    struct.pack_into('<2I', d, a + 140, nv, nf)
    b = n.off + 164
    lo, hi = V.min(0), V.max(0)
    avg = V.mean(0)
    struct.pack_into('<6f', d, b + 16, *lo, *hi)
    struct.pack_into('<4f', d, b + 40, float(np.linalg.norm(V - avg, axis=1).max()), *avg)
    struct.pack_into('<f', d, b + 60, area)
    struct.pack_into('<f', d, n.off + 140, float(np.linalg.norm(hi - lo) / 2))
    _identity(d, n)
    # the base's animations (fx_gem_002: off / off2on / on / on2off) carry their own copy of the mesh node with a
    # tilt (quaternion -0.27 0.13 -0.40 0.86) and an alpha fade: position / rotation of every copy -> 0 / identity
    copies = 0
    for mt in re.finditer(re.escape(n.name.encode('latin1')) + rb'\0', bytes(d[:model_end])):
        o = mt.start() - 32
        if o == n.off or o < BASE:
            continue
        try:
            c = m.parse_tree(o)[0]
        except (struct.error, IndexError, ValueError):
            continue
        if c.name == n.name:
            _identity(d, c)
            copies += 1
    lines = part['shader']
    o = len(tex)
    tex.extend(struct.pack('<2I', len(lines), o + 8) + b''.join(b' ' + l.encode('latin1') + b' \r\n\0' for l in lines))
    struct.pack_into('<I', d, b + 760, o)
    przebieg(d, b, lines)
    _granice_animacji(d, tex, lo, hi, float(np.linalg.norm(V - (lo + hi) / 2, axis=1).max()))
    d += blob
    off_tex_rel = len(d) - BASE
    struct.pack_into('<I', d, 16, off_tex_rel + len(tex) + 12)
    struct.pack_into('<2I', d, 24, off_tex_rel, len(tex))
    d += tex
    rename(d, m.name, new_name)
    out = bytes(d)
    # read back
    m2 = mdb.Model(out)
    n2 = [x for x in m2.nodes if x.tname == 'trimesh'][0]
    assert m2.name == new_name, m2.name
    assert np.abs(np.array(m2.vertices(n2), float) - V).max() < 1e-4
    assert np.array_equal(np.array(m2.faces(n2)), F)
    assert m2.tex_strings(n2) == lines, m2.tex_strings(n2)
    return out, copies


def przebieg(buf, body, lines):
    """przebieg rysowania węzła wg shadera: fx_gem_002 (gospodarz) jest półprzezroczysty (TRSP, lista 15), więc
    każda kopia rysowała się jak szkło - tekstura z alfą < 255 prześwitywała (szyby okien budynków z gry: widać było
    puste wnętrza, 2026-11-21). Shadery przezroczystości / świecenia zostają jak w krysztale, reszta jak zwykłe
    przedmioty gry (ob_table01, ob_stone01: AUTO, lista -1 = silnik wybiera sam)."""
    sh = lines[0].split()[-1] if lines else ''
    if sh.startswith(('transparency', 'normalmap_glow')):
        return
    buf[body + 424:body + 428] = b'AUTO'
    struct.pack_into('<I', buf, body + 416, 0xFFFFFFFF)
    struct.pack_into('<I', buf, body + 140, 0)


def _wpisz_siatke(buf, tex, body, arrays, part):
    """arrays of one part appended to buf; mesh arrays header at `arrays`, trimesh body at `body` (absolute offsets in
    buf, which starts with the 32-byte file header); shader record appended to tex -> (lo, hi) of the part"""
    V = np.asarray(part['verts'], float)
    N = np.asarray(part['normals'], float)
    UV = np.asarray(part['uv'], float)
    F = np.asarray(part['faces'], np.int64)
    nv, nf = len(V), len(F)
    assert nv < 65536 and F.max() < nv, f'{nv} wierzchołków / złe indeksy'
    T, B = tangents(V, N, UV, F)
    off = {}
    off['verts'] = len(buf); buf.extend(V.astype('<f4').tobytes())
    off['normals'] = len(buf); buf.extend(_i16(N).tobytes())
    off['uv0'] = len(buf); buf.extend(UV.astype('<f4').tobytes())
    off['tangents'] = len(buf); buf.extend(_i16(T).tobytes())
    off['binormals'] = len(buf); buf.extend(_i16(B).tobytes())
    off['faces'] = len(buf)
    frec, area = _faces(V, F, np.zeros(nf, np.uint32))
    buf.extend(frec.tobytes())
    end = len(buf)
    counts = {'verts': nv, 'normals': nv, 'uv0': nv, 'tangents': nv, 'binormals': nv, 'faces': nf}
    for i, k in enumerate(ARRAYS):
        p = off.get(k, off['uv0'] if k == 'unknown' else off['tangents'])
        c = counts.get(k, 0)
        struct.pack_into('<3I', buf, arrays + 4 + 12 * i, p - BASE, c, c)
    struct.pack_into('<3I', buf, arrays + 124, end - BASE, 0, 0)
    struct.pack_into('<2I', buf, arrays + 140, nv, nf)
    lo, hi = V.min(0), V.max(0)
    avg = V.mean(0)
    struct.pack_into('<6f', buf, body + 16, *lo, *hi)
    struct.pack_into('<4f', buf, body + 40, float(np.linalg.norm(V - avg, axis=1).max()), *avg)
    struct.pack_into('<f', buf, body + 60, area)
    struct.pack_into('<f', buf, body - HDR + 140, float(np.linalg.norm(hi - lo) / 2))
    lines = part['shader']
    o = len(tex)
    tex.extend(struct.pack('<2I', len(lines), o + 8) + b''.join(b' ' + l.encode('latin1') + b' \r\n\0' for l in lines))
    struct.pack_into('<I', buf, body + 760, o)
    przebieg(buf, body, lines)
    return lo, hi


def dwustronne(part):
    """open pieces of a part (an edge used by one triangle: half logs, planks, wall planes - the game's area art is
    made for the side the map shows, game 2026-11-03: fences 'with holes' from behind) get a reversed copy with
    flipped normals; closed pieces stay single -> new part (same keys)"""
    V = np.asarray(part['verts'], float)
    F = np.asarray(part['faces'], np.int64)
    key = np.round(V / 1e-3).astype(np.int64)
    _, w = np.unique(key, axis=0, return_inverse=True)
    w = w.reshape(-1)
    Fw = w[F]
    e = np.sort(np.concatenate([Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]]), 1)
    ue, cnt = np.unique(e, axis=0, return_counts=True)
    otwarte = {tuple(x) for x in ue[cnt == 1]}
    if not otwarte:
        return part
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    nf, nv = len(F), int(w.max()) + 1
    A = coo_matrix((np.ones(nf * 3), (np.repeat(np.arange(nf), 3), Fw.reshape(-1) + nf)), shape=(nf + nv, nf + nv))
    lab = connected_components(A, directed=False)[1][:nf]
    zla = {int(lab[i]) for i in range(nf) for a, b in ((0, 1), (1, 2), (2, 0))
           if tuple(sorted((Fw[i, a], Fw[i, b]))) in otwarte}
    sel = np.nonzero(np.isin(lab, list(zla)))[0]
    used, inv = np.unique(F[sel].reshape(-1), return_inverse=True)
    n0 = len(V)
    out = dict(part)
    out['verts'] = np.vstack([V, V[used]])
    out['normals'] = np.vstack([np.asarray(part['normals'], float), -np.asarray(part['normals'], float)[used]])
    out['uv'] = np.vstack([np.asarray(part['uv'], float), np.asarray(part['uv'], float)[used]])
    Fn = inv.reshape(-1, 3) + n0
    out['faces'] = np.vstack([F, Fn[:, [0, 2, 1]]])
    return out


def build_wiele(new_name, parts, base='fx_gem_002', res=None, dwustronnie=True):
    """parts: [part, ...] (see build) -> bytes of one model with len(parts) trimesh nodes (dwustronnie: open pieces
    get a back side, dwustronne())"""
    if dwustronnie:
        parts = [dwustronne(p) for p in parts]
    if len(parts) == 1:
        return build(new_name, parts[0], base, res)[0]
    r = res or ResIndex()
    src = r.get(base, T_MDB)
    m = mdb.Model(src)
    hosts = [n for n in m.nodes if n.tname == 'trimesh']
    assert len(hosts) == 1, f'{base}: {len(hosts)} siatek, potrzebna dokładnie jedna'
    n = hosts[0]
    assert n.mesh['arrays_off'] == n.off + HDR + TRI_BODY and not n.children and n.parent is m.root
    buf = bytearray(src[:m.off_tex])
    tex = bytearray(src[m.off_tex:m.off_tex + m.tex_size])
    tpl = bytes(src[n.off:n.off + HDR + TRI_BODY + ARR_HDR])
    _identity(buf, n)
    anim = []                                    # the host's copies in the animations (off, off2on, on, on2off)
    for mt in re.finditer(re.escape(n.name.encode('latin1')) + rb'\0', bytes(buf)):
        o = mt.start() - 32
        if o == n.off or o < BASE:
            continue
        try:
            c = m.parse_tree(o)[0]
        except (struct.error, IndexError, ValueError):
            continue
        if c.name == n.name:
            _identity(buf, c)
    # animation list = first array of the texture section (offsets of the animation headers, +72 = node tree)
    a_off, a_cnt = struct.unpack_from('<2I', tex, 4)
    for ah in struct.unpack_from(f'<{a_cnt}I', tex, a_off):
        tree = m.parse_tree(BASE + struct.unpack_from('<I', src, BASE + ah + 72)[0])
        anim += [(c, tree[0]) for c in tree if c.name == n.name and c.parent is tree[0]]
    numer = max(x.number for x in m.nodes) + 1
    los = np.random.default_rng(abs(hash(new_name)) % 2 ** 32)
    nodes = [(n.off, n.off + HDR, n.mesh['arrays_off'])]
    for k in range(1, len(parts)):
        o = len(buf)
        buf.extend(tpl)
        nm = f'zw_siatka{k:03d}'.encode('latin1')
        buf[o + 32:o + 96] = nm + b'\0' + b'\xdc' * (63 - len(nm))
        struct.pack_into('<I', buf, o + 28, numer + k - 1)
        struct.pack_into('<I', buf, o + HDR + 8, o + HDR + TRI_BODY - BASE)
        struct.pack_into('<I', buf, o + HDR + 56, int(los.integers(1, 2 ** 31)))
        nodes.append((o, o + HDR, o + HDR + TRI_BODY))
    kids = [c.off for c in m.root.children] + [o for o, _, _ in nodes[1:]]
    a = len(buf)
    buf.extend(struct.pack(f'<{len(kids)}I', *[k - BASE for k in kids]))
    struct.pack_into('<3I', buf, m.root.off + 104, a - BASE, len(kids), len(kids))
    # every copy also in every animation, as the host is (a node ONLY in the model, game 2026-11-03: drawn late or
    # not at all - fence posts missing, houses appearing after the camera turned away and back): a clone of the
    # host's animation node (header + body + arrays header, 0 vertices; controllers shared = identity + the alpha
    # fade of off2on / on2off), same name / number as the model copy, added to the animation root's children
    for c, ar in anim:
        rel_arr = c.mesh['arrays_off'] - c.off
        atpl = bytes(buf[c.off:c.off + rel_arr + ARR_HDR])
        nowe = []
        for o, _, _ in nodes[1:]:
            q = len(buf)
            buf.extend(atpl)
            buf[q + 32:q + 96] = buf[o + 32:o + 96]                    # name of the model copy
            struct.pack_into('<I', buf, q + 28, struct.unpack_from('<I', buf, o + 28)[0])
            struct.pack_into('<3I', buf, q + 104, 0, 0, 0)            # no children
            struct.pack_into('<I', buf, q + HDR + 8, q + rel_arr - BASE)
            nowe.append(q)
        allk = [x.off for x in ar.children] + nowe
        q = len(buf)
        buf.extend(struct.pack(f'<{len(allk)}I', *[k - BASE for k in allk]))
        struct.pack_into('<3I', buf, ar.off + 104, q - BASE, len(allk), len(allk))
    LO, HI = [], []
    for (o, body, arrays), part in zip(nodes, parts):
        lo, hi = _wpisz_siatke(buf, tex, body, arrays, part)
        LO.append(lo)
        HI.append(hi)
    lo, hi = np.min(LO, 0), np.max(HI, 0)
    _granice_animacji(buf, tex, lo, hi, float(np.linalg.norm(hi - lo) / 2))
    off_tex_rel = len(buf) - BASE
    struct.pack_into('<I', buf, 16, off_tex_rel + len(tex) + 12)
    struct.pack_into('<2I', buf, 24, off_tex_rel, len(tex))
    buf += tex
    rename(buf, m.name, new_name)
    out = bytes(buf)
    m2 = mdb.Model(out)                          # read back
    tri = [x for x in m2.nodes if x.tname == 'trimesh']
    assert m2.name == new_name and len(tri) == len(parts), (m2.name, len(tri))
    for c, ar in anim:
        an = [x.name for x in m2.parse_tree(ar.off) if x.tname == 'trimesh']
        assert an == [x.name for x in tri], (an, [x.name for x in tri])
    for x, part in zip(tri, parts):
        assert np.abs(np.array(m2.vertices(x), float) - np.asarray(part['verts'], float)).max() < 1e-3
        assert np.array_equal(np.array(m2.faces(x)), np.asarray(part['faces']))
        assert m2.tex_strings(x) == part['shader'], m2.tex_strings(x)
    return out


if __name__ == '__main__':
    m = mdb.Model(ResIndex().get(sys.argv[1], T_MDB))
    for n in m.nodes:
        print(n.tname, n.name, n.mesh and (n.mesh['verts'][1], n.mesh['faces'][1]), m.tex_strings(n) if n.mesh else '')
