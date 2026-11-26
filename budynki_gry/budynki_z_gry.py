# -*- coding: utf-8 -*-
r"""Ogon węża: budynki z oficjalnych obszarów gry -> szablony obiektów (placeable) bez Blendera (2026-10-31).

To samo, co przycisk dodatku „Zrób obiekt gry z zaznaczonego”, tylko zaznaczenie = prostokąt w świecie obszaru:
bierze wyspy trójkątów (spójne kawałki siatki) z węzłów obszaru (bez terenu, kolizji i dalekiego LOD), których środek
leży w prostokącie (i opcjonalnie w zakresie z), bez wybranych tekstur; pisze _assety\z_gry\<slug>\czesci.npz/.json
i uruchamia _assety\obiekt_z_gry.py <slug> (szablony zg_<slug>_NN w katalogu z_gry). Punkt obiektu = środek
podstawy prostokąta na wysokości TERENU obszaru pod budynkiem (fundamenty poniżej zostają pod ziemią).
Budynki wybrane z arkuszy miniatur (scratchpad budynki.py) z obszarów gl09 (Podgrodzie), gl12, gl21, gl23, gl24.
usage: budynki_z_gry.py [slug ...]     (bez argumentów: wszystkie z BUDYNKI); wynik: budynki_gry\budynki.json"""
import json, os, subprocess, sys
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
import area_patch
sys.stdout.reconfigure(encoding='utf-8')

Z_GRY = os.path.join(EKS, '_assety', 'z_gry')
WYNIK = os.path.join(HERE, 'budynki.json')
# slug (<= 10 znaków: szablon zg_<slug>_NN ma 16) -> obszar, prostokąt x0 y0 x1 y1 (świat), opcje:
#   z: (z0, z1) zakres środka wysp, bez: tekstury pominięte, podloga: 'dol' = punkt na spodzie (nie na terenie),
#   obrys: 'otoczka' = jeden obrys = wypukła otoczka całego budynku (parter bez pełnych ścian), opis
BUDYNKI = {
    'owmlyn':   dict(obszar='gl23', box=(1311.3, 1611.1, 1346.9, 1639.3), opis='Młyn wodny'),
    'owkapl':   dict(obszar='gl21', box=(1113.3, 1330.5, 1138.3, 1362.9), opis='Kaplica (kościół)'),
    'owdwor':   dict(obszar='gl21', box=(1681.4, 1616.5, 1719.7, 1630.6), bez=('mur_strmost', 'mur_strmost_01'),
                     podloga='dol', obrys='otoczka', opis='Dwór sołtysa'),   # w grze stoi na murze mostu: podłoga = spód
    'owchata1': dict(obszar='gl12', box=(1689.8, 1447.7, 1699.6, 1459.1), opis='Chałupa kryta strzechą'),
    'owchata2': dict(obszar='gl09', box=(1649.8, 1448.4, 1666.4, 1466.3), opis='Chałupa z beczkami'),
    'owchata4': dict(obszar='gl24', box=(1496.7, 1359.3, 1510.9, 1374.4), opis='Chałupa ze słomianym dachem'),
    'owchatka': dict(obszar='gl09', box=(1567.4, 1710.4, 1575.4, 1723.1), opis='Chatka zielarki'),
    'owkuznia': dict(obszar='gl23', box=(1447.1, 1409.6, 1475.9, 1434.0), opis='Kuźnia (zagroda z drewutnią)'),
    'owgosp':   dict(obszar='gl24', box=(1573.4, 1407.9, 1628.6, 1457.6), opis='Gospodarstwo'),
}
MAX_TROJKAT = 150.0               # m²: większe trójkąty to płaszczyzny tła
MAX_WYSPA = 60.0                  # m: dłuższa wyspa (przekątna xy) to tło / teren, nie budynek


