# -*- coding: utf-8 -*-
r"""Płoty z gry -> 5 prostych, poziomych odcinków ogrodzenia do palety D'jinni (2026-11-01).

Płoty w obszarach gry (katalog: Płot / Palisada) to długie, kręte ciągi dopasowane do jednej mapy. Tu z każdego
rodzaju bierze się JEDNO proste przęsło (od słupka A do słupka B, z całymi słupkami), obraca się je wzdłuż osi X,
wyrównuje spadek terenu (ścinanie z: słupki zostają pionowe) i powtarza N razy wzdłuż X -> odcinek ~6 m.
Siatka z cache\blender\<id>.npz (blender_biblioteka.py, układ budynku: z = 0 na terenie), trójkąty przycięte
płaszczyznami x = -r i x = L + r (UV interpolowane), normalne wygładzone w wyspach.
Wynik jak eksport.py: gra\<og>\zb_<og>.mdb / .wfx / .utp + obrys.json (nawigacja wycinana pod płotem),
wpis w _assety\z_gry\katalog.json (stawianie z Blendera) i cache\blender\<og>.npz (biblioteka Blendera).
Punkt obiektu = początek odcinka (oś słupka A) na ziemi; następny odcinek stawia się o 'dlugosc' dalej wzdłuż X.
usage: ogrodzenia.py [og01 ...]   potem instaluj.py og01 og02 ...  (szablony zb_og01..zb_og05)"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
ASSETY = os.path.join(EKS, '_assety')
for p in (EKS, ASSETY, HERE):
    sys.path.insert(0, p)
from obiekt_write import build_wiele
from swiecacy_obiekt import efekt, szablon
from budynki_z_gry import _obrysy
import katalog as K
from eksport import GRA_DIR, Z_GRY, KATALOG_Z_GRY, PLASKI, BEZ_SWIATLA, nazwa_szablonu, linie_shadera
sys.stdout.reconfigure(encoding='utf-8')

DLUGOSC = 0.0                      # m: docelowa długość odcinka; 0 = jedno przęsło (kreator samodzielny 2026-11-23:
                                   # krótkie moduły dają się dopasować do każdego boku linii bez zakładek i szpar)
# id: (nazwa, płot z gry, słupek A (x, y), słupek B, promień słupka, pół szerokości pasa)
OGRODZENIA = {
    'og01': ('Płot z żerdzi', 'wi016', (5.94, -1.05), (8.81, -0.07), 0.15, 0.6),
    'og02': ('Płot z belek', 'sw070', (4.80, 4.72), (6.76, 5.40), 0.15, 0.6),
    'og03': ('Płot sztachetowy', 'sw104', (-2.75, -0.38), (1.20, 1.43), 0.15, 0.6),
    'og04': ('Palisada z bali', 'sw068', (0.0, -1.6), (0.0, 1.6), 0.0, 0.6),    # 3,2 m zamiast 9,7 m
    'og05': ('Płot wiejski', 'po006', (2.67, -0.19), (2.81, -2.49), 0.15, 0.6),
}

# bramy: (nazwa, budynek z gry, zawias A (świat x, y), zawias B, zapas za zawiasami, pół szerokości pasa,
#         skrzydła: [(model, MAXDoorID w module gry, przy którym zawiasie 'A'/'B')], moduł gry, obszar, z drzwi (świat))
BRAMY = {
    'br01': ('Brama drewniana (Odmęty)', 'wi015', (1586.0, 1422.78), (1589.12, 1419.07), 0.4, 1.4,   # same słupy
             [('door_gl24_002', 93155, 'A'), ('door_gl24_001', 93157, 'B')], 'village_4.mod', 'l24', 2.59),
}
_PUNKT = {}                        # budynek źródłowy -> punkt obiektu (świat), z zrodlo()
SKRZYDLO = 2.36                    # m: szerokość skrzydła door_gl24_001/002 (węzeł drzwi_L24brama*, x -0.04..2.36)
SZCZELINA = 0.02                   # m: szpara między zamkniętymi skrzydłami (w Odmętach 13 cm - testerzy: za dużo)


def przytnij(V, UV, F, os_x, lo, hi):
    """trójkąty -> części między lo <= x <= hi (x = V @ os_x); zwraca nowe V, UV, F (wierzchołki nie dzielone)"""
    outV, outU = [], []
    for f in F:
        poly = [(V[i], UV[i]) for i in f]
        for d, c in ((1.0, lo), (-1.0, -hi)):              # x >= lo, potem -x >= -hi
            nowe = []
            for k in range(len(poly)):
                (p, u), (q, w) = poly[k], poly[(k + 1) % len(poly)]
                a, b = d * (p @ os_x) - c, d * (q @ os_x) - c
                if a >= 0:
                    nowe.append((p, u))
                if (a >= 0) != (b >= 0):
                    t = a / (a - b)
                    nowe.append((p + t * (q - p), u + t * (w - u)))
            poly = nowe
            if len(poly) < 3:
                break
        for k in range(1, len(poly) - 1):                  # wachlarz trójkątów
            for p, u in (poly[0], poly[k], poly[k + 1]):
                outV.append(p); outU.append(u)
    n = len(outV)
    return np.array(outV).reshape(-1, 3), np.array(outU).reshape(-1, 2), np.arange(n).reshape(-1, 3)


def spaw(V, UV, F, tol=1e-4):
    """wspólne wierzchołki (ta sama pozycja i UV) -> mniejsza siatka i gładkie normalne w wyspach"""
    key = np.round(np.hstack([V / tol, UV / tol])).astype(np.int64)
    _, idx, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return V[idx], UV[idx], inv.reshape(-1)[F]


def normalne(V, F):
    T = V[F]
    fn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])       # długość = 2 x pole: ważone polem
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, F[:, k], fn)                             # szew UV = ostra krawędź, jak w modelach gry
    return N / np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]


_ZRODLA = {}


def zrodlo(src):
    """siatka płotu z gry w układzie obiektu (v, f, uv Blendera, indeks materiału, tekstury) WPROST z geometrii
    obszaru (eksport.czesci), bez tyłu otwartych kawałków, który eksport dokłada od 2026-11-03 (z cache\\blender
    przód i tył na wspólnych wierzchołkach zerowały normalne). Tak jak siatki z 2026-10-31, z których warsztat
    zrobił sprawdzone w grze płoty."""
    if src in _ZRODLA:
        return _ZRODLA[src]
    import area_patch
    import eksport as E
    b = json.load(open(K.KATALOG, encoding='utf-8'))[src]
    e = area_patch.open_area(b['obszar'])
    parts, T = E.czesci(e, b)
    o = E.punkt(e, b, T)
    _PUNKT[src] = np.array(o, float)
    V, F, UV, M, tex = [], [], [], [], []
    base = 0
    for p in parts:
        t = p['tekstura']
        if t not in tex:
            tex.append(t)
        uv = np.array(p['uv'], float).copy()
        uv[:, 1] = 1.0 - uv[:, 1]                                 # jak blender_biblioteka (v w górę)
        V.append(np.array(p['verts'], float) - o); UV.append(uv)
        F.append(np.array(p['faces'], np.int64) + base); M.append(np.full(len(p['faces']), tex.index(t)))
        base += len(p['verts'])
    f32 = lambda x: np.concatenate(x).astype(np.float32).astype(float)    # jak zapis w .npz (float32)
    _ZRODLA[src] = (f32(V), np.concatenate(F), f32(UV), np.concatenate(M), tex)
    return _ZRODLA[src]


def _wyspy(V, F):
    """numer wyspy (spójnej części siatki, wierzchołki łączone po pozycji co 1 mm) dla każdego trójkąta"""
    _, inv = np.unique(np.round(V / 1e-3).astype(np.int64), axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    par = np.arange(inv.max() + 1)

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for f in inv[F]:
        ra = find(f[0])
        for b in f[1:]:
            rb = find(b)
            if rb != ra:
                par[rb] = ra
    return np.array([find(inv[f[0]]) for f in F])


def _uloz(czesci):
    """[(tekstura, V, UV, F)] -> jedna lista na teksturę"""
    out = {}
    for t, Vc, Uc, Fc in czesci:
        if not len(Fc):
            continue
        q = out.setdefault(t, [[], [], [], 0])
        q[0].append(Vc); q[1].append(Uc); q[2].append(Fc + q[3]); q[3] += len(Vc)
    return [[t, np.concatenate(q[0]), np.concatenate(q[1]), np.concatenate(q[2])] for t, q in out.items()]


def przeslo(src, A, B, r, w, tryb='pelne', f=1.0):
    """płot z gry -> [(tekstura, V, UV, F)] jednego przęsła w układzie: słupek A = (0, 0, 0), B = (f*L, 0, 0).
    tryb 'pelne':    wszystko przycięte w -r .. L+r (bramy); palisada (r = 0): przycięta w 0 .. f*L (wariant
                     długości = więcej / mniej bali, bez rozciągania);
         'slupek_A': słupek A (cała wyspa siatki) + belki / sztachety przycięte dokładnie na osiach słupków
                     (0 .. L) i rozciągnięte wzdłuż x o f; słupek B pomija się — kolejny odcinek stawia swój
                     słupek A, a ostatni w biegu dostaje osobny słupek <og>s;
         'slupek':   sam słupek A.
    Słupek = wyspa siatki wąska poziomo i wysoka, stojąca na osi A / B (test 2026-11-23 #3: dawny podział 'wszystkie
    wierzchołki blisko słupka' gubił końce belek przy słupku B i zostawiał kikuty za słupkiem A). Wyspy wychodzące
    mocno w bok (odnoga płotu z gry przy słupku) się pomija. Belki dostają poprawkę wysokości, żeby na obu końcach
    leżały tak samo wysoko — na wspólnym słupku belki sąsiednich odcinków spotykają się na tej samej wysokości."""
    V, F, UV, M, tex = zrodlo(src)
    A, B = np.array(A, float), np.array(B, float)
    d = B - A
    L = float(np.linalg.norm(d))
    ex = np.array([d[0], d[1], 0]) / L
    ey = np.array([-ex[1], ex[0], 0])
    P = V - np.array([A[0], A[1], 0])
    R0 = np.column_stack([P @ ex, P @ ey, P[:, 2]])              # układ przęsła
    T = R0[F]
    pas = np.abs(T[..., 1]).max(1) < w                           # trójkąty w pasie wzdłuż AB
    keep, slA, slB, dluga = pas.copy(), np.zeros(len(F), bool), np.zeros(len(F), bool), np.zeros(len(F), bool)
    if r > 0 and tryb != 'pelne':
        wys = _wyspy(V, F)
        sx = T[..., 0].mean(1)
        for wi in np.unique(wys[pas]):
            m = (wys == wi) & (sx > -0.6) & (sx < L + 0.6)       # część wyspy przy tym przęśle
            if not m.any():
                continue
            pts = T[m].reshape(-1, 3)
            lo, hi = pts.min(0), pts.max(0)
            ext = hi - lo
            c = (lo + hi) / 2
            slupek = np.hypot(ext[0], ext[1]) < 0.65 and ext[2] > 0.5     # słupek (albo sztacheta)
            if slupek and np.hypot(c[0], c[1]) < r + 0.1:
                slA |= m & pas
            elif slupek and np.hypot(c[0] - L, c[1]) < r + 0.1:
                slB |= m & pas
            elif ext[1] > 0.3 and ext[1] > 0.3 * ext[0] or abs(c[1]) > 0.3:
                keep &= wys != wi                              # odnoga w bok (inny płot przy słupku; sztacheta
                                                               # odnogi stała ukośnie przy każdym słupku - test (5))
            elif ext[0] > 1.0:
                dluga |= wys == wi                                       # belka (do poprawki wysokości)
    xB = L if (r > 0 or tryb != 'pelne') else f * L               # palisada: koniec wariantu
    czesci = []
    for mi, t in enumerate(tex):
        m = keep & (M == mi)
        if tryb == 'pelne':
            lo_, hi_ = (-r - 1e-3, L + r + 1e-3) if r > 0 else (0.0, f * L)
            if m.any():
                czesci.append((t, 'reszta') + przytnij(R0, UV, F[m], np.array([1.0, 0, 0]), lo_, hi_))
            continue
        post = F[m & slA]                                        # słupek A bez przycinania
        if len(post):
            czesci.append((t, 'slupek', R0[post].reshape(-1, 3), UV[post].reshape(-1, 2),
                           np.arange(len(post) * 3).reshape(-1, 3)))
        if tryb == 'slupek_A':
            for nazwa, mm in (('belka', m & ~slA & ~slB & dluga), ('reszta', m & ~slA & ~slB & ~dluga)):
                if mm.any():
                    czesci.append((t, nazwa) + przytnij(R0, UV, F[mm], np.array([1.0, 0, 0]), 0.0, L))
    czesci = [c for c in czesci if len(c[4])]
    # spadek terenu: dół słupków A i B (albo najniższy punkt przyciętej siatki przy końcach) -> ścinanie z
    Vw = np.concatenate([c[2] for c in czesci])

    def dol(x0, sl):
        if sl.any():
            return float(T[sl][..., 2].min())
        blisko = np.abs(Vw[:, 0] - x0) < r + 0.3
        return float(Vw[blisko, 2].min()) if blisko.any() else float(Vw[:, 2].min())
    zA, zB = dol(0.0, slA), dol(xB, slB)
    for c in czesci:                                             # ścinanie (x w układzie przed rozciągnięciem)
        c[2][:, 2] -= zA + (zB - zA) * c[2][:, 0] / xB
    if tryb == 'slupek_A':
        bel = [c[2] for c in czesci if c[1] == 'belka']
        if bel:
            Vb = np.concatenate(bel)
            pA, pB = Vb[Vb[:, 0] < 0.3], Vb[Vb[:, 0] > L - 0.3]
            if len(pA) and len(pB):
                dz = float(pA[:, 2].mean() - pB[:, 2].mean())   # belki przy B na wysokość belek przy A
                for c in czesci:
                    if c[1] != 'slupek':
                        c[2][:, 2] += dz * c[2][:, 0] / L
        for c in czesci:                                         # wariant długości: rozciągnięcie bez słupka
            if c[1] != 'slupek':
                c[2][:, 0] *= f
    przeslo.zA, przeslo.zB = 0.0, 0.0
    przeslo.zA_zrodla = zA                                       # baza wysokości przy słupku A (drzwi bramy)
    return [tuple(o) for o in _uloz([(c[0], c[2], c[3], c[4]) for c in czesci])], (f * L if f != 1.0 else L)


WARIANTY = tuple(round(0.30 + 0.05 * i, 2) for i in range(20))   # 0,30 .. 1,25 długości przęsła z gry


def nazwa_wariantu(og, f):
    """og01 + 0.85 -> og01_085 (f = 1: og01)"""
    return og if abs(f - 1.0) < 1e-6 else f'{og}_{int(round(f * 100)):03d}'


def zbuduj(og, f=1.0):
    brama = BRAMY.get(og)
    if brama:                                                # zawiasy w świecie -> układ budynku źródłowego
        nazwa, src, Aw, Bw, r, w, skrzydla, modul, obszar, zd = brama
        zrodlo(src)
        o = _PUNKT[src]
        A, B = np.array(Aw) - o[:2], np.array(Bw) - o[:2]
        tryb = 'pelne'
    elif og.endswith('s') and og[:-1] in OGRODZENIA:          # sam słupek (koniec linii, przerwa na drodze)
        nazwa, src, A, B, r, w = OGRODZENIA[og[:-1]]
        nazwa, tryb = f'Słupek: {nazwa}', 'slupek'
    else:
        nazwa, src, A, B, r, w = OGRODZENIA[og]
        tryb = 'slupek_A' if r > 0 else 'pelne'               # płoty ze słupkami: jeden słupek na odcinek
    baza = og
    og = nazwa_wariantu(og, f)
    czesci, L = przeslo(src, A, B, r, w, tryb, f)
    n = max(1, int(round(DLUGOSC / L)))
    parts, tris = [], []
    for t, V, UV, F in czesci:
        VV = np.concatenate([V + [k * L, 0, 0] for k in range(n)])
        UU = np.concatenate([UV] * n)
        FF = np.concatenate([F + k * len(V) for k in range(n)])
        VV, UU, FF = spaw(VV, UU, FF)
        parts.append(dict(tekstura=t, verts=VV, normals=normalne(VV, FF), uv=UU, faces=FF))
        tris.append(VV[FF])
    name = nazwa_szablonu(og)
    lines = linie_shadera                                      # eksport.py: przezroczystość / normalmap
    mparts = [dict(verts=p['verts'], normals=p['normals'], uv=np.column_stack([p['uv'][:, 0], 1.0 - p['uv'][:, 1]]),
                   faces=p['faces'], shader=lines(p['tekstura']))      # cache: UV Blendera (v w górę) -> gra
              for p in parts]
    data = build_wiele(name, mparts)
    out = os.path.join(GRA_DIR, og)
    os.makedirs(out, exist_ok=True)
    dl = n * L
    cfg = dict(BEZ_SWIATLA, nazwa_pl=f'Ogrodzenie: {nazwa} ({dl:.1f} m)', nazwa_en=f'Fence: {nazwa} ({dl:.1f} m)')
    if brama:
        cfg = dict(BEZ_SWIATLA, nazwa_pl=f'Brama: {nazwa}', nazwa_en=f'Gate: {nazwa}')
    wys = float(max(p['verts'][:, 2].max() for p in mparts))
    open(os.path.join(out, name + '.mdb'), 'wb').write(data)
    open(os.path.join(out, name + '.wfx'), 'wb').write(efekt(name, cfg, wys).encode('latin1'))
    open(os.path.join(out, name + '.utp'), 'wb').write(szablon(name, cfg))
    T = np.concatenate(tris)
    ob = _obrysy([T.reshape(-1, 3)])
    info = dict(id=og, szablon=name, nazwa=nazwa, obszar=None, z_plotu=src, przesla=n, przeslo=round(L, 3),
                dlugosc=round(dl, 3), punkt_w_obszarze=None, czesci=len(mparts),
                trojkaty=int(sum(len(p['faces']) for p in mparts)),
                wierzcholki=int(sum(len(p['verts']) for p in mparts)), wysokosc=round(wys, 2),
                tekstury=sorted({p['tekstura'] for p in parts}), drzwi=[], **ob)
    if tryb == 'slupek_A':
        info['slupki'] = True                                # odcinek ze słupkiem A; koniec linii: <og>s
    if not brama and tryb != 'slupek':
        info['baza'], info['wariant'] = baza, f              # wariant długości (obiekty.odcinki_linii)
        if f != 1.0:
            info['nazwa'] = f'{nazwa} ({dl:.2f} m)'
    if tryb == 'slupek':
        info['slupek'], info['dlugosc'] = True, 0.0
    if brama:                                                # skrzydła z gry jako drzwi (otwierają się w grze)
        z0 = (zd - float(o[2])) - przeslo.zA_zrodla
        wsun = max(0.0, (L - 2 * SKRZYDLO - SZCZELINA) / 2)   # zawiasy bliżej środka: skrzydła prawie się stykają
        info['brama'] = True
        info['zapas'] = r                                    # rama wystaje r m poza zawiasy (słupy)
        info['drzwi'] = [dict(model=m, x=round(wsun, 3) if gdzie == 'A' else round(L - wsun, 3), y=0.0, z=round(z0, 3),
                              obrot=0.0 if gdzie == 'A' else round(np.pi, 5), nazwa='Brama', modul=modul,
                              obszar=obszar, uid=f'gl24{mid}') for m, mid, gdzie in skrzydla]
    json.dump(info, open(os.path.join(out, 'obrys.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    kat = json.load(open(KATALOG_Z_GRY, encoding='utf-8')) if os.path.exists(KATALOG_Z_GRY) else {}
    kat[name] = {'slug': f'ogrodzenie_{og}', 'folder': os.path.relpath(out, ASSETY), 'tekstura': info['tekstury'][0],
                 **({'wariant': True} if f != 1.0 else {}),
                 'normalna': os.path.relpath(os.path.join(Z_GRY, PLASKI + '.dds'), ASSETY),
                 'obrysy': os.path.relpath(os.path.join(out, 'obrys.json'), ASSETY)}
    json.dump(kat, open(KATALOG_Z_GRY, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    # siatka dla Blendera (jak blender_biblioteka: v, f, uv, m, tex)
    V = np.concatenate([p['verts'] for p in parts]).astype(np.float32)
    base = np.cumsum([0] + [len(p['verts']) for p in parts])[:-1]
    Fb = np.concatenate([p['faces'] + b for p, b in zip(parts, base)])
    Mb = np.concatenate([np.full(len(p['faces']), i) for i, p in enumerate(parts)])
    np.savez_compressed(os.path.join(K.CACHE, 'blender', og + '.npz'), v=V, f=Fb,
                        uv=np.concatenate([p['uv'] for p in parts]).astype(np.float32), m=Mb,
                        tex=np.array([p['tekstura'] for p in parts]))
    print(f'{og} {name}: {nazwa} z {src}, przęsło {L:.2f} m x {n} = {dl:.2f} m, wys. {wys:.2f} m, '
          f'{info["trojkaty"]} trójkątów, {len(mparts)} siatek, obrysów {len(ob["obrysy"])}')
    return info


if __name__ == '__main__':
    for og in sys.argv[1:] or list(OGRODZENIA) + [k + 's' for k, v in OGRODZENIA.items() if v[4] > 0] + list(BRAMY):
        zbuduj(og)
        if og in OGRODZENIA:                                 # warianty długości (zamiast skalowania obiektu)
            for f in WARIANTY:
                if f != 1.0:
                    zbuduj(og, f)
