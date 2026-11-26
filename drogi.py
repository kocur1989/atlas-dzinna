r"""Roads on a new map (nowa_mapa.py, config key DROGI), built like the stream of woda.py:
  terrain   levelled across the road and sunk SINK m (profile along the road smoothed), blended back to the
            original ground over BLEND m beyond the road edge — done on the height grid before the mesh is made
  ribbons   trimesh nodes 4 cm above the (decimated) terrain along every road, split exactly at the lightmap tile
            borders (each node uses its tile's lightmap). fourCC TRSP / render list 15 like the official cobweb and
            root decals of gl09, so the texture's alpha blends the road edge into the grass:
              'sciezka'  zw_sciezka_01 = trn_sciezka_01 (path between grass, across = texture rows)
              'droga'    zw_droga_01   = trn_droga_02 | trn_droga_01 side by side (grass-dirt-dirt-grass,
                         across = texture columns)
            our copies carry an alpha that is 255 on the road and fades to 0 at the ribbon edge (the trn_ originals
            hold blend weights, mostly 0 = invisible on a trimesh)
  walkmesh  faces on a road get surface material 1 (Dirt): footstep sound
A road with "pas": false only levels the terrain (its surface is painted as ground, podloze.py).
Roads drawn from points in Blender: "srodek" (ground texture of the road's middle, or none) + "brzeg" (the edge:
'droga' / 'sciezka' = the game's road strip laid along the road with grass at its edges, a ground texture, or none);
"styl" = a preset of the two (STYLE). Baked into the ground decal (podloze.py) by road_profile(), the same profile the
Blender preview draws.
Config:
  "DROGI": [{"typ": "droga" | "sciezka", "szer": m, "pkt": [[x, y], ...]} ...]          model coordinates, or
  "DROGI": {"plik": "<drogi.json from obraz_na_teren>", "szerokosc": m}                image px -> model
           (a source picture of that width in metres, centred on the map; entries "typ" default by width)"""
import io, json, math, os
import numpy as np

SINK = 0.15            # m: road surface below the levelled ground
BLEND = 2.5            # m: back to the original ground beyond the road edge
ALONG = 6.0            # m: smoothing of the road's height profile along the road
LIFT = 0.04            # m: ribbon above the terrain
LIFT_STEP = 0.008      # m: extra lift per road (wider roads higher), so overlapping ribbons do not flicker
MAT_DIRT = 1           # surfacemat.2da: Dirt (walkable, footsteps on soil)
EDGE = {'sciezka': 1.7, 'droga': 1.35}        # ribbon half width = road half width x this (room for the fade)
REPEAT = {'sciezka': 5.0, 'droga': 6.0}       # m of road per texture repeat
TEX = {'sciezka': 'zw_sciezka_01', 'droga': 'zw_droga_01'}
# style (preset) -> (Polish name, default width m, edge: 'droga' | 'sciezka' | ground texture | None, middle texture or None)
STYLE = {
    'wiejska': ('Wiejska droga', 5.0, 'droga', None),
    'lesna': ('Leśna ścieżka', 3.0, 'sciezka', None),
    'ziemna': ('Ziemna droga (bez trawy na brzegach)', 5.0, None, 'trn_ziemia_02'),
    'bruk': ('Brukowana droga', 5.0, 'trn_klepisko_02', 'trn_brukszar_01'),
    'blotnista': ('Błotnista droga', 5.0, 'droga', 'trn_blotoc_01'),
}
PASY = ('droga', 'sciezka')                    # edges that are the game's road strips (laid along the road)


def _smooth(e0, e1, x):
    t = np.clip((x - e0) / max(e1 - e0, 1e-6), 0, 1)
    return t * t * (3 - 2 * t)


def road_reach(szer, brzeg):
    """half width of everything the road paints (edge included)"""
    hw = szer / 2
    return hw * (EDGE[brzeg] if brzeg in PASY else 1.3 if brzeg else 1.1)


def road_profile(d, szer, brzeg, srodek):
    """|distance to the centre line| (m) -> (middle weight, edge weight for textured edges); strip edges use the
    strip's own alpha. The Blender preview builds the same curves with Map Range nodes."""
    hw = szer / 2
    d = np.abs(d)
    if srodek:
        c = 1 - (_smooth(hw * 0.7, hw * 0.95, d) if brzeg else _smooth(hw * 0.85, hw * 1.1, d))
    else:
        c = np.zeros_like(d)
    e = (1 - _smooth(hw * 0.95, road_reach(szer, brzeg), d)) if (brzeg and brzeg not in PASY) else np.zeros_like(d)
    return c, e


def _catmull(pts, step):
    import woda
    return woda._catmull(pts, step)


