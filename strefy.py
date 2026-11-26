r"""Open / closed zones of a new map (config key STREFY, Blender panel 'drogi, trawa, drzewa' frame 'Strefy').

The unmodified game takes at most ~131 000 walkmesh (collision) triangles (AABB tree pool 2 MB) and 1024 nav rooms.
A big map with detailed relief has far more (Wilcze Doły 512 m: 331 000), so like CDPR on the Outskirts only a part
of the map is walkable: roads with fences, behind the fence no way in. Closed zone =
  - no navigation (Geralt cannot walk there),
  - terrain simplified (RTIN height error up to 'blad' m instead of MESH_ERR, ramp over PRZEJSCIE m from the edge),
  - walkmesh = the same simplified mesh (grass grows on the walkmesh and must lie on the drawn terrain); when even
    that is too much, only up to some metres behind the fence (further on no grass: it is not drawn that far anyway).
STREFY = {'tylko_drogi': bool  open = a band 'pas' m on each side of every road, the rest closed,
          'pas': 15.0, 'blad': 1.0,
          'zamkniete': [[[x, y], ...], ...]  closed polygons (model coordinates),
          'otwarte':   [[[x, y], ...], ...]  open polygons (win over everything: a village square in a closed forest)}
Pure numpy (also runs inside Blender, which has no scipy)."""
import numpy as np

PRZEJSCIE = 8.0          # m: the terrain error grows from MESH_ERR at the zone edge to 'blad' over this distance
KOL_MIN = 4.0            # m: walkmesh always kept this far behind the edge of the open zone
WALK_MAX = 120000        # walkmesh triangles we aim at (game limit ~131 072)
LIMIT_GRY = 131072
WEJSCIE_R = 12.0         # m: always open around the entrance


def on(cfg):
    """STREFY of a config (or the STREFY value itself) -> the dict when zones are set up, else None"""
    s = cfg.get('STREFY') if isinstance(cfg, dict) and 'STREFY' in cfg else cfg
    if not isinstance(s, dict):
        return None
    return s if (s.get('tylko_drogi') or s.get('zamkniete') or s.get('otwarte')) else None


def in_poly(x, y, poly):
    """points (any shape) inside a simple polygon (even-odd rule)"""
    P = np.asarray(poly, np.float64)
    out = np.zeros(np.shape(x), bool)
    if len(P) < 3:
        return out
    for (x1, y1), (x2, y2) in zip(P, np.roll(P, -1, 0)):
        dy = y2 - y1 if y2 != y1 else 1e-12
        out ^= ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / dy + x1)
    return out


def _stamp(mask, x0, step, samples, radius):
    """mask (rows y, cols x on a regular grid from x0 with step) |= discs of radius around the samples"""
    n_y, n_x = mask.shape
    for (px, py), r in zip(samples, radius):
        k = int(np.ceil(r / step))
        cx, cy = int(round((px - x0) / step)), int(round((py - x0) / step))
        a, b = max(cx - k, 0), min(cx + k + 1, n_x)
        c, d = max(cy - k, 0), min(cy + k + 1, n_y)
        if a >= b or c >= d:
            continue
        gx = x0 + np.arange(a, b) * step - px
        gy = x0 + np.arange(c, d) * step - py
        mask[c:d, a:b] |= gx[None, :] ** 2 + gy[:, None] ** 2 <= r * r


def road_samples(drogi_cfg, half):
    """config DROGI -> (points (k, 2) every metre, half widths (k,)) of all roads"""
    import drogi
    pts, hw = [], []
    for r in drogi.load(drogi_cfg, half) if drogi_cfg else []:
        if len(r['pkt']) < 2:
            continue
        P = drogi._catmull(r['pkt'], 1.0)
        pts.append(P)
        hw.append(np.full(len(P), float(r['szer']) / 2))
    if not pts:
        return np.zeros((0, 2)), np.zeros(0)
    return np.concatenate(pts), np.concatenate(hw)


def open_mask(s, half, step, drogi_cfg=None, entry=None):
    """-> (n, n) bool on the map grid (row = y from -half, column = x, spacing step): True = open (walkable)"""
    n = int(round(2 * half / step)) + 1
    c = np.linspace(-half, half, n)
    X, Y = np.meshgrid(c, c)
    if s.get('tylko_drogi'):
        m = np.zeros((n, n), bool)
        P, hw = road_samples(drogi_cfg, half)
        _stamp(m, -half, step, P, hw + float(s.get('pas', 15.0)))
    else:
        m = np.ones((n, n), bool)
    for poly in s.get('zamkniete') or []:
        m &= ~in_poly(X, Y, poly)
    for poly in s.get('otwarte') or []:
        m |= in_poly(X, Y, poly)
    if entry is not None:
        _stamp(m, -half, step, [entry], [WEJSCIE_R])
    return m


