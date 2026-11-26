"""Budynki z gry do miasta (MIASTA_PLAN.md, krok 2): które się nadają, gdzie mają front i której ściany brak.

Dla każdego budynku z biblioteki (budynki_gry/cache/blender/<id>.npz: wierzchołki, ściany, tekstura każdej ściany;
obrys.json: obrys podstawy co 0,25 m) liczy:
- prostokąt o najmniejszym polu wokół obrysu (kąt w układzie modelu, długości boków, środek);
- dla każdego z 4 boków: pole ścian z teksturą drzwi i okien zwróconych w tę stronę oraz pokrycie boku ścianą
  (część długości boku, gdzie na wysokości 1-3 m stoi pionowa ściana); bok bez ściany = w grze przylegał do sąsiada;
- front = bok z największym udziałem drzwi (×3) i okien, spośród boków ze ścianą.
Wynik w _cache/miasto_budynki.json (przeliczany, gdy przybędzie budynków).

    python miasto_budynki.py [--lista gl18]      # tabela do sprawdzenia
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sciezki  # noqa: E402

WERSJA = 8
MIEJSKIE = ('gl18', 'gl19', 'gl21', 'gl09')                # Wyzima Handlowa, Klasztorna, Stara Wyzima, Podgrodzie
RODZAJE = ('Dom', 'Duży budynek', 'Zabudowa', 'Chałupa', 'Szopa', 'Drewniana zabudowa')
DRZWI = ('drzw', 'drzwi', 'wrota', 'portal', 'brama')
OKNA = ('okn', 'okien', 'szkle', 'wykusz')
BOKI = ('+u', '-u', '+v', '-v')
CZARNA_LISTA = {'sw112'}                                   # obejrzane: ruina z poszarpanym murem (tekstura kanału)


def _plik_cache():
    return sciezki.zasob('_cache', 'miasto_budynki.json')


def _prostokat(P):
    """najmniejszy prostokąt: (kąt rad osi u, [Lu, Lv], środek w układzie modelu)"""
    from scipy.spatial import ConvexHull
    H = P[ConvexHull(P).vertices]
    best = None
    for i in range(len(H)):
        e = H[(i + 1) % len(H)] - H[i]
        a = math.atan2(e[1], e[0]) % (math.pi / 2)
        c, s = math.cos(a), math.sin(a)
        Q = H @ np.array([[c, -s], [s, c]])                 # współrzędne w osiach (u, v)
        lo, hi = Q.min(0), Q.max(0)
        pole = float(np.prod(hi - lo))
        if best is None or pole < best[0]:
            mid = (lo + hi) / 2
            best = (pole, a, hi - lo, np.array([mid[0] * c - mid[1] * s, mid[0] * s + mid[1] * c]))
    _, a, L, sr = best
    if L[1] > L[0]:                                         # oś u wzdłuż dłuższego boku
        a, L = a + math.pi / 2, L[::-1]
    return a, L, sr


def analizuj(bid):
    p_npz = sciezki.zasob('budynki_gry', 'cache', 'blender', f'{bid}.npz')
    p_ob = sciezki.zasob('budynki_gry', 'gra', bid, 'obrys.json')
    if not (os.path.exists(p_npz) and os.path.exists(p_ob)):
        return None
    ob = json.load(open(p_ob, encoding='utf-8'))
    z = np.load(p_npz)
    V, F, M, T = z['v'].astype(float), z['f'], z['m'], [str(t).lower() for t in z['tex']]
    if not len(F):
        return None
    z0 = float(np.clip(V[:, 2].min(), -1.0, 0.5))          # zero modelu = grunt w miejscu budynku w grze
    # podstawa = wierzchołki do 2,5 m nad ziemią (bez okapów i wykuszy pięter)
    P = V[V[:, 2] < z0 + 2.5, :2]
    if len(P) < 4:
        return None
    from scipy.spatial import ConvexHull
    a, L, sr = _prostokat(P)
    pole_otoczki = float(ConvexHull(P).volume)
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    N = np.cross(B - A, C - A)
    pole = np.linalg.norm(N, axis=1) * 0.5
    N = N / np.maximum(pole[:, None] * 2, 1e-9)
    S = (A + B + C) / 3
    u = np.array([math.cos(a), math.sin(a)])
    v = np.array([-u[1], u[0]])
    Su, Sv = (S[:, :2] - sr) @ u, (S[:, :2] - sr) @ v
    Nu, Nv = N[:, :2] @ u, N[:, :2] @ v
    # rozpiętość trójkąta wzdłuż osi i w pionie (duże trójkąty prostych domów mają środek wysoko)
    Tu = np.stack([(X[:, :2] - sr) @ u for X in (A, B, C)], 1)
    Tv = np.stack([(X[:, :2] - sr) @ v for X in (A, B, C)], 1)
    Tz = np.stack([A[:, 2], B[:, 2], C[:, 2]], 1) - z0
    pion = np.abs(N[:, 2]) < 0.35
    jest_drzwi = np.array([any(k in T[i] for k in DRZWI) for i in range(len(T))])[M]
    jest_okno = np.array([any(k in T[i] for k in OKNA) for i in range(len(T))])[M]
    boki = {}
    for nazwa, kier_n, poz, dl_boku, wzd in (('+u', Nu, Su, L[1], Tv), ('-u', -Nu, -Su, L[1], Tv),
                                             ('+v', Nv, Sv, L[0], Tu), ('-v', -Nv, -Sv, L[0], Tu)):
        pol = L[0] / 2 if nazwa[1] == 'u' else L[1] / 2
        w = pion & (np.abs(kier_n) > 0.55) & (poz > pol - 2.5)      # zwrot bywa do środka (siatki jednostronne)
        d = float(pole[w & jest_drzwi].sum())
        o = float(pole[w & jest_okno].sum())
        # pokrycie: siatka 0,5 m wzdłuż boku x 0,5 m w pionie (0,5-3,0 m nad gruntem); prostokąt każdej ściany
        # tej strony zaznacza komórki (różnice 2D + sumy narastające); przedział boku jest kryty, gdy ma 4 z 5 komórek
        nb, nh = max(1, int(dl_boku / 0.5)), 5
        kryte = np.zeros((nh + 1, nb + 1))
        if w.any():
            lo, hi = wzd[w].min(1), wzd[w].max(1)
            zl, zh = Tz[w].min(1), Tz[w].max(1)
            i0 = np.clip(np.floor((lo + dl_boku / 2) / 0.5), 0, nb).astype(int)
            i1 = np.clip(np.ceil((hi + dl_boku / 2) / 0.5), 0, nb).astype(int)
            h0 = np.clip(np.floor((zl - 0.5) / 0.5), 0, nh).astype(int)
            h1 = np.clip(np.ceil((zh - 0.5) / 0.5), 0, nh).astype(int)
            ok = (i1 > i0) & (h1 > h0)
            for di, dh, zn in ((i0, h0, 1), (i1, h0, -1), (i0, h1, -1), (i1, h1, 1)):
                np.add.at(kryte, (dh[ok], di[ok]), zn)
        siatka = np.cumsum(np.cumsum(kryte, 0), 1)[:nh, :nb] > 0
        cov = float((siatka.sum(0) >= 4).mean())
        boki[nazwa] = {'drzwi': round(d, 2), 'okna': round(o, 2), 'pokrycie': round(cov, 2)}
    pole_obrysu = pole_otoczki
    # zasięg ścian (z piętrami nadwieszonymi, bez okapów dachu) w osiach prostokąta, względem jego środka
    Wv = np.vstack([A[pion], B[pion], C[pion]])
    Wv = Wv[(Wv[:, 2] - z0 > 0.2)]
    if len(Wv):
        wu, wv = (Wv[:, :2] - sr) @ u, (Wv[:, :2] - sr) @ v
        zakres = [min(float(np.percentile(wu, 0.5)), -L[0] / 2), max(float(np.percentile(wu, 99.5)), L[0] / 2),
                  min(float(np.percentile(wv, 0.5)), -L[1] / 2), max(float(np.percentile(wv, 99.5)), L[1] / 2)]
    else:
        zakres = [-L[0] / 2, L[0] / 2, -L[1] / 2, L[1] / 2]
    # dach: część prostokąta podstawy (siatka 0,5 m) przykryta od góry ścianami pochyłymi/poziomymi powyżej 2,5 m
    # (wycięte z gry ruiny i fragmenty wnętrz nie mają dachu)
    nu, nv = max(1, int(L[0] / 0.5)), max(1, int(L[1] / 0.5))
    kd = np.zeros((nv + 1, nu + 1))
    gora = (np.abs(N[:, 2]) > 0.25) & (Tz.max(1) > 2.5)
    if gora.any():
        i0 = np.clip(np.floor((Tu[gora].min(1) + L[0] / 2) / 0.5), 0, nu).astype(int)
        i1 = np.clip(np.ceil((Tu[gora].max(1) + L[0] / 2) / 0.5), 0, nu).astype(int)
        j0 = np.clip(np.floor((Tv[gora].min(1) + L[1] / 2) / 0.5), 0, nv).astype(int)
        j1 = np.clip(np.ceil((Tv[gora].max(1) + L[1] / 2) / 0.5), 0, nv).astype(int)
        ok = (i1 > i0) & (j1 > j0)
        for di, dj, zn in ((i0, j0, 1), (i1, j0, -1), (i0, j1, -1), (i1, j1, 1)):
            np.add.at(kd, (dj[ok], di[ok]), zn)
    dach = float((np.cumsum(np.cumsum(kd, 0), 1)[:nv, :nu] > 0).mean())
    # pole dachu rzutowane z góry / pole podstawy (warstwy się sumują): spalone szkielety 0,9-1,0, dachy 1,9-8
    dach_pole = float((pole[gora] * np.abs(N[gora, 2])).sum() / max(float(L[0] * L[1]), 1.0))
    kand = [b for b in BOKI if boki[b]['pokrycie'] >= 0.6]
    ocena = {b: 3 * boki[b]['drzwi'] + boki[b]['okna'] for b in kand}
    front = max(ocena, key=ocena.get) if ocena and max(ocena.values()) > 0.5 else None
    return {'id': bid, 'kat_u': round(math.degrees(a), 2), 'L': [round(float(L[0]), 2), round(float(L[1]), 2)],
            'srodek': [round(float(sr[0]), 3), round(float(sr[1]), 3)], 'z0': round(z0, 3),
            'zakres': [round(x, 2) for x in zakres],
            'prostokatnosc': round(pole_obrysu / float(L[0] * L[1]), 2), 'dach': round(dach, 2), 'dach_pole': round(dach_pole, 2),
            'boki': boki, 'front': front,
            'wysokosc': ob.get('wysokosc')}


def wszystkie(odswiez=False):
    """{id: analiza} dla budynków z miast (cache)"""
    kat = json.load(open(sciezki.zasob('budynki_gry', 'katalog.json'), encoding='utf-8'))
    ids = sorted(b for b, v in kat.items() if isinstance(v, dict) and v['obszar'] in MIEJSKIE
                 and v['rodzaj'] in RODZAJE and not v.get('makieta'))
    p = _plik_cache()
    dane = {}
    if os.path.exists(p) and not odswiez:
        try:
            d = json.load(open(p, encoding='utf-8'))
            if d.get('wersja') == WERSJA:
                dane = d['budynki']
        except (OSError, ValueError):
            dane = {}
    brak = [b for b in ids if b not in dane]
    for b in brak:
        r = analizuj(b)
        if r:
            r['rodzaj'], r['obszar'], r['nazwa'] = kat[b]['rodzaj'], kat[b]['obszar'], kat[b]['nazwa']
            r['z_drzwi'] = bool(kat[b].get('z_drzwi'))
        dane[b] = r
    if brak:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump({'wersja': WERSJA, 'budynki': dane}, open(p, 'w', encoding='utf-8'), ensure_ascii=False)
    return {b: dane[b] for b in ids if dane.get(b)}


PRZECIWNY = {'+u': '-u', '-u': '+u', '+v': '-v', '-v': '+v'}


def fronty(a):
    """boki, którymi budynek może stanąć do ulicy: front z drzwiami/oknami, a gdy go nie ma, a bryła jest
    zamknięta ze wszystkich stron (proste kamienice z oknami namalowanymi na murze) - każdy bok"""
    if not a:
        return []
    if a['front']:
        return [a['front']]
    if all(a['boki'][b]['pokrycie'] >= 0.8 for b in BOKI):
        return list(BOKI)
    return []


def wymiary_frontu(a, front):
    """(szerokość frontu, głębokość) dla danego boku, z piętrami nadwieszonymi"""
    ulo, uhi, vlo, vhi = a['zakres']
    if front in ('+u', '-u'):
        return vhi - vlo, uhi - ulo
    return uhi - ulo, vhi - vlo


def kierunek_frontu(a, front):
    """kąt (stopnie, układ modelu) normalnej boku na zewnątrz"""
    return a['kat_u'] + {'+u': 0, '+v': 90, '-u': 180, '-v': 270}[front]


def nadaje_sie(a, front):
    """czy budynek może stanąć w pierzei tym bokiem: prawie prostokątny (nie okrągła wieżyczka), z dachem (nie ruina
    ani spalony szkielet), tył ze ścianą (boki mogą być ślepe, bo stykają się z sąsiadami), rozsądny rozmiar"""
    szer, gleb = wymiary_frontu(a, front)
    return (a['prostokatnosc'] >= 0.80 and a.get('dach', 0) >= 0.70 and a.get('dach_pole', 0) >= 1.4
            and a['id'] not in CZARNA_LISTA
            and a['boki'][front]['pokrycie'] >= 0.6 and a['boki'][PRZECIWNY[front]]['pokrycie'] >= 0.45
            and 4.5 <= szer <= 26 and 4.5 <= gleb <= 24 and (a['wysokosc'] or 0) >= 4.5)


def kandydaci_podworza(obszary=MIEJSKIE):
    """[(id, bok, szerokość, głębokość, wysokość, obszar)] na podwórza: także szopy i oficyny od 3 m, każdym
    bokiem, gdy wszystkie ściany są (inaczej frontem); z dachem, prawie prostokątne, do 12 m wysokości"""
    out = []
    for b, a in wszystkie().items():
        if a['obszar'] not in obszary or a['id'] in CZARNA_LISTA:
            continue
        if not (a['prostokatnosc'] >= 0.8 and a.get('dach', 0) >= 0.7 and a.get('dach_pole', 0) >= 1.4
                and 2.5 <= (a['wysokosc'] or 0) <= 12.0):
            continue
        boki = list(BOKI) if all(a['boki'][k]['pokrycie'] >= 0.5 for k in BOKI) else ([a['front']] if a['front'] else [])
        for f in boki:
            sz, gl = wymiary_frontu(a, f)
            if 3.0 <= min(sz, gl) and max(sz, gl) <= 16.0:
                out.append((b, f, sz, gl, a['wysokosc'], a['obszar']))
    return out


def kandydaci(obszary=MIEJSKIE):
    """[(id, front, szerokość, głębokość, wysokość, obszar)] do pierzei"""
    out = []
    for b, a in wszystkie().items():
        if a['obszar'] not in obszary:
            continue
        for f in fronty(a):
            if nadaje_sie(a, f):
                sz, gl = wymiary_frontu(a, f)
                out.append((b, f, sz, gl, a['wysokosc'], a['obszar']))
    return out


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    ap.add_argument('--lista', default='')
    ap.add_argument('--odswiez', action='store_true')
    arg = ap.parse_args()
    W = wszystkie(arg.odswiez)
    n_ok = 0
    for b, a in W.items():
        if arg.lista and not a['obszar'].startswith(arg.lista):
            continue
        ok = any(nadaje_sie(a, f) for f in fronty(a))
        n_ok += ok
        bk = ' '.join(f"{k}:{v['pokrycie']:.1f}/{v['drzwi']:.0f}/{v['okna']:.0f}" for k, v in a['boki'].items())
        print(f"{b} {'OK ' if ok else '-- '} {a['nazwa'][:18]:18} L={a['L']} pr={a['prostokatnosc']} dach={a['dach']}/{a['dach_pole']} "
              f"front={a['front']} h={a['wysokosc']}  {bk}")
    print(f'nadaje się: {n_ok} z {len(W)}')
