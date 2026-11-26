# -*- coding: utf-8 -*-
r"""Minimapa (róg ekranu) jako widok zbudowanego obszaru z góry, jak oficjalne minimapy (minigl24_1 Odmęty, minigl09
Podgrodzie): to, co gra naprawdę rysuje, zamiast rysunku (test w grze 2026-11-23: „kreator generuje coś innego”).

Warstwy (wszystko z plików zbudowanej mapy i z gry, nic gotowego z oficjalnych minimap):
  teren      tekstura trawy / skały (GRASS / ROCK, powtórzenie TEX_REPEAT, skała gdzie nz < ROCK_NZ jak w nowa_mapa)
             x upieczona lightmapa dnia (<ts>_l<ty><tx>!p.dds) — rzeźba i oświetlenie takie jak w grze
  podłoże    malowane podłoże i drogi stylowe (podloze.Podloze, ten sam wypiek co nakładka w grze)
  obiekty    budynki, płoty, bramy (OBIEKTY zb_*): siatki modeli z teksturami (cache\blender\<id>.npz,
             budynki_gry\tekstury\*.png), rzut z góry z buforem głębokości, cieniowanie słońcem dnia
  cienie     obiektów na ziemi (wysokość nad terenem, słońce dnia z nowa_mapa.SUNS['p'])
  reszta     zboże, woda, korony drzew i szarość poza nawigacją: mapa_rysunki.rysuj_mini (bez dróg i dachów)
Wejście/wyjście jak mapa_rysunki.rysuj_mini: col (N, N, 3) float w orientacji wyświetlania (wiersz 0 = północ)."""
import math, os
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
T_DDS = 2033
JASNOSC = 2.0                      # tekstura x lightmapa / 255 x JASNOSC (lightmapy jak w l08: ~0,5 = pełne światło)
SZAROSC = 0.12                     # lekkie odbarwienie całości (oficjalne minimapy są stonowane)
KOLOR_TERENU = np.array([1.45, 1.22, 1.20])   # teren jak trawa minigl24_1 (~100, 96, 62): w grze źdźbła trawy
                                              # rozjaśniają i zażółcają ziemię widzianą z góry
_tex_cache = {}


def _res():
    from w1res import ResIndex
    if 'ri' not in _tex_cache:
        _tex_cache['ri'] = ResIndex()
    return _tex_cache['ri']


def tekstura(name, side=None):
    """tekstura gry (RGB float) z budynki_gry\\tekstury\\<name>.png albo z gry; side: pomniejszona do side px"""
    key = (name.lower(), side)
    if key not in _tex_cache:
        p = os.path.join(HERE, 'budynki_gry', 'tekstury', name + '.png')
        img = None
        if os.path.isfile(p):
            img = Image.open(p).convert('RGB')
        else:
            try:
                import dds_zapis
                d = _res().get(name, T_DDS)
                if d:
                    a = dds_zapis.read_rgba(d)[..., :3]
                    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
            except Exception:
                img = None
        if img is None:
            _tex_cache[key] = None
        else:
            if side:
                img = img.resize((side, side), Image.LANCZOS)
            _tex_cache[key] = np.asarray(img, np.float64)
    return _tex_cache[key]


def _kafel(tex, X, Y, powt, s):
    """tekstura powtarzana co powt m, próbkowana w punktach (X, Y), pomniejszona do rozdzielczości mapy"""
    side = max(4, int(round(powt / s)))
    t = tekstura(tex, side)
    if t is None:
        return None
    ix = np.floor(X / powt * side).astype(int) % side
    iy = np.floor(-Y / powt * side).astype(int) % side
    return t[iy, ix]


def lightmapa(build, ts, half, tile, X, Y):
    """lightmapa dnia ('!p') zszyta z kafli, próbkowana w (X, Y); None, gdy brak plików"""
    import dds_zapis
    nt = int(round(2 * half / tile))
    rows = []
    for ty in range(nt):
        row = []
        for tx in range(nt):
            p = os.path.join(build, f'{ts}_l{ty:x}{tx:x}!p.dds')
            if not os.path.isfile(p):
                return None
            row.append(dds_zapis.read_rgba(open(p, 'rb').read())[..., :3])
        rows.append(np.concatenate(row, 1))
    L = np.concatenate(rows, 0)                        # wiersz 0 = południe (y = -half), jak uv lightmapy w nowa_mapa
    n = L.shape[0]
    u = np.clip(((X + half) / (2 * half) * n).astype(int), 0, n - 1)
    v = np.clip(((Y + half) / (2 * half) * n).astype(int), 0, n - 1)
    return L[v, u]


