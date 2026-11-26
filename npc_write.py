"""Write a new character model (cm_<x>.mdb) on the skeleton of an official one (npc.py has the format notes).

The official model is copied whole (skeleton, physics bones, everything not understood). For every part given:
  - an existing mesh node of that name gets new arrays appended after the model data (the texture section moves
    back; its contents are relative to its own start), bbox / radius / average / area rewritten,
  - a new name becomes a clone of the first skin node of the base (header + body + mesh header, controllers shared
    with the template, so its position is the template's) hung under the root,
  - skins get their bone list (inverse bind = inverse(bone world) @ skin world of the base's rest pose) appended to
    the texture section,
  - texture names that differ from the node's shader lines -> a new shader record appended to the texture section.
Mesh nodes not given are emptied (0 vertices / faces, render 0).
Part = dict(name, kind 'skin' | 'trimesh', verts (n,3) model space, normals (n,3), tangents / binormals (n,3) or
None, uv (n,2) game convention, faces (m,3), bones [names] + slots (n,4) int (-1 none) + weights (n,4) for skins,
tex / normalmap names or None = keep).
usage: from npc_write import build"""
import os, re, struct, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdb, npc
from mdb_transplant import rename, _hide
from mdb_write import _name

BASE = 32
ARRAYS = ['verts', 'normals', 'tangents', 'binormals', 'uv0', 'uv1', 'uv2', 'uv3', 'unknown', 'faces']
MAX_BONES = 35                      # most bones of any skin node in the game
SKIN_NODE = 164 + 780 + 160 + 24    # header + trimesh body + skin extra + mesh arrays header + 2 skin arraydefs
FLAT_NORMAL = 'zw_plaski_n'         # flat normal map for new meshes without one (installed with the character)


def flat_normal():
    """RGBA of FLAT_NORMAL: the game's normal maps are plain RGB tangent space, alpha = low specular"""
    a = np.empty((64, 64, 4), np.uint8)
    a[...] = (128, 128, 255, 16)
    return a


def _i16(a):
    return np.clip(np.round(np.asarray(a, float) * npc.UNIT), -32767, 32767).astype('<i2')


def tangents(verts, normals, uv, faces):
    """per-vertex T = dP/du, B = dP/dv (game uv) summed over the vertex's triangles, T made orthogonal to N, B to
    N (as the game's own meshes: T.dP/du ~ 1, B.dP/dv ~ 1); vertices are already split at uv seams"""
    v, uv, f = np.asarray(verts, float), np.asarray(uv, float), np.asarray(faces, np.int64)
    a, b, c = f[:, 0], f[:, 1], f[:, 2]
    e1, e2 = v[b] - v[a], v[c] - v[a]
    d1, d2 = uv[b] - uv[a], uv[c] - uv[a]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    ok = np.abs(det) > 1e-12
    r = np.where(ok, 1.0 / np.where(ok, det, 1), 0)[:, None]
    su = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * r
    sv = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) * r
    T, B = np.zeros_like(v), np.zeros_like(v)
    for k in (a, b, c):
        np.add.at(T, k, su)
        np.add.at(B, k, sv)
    N = np.asarray(normals, float)
    T -= N * (T * N).sum(1)[:, None]
    B -= N * (B * N).sum(1)[:, None]
    for X, fallback in ((T, np.cross(N, [0.0, 0.0, 1.0])), (B, None)):
        ln = np.linalg.norm(X, axis=1)
        bad = ln < 1e-9
        X /= np.where(bad, 1, ln)[:, None]
        if bad.any():
            X[bad] = fallback[bad] if fallback is not None else np.cross(N[bad], T[bad])
    return T, B


def _faces(v, f, mats):
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    cr = np.cross(b - a, c - a)
    ln = np.linalg.norm(cr, axis=1)
    n = cr / np.where(ln > 0, ln, 1)[:, None]
    rec = np.zeros(len(f), dtype=[('n', '<f4', 3), ('d', '<f4'), ('mat', '<u4'), ('idx', '<u4', 3)])
    rec['n'], rec['d'], rec['mat'], rec['idx'] = n, -(n * a).sum(1), mats, f
    return rec, float(ln.sum() / 2)


def _shader_lines(old, tex, normalmap):
    out, changed = [], False
    for line in old:
        p = line.split()
        if len(p) == 3 and p[1] == 'tex' and tex and p[2] != tex:
            line, changed = f'{p[0]} {p[1]} {tex}', True
        elif len(p) == 3 and p[1] == 'normalmap' and normalmap and p[2] != normalmap:
            line, changed = f'{p[0]} {p[1]} {normalmap}', True
        out.append(line)
    return out, changed