def load(cfg_value, half):
    """config DROGI -> list of dicts with model-space 'pkt' (k, 2), 'szer', 'typ'"""
    if isinstance(cfg_value, dict):
        here = os.path.dirname(os.path.abspath(__file__))
        p = cfg_value['plik']
        p = p if os.path.isabs(p) else os.path.join(here, p)
        src = json.load(open(p, encoding='utf-8'))
        wpx, hpx = src['obraz_px']
        w = float(cfg_value.get('szerokosc', 2 * half))
        h = w * hpx / wpx
        out = []
        for r in src['drogi']:
            pts = [[x / wpx * w - w / 2, h / 2 - y / hpx * h] for x, y in r['pkt']]
            typ = r.get('typ') or ('droga' if r['szer'] >= 5 else 'sciezka')
            out.append(dict(pkt=pts, szer=float(r['szer']), typ=typ, nazwa=r.get('nazwa', '')))
        return out
    out = []
    for r in cfg_value:
        d = dict(pkt=r['pkt'], szer=float(r['szer']), typ=r.get('typ', 'sciezka'), nazwa=r.get('nazwa', ''),
                 pas=r.get('pas', True), styl=r.get('styl'))
        if d['styl'] in STYLE or 'srodek' in r or 'brzeg' in r:     # baked into the ground decal, no ribbon node
            st = STYLE.get(d['styl'], (None, None, 'droga', None))
            d['brzeg'] = r['brzeg'] if 'brzeg' in r else st[2]
            d['srodek'] = r['srodek'] if 'srodek' in r else st[3]
            d['typ'] = d['brzeg'] if d['brzeg'] in PASY else 'droga'
            d['pas'], d['nowa'] = False, True
        out.append(d)
    return out


