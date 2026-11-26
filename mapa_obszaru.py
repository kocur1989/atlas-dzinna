r"""Area map + minimap of a new map (2026-10-22): without them the player marker never shows ('regions map
'reg<tileset>' ... doesn't exist! THE MAP IS FROZEN NOW').

How the engine does it (witcher.exe, reverse engineered and checked on 7 official areas):
  * name = .are RegMapOverride (else the tileset); resources reg<name>.bmp (type 1) + reg<name>.2da (2017),
    map<name>.dds (big map, A8R8G8B8 1024^2, no mips), mini<name>.dds (minimap, DXT5 with mips, alpha = paper edge),
    fog<name>.dds (unexplored overlay: the same blank parchment in every area), each with a .txi (2022)
  * reg BMP: 1024^2 8-bit indexed, uncompressed; index = region (row of the 2DA, 0 reserved), exactly TWO pixels
    with index 255 = calibration points
  * the area has waypoints tagged wp_special_near / wp_special_far; the pixel farther from the image centre belongs
    to wp_special_far. scale s = |far - near| (world) / |far - near| (pixels)
  * pixel (px, py from the top of the BMP) -> u = px - 511.5, v = 511.5 - py;
    world = c + s R(psi + 180 deg) (u, v), psi = yaw of the model's dummy 'north' (incl. its parent)
  * map / mini / fog DDS are stored upside down relative to the BMP (row 0 of the DDS = bottom of the map)
Our models get 'north' turned by 180 deg (mdb_transplant.add_north) -> psi + 180 = 0: the map is axis aligned,
image up = world +y, right = +x; c = map centre (1500, 1500), s from MAP_MARGIN.
usage: mapa_obszaru.py <map> [--install [adv]]    e.g. mapa_obszaru.py zt_wlk --install
       build: writes the map files into _obszary\<tileset>; --install also puts 'north' into the built model and
       installs model + map files + waypoints + .are RegMapOverride into the adventure (nothing else changes)."""
import json, math, os, shutil, struct, sys, time
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dds_zapis, gff, wob
from w1res import ResIndex
from sciezki import w_kopii

HERE = os.path.dirname(os.path.abspath(__file__))
ADV = __import__('sciezki').PRZYGODA
BACKUP = w_kopii('przygoda')
T_BMP, T_2DA, T_DDS, T_TXI, T_ARE, T_GIT, T_MDB = 1, 2017, 2033, 2022, 2012, 2023, 2070
N = 1024
C0 = 511.5
MAP_MARGIN = 1.12                    # map side = 2 * HALF * this (room for the torn paper edge)
NEAR_PX, FAR_PX = (612, 512), (912, 212)
TXI = b'mipmap 0\r\nondemand 1\r\ndownsamplemax 0\r\n'
TEMPLATE = 'l08_mod_0'               # paper edge (mini alpha) and blank parchment (fog) of the Kaer Morhen valley map
HOLE_JASKINIA_M2 = 6.0               # m^2: w jaskini wypełniane tylko okruchy (filary to skała)
HOLE_M2 = 2500.0                     # m^2: smaller holes in the nav (buildings, boulders) are not drawn as edges
STRREF = 880                         # region name in dialog_*.tlk ("Krajobraz, dolina"); config key MAP_STRREF


def calibration(half, centre=(1500.0, 1500.0)):
    s = 2 * half * MAP_MARGIN / N
    c = np.array(centre)

    def world(px, py):
        return c + s * np.array([px - C0, C0 - py])
    return s, c, world


def _heights(build, ts):
    H = np.load(os.path.join(build, f'{ts}_wysokosci.npy'))
    info = json.load(open(os.path.join(build, f'{ts}_info.json')))
    return H, info['half'], info.get('step', 1.0)


def _sample(H, half, x, y):
    """bilinear height at model coords (x, y arrays), clamped to the grid"""
    n = H.shape[0]
    fx = np.clip((x + half) / (2 * half) * (n - 1), 0, n - 1.001)
    fy = np.clip((y + half) / (2 * half) * (n - 1), 0, n - 1.001)
    ix, iy = fx.astype(int), fy.astype(int)
    tx, ty = fx - ix, fy - iy
    h00, h10, h01, h11 = H[iy, ix], H[iy, ix + 1], H[iy + 1, ix], H[iy + 1, ix + 1]
    return (h00 * (1 - tx) + h10 * tx) * (1 - ty) + (h01 * (1 - tx) + h11 * tx) * ty


def _pixel_grid(half):
    """world-model coords (x, y) of every pixel centre of the displayed map (row 0 = top = +y)"""
    s, c, _ = calibration(half, (0.0, 0.0))
    px = np.arange(N) + 0.5 - 0.5          # pixel index -> u = px - 511.5
    u = px - C0
    X = np.broadcast_to(u[None, :] * s, (N, N))
    Y = np.broadcast_to((C0 - px)[:, None] * s, (N, N))
    return X, Y, s