def _wyspy(W, F):
    key = np.round(W / 0.02).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    Fw = inv.reshape(-1)[F]
    nf, nv = len(Fw), inv.max() + 1
    A = coo_matrix((np.ones(nf * 3), (np.repeat(np.arange(nf), 3), Fw.reshape(-1) + nf)), shape=(nf + nv, nf + nv))
    return connected_components(A, directed=False)[1][:nf]


def _teren_z(e, x, y):
    """wysokość terenu obszaru (węzły texpaint) w punkcie x, y świata"""
    best = None
    for i in e.mesh_nodes():
        n = e.m.nodes[i]
        if n.tname == 'aabb' or n.mesh['kind'] != 'texpaint':
            continue
        T = e.world(i)[e.faces(i)]
        lo, hi = T[:, :, :2].min(1), T[:, :, :2].max(1)
        for t in np.nonzero((lo[:, 0] <= x) & (hi[:, 0] >= x) & (lo[:, 1] <= y) & (hi[:, 1] >= y))[0]:
            a, b, c = T[t]
            d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(d) < 1e-9:
                continue
            l1 = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d
            l2 = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d
            if min(l1, l2, 1 - l1 - l2) >= -1e-6:
                z = l1 * a[2] + l2 * b[2] + (1 - l1 - l2) * c[2]
                best = z if best is None else max(best, z)
    return best