class Drogi:
    def __init__(self, cfg_value, half, hsample, tileset=None):
        # tekstury pasów dróg z nazwą tilesetu (zt_xxx_droga): mogą leżeć luzem w Data (biblioteka tilesetów)
        # bez podmieniania dróg innych map; bez tilesetu stare wspólne zw_droga_01 / zw_sciezka_01
        self.tex = {t: f'{tileset}_{t}' for t in TEX} if tileset else dict(TEX)
        self.half = half
        self.roads = []
        for r in load(cfg_value, half):
            P = _catmull(r['pkt'], 1.0)
            # keep inside the map
            P = P[(np.abs(P[:, 0]) <= half - 0.5) & (np.abs(P[:, 1]) <= half - 0.5)]
            if len(P) < 3:
                continue
            s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
            T = np.gradient(P, axis=0)
            T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
            r.update(P=P, s=s, N=np.stack([-T[:, 1], T[:, 0]], -1), hw=r['szer'] / 2)
            self.roads.append(r)

    # ------------------------------------------------------------------ terrain
    def _nearest(self, r, x, y):
        """for points (m,) -> (distance to the centre line, index of the nearest sample)"""
        from scipy.spatial import cKDTree
        tree = r.setdefault('_tree', cKDTree(r['P']))
        d, k = tree.query(np.stack([x, y], -1))
        return d, k

    def carve(self, X, Y, H, hsample):
        """levelled, slightly sunk road bed on the height grid; returns the new H"""
        Hn = H.copy()
        for r in self.roads:
            prof = hsample(r['P'][:, 0], r['P'][:, 1])
            # smooth along the road (gaussian over ALONG m), ends kept
            k = int(ALONG)
            w = np.exp(-np.arange(-2 * k, 2 * k + 1) ** 2 / (2 * (ALONG / 2) ** 2))
            w /= w.sum()
            prof = np.convolve(np.pad(prof, 2 * k, mode='edge'), w, 'valid')
            r['prof'] = prof
            d, kk = self._nearest(r, X.ravel(), Y.ravel())
            d = d.reshape(X.shape)
            kk = kk.reshape(X.shape)
            target = prof[kk] - SINK
            t = np.clip((d - r['hw']) / BLEND, 0, 1)
            f = 1 - t * t * (3 - 2 * t)                    # 1 on the road, 0 beyond BLEND
            Hn = Hn * (1 - f) + target * f
        return Hn

    def on_road(self, x, y):
        m = np.zeros(len(x), bool)
        for r in self.roads:
            d, _ = self._nearest(r, x, y)
            m |= d <= r['hw']
        return m

    # ------------------------------------------------------------------ ribbons
    def ribbons(self, V, F, tiles, tile, lm_uv, lm_names, px, Mesh):
        """-> Mesh list (one per road type and lightmap tile), each with .transparent"""
        half = self.half
        surf = _Surface(V, F)
        per = {}                                       # (typ, ty, tx) -> (xy list, uv list)
        # overlapping ribbons at the same height flickered at junctions (zt_niv 2026-10-30): every road gets its own
        # lift (LIFT_STEP apart, wider roads on top); roads JOINED in Blender (splines of one curve object = the
        # same 'nazwa') form one element: a later (narrower) road drops its triangles lying on an earlier one
        order = sorted(range(len(self.roads)), key=lambda i: -self.roads[i]['szer'])
        lift = {i: LIFT + LIFT_STEP * (len(order) - k) for k, i in enumerate(order)}
        done = {}                                      # nazwa -> roads already laid in that group
        for ri in order:
            r = self.roads[ri]
            if not r.get('pas', True):                 # 'tylko teren': road painted as ground (podloze.py) instead
                continue
            typ = r['typ']
            grupa = done.setdefault(r.get('nazwa') or f'#{ri}', [])
            hw = r['hw'] * EDGE[typ]
            across = np.linspace(-1, 1, 7)
            P, N, s = r['P'], r['N'], r['s']
            rows = len(P)
            XY = (P[:, None, :] + N[:, None, :] * (across[None, :, None] * hw)).reshape(-1, 2)
            a = np.tile((across + 1) / 2, rows)            # 0..1 across
            b = np.repeat(s / REPEAT[typ], len(across))     # along
            UV = np.stack([b, a], -1) if typ == 'sciezka' else np.stack([a, b], -1)
            nc = len(across)
            tri = []
            for i in range(rows - 1):
                for j in range(nc - 1):
                    v00, v01 = i * nc + j, i * nc + j + 1
                    tri += [[v00, v01 + nc, v00 + nc], [v00, v01, v01 + nc]]
            if grupa:                                  # joined: skip what lies on the road surface of the group
                cen = XY[np.array(tri)].mean(1)
                pod = np.zeros(len(tri), bool)
                for g in grupa:
                    d, _ = self._nearest(g, cen[:, 0], cen[:, 1])
                    pod |= d <= g['hw']
                tri = [t for t, p in zip(tri, pod) if not p]
            grupa.append(r)
            for t in tri:
                poly = [(XY[q], UV[q]) for q in t]
                xs = [p[0][0] for p in poly]
                ys = [p[0][1] for p in poly]
                tx0 = int(np.clip(np.floor((min(xs) + half) / tile), 0, tiles - 1))
                tx1 = int(np.clip(np.floor((max(xs) + half) / tile), 0, tiles - 1))
                ty0 = int(np.clip(np.floor((min(ys) + half) / tile), 0, tiles - 1))
                ty1 = int(np.clip(np.floor((max(ys) + half) / tile), 0, tiles - 1))
                for ty in range(ty0, ty1 + 1):
                    for tx in range(tx0, tx1 + 1):
                        x0, y0 = -half + tx * tile, -half + ty * tile
                        c = _clip(poly, x0, x0 + tile, y0, y0 + tile)
                        if len(c) < 3:
                            continue
                        acc = per.setdefault((typ, ty, tx), [])
                        for k in range(1, len(c) - 1):
                            acc.append((c[0], c[k], c[k + 1], lift[ri]))
        out = []
        for (typ, ty, tx), tris in sorted(per.items()):
            xy = np.array([p[0] for t in tris for p in t[:3]])
            uv1 = np.array([p[1] for t in tris for p in t[:3]])
            lv = np.repeat([t[3] for t in tris], 3)
            # weld identical corners (of the same road: the lift is part of the key)
            key = np.round(np.column_stack([xy, uv1, lv]), 4)
            _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
            xy, uv1, lv = xy[first], uv1[first], lv[first]
            Fr = inv.reshape(-1, 3)
            Fr = Fr[(Fr[:, 0] != Fr[:, 1]) & (Fr[:, 1] != Fr[:, 2]) & (Fr[:, 0] != Fr[:, 2])]
            z = surf.z(xy[:, 0], xy[:, 1]) + lv
            Vr = np.column_stack([xy, z])
            cr = np.cross(Vr[Fr[:, 1]] - Vr[Fr[:, 0]], Vr[Fr[:, 2]] - Vr[Fr[:, 0]])
            flip = cr[:, 2] < 0
            Fr[flip] = Fr[flip][:, [0, 2, 1]]
            Nr = np.zeros_like(Vr)
            np.add.at(Nr, Fr.reshape(-1), np.repeat(np.cross(Vr[Fr[:, 1]] - Vr[Fr[:, 0]],
                                                             Vr[Fr[:, 2]] - Vr[Fr[:, 0]]), 3, axis=0))
            Nr /= np.maximum(np.linalg.norm(Nr, axis=1, keepdims=True), 1e-9)
            x0, y0 = -half + tx * tile, -half + ty * tile
            uv0 = np.stack([lm_uv(Vr[:, 0], x0, tile, px), lm_uv(Vr[:, 1], y0, tile, px)], -1)
            m = Mesh(f'droga_{typ[0]}{ty:x}{tx:x}', Vr, Nr, uv0, uv1, Fr, diffuse=self.tex[typ], lightmap=lm_names[(ty, tx)])
            m.transparent = True
            out.append(m)
        return out

    # ------------------------------------------------------------------ textures
    def textures(self):
        return ribbon_textures({x['typ'] for x in self.roads if x.get('pas', True)}, self.tex)


