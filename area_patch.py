"""Edit the geometry of a Witcher 1 area model in place (same vertex/face counts) and keep collision + navigation in sync.

Pieces of an area <name> (meshes00.bif, see mdb.py / oct.py / wob.py):
  <name>.mdb  visible meshes (trimesh, texpaint = painted terrain, LOD copies) + 'walkmesh' aabb node (collision, invisible)
  <name>.oct  BVH over the walkmesh faces          -> refit()
  <name>.wob  navigation mesh + walkmesh copy      -> collision copy rewritten, nav vertices follow the ground
  <name>.set  tileset INI (TILE0 Model=<name>)

AreaEdit.set_world(node_index, {vertex: (x, y, z)})  moves vertices (world coords);
AreaEdit.follow(...)  carries the displacement of edited meshes over to walkmesh / LOD / navigation (barycentric
over the edited triangles, matching only surfaces within FOLLOW_DZ metres in height);
AreaEdit.build(new_name) -> {ext: bytes}.
Lightmaps are not rebaked (shadows stay where they were)."""
import math, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mdb, oct as octmod, wob as wobmod
from area_geom import AREA_OFFSET, world_transform, qrot
import numpy as np

FOLLOW_DZ = 1.5          # a follower vertex takes the displacement of an edited surface at most this far above/below
EPS = 1e-6
from sciezki import GRA as GAME
T_MDB, T_SET, T_OCT, T_WOB = 2070, 2013, 2095, 2107   # erf_list.T calls 2070 'phy', the engine's extension is .mdb


def load_area(name, game=GAME):
    """{type: bytes} of every main.key resource called <name> (mdb, set, oct, wob)."""
    d = open(os.path.join(game, 'Data', 'main.key'), 'rb').read()
    bifc, keyc = struct.unpack_from('<2I', d, 8)
    off_ft, off_kt = struct.unpack_from('<2I', d, 20)
    bifs = []
    for i in range(bifc):
        size, noff, nlen = struct.unpack_from('<IIH', d, off_ft + i * 12)
        bifs.append(d[noff:noff + nlen].split(b'\0')[0].decode('latin1'))
    esz = (len(d) - off_kt) // keyc
    out = {}
    for i in range(keyc):
        o = off_kt + i * esz
        if d[o:o + 16].split(b'\0')[0].decode('latin1').lower() != name.lower():
            continue
        rt = struct.unpack_from('<H', d, o + 16)[0]
        idx, bb = struct.unpack_from('<2I', d, o + 18)
        with open(os.path.join(game, 'Data', bifs[bb >> 20]), 'rb') as f:
            varc, fixc, toff = struct.unpack_from('<3I', f.read(20), 8)
            f.seek(toff + idx * 20)
            rid, flags, roff, rsize, rtype = struct.unpack('<5I', f.read(20))
            f.seek(roff)
            out[rt] = f.read(rsize)
    return out


def open_area(name, game=GAME):
    r = load_area(name, game)
    loose = os.path.join(game, 'Data', 'Meshes', 'Locations', name.upper(), name.lower() + '.set')
    st = open(loose, 'rb').read() if os.path.exists(loose) else r[T_SET]   # patched loose .set wins, like in the game
    e = AreaEdit(r[T_MDB], r[T_OCT], r[T_WOB], st.decode('latin1'))
    e.extra = {ext: r[t] for ext, t in EXTRA_TYPES.items() if t in r}   # copied unchanged under the new name
    return e


EXTRA_TYPES = {'pvs': 2099}      # potential visibility set of city / interior tilesets


class _Grid:
    """Bucket grid over triangles (n,3,3) by XY bbox for fast neighbourhood queries."""
    def __init__(self, tris, cell):
        self.cell = cell
        self.b = {}
        if not len(tris):
            return
        lo, hi = tris[:, :, :2].min(axis=1), tris[:, :, :2].max(axis=1)
        for t in range(len(tris)):
            for gx in range(int(lo[t, 0] // cell), int(hi[t, 0] // cell) + 1):
                for gy in range(int(lo[t, 1] // cell), int(hi[t, 1] // cell) + 1):
                    self.b.setdefault((gx, gy), []).append(t)

    def near(self, p, extra=0.0):
        c = self.cell
        r = int(extra // c) + 1
        gx, gy = int(p[0] // c), int(p[1] // c)
        out = set()
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                out.update(self.b.get((gx + dx, gy + dy), ()))
        return np.array(sorted(out), dtype=np.int64)


def _seg_tri(p, q, tris):
    """Does segment p->q intersect any triangle (Möller–Trumbore)?"""
    if not len(tris):
        return False
    d = q - p
    e1, e2 = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    h = np.cross(d, e2)
    a = (e1 * h).sum(1)
    ok = np.abs(a) > 1e-12
    f = np.where(ok, 1.0 / np.where(ok, a, 1.0), 0.0)
    s = p - tris[:, 0]
    u = f * (s * h).sum(1)
    qq = np.cross(s, e1)
    v = f * (qq * d).sum(1)
    t = f * (e2 * qq).sum(1)
    return bool((ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1)).any())


def _crosses_wall(a, b, walls, end=0.15):
    """Would walking from a to b go through a wall? Tested 0.5 m and 1.2 m above the ground; the last `end`
    metres at both ends are ignored, so an edge that merely starts at the foot of a wall is not a crossing."""
    up = np.array([0, 0, 1.0])
    d = b - a
    ln = np.linalg.norm(d[:2])
    if ln <= 2 * end:
        return False
    s = end / ln
    a2, b2 = a + d * s, b - d * s
    return _seg_tri(a2 + 0.5 * up, b2 + 0.5 * up, walls) or _seg_tri(a2 + 1.2 * up, b2 + 1.2 * up, walls)


def _ground_z(q, tris, zref, zmax):
    """Height of the walkable triangle under XY point q closest to zref (and not above zmax), or None."""
    if not len(tris):
        return None
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    v0, v1 = b[:, :2] - a[:, :2], c[:, :2] - a[:, :2]
    v2 = q[:2] - a[:, :2]
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    ok = np.abs(den) > 1e-12
    den = np.where(ok, den, 1.0)
    l1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
    l2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
    inside = ok & (l1 >= -1e-6) & (l2 >= -1e-6) & (l1 + l2 <= 1 + 1e-6)
    if not inside.any():
        return None
    z = (a[:, 2] + l1 * (b[:, 2] - a[:, 2]) + l2 * (c[:, 2] - a[:, 2]))[inside]
    z = z[z <= zmax]
    if not len(z):
        return None
    return float(z[np.argmin(np.abs(z - zref))])


def _covered(q, tris, max_dz):
    """Is point q above/below one of the triangles tris (n,3,3) in XY, within max_dz in height?"""
    if not len(tris):
        return False
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    v0, v1 = b[:, :2] - a[:, :2], c[:, :2] - a[:, :2]
    v2 = q[:2] - a[:, :2]
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    ok = np.abs(den) > 1e-12
    den = np.where(ok, den, 1.0)
    l1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
    l2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
    inside = ok & (l1 >= -1e-6) & (l2 >= -1e-6) & (l1 + l2 <= 1 + 1e-6)
    if not inside.any():
        return False
    z = a[:, 2] + l1 * (b[:, 2] - a[:, 2]) + l2 * (c[:, 2] - a[:, 2])
    return bool((inside & (np.abs(z - q[2]) <= max_dz)).any())


def _hull2d(p):
    """Convex hull (monotone chain) of 2D points -> (k,2) counter-clockwise."""
    pts = sorted(set(map(tuple, np.round(p, 4))))
    if len(pts) < 3:
        return np.array(pts)
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for q in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], q) <= 0:
            lower.pop()
        lower.append(q)
    for q in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], q) <= 0:
            upper.pop()
        upper.append(q)
    return np.array(lower[:-1] + upper[:-1])


def _in_simple_poly(q, poly):
    """Point in any simple polygon (XY, either winding) - ray casting."""
    x, y = q[0], q[1]
    inside = False
    n = len(poly)
    for k in range(n):
        (x1, y1), (x2, y2) = poly[k][:2], poly[(k + 1) % n][:2]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _in_poly(q, poly):
    """Point in convex CCW polygon."""
    for k in range(len(poly)):
        a, b = poly[k], poly[(k + 1) % len(poly)]
        if (b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0]) < 0:
            return False
    return True