def _nav_mask(build, ts, half, dziury_m2=HOLE_M2):
    w = wob.Wob(open(os.path.join(build, f'{ts}.wob'), 'rb').read())
    s, c, _ = calibration(half)
    img = Image.new('L', (N, N), 0)
    dr = ImageDraw.Draw(img)
    for a, b, cc, *_ in w.nav_f:
        dr.polygon([((w.nav_v[k][0] - c[0]) / s + C0, C0 - (w.nav_v[k][1] - c[1]) / s) for k in (a, b, cc)], fill=255)
    nav = np.asarray(img) > 127
    from scipy import ndimage                     # holes under buildings / rocks (< HOLE_M2) are not drawn as shores
    lab, k = ndimage.label(ndimage.binary_fill_holes(nav) & ~nav)
    if k:
        small = np.concatenate([[False], ndimage.sum(np.ones_like(nav), lab, range(1, k + 1)) < dziury_m2 / s ** 2])
        nav = nav | small[lab]
    return nav.astype(np.float64)


def _mapa_jaskini(paper, nav, edge, h, s, ink):
    """mapa obszaru jaskini (2026-11-24): podłoga = czysty papier z warstwicami TYLKO podłogi, skała wokół przyciemniona
    i kreskowana przy ścianach, wyraźna linia ściany. Zwykły rysunek cieniował siatkę wysokości, która pod podziemiem ma
    sztuczną „skałę” 8 m wyżej: grube ciemne pasy wokół każdej ściany zjadały wąskie korytarze i przesuwały obrys."""
    from scipy import ndimage
    rgb = paper[..., :3].astype(np.float64).copy()
    pod = nav > 0.5
    skala = ~pod
    odl = ndimage.distance_transform_edt(skala) * s               # m od podłogi (w skale)
    k = np.where(skala, 0.16 + 0.22 * np.clip(1 - odl / 6.0, 0, 1), 0.0)[..., None]
    rgb = rgb * (1 - k) + ink * k
    hatch = ((np.arange(N)[:, None] + np.arange(N)[None, :]) % 7 < 2)
    pas = skala & (odl < 4.0) & hatch                             # kreskowanie skały przy ścianie
    rgb[pas] = rgb[pas] * 0.55 + ink * 0.45
    hp = np.where(pod, h, np.nan)
    if pod.any():
        wn = ndimage.binary_erosion(pod, iterations=2)
        hs = ndimage.gaussian_filter(np.where(pod, h, np.nanmean(hp)), 2.0 / s)
        ci = max(1.0, round(float(np.nanmax(hp) - np.nanmin(hp)) / 10, 1))
        band = np.floor(hs / ci)
        cont = ((np.abs(np.diff(band, axis=0, prepend=band[:1])) + np.abs(np.diff(band, axis=1, prepend=band[:, :1]))) > 0) & wn
        rgb[cont] = rgb[cont] * 0.6 + ink * 0.4
    sciana = (ndimage.binary_dilation(pod, iterations=1) & ~pod) | (pod & ~ndimage.binary_erosion(pod, iterations=1))
    rgb[sciana] = rgb[sciana] * 0.2 + ink * 0.8
    return rgb


def _plan_kanalow(build, ts, X, Y):
    """plan komórek kanałów (kanaly_siec.py zapisuje <ts>_plan_mapa.npz): typ (0 skała, 1 chodnik, 2 woda, 3 okno)
    i maska pomieszczeń / nisz w pikselach mapy -> (typ, pom) albo None"""
    p = os.path.join(build, f'{ts}_plan_mapa.npz')
    if not os.path.exists(p):
        return None
    d = np.load(p)
    typ, pom, H, cell = d['typ'], d['pom'], float(d['H']), float(d['cell'])
    n = typ.shape[0]
    i = np.clip(((X + H) / cell).astype(int), 0, n - 1)
    j = np.clip(((Y + H) / cell).astype(int), 0, n - 1)
    return typ[j, i], pom[j, i]


