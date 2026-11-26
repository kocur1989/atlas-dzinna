r"""Ground painted with a brush (roads, paths, mud, cobbles, sand ...) on our maps (nowa_mapa.py, config PODLOZE).

Our terrain is one grass + one rock texture per lightmap tile. Painted ground goes on top of it the same way as the
road ribbons of drogi.py (which the game draws fine): per lightmap tile with paint, one decal trimesh = the terrain
triangles of that tile under the paint, lifted LIFT m, with a texture BAKED for that tile:
  rgb   = the painted game ground textures (trn_*: their rgb; their alpha holds texpaint blend weights) tiled every
          'skala' m, layered in order (later layers over earlier ones)
  alpha = the union of the painted masks -> soft edges where the brush was soft
  uv1   = the tile itself (0..1), uv0 = the tile's lightmap, fourCC TRSP like the ribbons
Walkmesh faces under paint (mask > 0.5, the topmost layer wins) get that layer's surface material: footsteps, and
no grass (grass grows only on Grass materials) - except ground of the 'Trawa' group, which stays Grass.

Masks: grey PNG per texture, white = painted, row 0 = north (like the grass masks), painted in Blender (section 5).
Config key PODLOZE (mapy\<tileset>.json):
  {"px_na_m": 16, "warstwy": [{"tekstura": "trn_ziemia_02", "skala": 4.0, "maska": "_obszary/zt_drg/podloze/trn_ziemia_02.png"}]}
  optional per layer: "kat" = degrees the texture is turned (stripes of furrow textures run along that direction),
            "material" = walkmesh material of the layer instead of the catalogue one
  px_na_m = baked texture pixels per metre (16 = 6 cm, 32 = 3 cm, default); the decal is cut into chunks of
            <= 2048 px (64 m at 32), only where there is paint / a road; 2048 px = 5.6 MB
usage: podloze.py katalog     (re)writes _obszary\baza\podloze.json + miniatures _obszary\baza\podloze\<name>.png"""
import io, json, os, re, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CATALOG = os.path.join(HERE, '_obszary', 'baza', 'podloze.json')
MINI = __import__('sciezki').zasob('_obszary', 'baza', 'podloze')
T_DDS = 2033
MARGINES_TEKSELI = 16       # zapas tekstury kawałka nakładki na każdym brzegu (szwy przy filtrowaniu i mipmapach)
LIFT = 0.004               # m above the terrain: the game's litter (trawa_set10/14) lies 0.6-2 cm high and a
                           # higher decal covered it (2026-10-31); same triangles as the terrain, so no flicker
MAX_PX = 2048
# far from where one can walk the decal sits higher: 4 mm is below the depth-buffer precision 150-300 m from the camera,
# so the far terrain (rock walls, hills at the map border) flickered between terrain and decal while the camera moved
# (test 2026-11-24, also seen since the first wizard maps); nobody walks there and 20 cm is invisible from far away
LIFT_DALEKO = 0.20
LIFT_OD, LIFT_DO = 12.0, 50.0   # m from the walkable area: 4 mm up to LIFT_OD, LIFT_DALEKO from LIFT_DO on


def lift_od_obszaru(d):
    """decal lift (m) for points d m away from the walkable area"""
    t = np.clip((np.asarray(d, np.float64) - LIFT_OD) / (LIFT_DO - LIFT_OD), 0, 1)
    return LIFT + (LIFT_DALEKO - LIFT) * t * t * (3 - 2 * t)
