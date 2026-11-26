"""Rebuild the navigation part of a .wob (adjacency, rooms, room connections) from nav geometry + per-face room ids.
Used after the navigation mesh was edited (new faces filling holes). Fields that cannot be derived exactly are
kept from the original where the room / connection still exists:
  room.a  (representative face), connection k (path search budget ~0.46 x area of both rooms), extra 16 bytes.
usage: navmesh.py --check   (rebuild every game .wob from its own geometry and compare with the engine's data)"""
import math, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wob as wobmod
from wob import Room, Conn

BORDER = -3


def adjacency(faces):
    """faces: [(a, b, c)] -> flat list of 3 neighbours per face (edge k = verts k, k+1)."""
    edges = {}
    for i, f in enumerate(faces):
        for k in range(3):
            a, b = f[k], f[(k + 1) % 3]
            edges.setdefault((min(a, b), max(a, b)), []).append((i, k))
    adj = [BORDER] * (3 * len(faces))
    for lst in edges.values():
        if len(lst) == 2:
            (i, ki), (j, kj) = lst
            adj[3 * i + ki] = j
            adj[3 * j + kj] = i
    return adj


def _chains(edges):
    """Directed edges [(u, v)] -> list of vertex polylines (each edge used once)."""
    nxt = {}
    for u, v in edges:
        nxt.setdefault(u, []).append(v)
    starts = set(nxt) - {v for _, v in edges}
    out = []
    used = set()
    def walk(u):
        line = [u]
        while u in nxt:
            cand = [v for v in nxt[u] if (u, v) not in used]
            if not cand:
                break
            v = cand[0]
            used.add((u, v))
            line.append(v)
            u = v
        return line
    for s in sorted(starts):
        out.append(walk(s))
    for u, v in edges:                     # closed loops
        if (u, v) not in used:
            out.append(walk(u))
    return [l for l in out if len(l) > 1]


def polyline_mid(pts):
    """Point at half the XY length of the polyline."""
    seg = [math.dist(pts[i][:2], pts[i + 1][:2]) for i in range(len(pts) - 1)]
    half = sum(seg) / 2
    for i, s in enumerate(seg):
        if half <= s or i == len(seg) - 1:
            t = half / s if s > 0 else 0
            return [pts[i][k] + (pts[i + 1][k] - pts[i][k]) * t for k in range(3)], sum(seg)
        half -= s


