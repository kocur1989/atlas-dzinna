"""New area model on the SKELETON of an official one (2026-10-22).

A model written from scratch by mdb_write.py loads but is never drawn (not even an exact byte copy of an official
node placed in it), while an official model only renamed IS drawn. So the new geometry is put into an official
area model instead:
  - the base model (default gl39: outdoor, no lights / SpeedTrees / emitters / Anim24h) is renamed,
  - our meshes take over existing lightmapped day/night trimesh nodes hanging right under the root at position 0
    (their names, numbers and everything we do not understand stay): new vertex/normal/uv/face arrays are appended
    after the model data (the texture section moves back; its contents are relative to its own start, so nothing
    else changes), bbox/radius/average/area, textures [lightmap, diffuse], lightmap, day/night string are rewritten,
  - the walkmesh (aabb) gets our collision mesh the same way,
  - every other trimesh / texpaint (and the texpaint render copies in the texture section) gets 0 vertices and 0
    faces and render 0, so nothing of the base area is drawn.
usage: from mdb_transplant import transplant"""
import os, re, struct, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdb
from mdb_write import _geometry, _name
from w1res import ResIndex, T_MDB

BASE = 32
ARRAYS = ['verts', 'normals', 'tangents', 'binormals', 'uv0', 'uv1', 'uv2', 'uv3', 'unknown', 'faces']
C_POS, C_ROT = 84, 96


def _normals_i16(n):
    """vertex normals as the game stores them: 3 x int16 = unit normal x 8192 (6 bytes; every official trimesh / walkmesh
    of gl08 / gl17 / gl20 measured 2026-11-23, lengths 8191-8192). Floats (12 bytes) were read as int16 pairs -> normals
    ~0 -> the water shader's fresnel (1 - cos)^5 = 1 -> pure reflection: the 'mirror' water of the game test."""
    n = np.asarray(n, np.float64).reshape(-1, 3)
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    return np.clip(np.round(n * 8192), -32767, 32767).astype('<i2').tobytes()


def rename(d, old, new):
    hits = 0
    for o, n in ((old, new), (old + 'a', new + 'a')):
        o, n = o.encode(), n.encode()
        for mt in list(re.finditer(rb'(?<![A-Za-z0-9_])' + re.escape(o) + rb'\0', bytes(d))):
            k = mt.start()
            assert all(c in (0, 0xdc) for c in d[k + len(o) + 1:k + len(n) + 1]), f'brak miejsca na nazwę @{k}'
            d[k:k + max(len(o), len(n)) + 1] = n + b'\0' + b'\xdc' * max(0, len(o) - len(n))
            hits += 1
    return hits


def _hide(d, arrays_off, body):
    """0 vertices / faces in every array of a mesh, render off"""
    for i in range(len(ARRAYS)):
        o = arrays_off + 4 + 12 * i
        struct.pack_into('<2I', d, o + 4, 0, 0)
    struct.pack_into('<2I', d, arrays_off + 140, 0, 0)
    if body is not None:
        struct.pack_into('<I', d, body + 136, 0)


def _identity(d, n):
    """position 0, orientation identity in the node's own controllers"""
    (ko, kc), (do, _) = n.ctrl_keys, n.ctrl_data
    for i in range(kc):
        t, rows, ti, di, cols = struct.unpack_from('<IHHHB', d, ko + 12 * i)
        if rows == 0xFFFF:
            continue
        if t == C_POS and cols == 3:
            struct.pack_into('<3f', d, do + 4 * di, 0.0, 0.0, 0.0)
        elif t == C_ROT and cols == 4:
            struct.pack_into('<4f', d, do + 4 * di, 0.0, 0.0, 0.0, 1.0)


LIGHT_OFF = {248: 3, 260: 1, 308: 1}    # light controllers zeroed: colour (3), radius, multiplier