def distance(mask, step, cap):
    """approximate distance (m) of every grid point from the True points of mask, up to cap (octagonal dilation)"""
    d = np.where(mask, 0.0, np.inf)
    cur = mask.copy()
    k = 0
    while k * step < cap and not cur.all():
        k += 1
        nb = cur.copy()
        nb[1:] |= cur[:-1]
        nb[:-1] |= cur[1:]
        nb[:, 1:] |= cur[:, :-1]
        nb[:, :-1] |= cur[:, 1:]
        if k % 2 == 0:                                  # diagonal steps every other ring -> close to Euclidean
            nb[1:, 1:] |= cur[:-1, :-1]
            nb[1:, :-1] |= cur[:-1, 1:]
            nb[:-1, 1:] |= cur[1:, :-1]
            nb[:-1, :-1] |= cur[1:, 1:]
        d[nb & ~cur] = k * step
        cur = nb
    return d


def error_scale(dist, mesh_err, blad):
    """factor for rtin.rtin_errors(H, scale): 1 in the open zone, mesh_err / blad PRZEJSCIE m behind the edge"""
    t = np.clip(np.nan_to_num(dist, posinf=1e9) / PRZEJSCIE, 0, 1)
    return mesh_err / (mesh_err + (max(blad, mesh_err) - mesh_err) * t)


def walk_keep(face_dist, open_faces, budget=WALK_MAX):
    """faces of the terrain -> (keep mask, distance behind the fence up to which the walkmesh reaches or None = all)
    face_dist: distance of each face from the open zone (m), open_faces: faces in the open zone"""
    keep = np.ones(len(face_dist), bool)
    if keep.sum() <= budget:
        return keep, None
    must = open_faces | (face_dist <= KOL_MIN)
    rest = np.where(~must)[0]
    room = max(budget - int(must.sum()), 0)
    order = rest[np.argsort(face_dist[rest], kind='stable')][:room]
    keep = must.copy()
    keep[order] = True
    reach = float(face_dist[order].max()) if len(order) else KOL_MIN
    return keep, reach


def estimate(H, half, step, mesh_err, s, drogi_cfg=None, entry=None, cache=None, tile_cells=None):
    """walkmesh estimate for the Blender counter: -> dict(teren, walkmesh, otwarte (fraction), zasieg)
    H: (n, n) heights (without the road beds); cache: dict kept between calls (fine / coarse face counts)"""
    import rtin
    n = H.shape[0]
    cache = {} if cache is None else cache
    blad = float(s.get('blad', 1.0)) if s else mesh_err
    key = (H.shape, float(np.round(H, 2).sum()), float(np.abs(np.diff(H, axis=0)).sum()), mesh_err, blad)
    if cache.get('key') != key:
        tc = int(tile_cells or n - 1)
        cache.clear()
        cache['key'] = key
        for name, e in (('fine', mesh_err), ('coarse', blad)):
            F = rtin.rtin_mesh(rtin.rtin_errors(H, None if e == mesh_err else np.full(H.shape, mesh_err / e)),
                               n, mesh_err, tc)
            cnt = np.zeros(n * n)
            np.add.at(cnt, F[:, 0], 1.0)               # each face counted at its first vertex (area-faithful enough)
            cache[name] = cnt.reshape(n, n)
    fine, coarse = cache['fine'], cache['coarse']
    if not s:
        t = int(fine.sum())
        return dict(teren=t, walkmesh=t, otwarte=1.0, zasieg=None)
    m = open_mask(s, half, step, drogi_cfg, entry)
    d = distance(m, step, 2 * half)
    sc = error_scale(d, mesh_err, blad)                 # 1 .. mesh_err / blad
    w = (1 / sc - 1) / max(blad / mesh_err - 1, 1e-9)   # 0 fine .. 1 coarse
    per = (fine * (1 - w) + coarse * w).ravel()
    wm, reach = per.sum(), None
    if wm > WALK_MAX:                                   # like walk_keep: nearest to the open zone first
        dd = d.ravel()
        order = np.argsort(dd, kind='stable')
        cum = np.cumsum(per[order])
        must = per[dd <= KOL_MIN].sum()
        k = int(np.searchsorted(cum, WALK_MAX))
        wm = max(WALK_MAX, must)
        reach = max(float(dd[order][min(k, len(order) - 1)]), KOL_MIN)
    return dict(teren=int(per.sum()), walkmesh=int(wm), otwarte=float(m.mean()), zasieg=reach)
