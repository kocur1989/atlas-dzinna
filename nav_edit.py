"""Navigation drawn or edited by hand (Blender) -> the .wob navigation the engine needs, plus the checks and
repairs the add-on offers. Pure numpy (runs inside Blender and in the system Python).

  nav_from_mesh  any triangle/polygon mesh + per-face room hints -> nav_v, nav_f, adj, flags, table, rooms
  problems       border edges that act as walls (seams), separate pieces, small holes, non-manifold edges
  fill_holes     triangles closing small holes that have nothing standing in them"""
import hashlib, math
import numpy as np
import navmesh, wob as wobmod

ROOM_CELL = 16.0          # new rooms: connected new faces split by a grid of this size (m)
MAX_ROOMS = 1024          # the .wob room table has 1024 slots


def signature(verts, faces, rooms):
    """Hash of a navigation (positions to 1 mm) - tells whether the Blender copy was edited."""
    h = hashlib.sha1()
    h.update(np.round(np.asarray(verts, dtype=np.float64), 3).tobytes())
    h.update(np.asarray(faces, dtype=np.int64).tobytes())
    h.update(np.asarray(rooms, dtype=np.int64).tobytes())
    return h.hexdigest()


def _components(faces, adj, members=None):
    """connected pieces (through shared edges) of the given faces -> list of face lists"""
    members = set(range(len(faces))) if members is None else set(members)
    seen, out = set(), []
    for s in sorted(members):
        if s in seen:
            continue
        part, stack = [s], [s]
        seen.add(s)
        while stack:
            i = stack.pop()
            for j in adj[3 * i:3 * i + 3]:
                if j >= 0 and j in members and j not in seen:
                    seen.add(j)
                    part.append(j)
                    stack.append(j)
        out.append(part)
    return out