def _mapa_kanalow(paper, t, pom, s, ink):
    """mapa obszaru kanałów jak mapgl04 z gry (2026-11-24): skała = pergamin z poziomym kreskowaniem gęstym przy
    korytarzach, chodniki czysty jasny papier, woda złotą ochrą z gęstym poziomym kreskowaniem, obrys korytarzy
    cienką czerwonobrązową linią"""
    from scipy import ndimage
    rgb = paper[..., :3].astype(np.float64).copy()
    otw = (t == 1) | (t == 2)
    skala = ~otw
    odl = ndimage.distance_transform_edt(skala) * s
    wiersz = np.arange(N)[:, None] + np.zeros((1, N), int)
    k = np.where(skala, 0.12 * np.clip(1 - odl / 12.0, 0, 1), 0.0)[..., None]
    rgb = rgb * (1 - k) + ink * k
    kr = skala & (wiersz % 5 == 0)
    sila = (0.5 * np.clip(1 - odl / 30.0, 0, 1))[kr][:, None]
    rgb[kr] = rgb[kr] * (1 - sila) + ink * sila
    ch = t == 1
    rgb[ch] = rgb[ch] * 0.7 + np.array([238.0, 225.0, 192.0]) * 0.3
    w = t == 2
    rgb[w] = rgb[w] * 0.35 + np.array([212.0, 168.0, 78.0]) * 0.65
    wk = w & (wiersz % 3 == 0)
    rgb[wk] = rgb[wk] * 0.45 + ink * 0.55
    obrys = ndimage.binary_dilation(otw, iterations=1) & ~otw
    rgb[obrys] = rgb[obrys] * 0.15 + np.array([118.0, 50.0, 36.0]) * 0.85
    return rgb


def _mini_kanalow(t, pom):
    """minimapa kanałów jak minigl04: czarne tło, chodniki jasnoszare (jaśniej przy wodzie), pomieszczenia i nisze
    szare, woda niebieska"""
    from scipy import ndimage
    col = np.zeros(t.shape + (3,))
    ch = t == 1
    col[ch] = (172.0, 172.0, 164.0)
    col[ch & pom] = (122.0, 122.0, 118.0)
    przy = ch & ndimage.binary_dilation(t == 2, iterations=2)
    col[przy] = (206.0, 206.0, 198.0)
    w = t == 2
    szum = np.random.default_rng(4).normal(0, 6, t.shape)
    col[w] = np.stack([30 + szum, 94 + szum, 152 + szum], -1)[w]
    return col


def _plan_krypty(build, ts, X, Y):
    """plan komórek krypty (krypty_siec.py: <ts>_plan_mapa.npz z 'pod' = tekstura posadzki) w pikselach mapy
    -> (otwarte, sala, posadzka, nazwy tekstur posadzki) albo None"""
    p = os.path.join(build, f'{ts}_plan_mapa.npz')
    if not os.path.exists(p):
        return None
    d = np.load(p)
    if 'pod' not in d:
        return None
    typ, H, cell = d['typ'], float(d['H']), float(d['cell'])
    n = typ.shape[0]
    i = np.clip(((X + H) / cell).astype(int), 0, n - 1)
    j = np.clip(((Y + H) / cell).astype(int), 0, n - 1)
    return typ[j, i] > 0, d['pom'][j, i], d['pod'][j, i], [str(t) for t in d['tekstury']]


def _mapa_krypty(paper, otw, sala, s, ink):
    """mapa obszaru krypty jak mapg35 z gry (2026-11-24): posadzka jasnym papierem, skała przy ścianach kreskowana
    na krzyż i gęsto rysowanymi głazami (krawędzie komórek Woronoja z losowych punktów, zanikające w głąb skały),
    gruba linia ściany; filary hal = skała w środku sali (ciemne kropki)"""
    from scipy import ndimage
    rgb = paper[..., :3].astype(np.float64).copy()
    skala = ~otw
    odl = ndimage.distance_transform_edt(skala) * s
    pas = skala & (odl < 9.0)
    k = np.where(pas, 0.10 * np.clip(1 - odl / 9.0, 0, 1), 0.0)[..., None]
    rgb = rgb * (1 - k) + ink * k
    yy, xx = np.mgrid[0:N, 0:N]
    krzyz = (((xx + yy) % 6 == 0) | ((xx - yy) % 6 == 0)) & skala & (odl < 3.0)
    rgb[krzyz] = rgb[krzyz] * 0.6 + ink * 0.4
    rng = np.random.default_rng(35)
    ziarna = (rng.random((N, N)) < s * s / 2.5) & pas & (odl > 0.6)       # ~1 głaz na 2,5 m2 przy ścianie
    if ziarna.any():
        _, (jn, in_) = ndimage.distance_transform_edt(~ziarna, return_indices=True)
        lab = jn * N + in_
        kraw = np.zeros((N, N), bool)
        kraw[:, 1:] |= lab[:, 1:] != lab[:, :-1]
        kraw[1:, :] |= lab[1:, :] != lab[:-1, :]
        kraw &= pas & (odl > 0.5) & (odl < 7.0)
        sila = (0.75 * np.clip(1 - odl / 7.0, 0, 1))[kraw][:, None]
        rgb[kraw] = rgb[kraw] * (1 - sila) + ink * sila
    rgb[otw] = rgb[otw] * 0.62 + np.array([240.0, 228.0, 196.0]) * 0.38
    rgb[otw & sala] = rgb[otw & sala] * 0.9 + np.array([226.0, 210.0, 170.0]) * 0.1
    obrys = ndimage.binary_dilation(otw, iterations=2) & ~otw
    rgb[obrys] = rgb[obrys] * 0.15 + ink * 0.85
    return rgb


