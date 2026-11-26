# -*- coding: utf-8 -*-
r"""Budynki z katalogu (katalog.py) -> JEDNOCZĘŚCIOWE szablony obiektów do palety D'jinni (2026-10-31).

Budynek <id> (np. pg036 = Dom Abigail) -> budynki_gry\gra\<id>\:
  zb_<id>.mdb   jeden model, jedna siatka na teksturę (obiekt_write.build_wiele: węzeł fx_gem_002 + jego kopie),
                wierzchołki i normalne z modelu obszaru (wspólne wierzchołki wyspy, normalne obrócone jak węzeł),
                shader normalmap: tekstura gry + płaska normalna zg_plaski_n (jak _assety\obiekt_z_gry.py)
  zb_<id>.wfx / .utp   efekt z modelem + szablon (swiecacy_obiekt.efekt / szablon, bez światła)
  obrys.json    wielokąty podstawy w układzie obiektu (ściany 0.2-2.2 m nad ziemią, budynki_gry\budynki_z_gry._obrysy)
                -> nawigacja.py wycina je w .wob pod postawionym budynkiem
Punkt obiektu = środek prostokąta budynku na wysokości terenu obszaru pod nim (fundamenty zostają pod ziemią).
Szablony trafiają też do _assety\z_gry\katalog.json (obiekty_do_modulu.py: budynki stawiane z Blendera).
DRZWI jak w grze: drzwi nie są częścią budynku (w siatce obszaru jest otwór), tylko osobnymi obiektami z listy drzwi
obszaru (własny model door_glXX_NNN, nazwa, skrypt, LinkedTo do wnętrza). obrys.json['drzwi'] = drzwi z modułu gry
stojące w obrysie budynku (pozycja / obrót względem punktu budynku + skąd je skopiować); nawigacja.py stawia je
przy postawionym budynku.
usage: eksport.py <id> [id ...] | --wszystkie | --drzwi (tylko przypisanie drzwi w obrys.json, bez modeli)"""
import json, os, re, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
ASSETY = os.path.join(EKS, '_assety')
for p in (EKS, ASSETY, HERE):
    sys.path.insert(0, p)
import area_patch
from area_geom import qrot, world_transform
from obiekt_write import build_wiele
from swiecacy_obiekt import efekt, szablon
from dds_zapis import dds_dxt5
import budynki_z_gry
from budynki_z_gry import _teren_z, _obrysy
budynki_z_gry.KRATKA = 0.25          # kratka obrysu: 0.5 m dawało dziurę w nawigacji do pół metra za ścianą (2026-11-03)
import katalog as K
sys.stdout.reconfigure(encoding='utf-8')

GRA_DIR = os.path.join(HERE, 'gra')
Z_GRY = os.path.join(ASSETY, 'z_gry')
KATALOG_Z_GRY = os.path.join(Z_GRY, 'katalog.json')
PLASKI = 'zg_plaski_n'
BEZ_SWIATLA = dict(swiatlo=(0.0, 0.0, 0.0), zasieg=0.1, mnoznik=0.0, wysokosc_swiatla=0.5)
MAX_WIERZCH = 30000                 # na węzeł; build_wiele dokłada tył otwartych kawałków (do 2x), limit 65535


_alfa = {}


# nazwa tekstury szyby (także własnych budynków: zw_okno_01, szyba_kosciol, stained_glass, window_02)
SZYBA = re.compile(r'okn|okien|szyb|glass|window', re.IGNORECASE)


def linie_shadera(tex):
    """tekstura z wycięciami (alfa < 16 na >= 5% powierzchni: plecionka arc_plotwioska, szpice) -> transparency_2p
    (jak przedmiot it_npcwork_007; normalmap rysował wycięcia na czarno / pełne), inna -> normalmap + płaska normalna"""
    if tex not in _alfa:
        import io
        import bif_get
        from PIL import Image
        from sciezki import GRA
        try:
            a = np.asarray(Image.open(io.BytesIO(bif_get.get(GRA, tex + '.dds'))).convert('RGBA'))[..., 3]
            # wycięcia = piksele naprawdę puste (alfa < 16); szyby okien (arc_okienkaw: alfa 19-255 = połysk) i drzwi
            # były przez próg 128 rysowane jako przezroczyste -> widać było puste wnętrza (2026-11-21); bruk pdg_bruk_*
            # i trn_* mają w alfie wagę mieszania podłoża, nie wycięcia
            _alfa[tex] = not tex.startswith(('pdg_bruk', 'trn_')) and float((a < 16).mean()) >= 0.05
        except (Exception, SystemExit):
            _alfa[tex] = False
    if SZYBA.search(tex):
        # szyby: gra rysuje je shaderem odbicia (obiekt door_gl19_70264: envmapping + cube_blacha_1, mapy:
        # envmapping_lm_b); alfa okna = siła odbicia. Zwykły normalmap brał alfę jako przezroczystość (2026-11-21:
        # przez okna widać było świat za budynkiem)
        return ['shader envmapping', f'texture tex {tex}', 'texture envmap cube_blacha_1']
    if _alfa[tex]:
        return ['shader transparency_2p', f'texture texture0 {tex}']
    return ['shader normalmap', f'texture tex {tex}', f'bumpmap normalmap {PLASKI}']