def build(base_data, new_name, parts, base_name=None):
    c = npc.Character(base_data, base_name)
    m = c.m
    src = base_data
    model_end = m.off_tex
    d = bytearray(src[:model_end])
    tex = bytearray(src[m.off_tex:m.off_tex + m.tex_size])
    blob = bytearray()
    report = []

    def rel(p):
        return model_end + p - BASE

    def tex_add(b):
        o = len(tex)
        tex.extend(b)
        return o

    nodes = {n.name: n for n in m.nodes if n.mesh and n.mesh['kind'] == 'trimesh'}
    template = next(n for n in m.nodes if n.type == mdb.T_SKIN)
    root = m.root
    next_number = max(b.number for b in c.bones) + 1
    new_children = []
    used = set()
    all_v = []

    for part in parts:
        name, kind = part['name'], part['kind']
        n = nodes.get(name)
        if n is not None and n.off in used:
            raise ValueError(f'część {name} podana dwa razy')
        if n is not None and (n.type == mdb.T_SKIN) != (kind == 'skin'):
            raise ValueError(f'{name}: w modelu bazowym to {n.tname}, nie {kind}')
        if n is None:
            if kind != 'skin':
                raise ValueError(f'{name}: nowe sztywne siatki nieobsługiwane — dodaj ją jako skórę (wagi na kości)')
            # clone the template skin node into the blob
            p0 = len(blob)
            blob.extend(src[template.off:template.off + SKIN_NODE])
            node_abs = model_end + p0               # absolute offset in the output
            _name(blob, p0 + 32, name)
            struct.pack_into('<I', blob, p0 + 28, next_number)
            struct.pack_into('<3I', blob, p0 + 104, 0, 0, 0)
            struct.pack_into('<I', blob, p0 + 164 + 8, rel(p0 + 164 + 780))
            new_children.append(node_abs - BASE)
            # own shader record: plain 'skin_n' (the template's may carry its AO / env maps)
            assert part.get('tex'), f'{name}: nowa siatka potrzebuje tekstury (obraz w materiale)'
            shader = part.get('shader') or ['shader skin_n', f'texture tex {part["tex"]}',
                                            f'bumpmap normalmap {part.get("normalmap") or FLAT_NORMAL}']
            info = dict(off=None, blob=p0, number=next_number, world=c.by_number[template.number].world,
                        shader=shader, force_shader=True, arrays=p0 + 164 + 780, tname='skin')
            next_number += 1
            report.append(f'{name}: nowa skóra (klon {template.name})')
        else:
            used.add(n.off)
            # part['shader'] replaces the node's shader lines (e.g. drop an AO map that belonged to the old texture)
            info = dict(off=n.off, blob=None, number=n.number, world=c.by_number[n.number].world,
                        shader=part.get('shader') or m.tex_strings(n), force_shader=bool(part.get('shader')),
                        arrays=n.mesh['arrays_off'], tname=n.tname)

        # buffer and offsets of this node's fields
        if info['off'] is not None:
            buf, nb_off, arr = d, info['off'], info['arrays']
        else:
            buf, nb_off, arr = blob, info['blob'], info['arrays']
        b = nb_off + 164
        W = info['world']
        inv = np.linalg.inv(W)
        V = np.asarray(part['verts'], float)
        all_v.append(V)
        lv = V @ inv[:3, :3].T + inv[:3, 3]
        rot = inv[:3, :3]
        nv, F = len(lv), np.asarray(part['faces'], np.int64)
        nf = len(F)
        assert nv and nf and F.max() < nv, f'{name}: pusta siatka albo złe indeksy'
        assert nv < 65536, f'{name}: za dużo wierzchołków ({nv})'
        off = {}
        off['verts'] = len(blob); blob.extend(lv.astype('<f4').tobytes())
        off['normals'] = len(blob); blob.extend(_i16(np.asarray(part['normals']) @ rot.T).tobytes())
        uvs = part.get('uvs') or [part['uv']]
        assert 1 <= len(uvs) <= 2 and all(len(u) == nv for u in uvs), f'{name}: złe mapy UV'
        for k, u in enumerate(uvs):
            off[f'uv{k}'] = len(blob)
            blob.extend(np.asarray(u, '<f4').tobytes())
        has_tb = part.get('tangents') is not None and part.get('binormals') is not None
        off['tangents'] = len(blob)
        if has_tb:
            blob.extend(_i16(np.asarray(part['tangents']) @ rot.T).tobytes())
            off['binormals'] = len(blob)
            blob.extend(_i16(np.asarray(part['binormals']) @ rot.T).tobytes())
        if kind == 'skin':
            bones = list(part['bones'])
            slots = np.asarray(part['slots'], np.int64)
            weights = np.asarray(part['weights'], float)
            used_b = sorted({int(s) for s in slots[weights > 0].ravel() if s >= 0})
            assert len(used_b) <= MAX_BONES, f'{name}: {len(used_b)} kości, gra obsługuje najwyżej {MAX_BONES} na siatkę'
            remap = {k: i for i, k in enumerate(used_b)}
            sl = np.full(slots.shape, 255, np.uint8)
            wt = np.zeros(weights.shape, np.float32)
            for j in range(4):
                for i in range(nv):
                    s = int(slots[i, j])
                    if s >= 0 and weights[i, j] > 0:
                        sl[i, j] = remap[s]
                        wt[i, j] = weights[i, j]
            tot = wt.sum(1)
            assert (tot > 0).all(), f'{name}: {int((tot <= 0).sum())} wierzchołków bez wagi'
            wt /= tot[:, None]
            off['weights'] = len(blob); blob.extend(wt.astype('<f4').tobytes())
            off['slots'] = len(blob); blob.extend(sl.tobytes())
            rec = bytearray()
            for k in used_b:
                bn = c.by_name.get(bones[k])
                assert bn is not None, f'{name}: kość {bones[k]} nie istnieje w szkielecie'
                S = np.linalg.inv(bn.world) @ W
                q = npc.mat_quat(S[:3, :3])
                r = bytearray(96)
                struct.pack_into('<I', r, 0, bn.number)
                _name(r, 4, bn.name)
                struct.pack_into('<7f', r, 68, *S[:3, 3], *q)
                rec += r
            lo = tex_add(rec)
            struct.pack_into('<3I', buf, b + npc.SKIN_BONES, lo, len(used_b), len(used_b))
        off['faces'] = len(blob)
        mats = np.zeros(nf, np.uint32)
        frec, area = _faces(lv, F, mats)
        blob.extend(frec.tobytes())
        end = len(blob)
        counts = {'verts': nv, 'normals': nv, 'uv0': nv, 'uv1': nv if len(uvs) > 1 else 0,
                  'tangents': nv if has_tb else 0,
                  'binormals': nv if has_tb else 0, 'faces': nf}
        for i, k in enumerate(ARRAYS):
            p = off.get(k, off['uv0'] if k == 'unknown' else off['tangents'])
            cnt = counts.get(k, 0)
            struct.pack_into('<3I', buf, arr + 4 + 12 * i, rel(p), cnt, cnt)
        struct.pack_into('<3I', buf, arr + 124, rel(end), 0, 0)
        struct.pack_into('<2I', buf, arr + 140, nv, nf)
        if kind == 'skin':
            struct.pack_into('<3I', buf, b + npc.SKIN_WEIGHTS, rel(off['weights']), 4 * nv, 4 * nv)
            struct.pack_into('<3I', buf, b + npc.SKIN_SLOTS, rel(off['slots']), 4 * nv, 4 * nv)
        avg = lv.mean(0)
        struct.pack_into('<6f', buf, b + 16, *lv.min(0), *lv.max(0))
        struct.pack_into('<4f', buf, b + 40, float(np.linalg.norm(lv - avg, axis=1).max()), *avg)
        struct.pack_into('<f', buf, b + 60, area)
        # node +140 is NOT a radius in character models (the node's height or 0): left as in the base / template.
        # render flag (+136) too: the 'shadowbone' shadow proxies have 0 — forcing 1 drew them as black blobs
        # through the clothes (in-game test 2026-10-23)
        lines, changed = _shader_lines(info['shader'], part.get('tex'), part.get('normalmap'))
        if part.get('legacy_tex'):
            # the OLD material (2026-11-18, Vereena's hair): no shader lines, the diffuse in the node's texture slot
            # 0 - as Triss's own hair part (FUR_..., 'cr_triss2_f1'); the game draws it alpha-tested with depth,
            # while transparency_2ps let the head behind show through dark hair
            lines, changed = [], True
            buf[b + 148:b + 148 + 256] = part['legacy_tex'].encode('latin1')[:63].ljust(64, b'\0') + bytes(192)
        if changed or info.get('force_shader'):
            o = len(tex)
            tex.extend(struct.pack('<2I', len(lines), o + 8) + b''.join(b' ' + l.encode('latin1') + b' \r\n\0' for l in lines))
            struct.pack_into('<I', buf, b + 760, o)
        report.append(f'{name}: {nv} w., {nf} tr.' + (f', {len(used_b)} kości' if kind == 'skin' else ''))

    hidden = []
    for nm, n in nodes.items():
        if n.off in used or not n.mesh['verts'][1]:
            continue
        _hide(d, n.mesh['arrays_off'], n.off + 164)
        hidden.append(nm)
    if new_children:
        ch_off, ch_cnt = m.arr(root.off + 104)
        old = [struct.unpack_from('<I', src, ch_off + 4 * i)[0] for i in range(ch_cnt)]
        p = len(blob)
        blob.extend(struct.pack(f'<{len(old) + len(new_children)}I', *old, *new_children))
        struct.pack_into('<3I', d, root.off + 104, rel(p), len(old) + len(new_children), len(old) + len(new_children))
    # model bounds (+528 in the 240 B block after the 332 B model header: lo, hi, centre, radius). The game's own
    # values are not the mesh bbox (larger box, low centre, z ~0.62 for humans) and recomputing them made black
    # patches in game (2026-10-23): keep them, only grow lo / hi / radius when the new geometry sticks out.
    # cm_geralt has no such block (its root node follows the header at 332)
    if all_v and root.off - BASE >= 572:
        V = np.concatenate(all_v)
        blk = np.array(struct.unpack_from('<10f', d, BASE + 528), float)
        lo, hi, cen, rad = np.minimum(blk[:3], V.min(0)), np.maximum(blk[3:6], V.max(0)), blk[6:9], blk[9]
        rad = max(rad, float(np.linalg.norm(V - cen, axis=1).max()))
        struct.pack_into('<10f', d, BASE + 528, *lo, *hi, *cen, rad)
    d += blob
    off_tex_rel = len(d) - BASE
    struct.pack_into('<I', d, 16, off_tex_rel + len(tex) + 12)
    struct.pack_into('<2I', d, 24, off_tex_rel, len(tex))
    d += tex
    if new_name and new_name != m.name:
        rename(d, m.name, new_name)
    out = bytes(d)
    # read back
    c2 = npc.Character(out)
    got = {p.name: p for p in c2.parts}
    for part in parts:
        p2 = got.get(part['name'])
        assert p2 is not None, f'{part["name"]}: brak po zapisie'
        v2, _ = c2.rest_vertices(p2)
        err = np.abs(v2 - np.asarray(part['verts'])).max()
        assert err < 1e-3, f'{part["name"]}: odczyt różni się o {err:.4f} m'
    if hidden:
        report.append(f'ukryte (brak w scenie): {", ".join(hidden)}')
    return out, report