# group: (Polish name, Blender icon, surface material (surfacemat.2da), default texture repeat in m, name prefixes)
GRUPY = [
    ('drogi', 'Drogi, ścieżki, ziemia', 'CURVE_PATH', 1, 4.0,
     ('trn_droga', 'trn_sciezka', 'trn_koleiny', 'trn_klepisko', 'trn_ziemia', 'trn_trn_ziemia', 'trn_ziemskiby')),
    ('bloto', 'Błoto, kałuże, dno', 'MOD_FLUIDSIM', 13, 4.0, ('trn_bloto', 'trn_kaluza', 'trn_bagnodno', 'trn_dno')),
    ('bruk', 'Bruk i płyty', 'MESH_GRID', 15, 3.0, ('trn_bruk', 'trn_1000bruk', 'trn_plyty', 'trn_most')),
    ('piach', 'Piach, żwir, węgiel', 'SEQ_PREVIEW', 16, 4.0, ('trn_piach', 'trn_trn_piach', 'trn_zwirek', 'trn_wegiel')),
    ('runo', 'Ściółka, porosty', 'OUTLINER_OB_FORCE_FIELD', 14, 4.0, ('trn_sciolka', 'trn_porosty')),
    ('trawa', 'Trawa (bez zmiany kroków)', 'OUTLINER_OB_CURVES', 3, 6.0, ('trn_trawa', 'trn_1000trw')),
    ('skaly', 'Skały, skarpy, lód', 'MESH_ICOSPHERE', 4, 6.0,
     ('trn_skal', 'trn_skarp', 'trn_jaskin', 'trn_glacier')),
]
ZASLEPKI = {'trn_droga_03', 'trn_dno_pl', 'trn_skaly_pl'}    # placeholder art (text, flat purple / red)
# edge / strip textures: in the game laid ALONG a road (half grass, ruts, rows) - tiled by a brush they make stripes
KIERUNKOWE = {'trn_droga_01', 'trn_droga_02', 'trn_sciezka_01', 'trn_koleiny_01', 'trn_ziemskiby_01',
              'trn_ziemskiby_02', 'trn_ziemskiby_03'}
# shown first in the menu: plain ground that tiles without a pattern, good for roads and paths
POLECANE = ['trn_klepisko_02', 'trn_ziemia_02', 'trn_ziemia_01', 'trn_klepisko_01', 'trn_ziemia_03',
            'trn_klepisko_03', 'trn_blotoc_01', 'trn_bruk_05', 'trn_brukszar_01']
MAT_OVERRIDE = {'trn_kaluza_01': 6, 'trn_zwirek_01': 28, 'trn_zwirek_02': 28}      # puddle: shallow water, gravel
NAZWY = {'droga': 'droga', 'sciezka': 'ścieżka', 'koleiny': 'koleiny', 'klepisko': 'klepisko', 'ziemia': 'ziemia',
         'ziemskiby': 'ziemia ze skibami', 'blotoa': 'błoto A', 'blotob': 'błoto B', 'blotoc': 'błoto C',
         'blotod': 'błoto D', 'blotoe': 'błoto E', 'kaluza': 'kałuża', 'bagnodno': 'dno bagna', 'dno': 'dno',
         'dno1000': 'dno (duże)', 'bruk': 'bruk', 'brukszar': 'bruk szary', 'bruk2': 'bruk 2', 'bruk3': 'bruk 3',
         '1000bruk': 'bruk (duży)', 'plyty': 'płyty', 'most': 'deski mostu', 'piach': 'piach', 'zwirek': 'żwirek',
         'wegiel': 'węgiel', 'sciolka': 'ściółka', 'porosty': 'porosty', 'trawa': 'trawa', '1000trw': 'trawa (duża)',
         '1000trw2': 'trawa 2 (duża)', 'skal1000': 'skała (duża)', 'skaly': 'skały', 'skarpa': 'skarpa',
         'skarpaa': 'skarpa A', 'jaskin': 'jaskinia', 'glacier': 'lodowiec', 'glacier2': 'lodowiec 2',
         'glacier3': 'lodowiec 3'}


def _res():
    import w1res
    return w1res.ResIndex()


def _group(name):
    for g in GRUPY:
        if name.startswith(g[5]):
            return g
    return None


RECZNE = {'trn_bruk2_1000': 'bruk 2 (duży)', 'trn_bruk3_1000': 'bruk 3 (duży)', 'trn_bruk_1000': 'bruk (duży)',
          'trn_1000bruk': 'bruk (duży) 2', 'trn_skal1000': 'skała (duża)', 'trn_skal1000b': 'skała (duża) b',
          'trn_skal1000c': 'skała (duża) c', 'trn_skal1000d': 'skała (duża) d', 'trn_most_l17': 'deski mostu',
          'trn_dno1000': 'dno (duże)', 'trn_dno_pl': 'dno płaskie', 'trn_skaly_pl': 'skały płaskie',
          'trn_trn_ziemia_0': 'ziemia 0', 'trn_trn_piach_01': 'piach 0', 'trn_jaskin_mk01': 'jaskinia 1',
          'trn_jaskin_mk02': 'jaskinia 2', 'trn_jaskin_mk03': 'jaskinia 3', 'trn_jaskin_mk04': 'jaskinia 4',
          'trn_jaskin_mk05': 'jaskinia 5'}