def nazwa_szablonu(bid):
    return f'zb_{bid}'


def normalne(e, i):
    """normalne wierzchołków węzła obszaru w świecie (int16 * 8192 jak w modelach obiektów) albo None"""
    m = e.m
    n = m.nodes[i]
    off, cnt = n.mesh['normals']
    if cnt != n.mesh['verts'][1]:
        return None
    N = np.frombuffer(m.d, '<i2', cnt * 3, off).astype(np.float64).reshape(-1, 3) / 8192.0
    q, _ = world_transform(n)
    if abs(q[0]) < 0.999999:
        N = np.array([qrot(q, v) for v in N])
    ln = np.linalg.norm(N, axis=1)
    return N / np.where(ln > 1e-9, ln, 1)[:, None] if ((ln > 0.8) & (ln < 1.2)).mean() > 0.95 else None


def czesci(e, b):
    """budynek z katalogu -> (części [{tekstura, verts, normals, uv, faces}] w świecie, trójkąty świata)"""
    m = e.m
    chc = {}
    for w, l in b['wyspy']:
        chc.setdefault(w, set()).add(l)
    grupy = {}
    for i, ls in chc.items():
        n = m.nodes[i]
        tex = (m.diffuse_name(n) or '').lower()
        if tex == 'null':                                  # bez tekstury w grze (pomocnicza siatka krypty cb047)
            continue
        W, F = e.world(i), e.faces(i)
        uv = K.uv_tekstury(m, n, len(W))
        lab = K.wyspy(W, F)
        T = W[F]
        a = 0.5 * np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
        sel = np.nonzero(np.isin(lab, list(ls)) & (a < K.MAX_TROJKAT))[0]
        N = normalne(e, i)
        grupy.setdefault(tex, []).append((W, F[sel], uv, N))
    out, tris = [], []
    for tex, lst in sorted(grupy.items()):
        V, Nn, UV, FF = [], [], [], []
        base = 0
        for W, F, uv, N in lst:
            used, inv = np.unique(F.reshape(-1), return_inverse=True)
            if N is None:                                  # bez normalnych: płaskie z trójkątów
                T = W[F]
                fn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
                fn /= np.linalg.norm(fn, axis=1)[:, None] + 1e-12
                V.append(T.reshape(-1, 3)); Nn.append(np.repeat(fn, 3, 0)); UV.append(uv[F].reshape(-1, 2))
                FF.append(np.arange(len(F) * 3).reshape(-1, 3) + base)
                base += len(F) * 3
            else:
                V.append(W[used]); Nn.append(N[used]); UV.append(uv[used])
                FF.append(inv.reshape(-1, 3) + base)
                base += len(used)
            tris.append(W[F])
        V, Nn, UV, FF = (np.concatenate(x) for x in (V, Nn, UV, FF))
        for k in range(0, len(FF), MAX_WIERZCH // 3):        # za dużo wierzchołków na węzeł: kawałki
            f = FF[k:k + MAX_WIERZCH // 3]
            used, inv = np.unique(f.reshape(-1), return_inverse=True)
            out.append(dict(tekstura=tex, verts=V[used], normals=Nn[used], uv=UV[used], faces=inv.reshape(-1, 3)))
    return out, np.concatenate(tris)


def _plaska_pionowa(Q):
    """punkty (k, 3) -> (środek, e1, e2, n) płaszczyzny, gdy leżą na niej (±3 cm) i jest prawie pionowa; inaczej None"""
    c = Q.mean(0)
    _, _, vt = np.linalg.svd(Q - c)
    n = vt[2]
    if abs(n[2]) > 0.3 or np.abs((Q - c) @ n).max() > 0.03:
        return None
    e1 = vt[0]
    return c, e1, np.cross(n, e1), n


def zaslepki(parts, tol=2e-3):
    """otwarte, płaskie, pionowe końce wyciętych kawałków (murek przy Domu Wielebnego: skrzynka muru bez obu końców
    i spodu, bo w obszarze mur szedł dalej - test w grze 2026-11-23) -> nowe części z zaślepką (wachlarz trójkątów,
    tekstura sąsiedniej ściany, UV rzutem na płaszczyznę). Z każdej pętli brzegu bierze najdłuższe ciągi kolejnych
    wierzchołków w jednej pionowej płaszczyźnie (co najmniej 4, rozpiętość do 3 m, wielokąt wypukły)."""
    V = np.concatenate([p['verts'] for p in parts])
    owner, F, base = [], [], 0
    starts = []
    for k, p in enumerate(parts):
        starts.append(len(owner))
        F.append(np.asarray(p['faces']) + base)
        owner += [k] * len(p['faces'])
        base += len(p['verts'])
    F = np.concatenate(F)
    _, inv = np.unique(np.round(V / tol).astype(np.int64), axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    P = np.zeros((inv.max() + 1, 3))
    P[inv] = V
    FF = inv[F]
    licz, wl = {}, {}
    for fi, f in enumerate(FF):
        for a, c in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            key = (min(a, c), max(a, c))
            licz[key] = licz.get(key, 0) + 1
            wl[(a, c)] = fi
    nast = {}
    for (a, c), fi in wl.items():
        if licz[(min(a, c), max(a, c))] == 1:
            nast.setdefault(c, []).append((a, fi))   # pętla brzegu w odwrotnym kierunku
    petle, uzyte = [], set()
    for start in list(nast):
        if start in uzyte or len(nast[start]) != 1:
            continue
        loop, fis, v = [start], [], start
        while True:
            if len(nast.get(v, [])) != 1:
                loop = None
                break
            w, fi = nast[v][0]
            fis.append(fi)
            if w == start:
                break
            if w in loop or len(loop) > 200:
                loop = None
                break
            loop.append(w)
            v = w
        if loop and len(loop) >= 3:
            uzyte.update(loop)
            petle.append((loop, fis))
    out = []
    for loop, fis in petle:
        n_ = len(loop)
        wziete = np.zeros(n_, bool)
        cale = _plaska_pionowa(P[loop])
        runs = [list(range(n_))] if cale is not None else []
        if not runs:
            for i in range(n_):                        # najdłuższe ciągi w jednej płaszczyźnie, od każdego startu
                if wziete[i]:
                    continue
                run = [i, (i + 1) % n_, (i + 2) % n_]
                if _plaska_pionowa(P[[loop[j] for j in run]]) is None:
                    continue
                while len(run) < n_ and _plaska_pionowa(P[[loop[j] for j in run + [(run[-1] + 1) % n_]]]) is not None:
                    run.append((run[-1] + 1) % n_)
                if len(run) >= 4:
                    runs.append(run)
                    wziete[run[1:-1]] = True
        for run in runs:
            Q = P[[loop[j] for j in run]]
            pl = _plaska_pionowa(Q)
            if pl is None or np.ptp(Q, 0).max() > 3.0:
                continue
            if np.ptp(Q[:, 2]) > 1.8 and np.hypot(*np.ptp(Q[:, :2], 0)) > 0.7:
                continue                               # otwór drzwi / bramy: zostaje otwarty
            c, e1, e2, n = pl
            q2 = np.stack([(Q - c) @ e1, (Q - c) @ e2], -1)
            d1, d2 = np.roll(q2, -1, 0) - q2, np.roll(q2, -2, 0) - np.roll(q2, -1, 0)
            kr = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
            if not ((kr >= -1e-6).all() or (kr <= 1e-6).all()):
                continue                               # niewypukła: bez zaślepki
            Ft = np.array([[0, i, i + 1] for i in range(1, len(Q) - 1)])
            T = Q[Ft]
            fn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
            fi = fis[run[0]]
            k = owner[fi]
            Ts = np.asarray(parts[k]['verts'])[np.asarray(parts[k]['faces'])[fi - starts[k]]]
            ws = Ts.mean(0) - c                        # zaślepka patrzy od sąsiedniej ściany na zewnątrz
            if (fn.sum(0) @ ws) > 0:
                Ft = Ft[:, [0, 2, 1]]
            nn = n if (n @ ws) < 0 else -n
            out.append(dict(tekstura=parts[k]['tekstura'], verts=Q.copy(), normals=np.tile(nn, (len(Q), 1)),
                            uv=np.stack([q2[:, 0] / 2.0, q2[:, 1] / 2.0], -1), faces=Ft))
    return out


def punkt(e, b, T):
    """punkt obiektu: środek prostokąta xy, z = teren obszaru pod budynkiem (mediana próbek) albo spód"""
    lo, hi = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    dx, dy = (hi[0] - lo[0]) / 3, (hi[1] - lo[1]) / 3
    zs = [z for z in (_teren_z(e, cx + a * dx, cy + c * dy) for a in (-1, 0, 1) for c in (-1, 0, 1)) if z is not None]
    gz = float(np.median(zs)) if zs else float(lo[2])
    if not (lo[2] - 0.5 <= gz <= lo[2] + 0.4 * (hi[2] - lo[2])):   # teren dużo wyżej / niżej (most, mur): spód
        gz = float(lo[2])
    return np.array([cx, cy, gz])


DRZWI_ZASIEG = 1.0                  # m: drzwi najwyżej tyle od obrysu podstawy


def _odl_od_wielokata(p, P):
    P = np.asarray(P, float)
    if K_in(p, P):
        return 0.0
    best = 1e9
    for a, b in zip(P, np.roll(P, -1, 0)):
        ab = b - a
        t = np.clip(np.dot(p - a, ab) / max(np.dot(ab, ab), 1e-12), 0, 1)
        best = min(best, float(np.hypot(*(a + t * ab - p))))
    return best


def K_in(p, P):
    x, y = p
    ins = False
    for (x1, y1), (x2, y2) in zip(P, np.roll(P, -1, 0)):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            ins = not ins
    return ins


def przypisz_drzwi(info, drzwi_obszaru):
    """drzwi z modułu gry w obrysie budynku -> [{model, x, y, z (układ budynku), obrot, nazwa, modul, obszar, uid}]"""
    o = np.array(info['punkt_w_obszarze'])
    out = []
    for d in drzwi_obszaru:
        if not d['model']:
            continue
        p = np.array([d['x'], d['y'], d['z']]) - o
        if not (-1.5 <= p[2] <= info['wysokosc']):
            continue
        if min((_odl_od_wielokata(p[:2], P) for P in info['obrysy']), default=1e9) > DRZWI_ZASIEG:
            continue
        out.append(dict(model=d['model'], x=round(float(p[0]), 3), y=round(float(p[1]), 3), z=round(float(p[2]), 3),
                        obrot=round(d['obrot'], 5), nazwa=d['nazwa'], modul=d['modul'], obszar=d['obszar'],
                        uid=d['uid']))
    return out


WEJSCIE_SZER, WEJSCIE_DL, KRATKA_WEJSC = 1.6, 8.0, 0.1


def _kontury(mask, x0, y0, d):
    """maska (ny, nx) komórek d m od (x0, y0) -> kontury zewnętrzne [(k, 2)] (krawędzie komórek, przeciwnie do zegara)"""
    ny, nx = mask.shape
    m = np.pad(mask, 1)
    nast = {}
    for j, i in zip(*np.nonzero(mask)):
        jj, ii = j + 1, i + 1
        for (dj, di), (a, b) in (((-1, 0), ((i, j), (i + 1, j))), ((0, 1), ((i + 1, j), (i + 1, j + 1))),
                                  ((1, 0), ((i + 1, j + 1), (i, j + 1))), ((0, -1), ((i, j + 1), (i, j)))):
            if not m[jj + dj, ii + di]:
                nast.setdefault(a, []).append(b)
    out = []
    while nast:
        start = next(iter(nast))
        pts, v = [start], start
        while True:
            lst = nast[v]
            w = lst.pop()
            if not lst:
                del nast[v]
            if w == start:
                break
            pts.append(w)
            v = w
            if v not in nast:
                break
        P = np.array(pts, float) * d + [x0, y0]
        a = 0.5 * float(np.dot(P[:, 0], np.roll(P[:, 1], -1)) - np.dot(P[:, 1], np.roll(P[:, 0], -1)))
        if a > 0.3:                                 # zewnętrzny (dziury w masce mają ujemne pole)
            out.append(_uprosc(P, 0.12))
    return out


def _uprosc(P, tol):
    """Douglas-Peucker na zamkniętym konturze"""
    def dp(Q):
        if len(Q) < 3:
            return Q
        a, b = Q[0], Q[-1]
        ab = b - a
        L = np.hypot(*ab) or 1e-12
        dist = np.abs(ab[0] * (Q[:, 1] - a[1]) - ab[1] * (Q[:, 0] - a[0])) / L
        k = int(np.argmax(dist))
        if dist[k] <= tol:
            return np.array([a, b])
        return np.vstack([dp(Q[:k + 1])[:-1], dp(Q[k:])])
    k = int(np.argmax(np.hypot(*(P - P[0]).T)))
    A = dp(np.vstack([P[:k + 1]]))
    B = dp(np.vstack([P[k:], P[:1]]))
    return np.vstack([A[:-1], B[:-1]])


def wytnij_wejscia(obrysy, drzwi):
    """korytarz 1.6 m od każdych drzwi na zewnątrz wycięty z obrysu (ganek, schody): gra szuka dla drzwi punktu
    akcji przed nimi albo za nimi NA NAWIGACJI (witcher.exe FUN_00958990 / FUN_00891c70); obrys z gankiem zakrywał
    oba -> „Door ... has no valid action point for animation 18!” co klatkę i drzwi nie do użycia (gra 2026-11-03)"""
    if not drzwi:
        return obrysy
    out = []
    for P in obrysy:
        P = np.asarray(P, float)
        c0 = P.mean(0)
        kor = []
        for d in drzwi:
            u = np.array([np.cos(d['obrot']), np.sin(d['obrot'])])
            n = np.array([-u[1], u[0]])
            c = np.array([d['x'], d['y']]) + u * 0.6           # środek skrzydła (zawias w 0, szerokość ~1.2 m)
            if np.dot(c - c0, n) < 0:
                n = -n
            if _odl_od_wielokata(c, P) > 1.0:
                continue
            kor.append(np.array([c - u * WEJSCIE_SZER / 2, c + u * WEJSCIE_SZER / 2,
                                 c + u * WEJSCIE_SZER / 2 + n * WEJSCIE_DL, c - u * WEJSCIE_SZER / 2 + n * WEJSCIE_DL]))
        if not kor:
            out.append(P.round(2).tolist())
            continue
        lo, hi = P.min(0) - KRATKA_WEJSC, P.max(0) + KRATKA_WEJSC
        nx, ny = (np.ceil((hi - lo) / KRATKA_WEJSC)).astype(int)
        X, Y = np.meshgrid(lo[0] + (np.arange(nx) + 0.5) * KRATKA_WEJSC, lo[1] + (np.arange(ny) + 0.5) * KRATKA_WEJSC)
        q = np.stack([X.ravel(), Y.ravel()], 1)
        mask = _w_wiel(q, P)
        for R in kor:
            mask &= ~_w_wiel(q, R)
        for Q in _kontury(mask.reshape(ny, nx), lo[0], lo[1], KRATKA_WEJSC):
            out.append(Q.round(2).tolist())
    return out


def _w_wiel(q, P):
    x, y = q[:, 0], q[:, 1]
    ins = np.zeros(len(q), bool)
    for (x1, y1), (x2, y2) in zip(P, np.roll(P, -1, 0)):
        dy = y2 - y1 if y2 != y1 else 1e-12
        ins ^= ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / dy + x1)
    return ins


def tylko_drzwi():
    kat = json.load(open(K.KATALOG, encoding='utf-8'))
    dz = json.load(open(os.path.join(K.CACHE, 'drzwi.json'), encoding='utf-8'))['drzwi']
    n = 0
    for bid, b in kat.items():
        f = os.path.join(GRA_DIR, bid, 'obrys.json')
        info = json.load(open(f, encoding='utf-8'))
        info['drzwi'] = przypisz_drzwi(info, dz.get(b['obszar'], []))
        info['obrysy'] = wytnij_wejscia(info['obrysy'], info['drzwi'])
        n += len(info['drzwi'])
        json.dump(info, open(f, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'drzwi przypisane: {n} w {sum(1 for b in kat if json.load(open(os.path.join(GRA_DIR, b, "obrys.json"), encoding="utf-8"))["drzwi"])} budynkach')


def eksportuj(bid, b, cache):
    nm = b['obszar']
    e = cache.get(nm) or cache.setdefault(nm, area_patch.open_area(nm))
    parts, T = czesci(e, b)
    o = punkt(e, b, T)
    zas = zaslepki(parts)
    if zas:                                            # otwarte końce wyciętych murków / ścian: do części z tą teksturą
        parts = [dict(p) for p in parts]
        for z in zas:
            p = next(q for q in parts if q['tekstura'] == z['tekstura'])
            n0 = len(p['verts'])
            p['verts'] = np.concatenate([p['verts'], z['verts']])
            p['normals'] = np.concatenate([p['normals'], z['normals']])
            p['uv'] = np.concatenate([p['uv'], z['uv']])
            p['faces'] = np.concatenate([np.asarray(p['faces']), z['faces'] + n0])
        print(f'{bid}: zaślepki {len(zas)}', flush=True)
    name = nazwa_szablonu(bid)
    lines = linie_shadera
    mparts = [dict(verts=p['verts'] - o, normals=p['normals'], uv=p['uv'], faces=p['faces'],
                   shader=lines(p['tekstura'])) for p in parts]
    data = build_wiele(name, mparts)
    out = os.path.join(GRA_DIR, bid)
    os.makedirs(out, exist_ok=True)
    flat = os.path.join(Z_GRY, PLASKI + '.dds')
    os.makedirs(Z_GRY, exist_ok=True)                  # świeża paczka: folderu z_gry jeszcze nie ma
    if not os.path.exists(flat):
        img = np.zeros((8, 8, 4))
        img[...] = (128, 128, 255, 24)
        open(flat, 'wb').write(dds_dxt5(img))
    opis = f'{b["nazwa"]} ({b["obszar_pl"]})'
    cfg = dict(BEZ_SWIATLA, nazwa_pl=f'Budynek: {opis}', nazwa_en=f'Building: {opis}')
    wys = float(max(p['verts'][:, 2].max() for p in mparts))
    open(os.path.join(out, name + '.mdb'), 'wb').write(data)
    open(os.path.join(out, name + '.wfx'), 'wb').write(efekt(name, cfg, wys).encode('latin1'))
    open(os.path.join(out, name + '.utp'), 'wb').write(szablon(name, cfg))
    ob = _obrysy([(T - o).reshape(-1, 3)])       # zwarte kawałki -> otoczka, płoty -> pasy kratek
    info = dict(id=bid, szablon=name, nazwa=b['nazwa'], obszar=nm, punkt_w_obszarze=o.round(3).tolist(),
                czesci=len(mparts), trojkaty=int(sum(len(p['faces']) for p in mparts)),
                wierzcholki=int(sum(len(p['verts']) for p in mparts)), wysokosc=round(wys, 2),
                tekstury=sorted({p['tekstura'] for p in parts}), **ob)
    dz = json.load(open(os.path.join(K.CACHE, 'drzwi.json'), encoding='utf-8'))['drzwi']
    info['drzwi'] = przypisz_drzwi(info, dz.get(nm, []))
    info['obrysy'] = wytnij_wejscia(info['obrysy'], info['drzwi'])
    json.dump(info, open(os.path.join(out, 'obrys.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    kat = json.load(open(KATALOG_Z_GRY, encoding='utf-8')) if os.path.exists(KATALOG_Z_GRY) else {}
    kat[name] = {'slug': f'budynek_{bid}', 'folder': os.path.relpath(out, ASSETY), 'tekstura': info['tekstury'][0],
                 'normalna': os.path.relpath(flat, ASSETY), 'obrysy': os.path.relpath(os.path.join(out, 'obrys.json'), ASSETY)}
    json.dump(kat, open(KATALOG_Z_GRY, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'{bid} {name}: {opis}, {len(mparts)} siatek, {info["trojkaty"]} trójkątów, {len(data) // 1024} KB, '
          f'obrysów {len(ob["obrysy"])}', flush=True)
    return info


def main(a):
    kat = json.load(open(K.KATALOG, encoding='utf-8'))
    ids = list(kat) if a == ['--wszystkie'] else a
    cache, bledy = {}, []
    for bid in sorted(ids, key=lambda x: kat[x]['obszar']):
        try:
            eksportuj(bid, kat[bid], cache)
        except Exception as ex:                            # jeden budynek nie zatrzymuje reszty
            bledy.append(f'{bid}: {ex!r}')
            print('BŁĄD', bledy[-1], flush=True)
        if len(cache) > 2:
            cache.pop(next(iter(cache)))
    print(f'gotowe: {len(ids) - len(bledy)} / {len(ids)}' + (''.join('\n  ' + b for b in bledy)))


if __name__ == '__main__':
    tylko_drzwi() if sys.argv[1:] == ['--drzwi'] else main(sys.argv[1:])