def wytnij(slug, b, cache):
    e = cache.get(b['obszar']) or cache.setdefault(b['obszar'], area_patch.open_area(b['obszar']))
    m = e.m
    x0, y0, x1, y1 = b['box']
    z0, z1 = b.get('z', (-1e9, 1e9))
    bez = set(b.get('bez', ()))
    parts = {}
    for i in e.mesh_nodes():
        n = m.nodes[i]
        if n.tname == 'aabb' or n.min_lod >= 4 or n.mesh['kind'] == 'texpaint':
            continue
        tex = (m.diffuse_name(n) or '').lower()
        if not tex or tex in bez or tex.startswith('fx_'):
            continue
        W, F = e.world(i), e.faces(i)
        if not len(F):
            continue
        uv = None
        for k in (1, 0):                       # uv1 = tekstura (uv0 = lightmapa); bez lightmapy tekstura w uv0
            u = np.array(m.uvs(n, k), dtype=np.float64).reshape(-1, 2)
            if len(u) == len(W):
                uv = u
                break
        if uv is None:
            continue
        lab = _wyspy(W, F)
        T = W[F]
        for L in np.unique(lab):
            sel = np.nonzero(lab == L)[0]
            Ti = T[sel]
            a = 0.5 * np.linalg.norm(np.cross(Ti[:, 1] - Ti[:, 0], Ti[:, 2] - Ti[:, 0]), axis=1)
            sel, Ti = sel[a < MAX_TROJKAT], Ti[a < MAX_TROJKAT]
            if not len(sel):
                continue
            P = Ti.reshape(-1, 3)
            lo, hi = P.min(0), P.max(0)
            c = (lo + hi) / 2
            if np.hypot(*(hi - lo)[:2]) > MAX_WYSPA or not (x0 <= c[0] <= x1 and y0 <= c[1] <= y1 and z0 <= c[2] <= z1):
                continue
            for f in sel:
                t = W[F[f]]
                nrm = np.cross(t[1] - t[0], t[2] - t[0])
                nrm = nrm / (np.linalg.norm(nrm) or 1.0)
                parts.setdefault(tex, []).append((t, nrm, uv[F[f]]))
    assert parts, f'{slug}: nic w prostokącie'
    P = np.concatenate([np.array([t[0] for t in v]).reshape(-1, 3) for v in parts.values()])
    lo, hi = P.min(0), P.max(0)
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    zs = [z for z in (_teren_z(e, cx + dx, cy + dy) for dx, dy in ((0, 0), (-2, 0), (2, 0), (0, -2), (0, 2)))
          if z is not None]
    gz = float(np.median(zs)) if zs and b.get('podloga') != 'dol' else float(lo[2])
    origin = np.array([cx, cy, gz])
    src = os.path.join(Z_GRY, slug)
    os.makedirs(src, exist_ok=True)
    arrays, meta = {}, {'nazwa': b['opis'], 'czesci': [], 'zrodlo': b['obszar'], 'box': b['box']}
    for k, (tex, tris) in enumerate(sorted(parts.items())):
        V = np.concatenate([t[0] for t in tris]) - origin
        N = np.repeat(np.array([t[1] for t in tris]), 3, axis=0)
        UV = np.concatenate([t[2] for t in tris])                 # konwencja gry (v w dół) jak w dodatku po odwróceniu
        arrays.update({f'{k}_v': V, f'{k}_n': N, f'{k}_uv': UV, f'{k}_f': np.arange(len(V)).reshape(-1, 3)})
        meta['czesci'].append({'szablon': f'zg_{slug}_{k:02d}'[:16], 'tekstura': tex, 'trojkaty': len(tris)})
    np.savez(os.path.join(src, 'czesci.npz'), **arrays)
    json.dump(meta, open(os.path.join(src, 'czesci.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    p = subprocess.run([sys.executable, os.path.join(EKS, '_assety', 'obiekt_z_gry.py'), slug], capture_output=True,
                       text=True, encoding='utf-8', errors='replace', cwd=EKS)
    assert p.returncode == 0, p.stderr[-2000:]
    rozm = (hi - lo).tolist()
    print(f'{slug}: {b["opis"]}, {len(parts)} części, {sum(len(v) for v in parts.values())} trójkątów, '
          f'{rozm[0]:.1f} x {rozm[1]:.1f} m, wys. {hi[2] - gz:.1f} m nad terenem (fundament {gz - lo[2]:.1f} m)')
    return {'opis': b['opis'], 'szablony': [c['szablon'] for c in meta['czesci']],
            'rozmiar': [round(rozm[0], 2), round(rozm[1], 2)], 'wysokosc': round(float(hi[2] - gz), 2),
            # obrysy podstawy (do BLOKADY_TWARDE) w układzie obiektu
            **_obrysy([np.concatenate([t[0] for t in v]) - origin for v in parts.values()], b.get('obrys'))}


KRATKA = 0.5                     # m: siatka zajętości obrysów


def _hull(q):
    q = sorted(map(tuple, np.unique(np.round(q, 2), axis=0)))
    cross = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in q:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(q):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def _obrysy(tris, tryb=None):
    """trójkąty (3k, 3) części -> wielokąty bez nawigacji: kratki 0.5 m, przez które przechodzi ściana / płot na
    wysokości 0.2-2.2 m nad terenem; zwarte kawałki (budynki) -> wypukła otoczka, rzadkie (płoty, wiaty) -> pasy kratek.
    -> {'obrysy': [...], 'srodek': środek największego kawałka (tam stawia się budynek z obrazka)}"""
    if tryb == 'otoczka':
        P = np.concatenate(tris)
        h = _hull(P[:, :2])
        return {'obrysy': [[[round(a, 2), round(b, 2)] for a, b in h]],
                'srodek': [round(float(v), 2) for v in np.array(h).mean(0)]}
    from scipy import ndimage
    V = np.concatenate(tris).reshape(-1, 3, 3)
    keep = (V[:, :, 2].max(1) > 0.2) & (V[:, :, 2].min(1) < 2.2)
    V = V[keep]
    if not len(V):
        return {'obrysy': [], 'srodek': [0.0, 0.0]}
    lo = V[:, :, :2].reshape(-1, 2).min(0) - 1
    hi = V[:, :, :2].reshape(-1, 2).max(0) + 1
    nx, ny = (np.ceil((hi - lo) / KRATKA)).astype(int) + 1
    occ = np.zeros((ny, nx), bool)
    for t in V:                                    # próbki wzdłuż trójkąta (gęsto: krawędzie i wnętrze)
        n = int(max(np.linalg.norm(t[1] - t[0]), np.linalg.norm(t[2] - t[0]), np.linalg.norm(t[2] - t[1])) / (KRATKA / 2)) + 2
        u, v = np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, n))
        ok = u + v <= 1
        p = t[0] + u[ok, None] * (t[1] - t[0]) + v[ok, None] * (t[2] - t[0])
        p = p[(p[:, 2] > 0.2) & (p[:, 2] < 2.2)]
        ij = ((p[:, :2] - lo) / KRATKA).astype(int)
        occ[ij[:, 1], ij[:, 0]] = True
    occ = ndimage.binary_fill_holes(ndimage.binary_closing(occ, iterations=2))
    lab, n = ndimage.label(occ)
    out = []
    big = 1 + int(np.argmax(ndimage.sum(occ, lab, range(1, n + 1))))
    srodek = (np.argwhere(lab == big)[:, ::-1].mean(0) + 0.5) * KRATKA + lo
    for k in range(1, n + 1):
        cells = np.argwhere(lab == k)
        if len(cells) < 3:
            continue
        corners = np.concatenate([cells[:, ::-1] + d for d in ((0, 0), (1, 0), (0, 1), (1, 1))]) * KRATKA + lo
        h = _hull(corners)
        x, y = np.array(h).T
        ha = 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))
        if len(cells) * KRATKA ** 2 >= 0.6 * ha:
            out.append([[round(a, 2), round(b, 2)] for a, b in h])
            continue
        for j in np.unique(cells[:, 0]):           # rzadki kawałek: pasy kratek w wierszach
            xs = np.sort(cells[cells[:, 0] == j][:, 1])
            for run in np.split(xs, np.nonzero(np.diff(xs) > 1)[0] + 1):
                x0, x1 = lo[0] + run[0] * KRATKA, lo[0] + (run[-1] + 1) * KRATKA
                y0, y1 = lo[1] + j * KRATKA, lo[1] + (j + 1) * KRATKA
                out.append([[round(x0, 2), round(y0, 2)], [round(x1, 2), round(y0, 2)], [round(x1, 2), round(y1, 2)],
                            [round(x0, 2), round(y1, 2)]])
    return {'obrysy': out, 'srodek': [round(float(v), 2) for v in srodek]}