def _lights_off(d, nodes):
    """switch off the skeleton's lights (model and Anim24h copies): every key row of colour/radius/multiplier = 0"""
    n_off = 0
    for n in nodes:
        if n.tname != 'light':
            continue
        (ko, kc), (do, _) = n.ctrl_keys, n.ctrl_data
        for i in range(kc):
            t, rows, ti, di, cols = struct.unpack_from('<IHHHB', d, ko + 12 * i)
            if t in LIGHT_OFF and rows != 0xFFFF:
                for r in range(rows):
                    struct.pack_into(f'<{cols}f', d, do + 4 * (di + r * cols), *([0.0] * cols))
        n_off += 1
    return n_off


NORTH_DONOR = 'promyki'                        # gl36 hidden sun-ray mesh under 'gl36a' that becomes 'north'
OLD_NORTH = 'drzwi_L36_ma01'                   # first attempt (root child: 'AREA MAP ERROR ... node named north')
NORTH_YAW = (0.0, 0.0, 1.0, 0.0)               # 180 deg: the area map then shows world +y up (see mapa_obszaru.py)


def add_north(data):
    """The engine orients the area map / minimap (and the skybox) by the node 'north' under the location dummy
    '<model>a' (as in every official area) — gl36 has none ('AREA MAP ERROR: you should have a node named 'north'
    pointing north'). Rename gl36's hidden mesh 'promyki' (child of '<model>a', 0 faces) to 'north', put it at 0
    and turn it by 180 deg, in the model and in its Anim24h copy. Already right -> data unchanged."""
    m = mdb.Model(data)
    loc = [n for n in m.nodes if n.name.lower() == m.root.name.lower() + 'a']
    norths = [n for n in m.nodes if n.name.lower() == 'north']
    if norths and loc and norths[0].parent is loc[0]:
        # skeleton with its own 'north' (gl39: under a turned 'gl39a'): the same WORLD yaw as ours (180 deg), so
        # the area map rule of mapa_obszaru.py holds; gl36 never gets here (its 'north' is made below)
        return _north_world(data, m, norths[0], loc[0])
    d = bytearray(data)
    if norths:                                     # 2026-10-22 11:12 version: 'north' straight under the root
        assert rename(d, 'north', OLD_NORTH) >= 1
    nodes = [n for n in m.nodes if n.name == NORTH_DONOR and loc and n.parent is loc[0]]
    assert nodes, f'brak węzła {NORTH_DONOR} pod {m.root.name}a na dummy north'
    try:
        nodes += [n for n in m.parse_tree(BASE + struct.unpack_from('<I', data, BASE + 404)[0]) if n.name == NORTH_DONOR]
    except (struct.error, IndexError, ValueError):
        pass
    for n in nodes:
        (ko, kc), (do, _) = n.ctrl_keys, n.ctrl_data
        for i in range(kc):
            t, rows, ti, di, cols = struct.unpack_from('<IHHHB', d, ko + 12 * i)
            if rows == 0xFFFF:
                continue
            if t == C_POS and cols == 3:
                struct.pack_into('<3f', d, do + 4 * di, 0.0, 0.0, 0.0)
            elif t == C_ROT and cols == 4:
                struct.pack_into('<4f', d, do + 4 * di, *NORTH_YAW)
    assert rename(d, NORTH_DONOR, 'north') >= 1
    return bytes(d)


def _key(d, n, ctrl):
    """(data offset, columns) of the first key of a position / orientation controller of node n, or None"""
    (ko, kc), (do, _) = n.ctrl_keys, n.ctrl_data
    for i in range(kc):
        t, rows, ti, di, cols = struct.unpack_from('<IHHHB', d, ko + 12 * i)
        if t == ctrl and rows != 0xFFFF:
            return do + 4 * di, cols
    return None


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def _north_world(data, m, north, loc):
    """existing 'north' under the location dummy -> position 0, orientation = loc^-1 * NORTH_YAW (world yaw 180)"""
    kr = _key(data, loc, C_ROT)
    ql = struct.unpack_from('<4f', data, kr[0]) if kr and kr[1] == 4 else (0.0, 0.0, 0.0, 1.0)
    want = _qmul((-ql[0], -ql[1], -ql[2], ql[3]), NORTH_YAW)
    d = bytearray(data)
    kp, kq = _key(d, north, C_POS), _key(d, north, C_ROT)
    if kp and kp[1] == 3:
        struct.pack_into('<3f', d, kp[0], 0.0, 0.0, 0.0)
    if kq and kq[1] == 4:
        struct.pack_into('<4f', d, kq[0], *want)
    return bytes(d)