def _nazwa(name):
    if name in RECZNE:
        return RECZNE[name]
    core = name[4:]
    core = core[4:] if core.startswith('trn_') else core
    m = re.match(r'([a-z0-9]+?)_?(\d+[a-z]?|\d*)$', core.replace('_1000', '1000'))
    base, num = (m.group(1), m.group(2)) if m else (core, '')
    txt = NAZWY.get(base, base.replace('_', ' '))
    return f'{txt} {num.lstrip("0") or num}'.strip() if num else txt


def katalog():
    """all game ground textures (trn_*, without normal / spec maps and old copies) -> catalogue + miniatures"""
    import dds_zapis
    from PIL import Image
    r = _res()
    names = sorted(n for (n, t) in r.idx if t == T_DDS and n.startswith('trn_')
                   and not re.search(r'(_n|_s|_b|_h|_old|_a)$', n) and n != 'trn_aaaa')
    os.makedirs(MINI, exist_ok=True)
    for f in os.listdir(MINI):
        os.remove(os.path.join(MINI, f))
    out = {}
    for n in names:
        g = _group(n)
        if not g or n in ZASLEPKI:
            continue
        img = dds_zapis.read_rgba(r.get(n, T_DDS))[..., :3]
        if img.mean() < 12:                                      # black placeholders (trn_bagnodno_01, ziemia_0)
            continue
        mini = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).resize((96, 96), Image.LANCZOS)
        mini.save(os.path.join(MINI, f'{n}.png'))
        out[n] = {'nazwa': _nazwa(n) + (' (paski)' if n in KIERUNKOWE else ''), 'grupa': g[0], 'skala': g[4],
                  'material': MAT_OVERRIDE.get(n, g[3]), 'paski': n in KIERUNKOWE,
                  'kolor': [round(float(c), 1) for c in img.reshape(-1, 3).mean(0)], 'px': img.shape[1]}
    os.makedirs(os.path.dirname(CATALOG), exist_ok=True)
    json.dump(out, open(CATALOG, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return out


_CAT = None


def catalog():
    global _CAT
    if _CAT is None:
        _CAT = json.load(open(CATALOG, encoding='utf-8')) if os.path.exists(CATALOG) else katalog()
    return _CAT


def layers_of(cfg):
    if not cfg:
        return []
    return [l for l in cfg.get('warstwy', []) if l.get('tekstura') and l.get('maska')]


def _mask(path, size=None):
    from PIL import Image
    p = path if os.path.isabs(path) else os.path.join(HERE, path)
    im = Image.open(p).convert('L')
    if size and im.size != size:
        im = im.resize(size, Image.BILINEAR)
    return np.asarray(im, np.float32) / 255.0                    # row 0 = north


class Podloze:
    def __init__(self, cfg, half, tile, roads=None):
        """roads = config DROGI: styled roads add their fill textures as layers under the painted ones"""
        self.half, self.tile = half, tile
        self.layers = layers_of(cfg)
        self.ppm = float(cfg.get('px_na_m', 32)) if cfg else 32.0
        self.masks = [_mask(l['maska']) for l in self.layers]
        self.cat = catalog()
        self.n_fill = 0
        # roads drawn from points: middle texture + edge, baked under the brush-painted layers
        self.drogi = []
        if roads:
            import drogi
            for r in drogi.load(roads, half):
                if not r.get('nowa'):
                    continue
                P = drogi._catmull(r['pkt'], 0.5)
                if len(P) < 2:
                    continue
                T = np.gradient(P, axis=0)
                T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
                s_ = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
                reach = drogi.road_reach(r['szer'], r['brzeg'])
                self.drogi.append(dict(brzeg=r['brzeg'], srodek=r['srodek'], P=P, T=T,
                                       N=np.stack([-T[:, 1], T[:, 0]], -1), s=s_, reach=reach, szer=r['szer'],
                                       lo=P.min(0) - reach, hi=P.max(0) + reach))
            self.drogi.sort(key=lambda p: p['szer'])          # wider roads on top
        self._pas_img = {}
        self.lift_xy = None          # optional (x, y) -> lift in m (nowa_mapa: lift_od_obszaru by zones), else LIFT

    def __bool__(self):
        return bool(self.layers) or bool(self.drogi)

    def _tiled(self, tex, sk, px_m):
        """game ground texture resized so one repeat of sk m has sk * px_m pixels"""
        from PIL import Image
        import dds_zapis
        key = ('tex', tex, round(sk, 3), round(px_m, 3))
        if key not in self._pas_img:
            src = dds_zapis.read_rgba(_res().get(tex, T_DDS))[..., :3]
            side = max(8, int(round(sk * px_m)))
            self._pas_img[key] = np.asarray(Image.fromarray(np.clip(src, 0, 255).astype(np.uint8))
                                            .resize((side, side), Image.LANCZOS), np.float64)
        return self._pas_img[key]

    def _bake_drogi(self, X, Y, px_m, acc_rgb, acc_a):
        """roads: edge (game strip along the road / ground texture) and the middle texture over it, with the soft
        cross profile of drogi.road_profile - the same the Blender preview shows"""
        import drogi
        from PIL import Image
        from scipy.spatial import cKDTree
        for p in self.drogi:
            if X.max() < p['lo'][0] or X.min() > p['hi'][0] or Y.max() < p['lo'][1] or Y.min() > p['hi'][1]:
                continue
            sel = (X >= p['lo'][0]) & (X <= p['hi'][0]) & (Y >= p['lo'][1]) & (Y <= p['hi'][1])
            q = np.stack([X[sel], Y[sel]], -1)
            dist, k = cKDTree(p['P']).query(q)
            v = q - p['P'][k]
            d = (v * p['N'][k]).sum(1)
            al = p['s'][k] + (v * p['T'][k]).sum(1)
            ok = (np.abs(d) < p['reach']) & (al > -0.3) & (al < p['s'][-1] + 0.3)
            c, e = drogi.road_profile(d, p['szer'], p['brzeg'], p['srodek'])
            col = np.zeros((len(d), 3))
            ea = np.zeros(len(d))
            xs, ys = X[sel], Y[sel]
            if p['brzeg'] in drogi.PASY:                      # the game's strip, across x along
                key = (p['brzeg'], round(p['reach'], 2), round(px_m, 3))
                if key not in self._pas_img:
                    img = drogi.ribbon_rgba(p['brzeg'])
                    across = max(4, int(round(2 * p['reach'] * px_m)))
                    along = max(4, int(round(drogi.REPEAT[p['brzeg']] * px_m)))
                    size = (across, along) if p['brzeg'] == 'droga' else (along, across)
                    self._pas_img[key] = np.asarray(Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
                                                    .resize(size, Image.LANCZOS), np.float64)
                tex = self._pas_img[key]
                a = np.clip((d / p['reach'] + 1) / 2, 0, 0.9999)
                b = (al / drogi.REPEAT[p['brzeg']]) % 1.0
                h, w = tex.shape[:2]
                t = tex[(b * h).astype(int) % h, (a * w).astype(int)] if p['brzeg'] == 'droga' else \
                    tex[(a * h).astype(int), (b * w).astype(int) % w]
                col, ea = t[:, :3], t[:, 3] / 255.0
            elif p['brzeg']:                                   # a ground texture as the edge
                sk = self.cat.get(p['brzeg'], {}).get('skala', 4.0)
                src = self._tiled(p['brzeg'], sk, px_m)
                side = src.shape[0]
                col = src[(np.floor(ys / sk * side).astype(int)) % side, (np.floor(xs / sk * side).astype(int)) % side]
                ea = e
            if p['srodek']:
                sk = self.cat.get(p['srodek'], {}).get('skala', 4.0)
                src = self._tiled(p['srodek'], sk, px_m)
                side = src.shape[0]
                mid = src[(np.floor(ys / sk * side).astype(int)) % side, (np.floor(xs / sk * side).astype(int)) % side]
                col = col * (1 - c[:, None]) + mid * c[:, None]
                ea = ea * (1 - c) + c
            ta = ea * ok
            idx = np.nonzero(sel)
            cur, ca = acc_rgb[idx], acc_a[idx]
            acc_rgb[idx] = cur * (1 - ta[:, None]) + col * ta[:, None]
            acc_a[idx] = ca * (1 - ta) + ta

    def road_materials(self, x, y, mats, keep=()):
        """walkmesh faces on a road from points: the material of its middle texture (else its edge, else Dirt)"""
        import drogi
        from scipy.spatial import cKDTree
        out = np.array(mats).copy()
        q = np.stack([np.asarray(x), np.asarray(y)], -1)
        for p in self.drogi:
            tex = p['srodek'] or (p['brzeg'] if p['brzeg'] not in drogi.PASY else None)
            m = int(self.cat.get(tex, {}).get('material', drogi.MAT_DIRT)) if tex else drogi.MAT_DIRT
            dist, _ = cKDTree(p['P']).query(q)
            sel = (dist <= p['szer'] / 2) & ~np.isin(out, list(keep))
            out[sel] = m
        return out

    def sample(self, x, y):
        """-> (k, m) mask values of every layer at model points"""
        out = []
        for M in self.masks:
            h, w = M.shape
            u = (np.asarray(x) + self.half) / (2 * self.half) * w - 0.5
            v = (self.half - np.asarray(y)) / (2 * self.half) * h - 0.5
            x0 = np.clip(np.floor(u).astype(int), 0, w - 1)
            y0 = np.clip(np.floor(v).astype(int), 0, h - 1)
            x1, y1 = np.clip(x0 + 1, 0, w - 1), np.clip(y0 + 1, 0, h - 1)
            fx, fy = np.clip(u - x0, 0, 1), np.clip(v - y0, 0, 1)
            out.append((M[y0, x0] * (1 - fx) + M[y0, x1] * fx) * (1 - fy) + (M[y1, x0] * (1 - fx) + M[y1, x1] * fx) * fy)
        return np.array(out) if out else np.zeros((0, len(np.atleast_1d(x))))

    def materials(self, x, y, mats, keep=()):
        """walkmesh materials under paint: the topmost layer with mask > 0.5 (faces whose material is in keep stay)"""
        s = self.sample(x, y)
        out = np.array(mats).copy()
        for k, l in enumerate(self.layers):
            m = int(l.get('material', self.cat.get(l['tekstura'], {}).get('material', 1)))   # layer's own first
            sel = (s[k] > 0.5) & ~np.isin(out, list(keep))
            out[sel] = m
        return out

    # ---------------------------------------------------------------- baked tile textures + decal meshes
    def _tile_rgba(self, x0, y0, n, size):
        """baked RGBA (n, n, 4) of one chunk of `size` m; row r = y0 + (r + 0.5) / n * size (south first: v = row / n)"""
        import dds_zapis
        from PIL import Image
        r = _res()
        c = (np.arange(n) + 0.5) / n * size
        X, Y = np.meshgrid(x0 + c, y0 + c)
        acc_rgb = np.zeros((n, n, 3))
        acc_a = np.zeros((n, n))
        s = self.sample(X.ravel(), Y.ravel()).reshape(len(self.layers), n, n)
        for k, l in enumerate(self.layers):
            if k == self.n_fill and self.drogi:
                self._bake_drogi(X, Y, n / size, acc_rgb, acc_a)
            a = s[k]
            if a.max() <= 0.002:
                continue
            sk = float(l.get('skala') or self.cat.get(l['tekstura'], {}).get('skala', 4.0))
            src = dds_zapis.read_rgba(r.get(l['tekstura'], T_DDS))[..., :3]
            side = max(8, int(round(sk * n / size)))                # texture px for one repeat at this resolution
            src = np.asarray(Image.fromarray(np.clip(src, 0, 255).astype(np.uint8)).resize((side, side), Image.LANCZOS),
                             np.float64)
            Xl, Yl = X, Y
            if l.get('kat'):                                       # kierunek pasków (skiby wzdłu zagonu), stopnie
                ka = np.radians(float(l['kat']))
                Xl, Yl = X * np.cos(ka) + Y * np.sin(ka), -X * np.sin(ka) + Y * np.cos(ka)
            ix = (np.floor((Xl - 0.0) / sk * side).astype(int)) % side
            iy = (np.floor((Yl - 0.0) / sk * side).astype(int)) % side
            tex = src[iy, ix]
            acc_rgb = acc_rgb * (1 - a[..., None]) + tex * a[..., None]
            acc_a = acc_a * (1 - a) + a
        if self.n_fill >= len(self.layers) and self.drogi:
            self._bake_drogi(X, Y, n / size, acc_rgb, acc_a)
        rgb = acc_rgb / np.maximum(acc_a, 1e-6)[..., None]
        return np.concatenate([rgb, 255 * acc_a[..., None]], -1), acc_a

    def _chunks(self, tiles, k):
        """chunks of k m (inside the lightmap tiles) that carry paint or a road -> [(ty, tx, cy, cx, x0, y0)]"""
        out = []
        per = int(round(self.tile / k))
        g = np.arange(0.5, k, 1.0)
        for ty in range(tiles):
            for tx in range(tiles):
                for cy in range(per):
                    for cx in range(per):
                        x0 = -self.half + tx * self.tile + cx * k
                        y0 = -self.half + ty * self.tile + cy * k
                        near = any(not (x0 + k < p['lo'][0] or x0 > p['hi'][0] or y0 + k < p['lo'][1]
                                        or y0 > p['hi'][1]) for p in self.drogi)
                        if not near:
                            gx, gy = np.meshgrid(x0 + g, y0 + g)
                            if self.sample(gx.ravel(), gy.ravel()).max(initial=0) <= 0.01:
                                continue
                        out.append((ty, tx, cy, cx, x0, y0))
        return out

    def build(self, V, F, sel, tiles, lm_uv, lm_names, px, Mesh, tileset, budget=None):
        """V, F terrain mesh (model coords), sel = faces that may carry ground (not under water) ->
        (meshes, {name.dds: bytes}). The decal is cut into chunks small enough for px_na_m at <= 2048 px each;
        budget = how many more model nodes the skeleton takes: bigger chunks (less sharp) when needed"""
        import dds_zapis
        from drogi import _Surface, _clip
        k = float(self.tile)
        while k * self.ppm > MAX_PX and k / 2 >= 16:
            k /= 2
        chunks = self._chunks(tiles, k)
        while budget is not None and len(chunks) > budget and k < self.tile:
            k *= 2
            chunks = self._chunks(tiles, k)
        n = int(min(MAX_PX, 2 ** round(np.log2(max(64, k * self.ppm)))))
        self.info = dict(kawalek=k, px=n, cm=100.0 * k / n, ile=len(chunks))
        surf = _Surface(V, F)
        T = V[F]
        lo_t, hi_t = T[:, :, :2].min(1), T[:, :, :2].max(1)
        meshes, files = [], {}
        # margines 16 tekseli z sąsiedniego podłoża: UV kawałka trafia w środek tekstury, więc filtrowanie z
        # zawijaniem i mipmapy (z daleka) nie mieszają drugiego, pustego brzegu (cienka ciemna kreska na drodze
        # wzdłuż granic kawałków, test w grze 2026-11-23)
        pad = MARGINES_TEKSELI * k / n
        kp = k + 2 * pad
        for ty, tx, cy, cx, x0, y0 in chunks:
            rgba, alpha = self._tile_rgba(x0 - pad, y0 - pad, n, kp)
            cov = alpha > 0.004
            for _ in range(2):                                 # dilate by 2 px
                c = cov.copy()
                c[1:] |= cov[:-1]; c[:-1] |= cov[1:]; c[:, 1:] |= cov[:, :-1]; c[:, :-1] |= cov[:, 1:]
                cov = c
            ii = np.cumsum(np.cumsum(np.pad(cov, ((1, 0), (1, 0))).astype(np.int64), 0), 1)
            fi = np.where(sel & (hi_t[:, 0] > x0) & (lo_t[:, 0] < x0 + k) & (hi_t[:, 1] > y0) & (lo_t[:, 1] < y0 + k))[0]
            tris = []
            for f in fi:
                poly = _clip([(V[j][:2], V[j][:2]) for j in F[f]], x0, x0 + k, y0, y0 + k)
                if len(poly) < 3:
                    continue
                xy = np.array([q[0] for q in poly])
                a0 = np.clip(np.floor((xy.min(0) - [x0 - pad, y0 - pad]) / kp * n).astype(int), 0, n - 1)
                a1 = np.clip(np.ceil((xy.max(0) - [x0 - pad, y0 - pad]) / kp * n).astype(int), 0, n - 1)
                if ii[a1[1] + 1, a1[0] + 1] - ii[a0[1], a1[0] + 1] - ii[a1[1] + 1, a0[0]] + ii[a0[1], a0[0]] <= 0:
                    continue
                for q in range(1, len(xy) - 1):
                    tris.append((xy[0], xy[q], xy[q + 1]))
            if not tris:
                continue
            P = np.array(tris).reshape(-1, 2)
            key = np.round(P, 4)
            _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
            xy = P[first]
            Fr = inv.reshape(-1, 3)
            Fr = Fr[(Fr[:, 0] != Fr[:, 1]) & (Fr[:, 1] != Fr[:, 2]) & (Fr[:, 0] != Fr[:, 2])]
            lift = self.lift_xy(xy[:, 0], xy[:, 1]) if self.lift_xy else LIFT
            vt = np.column_stack([xy, surf.z(xy[:, 0], xy[:, 1]) + lift])
            cr = np.cross(vt[Fr[:, 1]] - vt[Fr[:, 0]], vt[Fr[:, 2]] - vt[Fr[:, 0]])
            flip = cr[:, 2] < 0
            Fr[flip] = Fr[flip][:, [0, 2, 1]]
            Nr = np.zeros_like(vt)
            np.add.at(Nr, Fr.reshape(-1), np.repeat(np.cross(vt[Fr[:, 1]] - vt[Fr[:, 0]], vt[Fr[:, 2]] - vt[Fr[:, 0]]),
                                                    3, axis=0))
            Nr /= np.maximum(np.linalg.norm(Nr, axis=1, keepdims=True), 1e-9)
            tx0, ty0 = -self.half + tx * self.tile, -self.half + ty * self.tile
            uv0 = np.stack([lm_uv(vt[:, 0], tx0, self.tile, px), lm_uv(vt[:, 1], ty0, self.tile, px)], -1)
            uv1 = np.stack([(vt[:, 0] - x0 + pad) / kp, (vt[:, 1] - y0 + pad) / kp], -1)
            tag = f'{ty:x}{tx:x}{cy:x}{cx:x}'
            tex = f'{tileset}_p{tag}'
            m = Mesh(f'podloze_{tag}', vt, Nr, uv0, uv1, Fr, diffuse=tex, lightmap=lm_names[(ty, tx)])
            m.transparent = True
            meshes.append(m)
            files[f'{tex}.dds'] = dds_zapis.dds_dxt5(rgba)
        return meshes, files

def _smooth_noise(size, cell, rng):
    """value noise: random values on a coarse grid, bilinear up to (size, size), about -1..1"""
    k = size // cell + 2
    g = rng.standard_normal((k, k))
    t = np.arange(size) / cell
    i = t.astype(int)
    f = t - i
    f = f * f * (3 - 2 * f)
    a = g[i][:, i] * (1 - f)[None, :] + g[i][:, i + 1] * f[None, :]
    b = g[i + 1][:, i] * (1 - f)[None, :] + g[i + 1][:, i + 1] * f[None, :]
    return a * (1 - f)[:, None] + b * f[:, None]


def maska_z_drog(roads_cfg, half, size=2048, typ=None, seed=1):
    """road curves (config DROGI, model coords) -> soft mask (size, size), row 0 = north: full on the road,
    fading to 0 over the outer part of its width with a little noise, so the edge is not a ruler line.
    numpy only (runs inside Blender too)"""
    import drogi
    rs = [r for r in (drogi.load(roads_cfg, half) if roads_cfg and 'P' not in roads_cfg[0] else roads_cfg)
          if typ is None or r['typ'] == typ]
    out = np.zeros((size, size), np.float32)
    if not rs:
        return out
    m_px = 2 * half / size
    noise = _smooth_noise(size, 24, np.random.default_rng(seed)) * 0.25
    for r in rs:
        P = drogi._catmull(r['pkt'], m_px)
        hw = r['szer'] / 2
        reach = hw * 1.3
        rp = int(np.ceil(reach / m_px)) + 1
        d = np.full((size, size), np.inf, np.float32)
        oy, ox = np.mgrid[-rp:rp + 1, -rp:rp + 1]
        for x, y in P:                                       # stamp the distance around every centre-line sample
            cx, cy = (x + half) / m_px, (half - y) / m_px
            ix, iy = int(cx), int(cy)
            xs, ys = ix + ox, iy + oy
            ok = (xs >= 0) & (xs < size) & (ys >= 0) & (ys < size)
            dd = np.hypot(xs + 0.5 - cx, ys + 0.5 - cy) * m_px
            np.minimum.at(d, (ys[ok], xs[ok]), dd[ok].astype(np.float32))
        t = np.clip((d - hw * 0.75) / (hw * 0.5) + noise, 0, 1)
        out = np.maximum(out, 1 - t * t * (3 - 2 * t))
    return out


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.argv[1:2] == ['katalog']:
        c = katalog()
        from collections import Counter
        print(len(c), 'tekstur:', dict(Counter(v['grupa'] for v in c.values())), '->', CATALOG)
    else:
        print(__doc__)