def nav_from_mesh(verts, faces, room_hint=None, flag_hint=None, flag2_hint=None, old_rooms=None, keep_steep=False):
    """verts (n,3) world, faces [(a, b, c)] triangles. room_hint: room id per face or -1 (new face).
    Faces are turned counter-clockwise (seen from above), flat or vertical ones dropped, unused vertices removed.
    New faces get new rooms (connected pieces split by ROOM_CELL); every room ends up as ONE connected piece
    (the engine's path search assumes it). -> (nav_v, nav_f, adj, flags, table, rooms, notes)"""
    V = np.asarray(verts, dtype=np.float64)
    F = np.asarray(faces, dtype=np.int64).reshape(-1, 3)
    m = len(F)
    rh = np.full(m, -1, dtype=np.int64) if room_hint is None else np.asarray(room_hint, dtype=np.int64).copy()
    f1 = np.ones(m, dtype=np.int64) if flag_hint is None else np.asarray(flag_hint, dtype=np.int64).copy()
    f2 = np.ones(m, dtype=np.int64) if flag2_hint is None else np.asarray(flag2_hint, dtype=np.int64).copy()
    notes = []
    t = V[F]
    cr = (t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 1, 1] - t[:, 0, 1]) * (t[:, 2, 0] - t[:, 0, 0])
    n3 = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    ok = (np.abs(cr) > 1e-6) & (np.abs(cr) > 0.05 * n3)        # not vertical (slope below ~87 deg)
    if keep_steep:                                             # the game's own nav may hold such faces: keep them
        ok = np.abs(cr) > 1e-12
    if (~ok).sum():
        notes.append(f'pominięte trójkąty pionowe / zerowe: {int((~ok).sum())}')
    flip = cr < 0
    F = F.copy()
    F[flip] = F[flip][:, [0, 2, 1]]
    F, rh, f1, f2 = F[ok], rh[ok], f1[ok], f2[ok]
    # drop exact duplicates
    key = {}
    keep = []
    for i, f in enumerate(F):
        k = tuple(sorted(f.tolist()))
        if k in key:
            continue
        key[k] = i
        keep.append(i)
    if len(keep) < len(F):
        notes.append(f'pominięte zdublowane trójkąty: {len(F) - len(keep)}')
    F, rh, f1, f2 = F[keep], rh[keep], f1[keep], f2[keep]
    used = np.unique(F)
    remap = -np.ones(len(V), dtype=np.int64)
    remap[used] = np.arange(len(used))
    V = V[used]
    F = remap[F]
    faces_l = [tuple(int(x) for x in f) for f in F]
    adj = navmesh.adjacency(faces_l)
    # new faces -> new rooms
    rid = int(rh.max()) + 1 if (rh >= 0).any() else 0
    new = np.where(rh < 0)[0]
    if len(new):
        for part in _components(faces_l, adj, new):
            cells = {}
            for i in part:
                c = V[F[i]].mean(axis=0)
                k = (int(c[0] // ROOM_CELL), int(c[1] // ROOM_CELL))
                if k not in cells:
                    cells[k] = rid
                    rid += 1
                rh[i] = cells[k]
        notes.append(f'nowe trójkąty: {len(new)} -> nowe pokoje')
    # every room one connected piece
    started = set()
    for r in sorted(set(rh.tolist())):
        members = np.where(rh == r)[0]
        parts = _components(faces_l, adj, members)
        parts.sort(key=len, reverse=True)
        for part in parts[1:]:
            rh[part] = rid
            rid += 1
    rooms_used = sorted(set(rh.tolist()))
    if rooms_used and max(rooms_used) >= MAX_ROOMS:
        # renumber compactly (keeps the ids that fit, packs the rest into free slots)
        free = [k for k in range(MAX_ROOMS) if k not in set(r for r in rooms_used if r < MAX_ROOMS)]
        over = [r for r in rooms_used if r >= MAX_ROOMS]
        if len(over) > len(free):
            raise ValueError(f'za dużo pokojów nawigacji: {len(rooms_used)} (gra przyjmuje {MAX_ROOMS}) — '
                             'połącz drobne kawałki albo usuń zbędne wysepki')
        mp = dict(zip(over, free))
        rh = np.array([mp.get(int(r), int(r)) for r in rh])
    flags = bytearray(int(x) & 0xFF for x in f2)
    nav_f = []
    for f, r, fl in zip(F, rh, f1):
        n, d = wobmod.plane(V[f[0]].tolist(), V[f[1]].tolist(), V[f[2]].tolist())
        nav_f.append([int(f[0]), int(f[1]), int(f[2]), int(r), int(fl), d, n[0], n[1], n[2]])
    nav_v = [[float(x) for x in p] for p in V]
    adj, flags, table, rooms = navmesh.rebuild(nav_v, [f[:3] for f in nav_f], [f[3] for f in nav_f], old_rooms, flags)
    return nav_v, nav_f, adj, flags, table, rooms, notes


def _grid(tris, cell=4.0):
    g = {}
    lo, hi = tris[:, :, :2].min(axis=1), tris[:, :, :2].max(axis=1)
    for t in range(len(tris)):
        for gx in range(int(lo[t, 0] // cell), int(hi[t, 0] // cell) + 1):
            for gy in range(int(lo[t, 1] // cell), int(hi[t, 1] // cell) + 1):
                g.setdefault((gx, gy), []).append(t)
    return g


def _covers(q, tris, max_dz):
    if not len(tris):
        return False
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    v0, v1, v2 = b[:, :2] - a[:, :2], c[:, :2] - a[:, :2], q[:2] - a[:, :2]
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    okd = np.abs(den) > 1e-12
    den = np.where(okd, den, 1.0)
    l1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
    l2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
    ins = okd & (l1 >= -1e-6) & (l2 >= -1e-6) & (l1 + l2 <= 1 + 1e-6)
    if not ins.any():
        return False
    z = a[:, 2] + l1 * (b[:, 2] - a[:, 2]) + l2 * (c[:, 2] - a[:, 2])
    return bool((ins & (np.abs(z - q[2]) <= max_dz)).any())


def problems(verts, faces, seam_probe=0.25, hole_area=2.0):
    """What makes a character stop where the ground goes on.
    -> dict: seams [edge (a, b)], nonmanifold [edge], islands [[faces]] (all pieces but the largest),
       holes [(loop, area)] up to hole_area m2, pieces (count)"""
    V = np.asarray(verts, dtype=np.float64)
    F = [tuple(int(x) for x in f) for f in faces]
    T = V[np.array(F)] if F else np.zeros((0, 3, 3))
    adj = navmesh.adjacency(F)
    cnt = {}
    for f in F:
        for k in range(3):
            e = (min(f[k], f[(k + 1) % 3]), max(f[k], f[(k + 1) % 3]))
            cnt[e] = cnt.get(e, 0) + 1
    nonman = [e for e, c in cnt.items() if c > 2]
    g = _grid(T) if len(T) else {}
    seams = []
    for i, f in enumerate(F):
        for k in range(3):
            if adj[3 * i + k] >= 0:
                continue
            a, b = V[f[k]], V[f[(k + 1) % 3]]
            ed = b - a
            out = np.array([ed[1], -ed[0], 0.0])
            ln = np.linalg.norm(out)
            if ln < 1e-6:
                continue
            q = (a + b) / 2 + out / ln * seam_probe
            near = [t for t in g.get((int(q[0] // 4.0), int(q[1] // 4.0)), ()) if t != i]
            if near and _covers(q, T[near], 0.5):
                seams.append((f[k], f[(k + 1) % 3]))
    parts = _components(F, adj)
    parts.sort(key=len, reverse=True)
    hs = [(loop, a) for loop, a, _ in navmesh.holes(V.tolist(), F) if a <= hole_area]
    return {'seams': seams, 'nonmanifold': nonman, 'islands': parts[1:], 'holes': hs, 'pieces': len(parts)}


def fill_holes(verts, faces, walls=None, visible=None, allow=None, max_area=2.0, max_radius=3.0):
    """Triangles that close small holes (<= max_area m2, all corners within max_radius of the middle) with no
    collision wall crossing them and nothing visible sticking up in them. allow(loop) -> bool can veto a hole
    (e.g. holes of the original navigation).
    -> list of ([(a, b, c) counter-clockwise], index of a face bordering the hole) per closed hole"""
    from area_patch import _Grid, _crosses_wall, _covered
    V = np.asarray(verts, dtype=np.float64)
    F = [tuple(int(x) for x in f) for f in faces]
    walls = np.zeros((0, 3, 3)) if walls is None else walls
    visible = np.zeros((0, 3, 3)) if visible is None else visible
    wg, vg = _Grid(walls, 4.0), _Grid(visible, 4.0)
    out = []
    for loop, area, owner in navmesh.holes(V.tolist(), F):
        if area > max_area or (allow and not allow(loop)):
            continue
        poly = loop[::-1]
        P = V[poly]
        c = P.mean(axis=0)
        if np.max(np.hypot(P[:, 0] - c[0], P[:, 1] - c[1])) > max_radius:
            continue
        tris = navmesh.ear_clip([p[:2] for p in P])
        if not tris:
            continue
        T = np.array([P[list(t)] for t in tris])
        near = walls[wg.near(c, extra=max_radius)] if len(walls) else walls
        if len(near) and any(_crosses_wall(t[a], t[b], near, end=0.05) for t in T for a, b in ((0, 1), (1, 2), (2, 0))):
            continue
        if len(near) and any(_covered(q, T, 2.0) for wt in near for q in list(wt) + [wt.mean(axis=0)] if q[2] > c[2] - 0.5):
            continue
        vn = visible[vg.near(c, extra=max_radius)] if len(visible) else visible
        if any(t[:, 2].max() > c[2] + 0.5 and t[:, 2].min() < c[2] + 1.8 and _covered(t.mean(axis=0), T, 3.0) for t in vn):
            continue
        out.append(([(poly[t[0]], poly[t[1]], poly[t[2]]) for t in tris], owner))
    return out