def ribbon_rgba(typ):
    """RGBA float image of a ribbon type with the edge fade; across = columns ('droga') or rows ('sciezka')"""
    import w1res, dds_zapis
    r = w1res.ResIndex()
    rgba = lambda n: dds_zapis.read_rgba(r.get(n, w1res.T_DDS))
    if typ == 'sciezka':
        img = rgba('trn_sciezka_01')
        h = img.shape[0]
        v = (np.arange(h) + 0.5) / h
        img[..., 3] = 255 * _fade(v, 0.14, 0.34)[:, None]
        return img
    a, b = rgba('trn_droga_02'), rgba('trn_droga_01')        # grass|dirt + dirt|grass
    img = np.concatenate([a, b], 1)[:, ::2]
    w = img.shape[1]
    u = (np.arange(w) + 0.5) / w
    img[..., 3] = 255 * _fade(u, 0.06, 0.24)[None, :]
    return img


def ribbon_textures(used, nazwy=None):
    import dds_zapis
    nazwy = nazwy or TEX
    return {nazwy[t] + '.dds': dds_zapis.dds_dxt5(ribbon_rgba(t)) for t in ('sciezka', 'droga') if t in used}


def _fade(t, e0, e1):
    """0 at the edges (t < e0 or t > 1 - e0), 1 inside (e1 .. 1 - e1), smooth between"""
    d = np.minimum(t, 1 - t)
    x = np.clip((d - e0) / (e1 - e0), 0, 1)
    return x * x * (3 - 2 * x)


def _clip(poly, x0, x1, y0, y1):
    """Sutherland-Hodgman: polygon of (xy, uv) against an axis-aligned rectangle; attributes interpolated"""
    def cut(pts, inside, inter):
        res = []
        for i in range(len(pts)):
            a, b = pts[i - 1], pts[i]
            ia, ib = inside(a[0]), inside(b[0])
            if ib:
                if not ia:
                    res.append(inter(a, b))
                res.append(b)
            elif ia:
                res.append(inter(a, b))
        return res

    def lerp(a, b, t):
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

    pts = [(np.asarray(p, float), np.asarray(q, float)) for p, q in poly]
    for ax, lim, keep_low in ((0, x0, False), (0, x1, True), (1, y0, False), (1, y1, True)):
        if not pts:
            break
        ins = (lambda p, ax=ax, lim=lim: p[ax] <= lim + 1e-9) if keep_low else \
              (lambda p, ax=ax, lim=lim: p[ax] >= lim - 1e-9)
        pts = cut(pts, ins, lambda a, b, ax=ax, lim=lim: lerp(a, b, (lim - a[0][ax]) / (b[0][ax] - a[0][ax])))
    return pts


class _Surface:
    """height of the decimated terrain mesh (V, F) at points: the ribbon sits on what is drawn, not on the grid"""
    def __init__(self, V, F, cell=2.0):
        self.V, self.F, self.cell = V, F, cell
        lo = V[F][:, :, :2].min(1)
        hi = V[F][:, :, :2].max(1)
        self.o = V[:, :2].min(0)
        self.bins = {}
        for i, (a, b) in enumerate(zip(np.floor((lo - self.o) / cell).astype(int), np.floor((hi - self.o) / cell).astype(int))):
            for gx in range(a[0], b[0] + 1):
                for gy in range(a[1], b[1] + 1):
                    self.bins.setdefault((gx, gy), []).append(i)

    def z(self, x, y):
        out = np.zeros(len(x))
        V, F = self.V, self.F
        for k, (px, py) in enumerate(zip(x, y)):
            g = (int((px - self.o[0]) // self.cell), int((py - self.o[1]) // self.cell))
            best = None
            for i in self.bins.get(g, ()):
                a, b, c = V[F[i]]
                d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
                if abs(d) < 1e-12:
                    continue
                l1 = ((b[1] - c[1]) * (px - c[0]) + (c[0] - b[0]) * (py - c[1])) / d
                l2 = ((c[1] - a[1]) * (px - c[0]) + (a[0] - c[0]) * (py - c[1])) / d
                l3 = 1 - l1 - l2
                if min(l1, l2, l3) >= -1e-6:
                    best = l1 * a[2] + l2 * b[2] + l3 * c[2]
                    break
            out[k] = best if best is not None else np.nan
        if np.isnan(out).any():                            # outside every face (map edge): nearest vertex height
            from scipy.spatial import cKDTree
            bad = np.isnan(out)
            _, j = cKDTree(V[:, :2]).query(np.stack([x[bad], y[bad]], -1))
            out[bad] = V[j, 2]
        return out