def rebuild(verts, faces, room_of, old_rooms=None, flags=None):
    """verts [(x,y,z)], faces [(a,b,c)], room_of [room id per face]. old_rooms: previous Room list (keeps a/k/extra).
    -> (adj, flags, table, rooms)"""
    adj = adjacency(faces)
    old = {rm.id: rm for rm in (old_rooms or [])}
    by_room = {}
    for i, rid in enumerate(room_of):
        by_room.setdefault(rid, []).append(i)
    area = {}
    for rid, fl in by_room.items():
        s = 0.0
        for i in fl:
            a, b, c = (verts[v] for v in faces[i])
            ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
            s += 0.5 * math.sqrt((uy * vz - uz * vy) ** 2 + (uz * vx - ux * vz) ** 2 + (ux * vy - uy * vx) ** 2)
        area[rid] = s
    rooms = []
    for rid in sorted(by_room):
        fl = by_room[rid]
        xs = [verts[v][0] for i in fl for v in faces[i]]
        ys = [verts[v][1] for i in fl for v in faces[i]]
        bbox = [min(xs), min(ys), 0.0, max(xs), max(ys), 0.0]
        # border edges towards every other room, in this room's face winding; targets in the order the engine
        # meets them walking the room's faces (matches 293 of 304 rooms of l08_mod)
        towards = {}
        for i in fl:
            for k in range(3):
                j = adj[3 * i + k]
                if j >= 0 and room_of[j] != rid:
                    towards.setdefault(room_of[j], []).append((faces[i][k], faces[i][(k + 1) % 3]))
        prev = old.get(rid)
        prev_conn = {}
        if prev:
            for cn in prev.conns:
                prev_conn.setdefault((cn.target, frozenset(cn.verts)), cn)
        conns = []
        for tgt in towards:
            for line in _chains(towards[tgt]):
                pc = prev_conn.get((tgt, frozenset(line)))
                if pc:                              # unchanged border: keep the engine's record as it is
                    if pc.verts and all(0 <= v < len(verts) for v in pc.verts):
                        conns.append(Conn(tgt, list(pc.verts), pc.width, pc.k, pc.extra, list(pc.mid)))
                        continue
                pts = [verts[v] for v in line]
                mid, width = polyline_mid(pts)
                k = int(math.ceil(1.5 * (area[rid] + area.get(tgt, 0)) + 64))
                conns.append(Conn(tgt, line, width, k, bytes(16), mid))
        if prev and {(c.target, frozenset(c.verts)) for c in conns} == set(prev_conn) and len(conns) == len(prev.conns):
            conns = [Conn(c.target, list(c.verts), c.width, c.k, c.extra, list(c.mid)) for c in prev.conns]
        if prev and prev.a in fl:
            a, b, c = prev.a, prev.b, prev.c
        else:
            cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
            a = min(fl, key=lambda i: (sum(verts[v][0] for v in faces[i]) / 3 - cx) ** 2 + (sum(verts[v][1] for v in faces[i]) / 3 - cy) ** 2)
            b = c = 0
        rooms.append(Room(rid, bbox, fl, a, b, c, conns))
    table = [0xFFFF] * 1024
    for rm in rooms:
        table[rm.id] = rm.id
    if flags is None or len(flags) != len(faces):
        flags = bytearray([1] * len(faces))
    return adj, flags, table, rooms