def zajazd():
    """zajazd z gl09 (zrobiony wcześniej w dodatku): tylko obrysy z jego czesci.npz"""
    src = os.path.join(Z_GRY, 'zajazd')
    meta = json.load(open(os.path.join(src, 'czesci.json'), encoding='utf-8'))
    z = np.load(os.path.join(src, 'czesci.npz'))
    tris = [z[f'{k}_v'] for k in range(len(meta['czesci']))]
    P = np.concatenate(tris)
    lo, hi = P.min(0), P.max(0)
    return {'opis': 'Karczma (zajazd z Podgrodzia)', 'szablony': [c['szablon'] for c in meta['czesci']],
            'rozmiar': [round(float(hi[0] - lo[0]), 2), round(float(hi[1] - lo[1]), 2)],
            'wysokosc': round(float(hi[2]), 2), **_obrysy(tris)}


def main(slugs):
    wynik = json.load(open(WYNIK, encoding='utf-8')) if os.path.exists(WYNIK) else {}
    cache = {}
    for s in slugs or BUDYNKI:
        wynik[s] = wytnij(s, BUDYNKI[s], cache)
    wynik['zajazd'] = zajazd()
    for s, w in wynik.items():                     # dla nowa_mapa.py OBRYSY_Z_OBIEKTOW (obrysy idą za budynkiem)
        json.dump(w['obrysy'], open(os.path.join(Z_GRY, s, 'obrysy.json'), 'w', encoding='utf-8'))
    for s, w in wynik.items():
        print(f'  {s}: obrysy {len(w["obrysy"])}')
    json.dump(wynik, open(WYNIK, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('zapisano', WYNIK)


if __name__ == '__main__':
    main(sys.argv[1:])