def _quat_mat(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def _siatka(sz):
    """szablon zb_<id> -> (v, f, uv, m, tex) z cache\\blender albo None"""
    key = ('npz', sz)
    if key not in _tex_cache:
        p = os.path.join(HERE, 'budynki_gry', 'cache', 'blender', sz[3:] + '.npz')
        if sz.startswith('zb_') and os.path.isfile(p):
            d = np.load(p)
            _tex_cache[key] = (d['v'].astype(np.float64), d['f'], d['uv'].astype(np.float64), d['m'],
                               [str(t) for t in d['tex']])
        else:
            _tex_cache[key] = None
    return _tex_cache[key]


def obiekty(obs, s, C0, N, slonce):
    """rzut z góry obiektów zb_*: -> (kolor (N, N, 3), krycie (N, N), wysokość z (N, N) albo -inf, liczba obiektów)"""
    rgb = np.zeros((N, N, 3))
    zbuf = np.full((N, N), -np.inf)
    sl = np.array(slonce, float)
    sl /= np.linalg.norm(sl)
    n_ob = 0
    for o in obs:
        g = _siatka(str(o.get('szablon', '')))
        if g is None:
            continue
        V, F, UV, M, tex = g
        R = _quat_mat(o['quat']) * float(o.get('skala', 1.0))
        W = V @ R.T + np.array(o['pos'], float)
        P = np.column_stack([W[:, 0] / s + C0, C0 - W[:, 1] / s])
        if P[:, 0].max() < 0 or P[:, 1].max() < 0 or P[:, 0].min() >= N or P[:, 1].min() >= N:
            continue
        n_ob += 1
        texs = [tekstura(t, 64) for t in tex]
        T = W[F]
        nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        ln = np.linalg.norm(nrm, axis=1)
        ok = ln > 1e-9
        nrm[ok] /= ln[ok][:, None]
        nrm[nrm[:, 2] < 0] *= -1                       # dwustronnie: widok z góry
        for fi in np.nonzero(ok)[0]:
            p = P[F[fi]]
            x0, y0 = int(max(0, math.floor(p[:, 0].min()))), int(max(0, math.floor(p[:, 1].min())))
            x1, y1 = int(min(N - 1, math.ceil(p[:, 0].max()))), int(min(N - 1, math.ceil(p[:, 1].max())))
            if x1 < x0 or y1 < y0:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            (ax, ay), (bx, by), (cx, cy) = p
            d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(d) < 1e-9:                              # pionowa ściana: rzut to kreska — 1 px wzdłuż niej
                continue
            l1 = ((by - cy) * (gx - cx) + (cx - bx) * (gy - cy)) / d
            l2 = ((cy - ay) * (gx - cx) + (ax - cx) * (gy - cy)) / d
            l3 = 1 - l1 - l2
            m = (l1 >= -0.02) & (l2 >= -0.02) & (l3 >= -0.02)
            if not m.any():
                continue
            t = T[fi]
            z = l1 * t[0, 2] + l2 * t[1, 2] + l3 * t[2, 2]
            sub = zbuf[y0:y1 + 1, x0:x1 + 1]
            m &= z > sub
            if not m.any():
                continue
            tx = texs[int(M[fi])] if int(M[fi]) < len(texs) else None
            if tx is not None:
                uv = UV[F[fi]]
                u = l1 * uv[0, 0] + l2 * uv[1, 0] + l3 * uv[2, 0]
                v = l1 * uv[0, 1] + l2 * uv[1, 1] + l3 * uv[2, 1]
                h_, w_ = tx.shape[:2]
                c = tx[(np.floor((1 - v) * h_).astype(int)) % h_, (np.floor(u * w_).astype(int)) % w_]
            else:
                c = np.full(gx.shape + (3,), 120.0)
            jas = 0.55 + 0.65 * max(0.0, float(nrm[fi] @ sl))
            sub[m] = z[m]
            rgb[y0:y1 + 1, x0:x1 + 1][m] = c[m] * jas
    return rgb, np.isfinite(zbuf).astype(np.float64), zbuf, n_ob


def cienie(wys, s, slonce, maks_m=14.0):
    """maska cienia (0..1) z mapy wysokości obiektów nad terenem (m), słońce = kierunek DO słońca (model)"""
    from scipy import ndimage
    sx, sy, sz = slonce
    hor = math.hypot(sx, sy)
    if hor < 1e-6:
        return np.zeros_like(wys)
    # cień leży w stronę przeciwną do słońca; px: x w prawo, wiersz w dół = -y
    dx, dy = -sx / hor, sy / hor
    nachyl = sz / hor                                 # wysokość / długość cienia
    cien = np.zeros_like(wys)
    kroki = int(maks_m / s)
    for k in range(1, kroki + 1):
        d = k * s
        sh = ndimage.shift(wys, (dy * k, dx * k), order=0, cval=0.0)
        cien = np.maximum(cien, (sh > d * nachyl).astype(np.float64))
    return ndimage.gaussian_filter(cien, 0.8)


def rysuj(col, cfg, ts, build, half, s, N, C0, X, Y, walk, hsample, eks):
    """kolor minimapy w miejscu (col nadpisane widokiem z góry); -> notatki albo None, gdy brak lightmap (wtedy
    zostaje dawny rysunek)"""
    import nowa_mapa as NM
    import mapa_rysunki
    tile = float(cfg.get('TILE', NM.TILE))
    L = lightmapa(build, ts, half, tile, X, Y)
    if L is None:
        return None
    inside = (np.abs(X) <= half) & (np.abs(Y) <= half)
    powt = float(cfg.get('TEX_REPEAT', NM.TEX_REPEAT))
    trawa = _kafel(cfg.get('GRASS', NM.GRASS), X, Y, powt, s)
    skala = _kafel(cfg.get('ROCK', NM.ROCK), X, Y, powt, s)
    if trawa is None:
        return None
    H = np.load(os.path.join(build, f'{ts}_wysokosci.npy'))
    step = 2 * half / (H.shape[0] - 1)
    gy, gx = np.gradient(H, step)
    nz = 1 / np.sqrt(1 + gx * gx + gy * gy)
    iy = np.clip(((Y + half) / (2 * half) * (H.shape[0] - 1)).round().astype(int), 0, H.shape[0] - 1)
    ix = np.clip(((X + half) / (2 * half) * (H.shape[1] - 1)).round().astype(int), 0, H.shape[1] - 1)
    rock = (nz[iy, ix] < float(cfg.get('ROCK_NZ', NM.ROCK_NZ)))[..., None]
    # powtarzana co kilka metrów tekstura trawy daje z góry regularną kratkę: słabszy kontrast + łagodne plamy
    # (jaśniejsza, żółtsza / ciemniejsza trawa na 10-40 m), jak na oficjalnych minimapach
    from scipy import ndimage
    rng = np.random.default_rng(sum(map(ord, ts)))
    sr = trawa.reshape(-1, 3).mean(0)
    trawa = sr + (trawa - sr) * 0.55

    def plamy(m):
        z = ndimage.gaussian_filter(rng.standard_normal((N, N)), m / s, mode='wrap')
        return z / max(z.std(), 1e-9)
    jas = 1 + 0.10 * plamy(12.0) + 0.07 * plamy(40.0)
    zolc = np.clip(0.25 + 0.22 * plamy(25.0), 0, 0.6)[..., None]
    trawa = trawa * jas[..., None] * (1 - zolc + zolc * np.array([1.12, 1.02, 0.78]))
    baza = np.where(rock, skala if skala is not None else trawa, trawa)
    notes = ['widok z góry']
    # malowane podłoże i drogi stylowe (ten sam wypiek co w grze)
    pcfg = cfg.get('PODLOZE') or {}
    drogi = cfg.get('DROGI')
    styled = list(drogi) if isinstance(drogi, (list, tuple)) and any(r.get('styl') for r in drogi) else None
    if pcfg.get('warstwy') or styled:
        import podloze
        pod = podloze.Podloze(pcfg, half, tile, roads=styled)
        if pod:
            n = int(min(2048, round(2 * half / s)))
            rgba, a = pod._tile_rgba(-half, -half, n, 2 * half)          # wiersz 0 = południe
            u = np.clip(((X + half) / (2 * half) * n).astype(int), 0, n - 1)
            v = np.clip(((Y + half) / (2 * half) * n).astype(int), 0, n - 1)
            al = (a[v, u] * inside)[..., None]
            baza = baza * (1 - al) + rgba[v, u, :3] * al
            notes.append('podłoże')
    teren = baza * L / 255.0 * JASNOSC * KOLOR_TERENU
    # obiekty z modeli
    slonce = NM.SUNS['p'][0]
    obs = [o for o in cfg.get('OBIEKTY') or [] if str(o.get('szablon', '')).startswith('zb_')]
    blok = np.zeros((N, N), bool)
    if obs:
        orgb, oa, oz, n_ob = obiekty(obs, s, C0, N, slonce)
        ziemia = hsample(X, Y)
        wys = np.where(oa > 0, np.maximum(oz - ziemia, 0), 0.0)
        sh = cienie(wys, s, slonce)
        teren = teren * (1 - 0.45 * sh[..., None])
        # obiekt dostaje to samo światło otoczenia co teren pod nim (lightmapa nie zna dachów) - jaśniej
        teren = teren * (1 - oa[..., None]) + orgb * oa[..., None] * 1.05
        blok = oa > 0
        notes.append(f'obiekty {n_ob}')
    col[:] = np.where(inside[..., None], teren, col)
    # zboże, woda, korony, szarość poza nawigacją (bez dróg - są w podłożu; bez dachów - są z modeli)
    extra = mapa_rysunki.rysuj_mini(col, cfg, ts, half, s, N, C0, X, Y, walk, hsample, eks,
                                    warstwy={'zyto', 'woda', 'drzewa', 'skaly'} | (set() if styled else {'drogi'}),
                                    zajete=blok)
    g = (col @ np.array([0.3, 0.55, 0.15]))[..., None]
    col[:] = col * (1 - SZAROSC) + g * SZAROSC
    return notes + list(extra or [])