def _point_tri_dist(p, tri):
    """Distance from point p (3,) to each triangle tri (n,3,3) — closest-point method (Ericson)."""
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1)
    bp = p - b
    d3, d4 = (ab * bp).sum(1), (ac * bp).sum(1)
    cp = p - c
    d5, d6 = (ab * cp).sum(1), (ac * cp).sum(1)
    va = d3 * d6 - d5 * d4
    vb = d5 * d2 - d1 * d6
    vc = d1 * d4 - d3 * d2
    den = va + vb + vc
    den = np.where(np.abs(den) < 1e-12, 1e-12, den)
    v, w = vb / den, vc / den
    q = a + ab * v[:, None] + ac * w[:, None]                      # interior
    # regions (vertex / edge) override the interior projection
    def edge(x, y, t):
        return x + (y - x) * np.clip(t, 0, 1)[:, None]
    t_ab = np.where((ab * ab).sum(1) > 0, d1 / np.maximum((ab * ab).sum(1), 1e-12), 0)
    t_ac = np.where((ac * ac).sum(1) > 0, d2 / np.maximum((ac * ac).sum(1), 1e-12), 0)
    bc = c - b
    t_bc = np.where((bc * bc).sum(1) > 0, (bc * bp).sum(1) / np.maximum((bc * bc).sum(1), 1e-12), 0)
    cands = np.stack([q, edge(a, b, t_ab), edge(a, c, t_ac), edge(b, c, t_bc)])
    inside = (va >= 0) & (vb >= 0) & (vc >= 0)
    dist = np.linalg.norm(cands - p, axis=2)                         # (4, n)
    dist[0] = np.where(inside, dist[0], np.inf)
    return dist.min(axis=0)


def _inv(q):
    w, x, y, z = q
    return (w, -x, -y, -z)