def stitch(verts, faces, n_old_verts, n_old_faces, weld=0.25, tj=0.3, dz=0.5, rounds=6, restrict=None):
    """Join new navigation to its neighbours where they only touch: border vertices closer than `weld` (XY, |dz|
    below dz) become one vertex, and a border edge with another border vertex lying on it (T-junction, within
    `tj`) is split there. Without this the walker stops at such a line as at a wall. Only pairs involving new
    geometry are touched (vertex index >= n_old_verts or face index >= n_old_faces); the designers' nav stays.
    Face indices are kept; pieces of split faces are appended. restrict: set of vertex indices - only welds and
    splits touching one of them happen (repairs limited to the reported seams).
    -> (faces, origin, stats) where origin[i] = index of the input face that face i comes from"""
    import numpy as np
    V = np.asarray(verts, dtype=np.float64)
    faces = [tuple(f) for f in faces]
    origin = list(range(len(faces)))
    cell = max(weld, tj) * 2

    def border():
        adj = adjacency(faces)
        out = [(i, k) for i in range(len(faces)) for k in range(3) if adj[3 * i + k] < 0]
        bv = sorted({faces[i][k2] for i, k in out for k2 in (k, (k + 1) % 3)})
        grid = {}
        for v in bv:
            grid.setdefault((int(V[v, 0] // cell), int(V[v, 1] // cell)), []).append(v)
        return out, bv, grid

    def near(grid, x, y, r):
        for gx in range(int((x - r) // cell), int((x + r) // cell) + 1):
            for gy in range(int((y - r) // cell), int((y + r) // cell) + 1):
                yield from grid.get((gx, gy), ())

    def area2(a, b, c):
        return (V[b, 0] - V[a, 0]) * (V[c, 1] - V[a, 1]) - (V[b, 1] - V[a, 1]) * (V[c, 0] - V[a, 0])
    stats = dict(welded=0, split=0)
    for _ in range(rounds):
        changed = False
        # 1) weld
        _, bv, grid = border()
        owner = {}
        for i, f in enumerate(faces):
            for v in f:
                owner.setdefault(v, set()).add(i)
        gone = set()
        for q in bv:
            if q < n_old_verts:
                continue
            cand = []
            for p in near(grid, V[q, 0], V[q, 1], weld):
                if p == q or p in gone or (p >= q and p >= n_old_verts) or owner[p] & owner[q]:
                    continue
                if restrict is not None and q not in restrict and p not in restrict:
                    continue
                d = math.hypot(V[p, 0] - V[q, 0], V[p, 1] - V[q, 1])
                if d < weld and abs(V[p, 2] - V[q, 2]) < dz:
                    cand.append((d, p))
            for _, p in sorted(cand):
                # the weld must not flip or flatten any face it moves (face indices stay as they are)
                moved = {i: tuple(p if v == q else v for v in faces[i]) for i in owner[q]}
                if all(area2(*g) * area2(*faces[i]) > 1e-6 for i, g in moved.items()):
                    for i, g in moved.items():
                        faces[i] = g
                    owner[p] |= owner.pop(q)
                    gone.add(q)
                    stats['welded'] += 1
                    changed = True
                    break
        # 2) T-junctions
        bord, bv, grid = border()
        done = set()
        add_f, add_o = [], []
        for i, k in bord:
            if i in done:
                continue
            f = faces[i]
            u, v, x = f[k], f[(k + 1) % 3], f[(k + 2) % 3]
            new_face = origin[i] >= n_old_faces
            e = V[v, :2] - V[u, :2]
            L = float(np.hypot(*e))
            if L < 2 * tj:
                continue
            mx, my = (V[u, :2] + V[v, :2]) / 2
            hits = []
            for p in near(grid, mx, my, L / 2 + tj):
                if p in f or (not new_face and p < n_old_verts):
                    continue
                if restrict is not None and u not in restrict and v not in restrict and p not in restrict:
                    continue
                t = float(np.dot(V[p, :2] - V[u, :2], e)) / (L * L)
                if t * L < tj or (1 - t) * L < tj:
                    continue
                q = V[u] + t * (V[v] - V[u])
                if math.hypot(V[p, 0] - q[0], V[p, 1] - q[1]) < tj and abs(V[p, 2] - q[2]) < dz:
                    hits.append((t, p))
            if not hits:
                continue
            hits.sort()
            chain = [u] + [p for _, p in hits] + [v]
            fan = [(chain[j], chain[j + 1], x) for j in range(len(chain) - 1)]
            s = area2(u, v, x)
            if any(area2(*t) * s <= 1e-6 for t in fan):
                continue
            done.add(i)
            faces[i] = fan[0]                       # first piece keeps the face's index
            add_f += fan[1:]
            add_o += [origin[i]] * (len(fan) - 1)
            stats['split'] += 1
        if done:
            faces += add_f
            origin += add_o
            changed = True
        if not changed:
            break
    return faces, origin, stats


def delaunay(pts):
    """Bowyer-Watson in XY for a few hundred points -> list of (i, j, k) counter-clockwise."""
    n = len(pts)
    if n < 3:
        return []
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    mx, my = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    d = max(max(xs) - min(xs), max(ys) - min(ys)) * 20 + 1
    P = [(p[0], p[1]) for p in pts] + [(mx - d, my - d), (mx + d, my - d), (mx, my + d)]
    tris = [(n, n + 1, n + 2)]

    def circ(t):
        (ax, ay), (bx, by), (cx, cy) = P[t[0]], P[t[1]], P[t[2]]
        dd = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
        if abs(dd) < 1e-12:
            return (0, 0, float('inf'))
        ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / dd
        uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / dd
        return (ux, uy, (ax - ux) ** 2 + (ay - uy) ** 2)
    cache = {}
    for i in range(n):
        x, y = P[i]
        bad = []
        for t in tris:
            c = cache.get(t) or cache.setdefault(t, circ(t))
            if (x - c[0]) ** 2 + (y - c[1]) ** 2 < c[2] - 1e-9:
                bad.append(t)
        edges = {}
        for t in bad:
            for e in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                k = (min(e), max(e))
                edges[k] = edges.get(k, 0) + 1
        tris = [t for t in tris if t not in bad]
        for (a, b), cnt in edges.items():
            if cnt == 1:
                tris.append((a, b, i))
    out = []
    for t in tris:
        if max(t) >= n:
            continue
        (ax, ay), (bx, by), (cx, cy) = P[t[0]], P[t[1]], P[t[2]]
        cross = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        if abs(cross) < 1e-9:
            continue
        out.append(t if cross > 0 else (t[0], t[2], t[1]))
    return out


def delaunay_np(pts):
    """Bowyer-Watson with numpy circumcircle tests (thousands of points). -> list of (i, j, k) counter-clockwise."""
    import numpy as np
    P = np.array([(p[0], p[1]) for p in pts], dtype=np.float64)
    n = len(P)
    if n < 3:
        return []
    mn, mx = P.min(axis=0), P.max(axis=0)
    c = (mn + mx) / 2
    dd = float((mx - mn).max()) * 20 + 1
    P = np.vstack([P, [c[0] - dd, c[1] - dd], [c[0] + dd, c[1] - dd], [c[0], c[1] + dd]])
    cap = 8 * n + 16
    T = np.zeros((cap, 3), dtype=np.int64)
    C = np.zeros((cap, 3))                      # circumcentre x, y, r^2
    alive = np.zeros(cap, dtype=bool)
    cnt = 0

    def add(a, b, cc):
        nonlocal cnt
        (ax, ay), (bx, by), (cx, cy) = P[a], P[b], P[cc]
        d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
        if abs(d) < 1e-12:
            ux, uy, r2 = 0.0, 0.0, -1.0          # degenerate: never "bad", dropped at the end
        else:
            ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
            uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
            r2 = (ax - ux) ** 2 + (ay - uy) ** 2
        T[cnt] = (a, b, cc)
        C[cnt] = (ux, uy, r2)
        alive[cnt] = True
        cnt += 1
    add(n, n + 1, n + 2)
    order = np.random.RandomState(1).permutation(n)
    for i in order:
        x, y = P[i]
        act = np.nonzero(alive[:cnt])[0]
        bad = act[(x - C[act, 0]) ** 2 + (y - C[act, 1]) ** 2 < C[act, 2] - 1e-9]
        if not len(bad):
            continue
        edges = {}
        for t in bad:
            a, b, cc = T[t]
            for e in ((a, b), (b, cc), (cc, a)):
                k = (min(e), max(e))
                edges[k] = edges.get(k, 0) + 1
        alive[bad] = False
        if cnt + len(edges) >= cap:
            break
        for (a, b), m in edges.items():
            if m == 1:
                add(a, b, i)
    out = []
    for t in np.nonzero(alive[:cnt])[0]:
        a, b, cc = (int(v) for v in T[t])
        if max(a, b, cc) >= n or C[t, 2] < 0:
            continue
        cross = (P[b, 0] - P[a, 0]) * (P[cc, 1] - P[a, 1]) - (P[b, 1] - P[a, 1]) * (P[cc, 0] - P[a, 0])
        if abs(cross) < 1e-9:
            continue
        out.append((a, b, cc) if cross > 0 else (a, cc, b))
    return out


def holes(verts, faces):
    """Holes of a nav mesh: closed border loops running clockwise in XY (faces are counter-clockwise).
    -> list of (vertex loop, area m2, index of a face on the loop)"""
    adj = adjacency(faces)
    edges, owner = [], {}
    for i, f in enumerate(faces):
        for k in range(3):
            if adj[3 * i + k] < 0:
                e = (f[k], f[(k + 1) % 3])
                edges.append(e)
                owner[e] = i
    out = []
    for line in _chains(edges):
        if len(line) < 4 or line[0] != line[-1] or len(set(line[:-1])) != len(line) - 1:
            continue                                # open chain or a pinched loop
        loop = line[:-1]
        a = 0.0
        for j in range(len(loop)):
            p, q = verts[loop[j]], verts[loop[(j + 1) % len(loop)]]
            a += p[0] * q[1] - q[0] * p[1]
        if a < 0:
            out.append((loop, -a / 2, owner[(line[0], line[1])]))
    return out


def ear_clip(P):
    """Triangulate a simple counter-clockwise polygon P [(x, y)] -> [(i, j, k)] or None if it fails."""
    idx = list(range(len(P)))
    out = []

    def cross(a, b, c):
        return (P[b][0] - P[a][0]) * (P[c][1] - P[a][1]) - (P[b][1] - P[a][1]) * (P[c][0] - P[a][0])
    guard = 0
    while len(idx) > 3 and guard < 10 * len(P) * len(P):
        guard += 1
        for n in range(len(idx)):
            a, b, c = idx[n - 1], idx[n], idx[(n + 1) % len(idx)]
            if cross(a, b, c) <= 1e-9:
                continue
            if any(cross(a, b, p) >= 0 and cross(b, c, p) >= 0 and cross(c, a, p) >= 0
                   for p in idx if p not in (a, b, c)):
                continue
            out.append((a, b, c))
            idx.pop(n)
            break
        else:
            return None
    if len(idx) == 3:
        if cross(*idx) <= 1e-9:
            return None
        out.append(tuple(idx))
    return out


def constrain(P, tris, cons, max_flips=20000):
    """Force edges into a triangulation by edge flips (Sloan's method). P: [(x, y)], tris: CCW (i, j, k) covering
    the points' hull (delaunay_np), cons: [(a, b)] vertex pairs. Constraints that pass through another vertex or
    cannot be recovered are left out. -> (tris, number of constraints present at the end)"""
    P = [(float(p[0]), float(p[1])) for p in P]

    def orient(a, b, c):
        return (P[b][0] - P[a][0]) * (P[c][1] - P[a][1]) - (P[b][1] - P[a][1]) * (P[c][0] - P[a][0])

    def crosses(a, b, u, v):
        """segment a-b and u-v cross in their interiors"""
        if len({a, b, u, v}) < 4:
            return False
        return orient(a, b, u) * orient(a, b, v) < 0 and orient(u, v, a) * orient(u, v, b) < 0
    T = [list(t) for t in tris]
    alive = [True] * len(T)
    emap, vt = {}, {}

    def link(t):
        a, b, c = T[t]
        for e in ((a, b), (b, c), (c, a)):
            emap.setdefault((min(e), max(e)), set()).add(t)
        for v in (a, b, c):
            vt.setdefault(v, set()).add(t)

    def unlink(t):
        a, b, c = T[t]
        for e in ((a, b), (b, c), (c, a)):
            emap[(min(e), max(e))].discard(t)
        for v in (a, b, c):
            vt[v].discard(t)
        alive[t] = False
    for t in range(len(T)):
        link(t)

    def ccw(a, b, c):
        return [a, b, c] if orient(a, b, c) > 0 else [a, c, b]

    def flip(u, v):
        ts = list(emap.get((min(u, v), max(u, v)), ()))
        if len(ts) != 2:
            return None
        p = next(x for x in T[ts[0]] if x not in (u, v))
        q = next(x for x in T[ts[1]] if x not in (u, v))
        if not crosses(p, q, u, v):                 # quad not convex
            return None
        for t in ts:
            unlink(t)
        for tri in (ccw(p, q, u), ccw(p, q, v)):
            T.append(tri)
            alive.append(True)
            link(len(T) - 1)
        return p, q
    ok = 0
    flips = 0
    for a, b in cons:
        if a == b:
            continue
        if emap.get((min(a, b), max(a, b))):
            ok += 1
            continue
        # walk from a towards b collecting the edges the segment crosses
        cross_list, bad = [], False
        start = None
        for t in vt.get(a, ()):
            x, y = [v for v in T[t] if v != a]
            if crosses(a, b, x, y):
                start = (t, x, y)
                break
        if start is None:
            continue                                # passes through a vertex / outside the hull
        t, x, y = start
        seen = 0
        while True:
            cross_list.append((x, y))
            nxt = [s for s in emap.get((min(x, y), max(x, y)), ()) if s != t]
            if not nxt:
                bad = True
                break
            t = nxt[0]
            z = next(v for v in T[t] if v not in (x, y))
            if z == b:
                break
            oz = orient(a, b, z)
            if abs(oz) < 1e-9:
                bad = True                          # the constraint runs through vertex z
                break
            if crosses(a, b, x, z):
                y = z
            elif crosses(a, b, z, y):
                x = z
            else:
                bad = True
                break
            seen += 1
            if seen > 10000:
                bad = True
                break
        if bad:
            continue
        queue = list(cross_list)
        guard = 0
        while queue and guard < 50 * len(cross_list) + 100:
            guard += 1
            u, v = queue.pop(0)
            if not emap.get((min(u, v), max(u, v))):
                continue
            r = flip(u, v)
            flips += 1
            if r is None:
                queue.append((u, v))
            elif crosses(a, b, *r):
                queue.append(r)
            if flips > max_flips:
                break
        if emap.get((min(a, b), max(a, b))):
            ok += 1
    return [tuple(T[t]) for t in range(len(T)) if alive[t]], ok


def compare(w):
    """Rebuild w's navigation from its geometry and compare with the stored engine data. -> dict of counters."""
    faces = [f[:3] for f in w.nav_f]
    room_of = [f[3] for f in w.nav_f]
    adj, flags, table, rooms = rebuild(w.nav_v, faces, room_of, w.rooms, w.flags)
    st = {'adj_same': adj == w.adj, 'table_same': list(table) == list(w.table)}
    orig = {rm.id: rm for rm in w.rooms}
    n = dict(rooms=0, rooms_faces_same=0, bbox_same=0, conn_orig=0, conn_found=0, conn_order_same=0,
             width_same=0, mid_same=0, verts_same=0, conn_new=0)
    for rm in rooms:
        o = orig.get(rm.id)
        if not o:
            continue
        n['rooms'] += 1
        n['rooms_faces_same'] += sorted(o.faces) == sorted(rm.faces)
        n['bbox_same'] += max(abs(a - b) for a, b in zip(o.bbox, rm.bbox)) < 1e-3
        n['conn_orig'] += len(o.conns)
        key = lambda cn: (cn.target, frozenset(cn.verts))
        mine = {key(cn): cn for cn in rm.conns}
        n['conn_order_same'] += [key(c) for c in o.conns] == [key(c) for c in rm.conns]
        for cn in o.conns:
            m = mine.get(key(cn))
            if m:
                n['conn_found'] += 1
                n['verts_same'] += list(m.verts) == list(cn.verts)
                n['width_same'] += abs(m.width - cn.width) < 1e-3
                n['mid_same'] += max(abs(a - b) for a, b in zip(m.mid, cn.mid)) < 1e-3
        n['conn_new'] += sum(1 for k2 in mine if k2 not in {key(c) for c in o.conns})
    st.update(n)
    return st


if __name__ == '__main__':
    import w1res
    r = w1res.ResIndex()
    tot = {}
    same = 0
    for (name, t) in sorted(r.idx):
        if t != 2107:
            continue
        raw = r.get(name, t)
        w = wobmod.Wob(raw)
        if not w.nav_f:
            continue
        st = compare(w)
        # full rebuild of the file from geometry (+ kept a/k/extra) must give the same bytes
        w.adj, w.flags, w.table, w.rooms = rebuild(w.nav_v, [f[:3] for f in w.nav_f], [f[3] for f in w.nav_f], w.rooms, w.flags)
        w.write_navtail()
        st['bytes_identical'] = w.write() == raw
        same += st['bytes_identical']
        print(name, st)
        for k, v in st.items():
            tot[k] = tot.get(k, 0) + int(v)
    print('TOTAL', tot)