def parts_of(c, which=None):
    """parts of an official Character in the build() format (round-trip tests, keeping untouched meshes)"""
    out = []
    for p in c.parts:
        if which and p.name not in which:
            continue
        v, nrm = c.rest_vertices(p)
        W = p.bone.world
        rot = W[:3, :3]
        part = dict(name=p.name, kind=p.kind, verts=v, uvs=p.uvs[:2] if p.uvs else [np.zeros((len(v), 2))],
                    faces=p.faces, normals=(p.normals if p.normals is not None else np.zeros_like(v)) @ rot.T,
                    tangents=None if p.tangents is None else p.tangents @ rot.T,
                    binormals=None if p.binormals is None else p.binormals @ rot.T)
        if p.kind == 'skin':
            part['bones'] = [nm for _, nm, _ in p.bone_list]
            part['slots'] = np.where(p.slots == 255, -1, p.slots.astype(np.int64))
            part['weights'] = p.weights
        out.append(part)
    return out


if __name__ == '__main__':
    # round trip: rebuild every mesh of an official model from its own data
    from w1res import ResIndex
    r = ResIndex()
    name = sys.argv[1] if len(sys.argv) > 1 else 'cm_guard1'
    c = npc.load(r, name)
    out, rep = build(c.data, sys.argv[2] if len(sys.argv) > 2 else None, parts_of(c), c.name)
    print('\n'.join(rep))
    c2 = npc.Character(out)
    for p, p2 in zip(c.parts, c2.parts):
        assert p.name == p2.name
        dn = np.abs(p.normals - p2.normals).max()
        dv = np.abs(p.verts - p2.verts).max()
        dt = 0 if p.tangents is None else np.abs(p.tangents - p2.tangents).max()
        dw = np.abs(p.weights - p2.weights).max() if p.kind == 'skin' else 0
        if max(dn, dv, dt, dw) > 1e-4:
            print('  DIFF', p.name, dv, dn, dt, dw)
    print(f'{len(c.data)} -> {len(out)} B')
    if len(sys.argv) > 3:
        open(sys.argv[3], 'wb').write(out)