def _mini_krypty(otw, pod, tekstury, X, Y, ri):
    """minimapa krypty jak minig35: czarne tło, posadzka widziana z góry teksturami gry, przyciemniona przy ścianach,
    jasny obrys"""
    import io
    from scipy import ndimage
    col = np.zeros(otw.shape + (3,))
    for k, nazwa in enumerate(tekstury):
        m = otw & (pod == k)
        if not m.any():
            continue
        try:
            img = np.asarray(Image.open(io.BytesIO(ri.get(nazwa, T_DDS))).convert('RGB').resize((256, 256)),
                             np.float64)
        except Exception:
            img = np.full((2, 2, 3), 128.0)
        sk = 1.0 if 'schody' in nazwa else 4.0
        u = ((X[m] / sk) % 1.0 * (img.shape[1] - 1)).astype(int)
        v = ((Y[m] / sk) % 1.0 * (img.shape[0] - 1)).astype(int)
        col[m] = img[v, u]
    odl = ndimage.distance_transform_edt(otw)
    col *= np.clip(0.55 + 0.12 * odl, 0.55, 1.0)[..., None] * 1.15
    obrys = ndimage.binary_dilation(otw, iterations=1) & ~otw
    col[obrys] = (150.0, 146.0, 138.0)
    return col


def _mapa_bagna(rgb, paper, inside, gra, lam, s, ink, cfg, podklad=False, hp=None):
    """mapa obszaru bagien jak mapgl25 z gry (2026-11-24, BAGNA_PLAN krok 4): woda = gęste poziome kreskowanie
    brązowym tuszem na pergaminie (podklad: niebieskoszary podkład i jasna poświata przy brzegu jak mapgl12), linia
    brzegu podwójna (ciemny kontur i cieńsza równoległa linia kilka pikseli w głąb lądu, pas między nimi lekko
    przyciemniony), ląd w obszarze gry czystym papierem z delikatnym cieniem rzeźby (bez poziomic), kładki jak deski"""
    import mapa_rysunki
    from scipy import ndimage
    m, din, dout = mapa_rysunki._maski['woda']
    wet = m > 0.5
    poziom = (((cfg.get('WODA') or {}).get('bagno') or {}).get('poziom'))
    if hp is not None and poziom is not None:                    # linia wody z wysokości terenu w pełnej rozdzielczości
        wet = (hp < float(poziom) - 0.01) & ndimage.binary_dilation(wet, iterations=4)   # (maska Woda: pół rozdzielczości
        din = ndimage.distance_transform_edt(wet)                                       # dawała schodki na brzegu)
        dout = ndimage.distance_transform_edt(~wet)
    out = rgb.copy()
    gp = gra[..., None]                                          # w obszarze gry: papier zamiast rysunku rzeźby
    czysty = paper[..., :3] * (1 - np.clip((0.75 - lam) * 0.5, 0, 0.25))[..., None] + ink * 0.0
    out = out * (1 - gp) + czysty * gp
    wiersz = np.arange(N)[:, None] + np.zeros((1, N), int)
    w = wet[..., None]
    woda = out * 0.78 + np.array([214.0, 160.0, 82.0]) * 0.22    # ciepły złotobrązowy ton wody (mapgl25)
    if podklad:
        woda = woda * 0.6 + np.array([150.0, 168.0, 165.0]) * 0.4
        hal = np.clip(1 - din / 7.0, 0, 1)[..., None] * 0.45
        woda = woda * (1 - hal) + np.array([236.0, 228.0, 200.0]) * hal
    kr = (wiersz % 3 == 0)[..., None]
    kr2 = (wiersz % 3 == 1)[..., None]
    woda = np.where(kr, woda * 0.3 + ink * 0.7, np.where(kr2, woda * 0.8 + ink * 0.2, woda))
    out = out * (1 - w) + woda * w
    lad = ~wet
    czarny = np.array([40.0, 26.0, 12.0])
    pas = lad & (dout > 1.0) & (dout < 5.5)                      # brązowa obwódka wyspy między dwiema liniami
    out[pas] = out[pas] * 0.7 + np.array([150.0, 102.0, 52.0]) * 0.3
    l1 = lad & (dout <= 2.0)                                     # gruby ciemny kontur brzegu
    out[l1] = out[l1] * 0.12 + czarny * 0.88
    l2 = lad & (np.abs(dout - 5.8) < 0.8)                        # druga, cieńsza linia w głąb lądu
    out[l2] = out[l2] * 0.4 + ink * 0.6
    from PIL import ImageDraw
    kl = (((cfg.get('WODA') or {}).get('bagno') or {}).get('kladki') or [])
    if kl:                                                       # kładki: dwie kreski wzdłuż i deski w poprzek
        img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(img)
        px = lambda x, y: (x / s + C0, C0 - y / s)
        for k in kl:
            a = math.radians(k['azymut'])
            t = np.array([math.cos(a), math.sin(a)])
            nn = np.array([-t[1], t[0]])
            c, L, W = np.array(k['pkt']), k['dlugosc'], k['szerokosc']
            for zn in (-1, 1):
                d.line([px(*(c - t * L / 2 + nn * zn * W / 2)), px(*(c + t * L / 2 + nn * zn * W / 2))],
                       fill=tuple(int(v) for v in ink), width=1)
            for u in np.arange(-L / 2, L / 2 + 1e-6, max(0.9, 1.6 * s)):
                d.line([px(*(c + t * u - nn * W / 2)), px(*(c + t * u + nn * W / 2))],
                       fill=tuple(int(v) for v in ink), width=1)
        out = np.asarray(img, np.float64)
    return out