def transplant(new_name, walkmesh, meshes, base='gl36', day_night=None, res=None):
    """base: official area model used as the skeleton. gl36 (inn, 2 MB, 49 hosts, 10 lights switched off) keeps the
    adventure small — the module file must stay under 256 MiB (2^28: the engine cannot read resources past that
    offset, 'Cannot recover from errors, during module loading process. Error id: 3'). gl39 (24 MB) also works."""
    r = res or ResIndex()
    src = r.get(base, T_MDB)
    m = mdb.Model(src)
    d = bytearray(src)
    model_end = m.off_tex                       # absolute; data appended here, texture section after it
    tex = bytes(d[m.off_tex:m.off_tex + m.tex_size])
    d = d[:model_end]
    blob = bytearray()

    def rel(n):                                 # offset of blob position n, relative to model data
        return model_end + n - BASE

    hosts = [n for n in m.nodes if n.tname == 'trimesh' and n.parent is m.root and n.mesh['lightmapped']
             and n.mesh['daynight'] and n.mesh['render'] == 1 and not m.tex_strings(n)
             and n.min_lod == -1 and n.max_lod == -1]
    # opaque hosts (fourCC AUTO/OPQE, render list 8) first; TRSP tree meshes only when they run out
    hosts.sort(key=lambda n: (d[n.off + 164 + 424:n.off + 164 + 428] == b'TRSP', d[n.off + 164 + 404] != 0))
    assert len(hosts) >= len(meshes), f'{base}: tylko {len(hosts)} węzłów-gospodarzy na {len(meshes)} siatek'
    walk = [n for n in m.nodes if n.tname == 'aabb']
    assert len(walk) == 1 and walk[0].parent is m.root, 'model bazowy: jeden walkmesh pod korzeniem'
    used = set()
    shader_recs = []

    def put(n, mesh, kind):
        g = _geometry(mesh)
        nv, nf = len(mesh.verts), len(mesh.faces)
        off = {}
        for k, arr in (('verts', mesh.verts), ('normals', mesh.normals), ('uv0', mesh.uv0), ('uv1', mesh.uv1)):
            if arr is None:
                continue
            off[k] = len(blob)
            blob.extend(_normals_i16(arr) if k == 'normals' else np.asarray(arr, '<f4').tobytes())
        off['faces'] = len(blob)
        rec = np.zeros(nf, dtype=[('n', '<f4', 3), ('d', '<f4'), ('mat', '<u4'), ('idx', '<u4', 3)])
        rec['n'], rec['d'], rec['mat'], rec['idx'] = g['fn'], g['fd'], mesh.mats, mesh.faces
        blob.extend(rec.tobytes())
        end = len(blob)
        counts = {'verts': nv, 'normals': nv, 'uv0': nv, 'uv1': nv if mesh.uv1 is not None else 0, 'faces': nf}
        a = n.mesh['arrays_off']
        for i, k in enumerate(ARRAYS):
            p = off.get(k, off['uv0'] if k == 'unknown' else off['faces'])
            c = counts.get(k, 0)
            struct.pack_into('<3I', d, a + 4 + 12 * i, rel(p), c, c)
        struct.pack_into('<3I', d, a + 124, rel(end), 0, 0)
        struct.pack_into('<2I', d, a + 140, nv, nf)
        b = n.off + 164
        struct.pack_into('<6f', d, b + 16, *g['bmin'], *g['bmax'])
        struct.pack_into('<4f', d, b + 40, g['radius'], *g['avg'])
        struct.pack_into('<f', d, b + 60, g['area'])
        # gl36 'fade_krm_sciany' hosts (inn walls fading out in front of the camera) differ from plain hosts only by
        # +404 = 1, +460 = 1 and render list -1: cleared to the plain values (needed from ~35 meshes on, 2026-10-22)
        d[b + 404] = 0
        d[b + 460] = 0
        # diagnostic (2026-10-22) tex_mode: 'ours' | 'host_lm' (host's lightmap, our diffuse) | 'host_all'
        # (host's lightmap + diffuse untouched) | 'host_diffuse' (our lightmap, host's diffuse);
        # keep_fourcc: leave fourCC / render list / transparency hint as the host has them
        mode = getattr(mesh, 'tex_mode', 'ours') if kind == 'tri' else 'ours'
        write_lm = mode in ('ours', 'host_diffuse')
        write_diffuse = mode in ('ours', 'host_lm')
        keep = not write_lm
        shader = getattr(mesh, 'shader', None) if kind == 'tri' else None
        if shader:
            # shader mesh (water, 2026-10-22) like the l08_mod 'river' nodes: no texture / lightmap names, fourCC
            # AUTO, render list 8, +666 = 1 (shader), +668 reflection plane (n, d: n.p + d = 0), +760 -> record of
            # shader lines appended to the texture section below
            # swamp (2026-11-14, like gl25 woda_w_mesch01): texture names ['_shader_', material] and the node's own
            # lightmap as well (shader swamp_rtref reads 'texture lightmap Lightmap' = the node lightmap)
            names = list(getattr(mesh, 'shader_textures', None) or [])
            for i in range(4):
                _name(d, b + 148 + 64 * i, names[i] if i < len(names) else '')
            _name(d, b + 688, mesh.lightmap if names else '')
            # kanały gl04 (dirty_water_ref, 2026-11-24): fourCC TRUG, render list 14 -> mesh.fourcc / mesh.render_list
            d[b + 424:b + 428] = getattr(mesh, 'fourcc', b'AUTO')
            struct.pack_into('<I', d, b + 140, 0)
            struct.pack_into('<I', d, b + 416, getattr(mesh, 'render_list', 8))
            d[b + 666] = getattr(mesh, 'plane_flag', 1)   # 1 = woda z odbiciem; smugi/strugi/odblaski gl04: 0
            struct.pack_into('<4f', d, b + 668, *mesh.plane)
            shader_recs.append((b, shader))
            dn = getattr(mesh, 'day_night', None) or day_night
            if dn:
                _name(d, b + 465, dn, 200)
            struct.pack_into('<f', d, n.off + 140, float(np.linalg.norm(g['bmax'] - g['bmin']) / 2))
            _identity(d, n)
            used.add(n.off)
            return
        if kind == 'tri':
            if write_lm:
                _name(d, b + 148, mesh.lightmap)
            if write_diffuse:
                _name(d, b + 148 + 64, mesh.diffuse)
            if mode == 'ours':
                _name(d, b + 148 + 128, '')
                _name(d, b + 148 + 192, '')
            if getattr(mesh, 'fourcc', None):
                # własny fourCC / lista / podpowiedź przezroczystości (kanały gl04: śmieci na wodzie kan_woda_syfki =
                # tekstura 'woda' z alfą, TRUG, lista 14, +140 = 1)
                d[b + 424:b + 428] = mesh.fourcc
                struct.pack_into('<I', d, b + 140, getattr(mesh, 'transparency_hint', 0))
                struct.pack_into('<I', d, b + 416, getattr(mesh, 'render_list', 8))
            elif getattr(mesh, 'transparent', False):
                # alpha-blended decal (road ribbons, drogi.py) like the gl09 cobweb / root decals: TRSP, list 15
                d[b + 424:b + 428] = b'TRSP'
                struct.pack_into('<I', d, b + 140, 0)
                struct.pack_into('<I', d, b + 416, 15)
            elif not getattr(mesh, 'keep_fourcc', False):
                d[b + 424:b + 428] = b'OPQE'        # opaque (the trn_ textures carry blend alpha)
                struct.pack_into('<I', d, b + 140, 0)   # transparency hint off (some hosts are tree meshes)
                struct.pack_into('<I', d, b + 416, 8)   # default render list: 8 = opaque (TRSP hosts have 15)
        struct.pack_into('<f', d, n.off + 140, float(np.linalg.norm(g['bmax'] - g['bmin']) / 2))   # node radius
        if not keep:
            _name(d, b + 688, mesh.lightmap)
        dn = getattr(mesh, 'day_night', None) or day_night
        if dn and not keep:
            _name(d, b + 465, dn, 200)
        _identity(d, n)
        used.add(n.off)

    put(walk[0], walkmesh, 'walk')
    for n, mesh in zip(hosts, meshes):
        put(n, mesh, 'tri')
    hidden = 0
    for n in m.nodes:
        if n.off in used or not n.mesh:
            continue
        _hide(d, n.mesh['arrays_off'], n.off + 164 if n.tname == 'trimesh' else None)
        hidden += 1
        if n.tname == 'texpaint':
            for c in m.render_copies(n):       # trimesh copies inside the texture section (offsets in `tex`)
                t = bytearray(tex)
                _hide(t, c.mesh['arrays_off'] - m.off_tex, c.off - m.off_tex + 164)
                tex = bytes(t)
                hidden += 1
    # shader records: u32 line count, u32 offset of the first line (both relative to the texture section), then the
    # lines as the game writes them (' shader water_running \r\n\0' ...)
    for b, lines in shader_recs:
        o = len(tex)
        tex = tex + struct.pack('<2I', len(lines), o + 8) + b''.join(b' ' + l.encode('latin1') + b' \r\n\0' for l in lines)
        struct.pack_into('<I', d, b + 760, o)
    lights = _lights_off(d, m.nodes)
    try:
        anim = m.parse_tree(BASE + struct.unpack_from('<I', src, BASE + 404)[0])
        lights += _lights_off(d, anim)
    except (struct.error, IndexError, ValueError):
        pass                                    # skeleton without Anim24h (gl39)
    # model bounding box (+528 after the file header: lo, hi, centre, radius) = OUR geometry, not the skeleton's:
    # the engine sizes the area's spatial grid from it — with gl36's 28 x 26 m box, triggers ~200 m from the
    # centre of a 512 m map were never detected (return transitions dead, 2026-10-22)
    # The 10 floats sit at +196 of the Anim24h header, which follows the 332-byte model header (gl36: name 'Anim24h' at
    # +340). A skeleton without Anim24h (gl39: the root node starts right at +332) has its ROOT NODE there: writing
    # the box broke the node's child pointers (struct.error / corrupt model, 2026-11-21) -> only with Anim24h.
    if bytes(src[BASE + 340:BASE + 344]) == b'Anim' and struct.unpack_from('<I', src, 104)[0] >= 528 + 40:
        allv = np.concatenate([np.asarray(m_.verts, np.float64) for m_ in [walkmesh] + list(meshes)])
        lo, hi = allv.min(0), allv.max(0)
        cen = (lo + hi) / 2
        struct.pack_into('<10f', d, BASE + 528, *lo, *hi, *cen, float(np.linalg.norm(allv - cen, axis=1).max()))
    d += blob
    off_tex_rel = len(d) - BASE
    struct.pack_into('<I', d, 16, off_tex_rel + len(tex) + 12)
    struct.pack_into('<2I', d, 24, off_tex_rel, len(tex))
    d += tex
    hits = rename(d, m.name, new_name)
    out = add_north(bytes(d))
    # read back
    m2 = mdb.Model(out)
    by_off = {n.off: n for n in m2.nodes}
    for n, mesh in [(walk[0], walkmesh)] + list(zip(hosts, meshes)):
        n2 = by_off[n.off]
        assert np.array_equal(np.array(m2.vertices(n2), np.float32), np.asarray(mesh.verts, np.float32)), n.name
        assert np.array_equal(np.array(m2.faces(n2)), np.asarray(mesh.faces)), n.name
    return out, dict(base=base, hosts=len(meshes), hidden=hidden, renamed=hits, lights=lights)