class AreaEdit:
    def __init__(self, mdb_bytes, oct_bytes, wob_bytes, set_text, offset=AREA_OFFSET):
        self.d = bytearray(mdb_bytes)
        self.m = mdb.Model(bytes(mdb_bytes))
        self.oct = octmod.Oct(oct_bytes)
        self.wob = wobmod.Wob(wob_bytes)
        self.set_text = set_text
        self.offset = offset
        self.orig = {}       # node index -> np array (n,3) world positions before editing
        self.cur = {}        # node index -> np array (n,3) world positions now
        self.moved = {}      # node index -> set of vertex indices
        self.deleted = {}    # node index -> set of hidden face indices
        self.nav_changed = False
        self.walk_off = set()  # walkmesh faces switched to material 0
        self.walkmesh = next(i for i, n in enumerate(self.m.nodes) if n.tname == 'aabb')

    # ---- geometry access -------------------------------------------------------------------------------------
    def world(self, i):
        if i not in self.cur:
            n = self.m.nodes[i]
            q, t = world_transform(n)
            v = np.array(self.m.vertices(n), dtype=np.float64).reshape(-1, 3)
            if abs(q[0]) < 0.999999:
                v = np.array([qrot(q, p) for p in v])
            v = v + np.array(t) + np.array(self.offset)
            self.orig[i] = v.copy()
            self.cur[i] = v
        return self.cur[i]

    def faces(self, i):
        return np.array(self.m.faces(self.m.nodes[i]), dtype=np.int64).reshape(-1, 3)

    def mesh_nodes(self):
        return [i for i, n in enumerate(self.m.nodes) if n.mesh and n.mesh['verts'][1] > 0]

    def set_world(self, i, changes):
        v = self.world(i)
        s = self.moved.setdefault(i, set())
        for k, p in changes.items():
            if np.any(np.abs(v[k] - p) > EPS):
                v[k] = p
                s.add(k)

    # ---- displacement transfer -------------------------------------------------------------------------------
    def _source_triangles(self, sources):
        """Triangles of edited nodes touching a moved vertex: original corners (m,3,3) and deltas (m,3,3)."""
        tris, dels = [], []
        for i in sources:
            if not self.moved.get(i):
                continue
            f = self.faces(i)
            mv = np.zeros(len(self.cur[i]), bool)
            mv[list(self.moved[i])] = True
            sel = f[mv[f].any(axis=1)]
            tris.append(self.orig[i][sel])
            dels.append(self.cur[i][sel] - self.orig[i][sel])
        if not tris:
            return None, None
        return np.concatenate(tris), np.concatenate(dels)

    def displacement(self, pts, sources):
        """Displacement (n,3) for world points pts, interpolated over the edited triangles of the source nodes."""
        tri, dl = self._source_triangles(sources)
        out = np.zeros((len(pts), 3))
        if tri is None:
            return out
        # bucket grid over the triangles' XY boxes (numpy only: also runs inside Blender)
        tlo, thi = tri[:, :, :2].min(axis=1), tri[:, :, :2].max(axis=1)
        lo, hi = tlo.min(axis=0), thi.max(axis=0)
        cell = 4.0
        grid = {}
        for t in range(len(tri)):
            for gx in range(int((tlo[t, 0] - lo[0]) // cell), int((thi[t, 0] - lo[0]) // cell) + 1):
                for gy in range(int((tlo[t, 1] - lo[1]) // cell), int((thi[t, 1] - lo[1]) // cell) + 1):
                    grid.setdefault((gx, gy), []).append(t)
        inside = np.where((pts[:, 0] >= lo[0]) & (pts[:, 0] <= hi[0]) & (pts[:, 1] >= lo[1]) & (pts[:, 1] <= hi[1]))[0]
        for k in inside:
            p = pts[k]
            best = None
            for t in grid.get((int((p[0] - lo[0]) // cell), int((p[1] - lo[1]) // cell)), ()):
                a, b, c = tri[t]
                den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
                if abs(den) < 1e-12:
                    continue
                l1 = ((b[1] - c[1]) * (p[0] - c[0]) + (c[0] - b[0]) * (p[1] - c[1])) / den
                l2 = ((c[1] - a[1]) * (p[0] - c[0]) + (a[0] - c[0]) * (p[1] - c[1])) / den
                l3 = 1 - l1 - l2
                if min(l1, l2, l3) < -1e-5:
                    continue
                dz = abs(l1 * a[2] + l2 * b[2] + l3 * c[2] - p[2])
                if dz <= FOLLOW_DZ and (best is None or dz < best[0]):
                    best = (dz, l1 * dl[t, 0] + l2 * dl[t, 1] + l3 * dl[t, 2])
            if best is not None:
                out[k] = best[1]
        return out

    def follow(self, sources, followers):
        """Move the follower nodes' vertices by the displacement of the edited source nodes."""
        for i in followers:
            v = self.world(i)
            dv = self.displacement(self.orig[i], sources)
            idx = np.where(np.abs(dv).max(axis=1) > EPS)[0]
            if len(idx):
                self.set_world(i, {int(k): self.orig[i][k] + dv[k] for k in idx})

    def follow_nav(self, sources):
        """Navigation vertices follow the ground; returns how many moved."""
        nv = np.array(self.wob.nav_v, dtype=np.float64)
        dv = self.displacement(nv, sources)
        idx = np.where(np.abs(dv).max(axis=1) > EPS)[0]
        for k in idx:
            self.wob.nav_v[k] = list(nv[k] + dv[k])
        moved = set(int(k) for k in idx)
        self.wob.nav_planes([j for j, f in enumerate(self.wob.nav_f) if moved & {f[0], f[1], f[2]}])
        return len(idx)

    # ---- deleting ---------------------------------------------------------------------------------------------
    def delete_faces(self, i, faces):
        """Hide faces of a visible node: all three indices -> the face's first vertex (zero area, nothing drawn,
        neighbours keep their shared vertices). Walkmesh faces are switched off instead (disable_walk)."""
        n = self.m.nodes[i]
        if n.tname == 'aabb':
            self.disable_walk(faces)
            return
        foff, fcnt = n.mesh['faces']
        fs = n.mesh['face_size']
        for j in faces:
            p = foff + fs * int(j)
            if n.mesh['kind'] == 'trimesh':
                a = struct.unpack_from('<I', self.d, p + 20)[0]
                struct.pack_into('<3I', self.d, p + 20, a, a, a)
            else:                                   # texpaint: three identical index triples
                a = struct.unpack_from('<I', self.d, p)[0]
                struct.pack_into('<9I', self.d, p, *([a] * 9))
        self.deleted.setdefault(i, set()).update(int(j) for j in faces)
        # texpaint is DRAWN from compiled trimesh copies: hide the same faces there (matched by vertex positions)
        rcs = self.render_copies(i)
        if rcs:
            keys = self._local_keys(n)
            tf = self.m.faces(n)
            gone = {tuple(sorted(keys[v] for v in tf[int(j)])) for j in faces}
            for rc in rcs:
                rkeys = self._local_keys(rc)
                rfoff = rc.mesh['faces'][0]
                for j, (a, b, c) in enumerate(self.m.faces(rc)):
                    if tuple(sorted((rkeys[a], rkeys[b], rkeys[c]))) in gone:
                        struct.pack_into('<3I', self.d, rfoff + 32 * j + 20, a, a, a)

    def disable_walk(self, faces):
        """Walkmesh faces -> surface material 0 'NotDefined' (no walking, no collision, no camera) in the mdb and
        in the walkmesh copy inside .wob."""
        self.set_walk_material(faces, 0)

    def set_walk_material(self, faces, mat):
        """Walkmesh faces -> surface material `mat` (surfacemat.2da row) in the mdb and in the .wob copy."""
        n = self.m.nodes[self.walkmesh]
        foff = n.mesh['faces'][0]
        for j in faces:
            struct.pack_into('<I', self.d, foff + 32 * int(j) + 16, int(mat))
            self.wob.col_f[int(j)][3] = int(mat)
            if int(mat) == 0:
                self.walk_off.add(int(j))
            else:
                self.walk_off.discard(int(j))

    def walk_materials(self):
        n = self.m.nodes[self.walkmesh]
        foff = n.mesh['faces'][0]
        return np.array([struct.unpack_from('<I', self.d, foff + 32 * j + 16)[0] for j in range(n.mesh['faces'][1])])

    def wall_tris(self):
        """Steep walkmesh faces that stop a walking character (current materials) as (n,3,3) world triangles."""
        tri = self.world(self.walkmesh)[self.faces(self.walkmesh)]
        nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        nz = np.abs(nrm[:, 2]) / np.maximum(np.linalg.norm(nrm, axis=1), 1e-12)
        return tri[(nz < 0.5) & ~np.isin(self.walk_materials(), list(self.NO_BLOCK))]

    def visible_steep_tris(self):
        """Steep triangles of everything drawn (wells, posts, walls) as (n,3,3) world triangles."""
        vis = []
        for i in self.mesh_nodes():
            n = self.m.nodes[i]
            if n.tname != 'aabb' and n.min_lod < 4:
                t = self.world(i)[self.faces(i)]
                nn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
                vis.append(t[np.abs(nn[:, 2]) < 0.5 * np.maximum(np.linalg.norm(nn, axis=1), 1e-12)])
        return np.concatenate(vis) if vis else np.zeros((0, 3, 3))

    def set_nav(self, nav_v, nav_f, adj, flags, table, rooms):
        """Replace the whole navigation (e.g. by the one edited in Blender, nav_edit.nav_from_mesh)."""
        w = self.wob
        w.nav_v, w.nav_f, w.adj, w.flags, w.table, w.rooms = nav_v, nav_f, adj, flags, table, rooms
        self.nav_changed = True

    def collision_of_deleted(self, max_dist=0.6):
        """Walkmesh faces of deleted objects = those lying on deleted triangles (_collision_on_deleted) plus those
        inside the volume the deleted object occupied (_collision_in_volume)."""
        on = set(self._collision_on_deleted(max_dist))
        return sorted(on | set(self._collision_in_volume()))

    def _deleted_clusters(self, cell=2.0):
        """Deleted visible triangles grouped by XY proximity -> list of (n,3,3) arrays."""
        tris = []
        for i in self.mesh_nodes():
            n = self.m.nodes[i]
            if n.tname == 'aabb' or n.min_lod >= 4 or not self.deleted.get(i):
                continue
            f, v = self.faces(i), self.world(i)
            tris.append(v[f[sorted(self.deleted[i])]])
        if not tris:
            return []
        tris = np.concatenate(tris)
        cen = tris.mean(axis=1)
        key = [tuple(k) for k in np.floor(cen[:, :2] / cell).astype(int)]
        cells = {}
        for t, k in enumerate(key):
            cells.setdefault(k, []).append(t)
        seen, out = set(), []
        for k in cells:                      # flood fill over neighbouring cells
            if k in seen:
                continue
            stack, members = [k], []
            seen.add(k)
            while stack:
                c = stack.pop()
                members += cells[c]
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        nb = (c[0] + dx, c[1] + dy)
                        if nb in cells and nb not in seen:
                            seen.add(nb)
                            stack.append(nb)
            out.append(tris[members])
        return out

    def _collision_in_volume(self, margin=0.3, floor=0.3, keep_dist=0.15):
        """Walkmesh faces whose centroid lies inside the XY hull of a deleted cluster, above its floor
        (zmin + floor) and not on remaining visible geometry (farther than keep_dist)."""
        clusters = self._deleted_clusters()
        if not clusters:
            return []
        wf, wv = self.faces(self.walkmesh), self.world(self.walkmesh)
        cen = wv[wf].mean(axis=1)
        keep = []
        for i in self.mesh_nodes():
            n = self.m.nodes[i]
            if n.tname == 'aabb' or n.min_lod >= 4:
                continue
            f, v = self.faces(i), self.world(i)
            m = np.ones(len(f), bool)
            m[list(self.deleted.get(i, ()))] = False
            keep.append(v[f[m]])
        keep = np.concatenate(keep)
        kc = keep.mean(axis=1)
        kn = np.cross(keep[:, 1] - keep[:, 0], keep[:, 2] - keep[:, 0])
        k_steep = np.abs(kn[:, 2]) < 0.5 * np.maximum(np.linalg.norm(kn, axis=1), 1e-12)
        wn = np.cross(wv[wf[:, 1]] - wv[wf[:, 0]], wv[wf[:, 2]] - wv[wf[:, 0]])
        w_steep = np.abs(wn[:, 2]) < 0.5 * np.maximum(np.linalg.norm(wn, axis=1), 1e-12)
        wz = wv[wf][:, :, 2]
        out = []
        for tris in clusters:
            pts = tris.reshape(-1, 3)
            hull = _hull2d(pts[:, :2])
            c = hull.mean(axis=0)
            d = hull - c
            ln = np.linalg.norm(d, axis=1, keepdims=True)
            hull = c + d * (ln + margin) / np.maximum(ln, 1e-9)
            zmin, zmax = pts[:, 2].min(), pts[:, 2].max()
            lo, hi = hull.min(axis=0), hull.max(axis=0)
            cand = np.where((cen[:, 0] >= lo[0]) & (cen[:, 0] <= hi[0]) & (cen[:, 1] >= lo[1]) & (cen[:, 1] <= hi[1])
                            & (cen[:, 2] > zmin + floor) & (cen[:, 2] <= zmax + 0.5))[0]
            sel = ((kc[:, :2] >= lo - 10) & (kc[:, :2] <= hi + 10)).all(axis=1)
            near, near_steep = keep[sel], keep[sel & k_steep]
            for j in cand:
                if j in self.walk_off or not _in_poly(cen[j, :2], hull):
                    continue
                if wz[j].min() < zmin - 1.0 or wz[j].max() > zmax + 1.0:
                    continue                    # reaches far beyond the deleted object: part of something bigger
                # a steep face (wall / kerb) survives only on a remaining steep surface (a real wall);
                # a flat one survives on any remaining surface (the ground)
                ref = near_steep if w_steep[j] else near
                if len(ref) and _point_tri_dist(cen[j], ref).min() <= keep_dist:
                    continue
                out.append(int(j))
        return out

    def _collision_on_deleted(self, max_dist=0.6):
        """Walkmesh faces lying on deleted visible geometry: centroid within max_dist of a deleted triangle and
        clearly farther from every remaining visible triangle."""
        dele, keep = [], []
        for i in self.mesh_nodes():
            n = self.m.nodes[i]
            if n.tname == 'aabb' or n.min_lod >= 4:
                continue
            f, v = self.faces(i), self.world(i)
            gone = np.zeros(len(f), bool)
            gone[list(self.deleted.get(i, ()))] = True
            if gone.any():
                dele.append(v[f[gone]])
            keep.append(v[f[~gone]])
        if not dele:
            return []
        dele = np.concatenate(dele)
        keep = np.concatenate(keep)
        lo, hi = dele.reshape(-1, 3).min(axis=0) - 1, dele.reshape(-1, 3).max(axis=0) + 1
        wf, wv = self.faces(self.walkmesh), self.world(self.walkmesh)
        cen = wv[wf].mean(axis=1)
        cand = np.where((cen >= lo).all(axis=1) & (cen <= hi).all(axis=1))[0]
        if not len(cand):
            return []
        kc = keep.mean(axis=1)
        near_keep = keep[((kc >= lo - 20) & (kc <= hi + 20)).all(axis=1)]
        dc = dele.mean(axis=1)
        wz = wv[wf][:, :, 2]
        out = []
        for j in cand:
            if j in self.walk_off:
                continue
            p = cen[j]
            d_del = _point_tri_dist(p, dele).min()
            if d_del > max_dist:
                continue
            local = dele[np.linalg.norm(dc[:, :2] - p[:2], axis=1) < 5.0]
            if len(local) and (wz[j].min() < local[:, :, 2].min() - 1.0 or wz[j].max() > local[:, :, 2].max() + 1.0):
                continue                        # reaches far beyond the deleted object: part of something bigger
            d_keep = _point_tri_dist(p, near_keep).min() if len(near_keep) else 1e9
            if d_del < d_keep - 0.05:
                out.append(int(j))
        return out

    # ---- navigation ------------------------------------------------------------------------------------------
    WALK_MATS = {1, 2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 14, 15, 16, 18, 19, 21, 22, 23, 24, 25, 26, 28, 29, 30}

    def fill_nav_gaps(self, reach=2.0, max_edge=4.0, max_dz=0.6, step=1.5, min_nz=0.45):
        """Characters walk only on the navigation mesh, which has holes / gaps where deleted objects stood.
        For every deleted cluster: Delaunay over the nav BORDER vertices around it, keep triangles that lie
        outside the existing nav, over walkable collision ground, not too long or steep; each connected group
        becomes a new room linked to its neighbours (navmesh.rebuild). Returns [(room id, faces added)]."""
        import navmesh
        clusters = self._deleted_clusters()
        if not clusters:
            return []
        w = self.wob
        nv = np.array(w.nav_v, dtype=np.float64)
        nf = np.array([f[:3] for f in w.nav_f], dtype=np.int64)
        adj = np.array(w.adj).reshape(-1, 3)
        border = set()
        for i in range(len(nf)):
            for k in range(3):
                if adj[i, k] < 0:
                    border.add(int(nf[i, k]))
                    border.add(int(nf[i, (k + 1) % 3]))
        border = np.array(sorted(border))
        # walkable collision (after the deletions switched some faces off)
        wm = self.m.nodes[self.walkmesh]
        foff = wm.mesh['faces'][0]
        wf, wv = self.faces(self.walkmesh), self.world(self.walkmesh)
        mats = np.array([struct.unpack_from('<I', self.d, foff + 32 * j + 16)[0] for j in range(len(wf))])
        walk = np.isin(mats, list(self.WALK_MATS))
        new_faces = []
        for tris in clusters:
            pts = tris.reshape(-1, 3)
            hull = _hull2d(pts[:, :2])
            c = hull.mean(axis=0)
            d = hull - c
            ln = np.linalg.norm(d, axis=1, keepdims=True)
            far = c + d * (ln + reach) / np.maximum(ln, 1e-9)
            near_h = c + d * (ln + 1.0) / np.maximum(ln, 1e-9)
            zlo, zhi = pts[:, 2].min() - 2.0, pts[:, 2].max() + 1.0
            cand = [int(v) for v in border if zlo <= nv[v, 2] <= zhi and _in_poly(nv[v, :2], far)]
            if len(cand) < 3:
                continue
            lo, hi = far.min(axis=0) - 1, far.max(axis=0) + 1
            fc = nv[nf].mean(axis=1)
            exist = nf[((fc[:, :2] >= lo - 10) & (fc[:, :2] <= hi + 10)).all(axis=1)]
            gsel = np.where(walk & ((wv[wf].mean(axis=1)[:, :2] >= lo) & (wv[wf].mean(axis=1)[:, :2] <= hi)).all(axis=1))[0]
            ground = wv[wf[gsel]]
            # interior points on the walkable ground every `step` metres, so new faces follow the terrain
            zref = float(np.median(nv[cand, 2]))
            inner = []
            for gx in np.arange(near_h[:, 0].min(), near_h[:, 0].max() + 1e-6, step):
                for gy in np.arange(near_h[:, 1].min(), near_h[:, 1].max() + 1e-6, step):
                    q = np.array([gx, gy])
                    if not _in_poly(q, near_h):
                        continue
                    z = _ground_z(q, ground, zref, zhi)
                    if z is None or _covered(np.array([gx, gy, z]), nv[exist], max_dz):
                        continue
                    if len(cand) and np.min(np.linalg.norm(nv[cand, :2] - q, axis=1)) < step * 0.5:
                        continue
                    inner.append([gx, gy, z])
            base = len(nv)
            nv = np.vstack([nv, np.array(inner)]) if inner else nv
            pool = cand + list(range(base, base + len(inner)))
            for t in navmesh.delaunay([nv[v] for v in pool]):
                tri = [pool[t[0]], pool[t[1]], pool[t[2]]]
                p = nv[tri]
                if max(np.linalg.norm(p[a, :2] - p[b, :2]) for a, b in ((0, 1), (1, 2), (2, 0))) > max_edge:
                    continue
                nrm = np.cross(p[1] - p[0], p[2] - p[0])
                if nrm[2] <= 0 or nrm[2] / np.linalg.norm(nrm) < min_nz:
                    continue
                cen = p.mean(axis=0)
                if not _in_poly(cen[:2], near_h):
                    continue
                probes = [cen] + [(p[a] + p[b]) / 2 * 0.9 + cen * 0.1 for a, b in ((0, 1), (1, 2), (2, 0))]
                if any(_covered(q, nv[exist], max_dz) for q in probes):
                    continue                       # overlaps the existing navigation
                if not all(_covered(q, ground, max_dz) for q in probes):
                    continue                       # no walkable ground under it
                new_faces.append(tri)
        if not new_faces:
            return []
        # keep only the interior points that new faces use, append them to the navigation vertices
        used_new = sorted({v for f in new_faces for v in f if v >= len(w.nav_v)})
        n_old_v = len(w.nav_v)
        remap = {}
        for v in used_new:
            remap[v] = len(w.nav_v)
            w.nav_v.append([float(x) for x in nv[v]])
        new_faces = [[remap.get(v, v) for v in f] for f in new_faces]
        # connected groups of new faces -> new rooms
        groups, seen = [], set()
        by_edge = {}
        for i, f in enumerate(new_faces):
            for k in range(3):
                by_edge.setdefault(tuple(sorted((f[k], f[(k + 1) % 3]))), []).append(i)
        for i in range(len(new_faces)):
            if i in seen:
                continue
            stack, g = [i], []
            seen.add(i)
            while stack:
                a = stack.pop()
                g.append(a)
                f = new_faces[a]
                for k in range(3):
                    for b in by_edge[tuple(sorted((f[k], f[(k + 1) % 3])))]:
                        if b not in seen:
                            seen.add(b)
                            stack.append(b)
            groups.append(g)
        used = {f[3] for f in w.nav_f}
        rid = max(used) + 1
        added = []
        for g in groups:
            assert rid < 1024, 'za dużo pokojów'
            for i in g:
                a, b, cc = new_faces[i]
                n, dd = wobmod.plane(w.nav_v[a], w.nav_v[b], w.nav_v[cc])
                w.nav_f.append([a, b, cc, rid, 1, dd, n[0], n[1], n[2]])
            added.append((rid, len(g)))
            rid += 1
        w.flags = bytearray(w.flags) + bytearray([1] * len(new_faces))
        self._stitch_nav(n_old_v, len(w.nav_f) - len(new_faces))
        return added

    def _fill_holes(self, nav_f, flags, n_old_v, max_area=2.0, max_radius=3.0):
        """Close small holes in the navigation (slivers left between stair steps, at seams) unless something
        stands in them (a post, a wall, a well). Holes of the original navigation stay: the designers cut them
        around objects whose collision does not stop walking (a well has camera-only collision).
        Appends faces to nav_f / flags. -> number of holes closed"""
        import nav_edit
        w = self.wob
        got = nav_edit.fill_holes(w.nav_v, [f[:3] for f in nav_f], self.wall_tris(), self.visible_steep_tris(),
                                  allow=lambda loop: any(v >= n_old_v for v in loop),
                                  max_area=max_area, max_radius=max_radius)
        for tris, owner in got:
            room = nav_f[owner][3]
            for a, b, cc in tris:
                n, dd = wobmod.plane(w.nav_v[a], w.nav_v[b], w.nav_v[cc])
                nav_f.append([a, b, cc, room, 1, dd, n[0], n[1], n[2]])
                flags.append(1)
        return len(got)

    def _stitch_nav(self, n_old_v, n_old_f):
        """After new nav faces were appended: weld them to their neighbours (navmesh.stitch), drop new vertices
        nothing uses any more, then rebuild adjacency and rooms."""
        import navmesh
        w = self.wob
        faces, origin, st = navmesh.stitch(w.nav_v, [f[:3] for f in w.nav_f], n_old_v, n_old_f)
        # keep only the pieces joined to the original navigation (the rest cannot be reached anyway)
        adj = navmesh.adjacency(faces)
        piece = [-1] * len(faces)
        for s in range(len(faces)):
            if piece[s] >= 0:
                continue
            piece[s] = s
            stack = [s]
            while stack:
                i = stack.pop()
                for j in adj[3 * i:3 * i + 3]:
                    if j >= 0 and piece[j] < 0:
                        piece[j] = s
                        stack.append(j)
        linked = {piece[i] for i in range(min(n_old_f, len(faces)))}
        keep = [i for i in range(len(faces)) if i < n_old_f or piece[i] in linked]
        st['dropped'] = len(faces) - len(keep)
        faces, origin = [faces[i] for i in keep], [origin[i] for i in keep]
        nav_f, flags = [], bytearray()
        for f, o in zip(faces, origin):
            src = w.nav_f[o]
            if list(f) == list(src[:3]):
                nav_f.append(list(src))
            else:
                n, dd = wobmod.plane(w.nav_v[f[0]], w.nav_v[f[1]], w.nav_v[f[2]])
                nav_f.append([f[0], f[1], f[2], src[3], src[4], dd, n[0], n[1], n[2]])
            flags.append(w.flags[o])
        # a new room must be one connected piece of faces, or the engine's path search plans through a gap
        first_new = max([f[3] for f in w.nav_f[:n_old_f]], default=-1) + 1
        adj = navmesh.adjacency(faces)
        rid = max(f[3] for f in nav_f) + 1
        seen, started = set(), set()
        for s in range(len(nav_f)):
            r = nav_f[s][3]
            if r < first_new or s in seen:
                continue
            part, stack = [s], [s]
            seen.add(s)
            while stack:
                i = stack.pop()
                for j in adj[3 * i:3 * i + 3]:
                    if j >= 0 and j not in seen and nav_f[j][3] == r:
                        seen.add(j)
                        part.append(j)
                        stack.append(j)
            if r in started:                        # not the room's first piece: give it its own id
                for i in part:
                    nav_f[i][3] = rid
                rid += 1
            started.add(r)
        assert rid < 1024, 'za dużo pokojów'
        st['holes'] = self._fill_holes(nav_f, flags, n_old_v)
        used = {v for f in nav_f for v in f[:3]}
        remap = {}
        verts = [p for p in w.nav_v[:n_old_v]]
        for v in range(n_old_v, len(w.nav_v)):
            if v in used:
                remap[v] = len(verts)
                verts.append(w.nav_v[v])
        for f in nav_f:
            f[:3] = [remap.get(v, v) for v in f[:3]]
        w.nav_v, w.nav_f = verts, nav_f
        w.adj, w.flags, w.table, w.rooms = navmesh.rebuild(
            w.nav_v, [f[:3] for f in w.nav_f], [f[3] for f in w.nav_f], w.rooms, flags)
        self.nav_changed = True
        self.stitch_stats = st

    def remove_invisible_barriers(self, side=0.6, vis_dist=0.3, bbox=None):
        """Invisible walls the designers put on the edge of the playable part: steep collision faces with no
        visible geometry within vis_dist and walkable ground on BOTH sides (side metres away, at the foot of the
        wall). Switched to material 0. Faces over drops / water (no ground on one side) stay.
        -> list of switched-off walkmesh faces"""
        wm = self.m.nodes[self.walkmesh]
        foff = wm.mesh['faces'][0]
        wf, wv = self.faces(self.walkmesh), self.world(self.walkmesh)
        mats = np.array([struct.unpack_from('<I', self.d, foff + 32 * j + 16)[0] for j in range(len(wf))])
        tri = wv[wf]
        nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        ln = np.maximum(np.linalg.norm(nrm, axis=1), 1e-12)
        nz = np.abs(nrm[:, 2]) / ln
        ground = np.isin(mats, list(self.WALK_MATS - self.NOT_GROUND)) & (nz >= 0.6)
        steep = (nz < 0.3) & ~np.isin(mats, list(self.NO_BLOCK))
        cen = tri.mean(axis=1)
        if bbox:
            steep &= (cen[:, 0] >= bbox[0]) & (cen[:, 0] <= bbox[2]) & (cen[:, 1] >= bbox[1]) & (cen[:, 1] <= bbox[3])
        gt = tri[ground]
        gg = _Grid(gt, 4.0)
        vis = []
        for i in self.mesh_nodes():
            n = self.m.nodes[i]
            if n.tname != 'aabb' and n.min_lod < 4:
                vis.append(self.world(i)[self.faces(i)])
        vis = np.concatenate(vis)
        vg = _Grid(vis, 4.0)
        out = []
        for j in np.where(steep)[0]:
            h = nrm[j].copy()
            h[2] = 0
            hl = np.linalg.norm(h)
            if hl < 1e-9:
                continue
            h /= hl
            foot = cen[j].copy()
            foot[2] = tri[j, :, 2].min()
            if not all(_covered(foot + s * side * h + np.array([0, 0, 0.1]), gt[gg.near(foot + s * side * h)], 0.5)
                       for s in (-1, 1)):
                continue
            probes = [cen[j]] + [(cen[j] * 2 + tri[j, k]) / 3 for k in range(3)]
            near = vis[vg.near(cen[j], extra=1.0)]
            if len(near) and min(_point_tri_dist(p, near).min() for p in probes) <= vis_dist:
                continue                            # lies on something you can see: a real wall
            out.append(int(j))
        self.disable_walk(out)
        return out

    NOT_GROUND = {2, 19, 22, 24}                  # walls (Obscuring) and *NonWalk grass
    NO_BLOCK = {0, 7, 17, 20, 27}                 # materials that do not stop a walking character

    def open_unwalkable(self, step=1.5, max_edge=5.0, max_dz=0.6, min_nz=0.5, room_cell=16.0, min_zone=20.0,
                        bbox=None, only_connected=True, ground_nz=0.6, keep_hole_area=50.0, faces=None):
        """Make the 'hatched' parts walkable: navigation over all flat walkable collision ground that has none.
        Per connected zone: Delaunay over ground points every `step` m + the nav border vertices next to it;
        keep triangles over walkable ground, outside the existing nav, not crossing a wall (edges tested 0.4 m
        and 1.2 m above the ground); new rooms of about room_cell x room_cell m. bbox=(x0,y0,x1,y1) limits it.
        -> list of (zone area m2, new faces, connected to the old nav?)"""
        import navmesh
        w = self.wob
        wm = self.m.nodes[self.walkmesh]
        foff = wm.mesh['faces'][0]
        wf, wv = self.faces(self.walkmesh), self.world(self.walkmesh)
        mats = np.array([struct.unpack_from('<I', self.d, foff + 32 * j + 16)[0] for j in range(len(wf))])
        tri = wv[wf]
        nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        ln = np.maximum(np.linalg.norm(nrm, axis=1), 1e-12)
        nz = np.abs(nrm[:, 2]) / ln
        area = 0.5 * ln
        ground = np.isin(mats, list(self.WALK_MATS - self.NOT_GROUND)) & (nz >= ground_nz)   # stairs ramps ~45°
        walls = (nz < 0.5) & ~np.isin(mats, list(self.NO_BLOCK))
        cen = tri.mean(axis=1)
        if bbox:
            inb = (cen[:, 0] >= bbox[0]) & (cen[:, 0] <= bbox[2]) & (cen[:, 1] >= bbox[1]) & (cen[:, 1] <= bbox[3])
            ground &= inb
        if faces is not None:                       # only the walkmesh faces picked by the user
            sel = np.zeros(len(wf), bool)
            sel[np.asarray(list(faces), dtype=np.int64)] = True
            ground &= sel
        nv = np.array(w.nav_v, dtype=np.float64)
        nf = np.array([f[:3] for f in w.nav_f], dtype=np.int64)
        navtri = nv[nf]
        ngrid = _Grid(navtri, 4.0)
        # small holes of the original nav are the designers' cut-outs around wells, statues, stalls whose
        # collision does not stop walking - they stay closed
        kept_holes = [(nv[loop], nv[loop][:, 2].mean()) for loop, a, _ in navmesh.holes(w.nav_v, nf.tolist())
                      if a < keep_hole_area]

        def in_hole(q):
            return any(abs(q[2] - hz) < 1.5 and _in_simple_poly(q, P) for P, hz in kept_holes)
        unc = np.array([j for j in np.where(ground)[0] if not _covered(cen[j], navtri[ngrid.near(cen[j])], 1.0)
                        and not in_hole(cen[j])])
        if not len(unc):
            return []
        # zones: uncovered ground faces connected in 3D (sharing a vertex position), so stacked levels
        # (street over a sunken yard) stay apart and stairs join the levels they lead to
        parent = {int(j): int(j) for j in unc}

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a
        by_pos = {}
        for j in unc:
            for p in np.round(tri[j], 2):
                by_pos.setdefault(tuple(p), []).append(int(j))
        for js in by_pos.values():
            r0 = find(js[0])
            for j in js[1:]:
                rj = find(j)
                if rj != r0:
                    parent[rj] = r0
        comp = {}
        for j in unc:
            comp.setdefault(find(int(j)), []).append(int(j))
        zones = [np.array(g) for g in comp.values() if area[g].sum() >= min_zone]
        zones.sort(key=lambda g: -area[g].sum())
        ggrid = _Grid(tri[ground], 4.0)
        gtris = tri[ground]
        wgrid = _Grid(tri[walls], 4.0)
        wtris = tri[walls]
        n_old_v, n_old_f = len(w.nav_v), len(w.nav_f)
        rid = max(f[3] for f in w.nav_f) + 1
        report = []
        for zi, g in enumerate(zones):
            # the navigation as it is now (old + zones done so far) and its border edges
            nv = np.array(w.nav_v, dtype=np.float64)
            nf = np.array([f[:3] for f in w.nav_f], dtype=np.int64)
            navtri = nv[nf]
            ngrid = _Grid(navtri, 4.0)
            adjn = np.array(navmesh.adjacency(nf.tolist())).reshape(-1, 3)
            bedges = [(int(nf[i, k]), int(nf[i, (k + 1) % 3])) for i, k in zip(*np.nonzero(adjn < 0))]
            border = np.array(sorted({v for e in bedges for v in e}), dtype=np.int64)
            zt = tri[g]
            lo, hi = zt.reshape(-1, 3).min(axis=0), zt.reshape(-1, 3).max(axis=0)
            # 1) the collision ground's own vertices: they sit right at the foot of walls, so the new
            #    navigation reaches the walls instead of stopping a grid step short
            cv = np.unique(np.round(zt.reshape(-1, 3), 2), axis=0)
            pts, taken = [], {}
            for p in cv[np.argsort(-cv[:, 2])]:
                # a stair riser has its top and bottom edge at the same XY: keep one of them (the tread above),
                # or the triangulation stands triangles on end there and every step becomes a hole
                key = (int(p[0] // 0.15), int(p[1] // 0.15))
                if any(abs(q[2] - p[2]) < 0.6 and np.hypot(q[0] - p[0], q[1] - p[1]) < 0.15
                       for dx in (-1, 0, 1) for dy in (-1, 0, 1) for q in taken.get((key[0] + dx, key[1] + dy), ())):
                    continue
                if _covered(p, navtri[ngrid.near(p)], 1.0):
                    continue
                taken.setdefault(key, []).append(p)
                pts.append(p)
            # 2) grid points on open ground, away from those vertices
            have = np.array(pts) if pts else np.zeros((0, 3))
            hgrid = {}
            for k, p in enumerate(have):
                hgrid.setdefault((int(p[0] // step), int(p[1] // step)), []).append(k)
            for gx in np.arange(lo[0], hi[0] + 1e-6, step):
                for gy in np.arange(lo[1], hi[1] + 1e-6, step):
                    q = np.array([gx, gy])
                    z = _ground_z(q, zt, (lo[2] + hi[2]) / 2, hi[2] + 0.1)
                    if z is None:
                        continue
                    p = np.array([gx, gy, z])
                    near = [k for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                            for k in hgrid.get((int(gx // step) + dx, int(gy // step) + dy), ())]
                    if near and np.min(np.linalg.norm(have[near] - p, axis=1)) < step * 0.4:
                        continue
                    if _covered(p, navtri[ngrid.near(p)], 1.0):
                        continue
                    pts.append(p)
            if not pts:
                continue
            pts = np.array(pts)
            # existing nav border vertices next to the zone; the border edges between them are forced into the
            # new triangulation, so old and new faces share exact edges (no seam the walker would stop at)
            bsel = [int(v) for v in border if lo[0] - 3 <= nv[v, 0] <= hi[0] + 3 and lo[1] - 3 <= nv[v, 1] <= hi[1] + 3
                    and lo[2] - 1.5 <= nv[v, 2] <= hi[2] + 1.5
                    and np.min(np.hypot(pts[:, 0] - nv[v, 0], pts[:, 1] - nv[v, 1])) < 3.0]
            pool = [('old', v, nv[v]) for v in bsel] + [('new', k, pts[k]) for k in range(len(pts))]
            at = {v: k for k, v in enumerate(bsel)}
            # long old border edges get points every `step` m: next to one long edge every new triangle would
            # be long too and fail max_edge, leaving a sliver hole the walker cannot cross (stitch later splits
            # the old face at the points that get used)
            cons = []
            bxy = nv[bsel][:, :2] if bsel else np.zeros((0, 2))
            for a, b in bedges:
                if a not in at or b not in at:
                    continue
                A, B = nv[a], nv[b]
                n = int(np.ceil(np.hypot(*(B[:2] - A[:2])) / step))
                mids = [A + (B - A) * k / n for k in range(1, n)]
                if any(len(bxy) and np.min(np.hypot(bxy[:, 0] - q[0], bxy[:, 1] - q[1])) < 0.05 for q in mids):
                    continue                        # already split by an earlier zone
                chain = [at[a]]
                for q in mids:
                    pool.append(('new', None, q))
                    chain.append(len(pool) - 1)
                chain.append(at[b])
                cons += list(zip(chain[:-1], chain[1:]))
            coords = [p for _, _, p in pool]
            tris, _ = navmesh.constrain([p[:2] for p in coords], navmesh.delaunay_np(coords), cons)
            cset = {(min(a, b), max(a, b)) for a, b in cons}
            kept = []
            for t in tris:
                p = np.array([coords[t[0]], coords[t[1]], coords[t[2]]])
                free = [(a, b) for a, b in ((0, 1), (1, 2), (2, 0))
                        if (min(t[a], t[b]), max(t[a], t[b])) not in cset]     # old border edges are fine as they are
                if any(np.linalg.norm(p[a, :2] - p[b, :2]) > max_edge for a, b in free):
                    continue
                n = np.cross(p[1] - p[0], p[2] - p[0])
                if n[2] <= 0 or n[2] / np.linalg.norm(n) < min_nz:
                    continue
                c = p.mean(axis=0)
                probes = [c] + [(p[a] + p[b]) / 2 * 0.7 + c * 0.3 for a, b in ((0, 1), (1, 2), (2, 0))]
                if any(_covered(q, navtri[ngrid.near(q)], 1.8) for q in probes):
                    continue                        # under / over existing nav closer than a man is tall
                if any(in_hole(q) for q in probes):
                    continue
                if not all(_covered(q, gtris[ggrid.near(q)], max_dz) for q in probes):
                    continue
                if any(_crosses_wall(p[a], p[b], wtris[wgrid.near((p[a] + p[b]) / 2, extra=max_edge)])
                       for a, b in free):
                    continue
                kept.append(t)
            if not kept:
                continue
            linked = any(pool[k][0] == 'old' for t in kept for k in t)
            if only_connected and not linked:
                report.append([float(area[g].sum()), 0, False])   # unreachable island (roof, wall top...)
                continue
            # append the zone at once: the next zones stitch to it like to the old navigation
            idx = {}
            faces = []
            for t in kept:
                f = []
                for k in t:
                    kind, ref, p = pool[k]
                    if kind == 'old':
                        f.append(ref)
                    else:
                        if k not in idx:
                            idx[k] = len(w.nav_v)
                            w.nav_v.append([float(x) for x in p])
                        f.append(idx[k])
                faces.append(f)
            # rooms: the zone split by a room_cell grid
            key_room = {}
            for f in faces:
                c = np.mean([w.nav_v[v] for v in f], axis=0)
                key = (int(c[0] // room_cell), int(c[1] // room_cell))
                if key not in key_room:
                    key_room[key] = rid
                    rid += 1
                assert rid < 1024, 'za dużo pokojów'
                n, dd = wobmod.plane(w.nav_v[f[0]], w.nav_v[f[1]], w.nav_v[f[2]])
                w.nav_f.append([f[0], f[1], f[2], key_room[key], 1, dd, n[0], n[1], n[2]])
            report.append([float(area[g].sum()), len(kept), linked])
        if len(w.nav_f) == n_old_f:
            return report
        w.flags = bytearray(w.flags) + bytearray([1] * (len(w.nav_f) - n_old_f))
        self._stitch_nav(n_old_v, n_old_f)
        return report

    # ---- writing ---------------------------------------------------------------------------------------------
    def render_copies(self, i):
        """Compiled trimesh copies the game actually draws a texpaint node with (mdb.Model.render_copies)."""
        if not hasattr(self, '_rc'):
            self._rc = {}
        if i not in self._rc:
            n = self.m.nodes[i]
            self._rc[i] = self.m.render_copies(n) if n.mesh and n.mesh['kind'] == 'texpaint' else []
        return self._rc[i]

    def _local_keys(self, n):
        return [tuple(r) for r in np.round(np.array(self.m.vertices(n), dtype=np.float64), 4)]

    def _write_node(self, i):
        n = self.m.nodes[i]
        q, t = world_transform(n)
        local = self.cur[i] - np.array(t) - np.array(self.offset)
        if abs(q[0]) < 0.999999:
            qi = _inv(q)
            local = np.array([qrot(qi, p) for p in local])
        self._write_mesh(n, self.faces(i), local, self.moved[i])
        # texpaint: the game draws the compiled copies -> same vertices there (matched by original local position)
        rcs = self.render_copies(i)
        if rcs:
            keys = self._local_keys(n)
            newpos = {keys[k]: local[k] for k in self.moved[i]}
            for rc in rcs:
                rkeys = self._local_keys(rc)
                rloc = np.array(self.m.vertices(rc), dtype=np.float64)
                rmoved = set()
                for k, kk in enumerate(rkeys):
                    if kk in newpos:
                        rloc[k] = newpos[kk]
                        rmoved.add(k)
                if rmoved:
                    self._write_mesh(rc, np.array(self.m.faces(rc), dtype=np.int64).reshape(-1, 3), rloc, rmoved)

    def _write_mesh(self, n, f, local, moved):
        """Write moved vertices (local coords), face planes, vertex normals and bbox of one mesh node."""
        voff, cnt = n.mesh['verts']
        for k in moved:
            struct.pack_into('<3f', self.d, voff + 12 * k, *local[k])
        loc = local.astype(np.float32).astype(np.float64)
        fn = np.cross(loc[f[:, 1]] - loc[f[:, 0]], loc[f[:, 2]] - loc[f[:, 0]])
        # stored face planes (trimesh / aabb face records: normal, d, material, 3 idx)
        if n.mesh['kind'] == 'trimesh':
            foff, fcnt = n.mesh['faces']
            mvset = moved
            for j in range(fcnt):
                if not (f[j, 0] in mvset or f[j, 1] in mvset or f[j, 2] in mvset):
                    continue
                ln = np.linalg.norm(fn[j])
                if ln < 1e-12:
                    continue
                nn = fn[j] / ln
                old = struct.unpack_from('<3f', self.d, foff + 32 * j)
                if np.dot(nn, old) < 0:      # keep the file's winding convention
                    nn = -nn
                struct.pack_into('<4f', self.d, foff + 32 * j, *nn, -float(np.dot(nn, loc[f[j, 0]])))
        # vertex normals: area-weighted face normals, welded by position, only around moved vertices
        noff, ncnt = n.mesh['normals']
        if ncnt == cnt:
            keys = [tuple(r) for r in np.round(loc, 4)]
            wanted = {keys[k] for k in moved}
            groups = {}
            for k, kk in enumerate(keys):
                if kk in wanted:
                    groups.setdefault(kk, []).append(k)
            acc = {kk: np.zeros(3) for kk in groups}
            for j in range(len(f)):
                for kk in {keys[c] for c in f[j]} & wanted:
                    acc[kk] += fn[j]
            for kk, ks in groups.items():
                s = acc[kk]
                ln = np.linalg.norm(s)
                if ln < 1e-12:
                    continue
                s = s / ln
                for k in ks:
                    old = struct.unpack_from('<3f', self.d, noff + 12 * k)
                    nn = s if np.dot(s, old) >= 0 or np.linalg.norm(old) == 0 else -s
                    struct.pack_into('<3f', self.d, noff + 12 * k, *nn)
        # node bounding box (trimesh body +16, local coords)
        if n.mesh['kind'] == 'trimesh':
            b = n.off + 164 + 16
            old = struct.unpack_from('<6f', self.d, b)
            mn, mx = loc.min(axis=0), loc.max(axis=0)
            struct.pack_into('<6f', self.d, b, *np.minimum(mn, old[:3]), *np.maximum(mx, old[3:]))

    def _rename(self, old, new):
        """Model name, root node (also as Anim24h animation root) and location dummy (<name>a):
        exact NUL-terminated names that do not continue an identifier on the left."""
        import re
        assert 0 < len(new) <= 15 and re.fullmatch(r'[a-z0-9_]+', new), 'nazwa: do 15 znaków a-z 0-9 _'
        hits = 0
        for o, n in ((old, new), (old + 'a', new + 'a')):
            o, n = o.encode(), n.encode()
            for mt in list(re.finditer(rb'(?<![A-Za-z0-9_])' + re.escape(o) + rb'\0', bytes(self.d))):
                k = mt.start()
                if len(n) > len(o):     # names sit in 64-byte fields padded with 0xdc / 0 after the NUL
                    assert all(c in (0, 0xdc) for c in self.d[k + len(o) + 1:k + len(n) + 1]), f'brak miejsca na nazwę @{k}'
                self.d[k:k + max(len(o), len(n)) + 1] = n + b'\0' + b'\xdc' * max(0, len(o) - len(n))
                hits += 1
        return hits

    def build(self, new_name):
        for i in self.moved:
            if self.moved[i]:
                self._write_node(i)
        # collision copies: .oct boxes and the walkmesh copy inside .wob
        w = self.walkmesh
        cv = self.world(w).astype(np.float32).astype(np.float64)
        wf = self.faces(w)
        boxes = [tuple(cv[f].min(axis=0)) + tuple(cv[f].max(axis=0)) for f in wf]
        self.oct.refit(boxes)
        for j, cf in enumerate(self.wob.col_f):
            for c in range(3):
                self.wob.col_v[cf[c]] = list(cv[wf[j, c]])
        if self.nav_changed:
            self.wob.write_navtail()
        old = self.m.name
        hits = self._rename(old, new_name)
        st = self.set_text
        st = st.replace(f'Name={old}\r', f'Name={new_name}\r').replace(f'Model={old}\r', f'Model={new_name}\r')
        files = {'mdb': bytes(self.d), 'oct': self.oct.write(), 'wob': self.wob.write(), 'set': st.encode('latin1')}
        files.update(getattr(self, 'extra', {}))
        return files, hits