def _shade(H, half, X, Y, s, light=(-0.6, 0.6, 0.55)):
    from scipy import ndimage
    h = ndimage.gaussian_filter(_sample(H, half, X, Y), 1.5 / s)   # the relief, not the 1 m grid's dimples
    gy, gx = np.gradient(h, s)
    gy = -gy                                    # rows go down = -y
    nrm = np.stack([-gx, -gy, np.ones_like(h)], -1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    L = np.array(light) / np.linalg.norm(light)
    return h, np.clip(nrm @ L, 0, 1), nrm[..., 2]


def render(build, ts, styl=None, cfg=None):
    """-> (map RGBA, mini RGBA) in DISPLAY orientation (row 0 = top of the map), uint8
    styl 'jaskinia' (config key STYL_MAPY): minimap like the game's caves — walkable floor grey with a pale outline,
    everything beyond the walls black
    cfg: the map's config — its water, roads, trees and buildings are drawn on the big map (mapa_rysunki.py)"""
    ri = ResIndex()
    H, half, step = _heights(build, ts)
    X, Y, s = _pixel_grid(half)
    inside = (np.abs(X) <= half) & (np.abs(Y) <= half)
    h, lam, nz = _shade(H, half, X, Y, s)
    # jaskinia: dziura w nawigacji to prawdziwa skała (filar w pętli korytarzy) — wypełniane tylko okruchy (strome garby
    # podłogi); 2500 m² zamalowywało filar i tunel wokół niego znikał z minimapy (test 2026-11-24)
    nav = _nav_mask(build, ts, half, HOLE_JASKINIA_M2 if styl == 'jaskinia' else HOLE_M2)
    if cfg and cfg.get('WODA'):
        # water deeper than the ford is left out of the nav (no wading there): on both maps it is still WATER, not grey
        # 'unwalkable' land with the jagged outline of the nav triangles (game test 2026-11-23)
        import mapa_rysunki
        wm = mapa_rysunki._water_mask(cfg['WODA'], ts, half, s, N, lambda x, y: _sample(H, half, x, y))
        mapa_rysunki._maski['woda'] = wm
        nav = np.maximum(nav, np.clip(wm[0] * 2 - 0.5, 0, 1))
    nav_soft = np.asarray(Image.fromarray((nav * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2)), np.float64) / 255
    edge = np.clip(nav_soft * (1 - nav) * 3 + (1 - nav_soft) * nav * 3, 0, 1)

    # ---- big map: ink drawing on the clean parchment of the official maps
    import mapa_rysunki
    paper = mapa_rysunki.papier(ri)
    rgb = paper[..., :3].copy()
    ink = np.array([92.0, 62.0, 34.0])
    rel = (h - h[inside].min()) / max(1e-6, np.ptp(h[inside]))
    flat = 0.55 / np.linalg.norm((-0.6, 0.6, 0.55))            # light on level ground (_shade's light): plain paper
    k = np.where(inside, np.clip((flat - lam) * 1.3, 0, 0.75) + rel * 0.15, 0)[..., None]
    rgb = rgb * (1 - k) + ink * k
    from scipy import ndimage
    hs = ndimage.gaussian_filter(h, 2.0 / s)                   # contours of the relief, not of the 1 m bumps
    ci = max(2.0, round(np.ptp(h[inside]) / 14))             # ~14 contour lines over the relief, at least 2 m apart
    band = np.floor(hs / ci)
    cont = (np.abs(np.diff(band, axis=0, prepend=band[:1])) + np.abs(np.diff(band, axis=1, prepend=band[:, :1]))) > 0
    cont &= inside
    rgb[cont] = rgb[cont] * 0.35 + ink * 0.65
    steep = inside & (nz < 0.75)                               # cliffs: hatched darker
    hatch = ((np.arange(N)[:, None] + np.arange(N)[None, :]) % 6 < 2)
    rgb[steep & hatch] = rgb[steep & hatch] * 0.45 + ink * 0.55
    walk = nav[..., None]
    rgb = rgb * (1 - 0.10 * walk) + np.array([236.0, 214.0, 170.0]) * 0.10 * walk   # walkable land: lighter wash
    rgb[edge > 0.3] = rgb[edge > 0.3] * 0.6 + ink * 0.4
    if styl == 'bagno' and cfg and 'woda' in mapa_rysunki._maski:
        import strefy
        obrys = (cfg.get('KREATOR') or {}).get('obszar_gry')
        gra = strefy.in_poly(X, Y, obrys) if obrys else inside
        rgb = _mapa_bagna(rgb.astype(np.float64), paper, inside, gra, lam, s, ink, cfg,
                          podklad=bool(cfg.get('MAPA_PODKLAD_WODY')), hp=_sample(H, half, X, Y))
        # reszta jak zwykle, ale bez wody (już jest) i z drzewami tylko poza obszarem gry (las dookoła jak w mapgl25)
        cfg_r = {k: v for k, v in cfg.items() if k != 'WODA'}
        if obrys:
            T = [t for t in cfg.get('DRZEWA') or [] if not strefy.in_poly(np.array([t[1]]), np.array([t[2]]), obrys)[0]]
            cfg_r['DRZEWA'] = T
        notes = mapa_rysunki.rysuj(rgb, ri, cfg_r, ts, half, s, N, C0, lambda x, y: _sample(H, half, x, y))
        if notes:
            print('mapa obszaru (bagno):', ', '.join(notes))
    elif cfg and styl not in ('jaskinia', 'kanaly', 'krypta'):
        rgb = rgb.astype(np.float64)
        notes = mapa_rysunki.rysuj(rgb, ri, cfg, ts, half, s, N, C0, lambda x, y: _sample(H, half, x, y))
        if notes:
            print('mapa obszaru:', ', '.join(notes))
    if styl == 'jaskinia':
        rgb = _mapa_jaskini(paper, nav, edge, h, s, ink)
    plan_k = _plan_kanalow(build, ts, X, Y) if styl == 'kanaly' else None
    if plan_k is not None:
        rgb = _mapa_kanalow(paper, plan_k[0], plan_k[1], s, ink)
    plan_kr = _plan_krypty(build, ts, X, Y) if styl == 'krypta' else None
    if plan_kr is not None:
        rgb = _mapa_krypty(paper, plan_kr[0], plan_kr[1], s, ink)
    big = np.concatenate([np.clip(rgb, 0, 255), paper[..., 3:4]], -1).astype(np.uint8)

    # ---- minimap: coloured relief like the official ones (grey rock outside, green walkable land, pale outline)
    rock = np.array([128.0, 128.0, 124.0])
    land = np.array([96.0, 120.0, 52.0])
    col = rock * (1 - walk) + land * walk
    tint = os.path.join(build, f'{ts}_kolor.npy')
    if os.path.exists(tint):                                   # colour map of the source (teren_import.py)
        tc = np.load(tint).astype(np.float64)
        ty = np.clip(((Y + half) / (2 * half) * (tc.shape[0] - 1)).astype(int), 0, tc.shape[0] - 1)
        tx = np.clip(((X + half) / (2 * half) * (tc.shape[1] - 1)).astype(int), 0, tc.shape[1] - 1)
        src = tc[ty, tx, :3]
        col = col * 0.55 + src * 0.45 * (walk * 0.6 + 0.4)
    col = col * (0.45 + 0.75 * lam[..., None])
    col = np.where(inside[..., None], col, rock * 0.55)
    if cfg and styl not in ('jaskinia', 'kanaly', 'krypta'):           # fields, roads, water, roofs, crowns seen from above
        import minimapa_z_gory                                 # widok z góry jak w grze (2026-11-23)
        notes = minimapa_z_gory.rysuj(col, cfg, ts, build, half, s, N, C0, X, Y, nav,
                                      lambda x, y: _sample(H, half, x, y), os.path.dirname(os.path.abspath(__file__)))
        if notes is None:                                      # brak lightmap: dawny rysunek
            notes = mapa_rysunki.rysuj_mini(col, cfg, ts, half, s, N, C0, X, Y, nav,
                                            lambda x, y: _sample(H, half, x, y), os.path.dirname(os.path.abspath(__file__)))
        if notes:
            print('minimapa:', ', '.join(notes))
    col[edge > 0.3] = col[edge > 0.3] * 0.4 + np.array([220.0, 220.0, 190.0]) * 0.6
    if styl == 'jaskinia':
        grey = np.array([120.0, 120.0, 116.0]) * (0.75 + 0.35 * lam[..., None])
        col = np.where(walk > 0.5, grey, 0.0)
        col[edge > 0.3] = np.array([200.0, 200.0, 192.0])
    if plan_k is not None:
        col = _mini_kanalow(plan_k[0], plan_k[1])
    if plan_kr is not None:
        col = _mini_krypty(plan_kr[0], plan_kr[2], plan_kr[3], X, Y, ri)
    mini_alpha = np.flipud(dds_zapis.read_rgba(ri.get('mini' + TEMPLATE, T_DDS)))[..., 3:4]
    mini = np.concatenate([np.clip(col, 0, 255), mini_alpha], -1).astype(np.uint8)
    return big, mini


def dds_argb32(img):
    """A8R8G8B8 without mipmaps, header like map<name>.dds of the game (flags 0x81007, caps 0x1000)"""
    h, w = img.shape[:2]
    head = struct.pack('<4s7I44x', b'DDS ', 124, 0x81007, h, w, w * h * 4, 0, 0)
    head += struct.pack('<2I4s5I', 32, 0x41, b'\0\0\0\0', 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)
    head += struct.pack('<5I', 0x1000, 0, 0, 0, 0)
    return head + img[..., [2, 1, 0, 3]].astype(np.uint8).tobytes()


def regions_bmp(region=1):
    pal = bytearray(1024)
    pal[4 * region:4 * region + 4] = bytes((255, 0, 0, 0))     # BGRA, like regl08_mod_0 (index 1 = blue)
    pal[4 * 255:4 * 256] = bytes((255, 255, 255, 0))
    pix = np.full((N, N), region, np.uint8)                       # display rows (0 = top)
    for px, py in (NEAR_PX, FAR_PX):
        pix[py, px] = 255
    body = np.flipud(pix).tobytes() + b'\0\0'                     # BMP rows bottom-up; +2 like the game's files
    off = 14 + 40 + 1024
    head = struct.pack('<2sIHHI', b'BM', off + len(body), 0, 0, off)
    head += struct.pack('<IiiHHIIiiII', 40, N, N, 1, 8, 0, len(body), 2834, 2834, 0, 0)
    return head + bytes(pal) + body


def regions_2da(strref, comment):
    rows = ['2DA V2.0', '', '\tSTRREF\tRevealOnlyOnEnter\tComment',
            '0\t****\t****\tCzarny_wiersz_zerowy_kolor_0_jest_zarezerwowany',
            f'1\t{strref}\t1\t{comment}', '']
    return '\r\n'.join(rows).encode('latin1')


def build(name):
    """write the map files of mapy\\<name>.json into its build folder; returns (files {resname,type: bytes}, waypoints)"""
    cfg = json.load(open(os.path.join(HERE, 'mapy', name + '.json'), encoding='utf-8-sig'))
    ts = cfg['TILESET']
    out = os.path.join(HERE, '_obszary', ts)
    ri = ResIndex()
    styl = cfg.get('STYL_MAPY') or {'kanaly': 'kanaly', 'krypta': 'krypta'}.get(cfg.get('TYP')) or         {'bagna': 'bagno'}.get((cfg.get('KREATOR') or {}).get('typ'))                     # styl gry domyślnie
    big, mini = render(out, ts, styl, cfg)
    files = {
        ('reg' + ts, T_BMP): regions_bmp(),
        ('reg' + ts, T_2DA): regions_2da(cfg.get('MAP_STRREF', STRREF), ts),
        ('map' + ts, T_DDS): dds_argb32(np.flipud(big)),
        ('mini' + ts, T_DDS): dds_zapis.dds_dxt5(np.flipud(mini).astype(np.float64), mipmaps=True),
        ('fog' + ts, T_DDS): ri.get('fog' + TEMPLATE, T_DDS),
    }
    for k in ('map', 'mini', 'fog'):
        files[(k + ts, T_TXI)] = TXI
    H, half, step = _heights(out, ts)
    s, c, world = calibration(half)
    wps = {}
    for tag, (px, py) in (('wp_special_near', NEAR_PX), ('wp_special_far', FAR_PX)):
        x, y = world(px, py)
        z = _sample(H, half, np.array([x - c[0]]), np.array([y - c[1]]))[0]
        wps[tag] = (round(float(x), 3), round(float(y), 3), round(float(z), 3))
    # self-check with the engine's rule (far = pixel farther from the centre, psi + 180 = 0 for our 'north')
    uv = {t: np.array([p[0] - C0, C0 - p[1]]) for t, p in (('n', NEAR_PX), ('f', FAR_PX))}
    assert np.linalg.norm(uv['f']) > np.linalg.norm(uv['n'])
    wn, wf = np.array(wps['wp_special_near'][:2]), np.array(wps['wp_special_far'][:2])
    s2 = np.linalg.norm(wf - wn) / np.linalg.norm(uv['f'] - uv['n'])
    assert abs(s2 - s) < 1e-6 and np.allclose(wf - s2 * uv['f'], c)
    ext = {T_BMP: 'bmp', T_2DA: '2da', T_DDS: 'dds', T_TXI: 'txi'}
    mapdir = os.path.join(out, 'mapa')
    os.makedirs(mapdir, exist_ok=True)
    for (n, t), d in files.items():
        open(os.path.join(mapdir, f'{n}.{ext[t]}'), 'wb').write(d)
    Image.fromarray(big).save(os.path.join(mapdir, f'podglad_mapa_{ts}.png'))
    Image.fromarray(mini).save(os.path.join(mapdir, f'podglad_mini_{ts}.png'))
    json.dump({'waypoints': wps, 'scale': s, 'centre': list(c)}, open(os.path.join(mapdir, f'{ts}_mapa.json'), 'w'), indent=1)
    return cfg, files, wps


def load_built(build_dir, ts):
    """(files, waypoints) written earlier by build() into <build>\\mapa, or None"""
    d = os.path.join(build_dir, 'mapa')
    info = os.path.join(d, f'{ts}_mapa.json')
    if not os.path.exists(info):
        return None
    types = {'bmp': T_BMP, '2da': T_2DA, 'dds': T_DDS, 'txi': T_TXI}
    files = {}
    for fn in os.listdir(d):
        stem, ext = os.path.splitext(fn)
        if ext[1:].lower() in types and stem.lower() in (k + ts.lower() for k in ('reg', 'map', 'mini', 'fog')):
            files[(stem, types[ext[1:].lower()])] = open(os.path.join(d, fn), 'rb').read()
    wps = {k: tuple(v) for k, v in json.load(open(info))['waypoints'].items()}
    return files, wps


def apply(res, cfg, files, wps):
    """resource list of an adventure -> new list with the map resources, waypoints and RegMapOverride of this map"""
    ts, area = cfg['TILESET'], cfg['AREA'].lower()
    names = {(n.lower(), t) for n, t in files}
    out = []
    for n, t, d in res:
        if (n.lower(), t) in names:
            continue
        if n.lower() == area and t == T_ARE:
            ft, ver, a = gff.read(d)
            a['RegMapOverride'] = a['Reg2daOverride'] = ts
            d = gff.write(a, ft, ver)
        elif n.lower() == area and t == T_GIT:
            ft, ver, g = gff.read(d)
            proto = [w for w in g['WaypointList'] if w['Tag'] == f'{area}_wejscie'] or g['WaypointList']
            keep = [w for w in g['WaypointList'] if w['Tag'] not in wps]
            for tag, (x, y, z) in wps.items():
                w = proto[0].clone()
                w['Tag'] = tag
                w['LocalizedName'] = {'strref': -1, 10: tag, 0: tag, 6: tag}
                w['UniqueID'] = f'{tag}-{area}##{area}'
                w['XPosition'], w['YPosition'], w['ZPosition'] = x, y, z
                w['HasMapNote'] = w['MapNoteEnabled'] = 0
                keep.append(w)
            g['WaypointList'] = keep
            d = gff.write(g, ft, ver)
        out.append((n, t, d))
    return out + [(n, t, d) for (n, t), d in files.items()]


def install(name, adv=ADV):
    import area_embed
    cfg, files, wps = build(name)
    ts = cfg['TILESET']
    mdb_path = os.path.join(HERE, '_obszary', ts, f'{ts}.mdb')
    import mdb_transplant
    data = open(mdb_path, 'rb').read()
    nd = mdb_transplant.add_north(data)
    if nd is not data:
        open(mdb_path, 'wb').write(nd)
    hdr, res = gff.read_erf(adv)
    have = {(n.lower(), t) for n, t, d in res}
    assert (ts.lower(), T_MDB) in have and (cfg['AREA'].lower(), T_ARE) in have, f'{ts} nie jest w przygodzie'
    res = [(n, t, nd if (n.lower(), t) == (ts.lower(), T_MDB) else d) for n, t, d in res]
    res = apply(res, cfg, files, wps)
    os.makedirs(BACKUP, exist_ok=True)
    bk = os.path.join(BACKUP, f'przygoda_przed_mapa_{ts}_{time.strftime("%H%M%S")}.adv')
    shutil.copy2(adv, bk)
    tmp = adv + '.nowy'
    gff.write_erf(tmp, hdr, res)
    os.replace(tmp, adv)
    print(f'{cfg["NAME"]}: mapa + minimapa + regiony + wp_special_near/far + dummy north; kopia {bk}')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    a = sys.argv[1:]
    if '--install' in a:
        k = a.index('--install')
        adv = a[k + 1] if len(a) > k + 1 else ADV
        install(a[0], adv)
    else:
        cfg, files, wps = build(a[0])
        print(cfg['NAME'], {f'{n}.{t}': len(d) for (n, t), d in files.items()}, wps)
