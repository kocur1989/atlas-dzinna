# -*- coding: utf-8 -*-
r"""Kanały, krok 2 (KANALY_PLAN.md): generator sieci kanałów jak w Wyzimie (gl04) -> pliki obszaru.

Wzór: układ gl04 (kanaly\uklad_gl04.png) — długie główne tunele w rzędach (wschód-zachód), połączone krótszymi
poprzecznymi (często zalanymi, z komorą w połowie), ślepe zalane odnogi za końcami rzędów, małe pomieszczenia boczne,
na końcu wylot z basenem. Nazwy komór i pomieszczeń z listy infrastruktury kanałów (osadnik, komora rozdzielcza,
warsztat, kryjówka przemytników, gniazdo utopców...) — na razie tylko etykiety na planie i w info (wyposażenie: krok 4).

Jak:
  1. układ (ziarno, rozmiar S/M/L): kratownica węzłów o losowych odstępach (rzędy 38-56 m, kolumny 30-48 m), drzewo
     rozpinające + pętle, dziury; rodzaje tuneli: szeroki (gl04: chodniki 2 x 3 m, kanał 6 m), jednostronny,
     zalany (6 m, cały w wodzie), kolektor (chodniki 4 m, kanał 10 m), wąski suchy (wejście); komory w węzłach
     i w połowie poprzecznych tuneli (basen z obrzeżem, osadnik z filarami w wodzie, sucha komora rewizyjna),
     wylot z basenem, ślepe zalane odnogi, pomieszczenia boczne za drzwiami, nisze w ścianach chodników;
  2. plan na siatce komórek 0,5 m: skała / chodnik (z 0,8) / kanał (dno z 0); zejścia do wody na chodnikach
     (pochylnia jak w kroku 1) tak, żeby z każdego kawałka chodnika dało się wejść do wody;
  3. siatka: podłoga z wysokości w wierzchołkach (krawężnik = skos jednej komórki), ściany pionowe pasami tekstur gl04,
     sklepienie z odległości od ściany liczonej osobno wzdłuż x i y (profil łuku gl04: gzyms 6,3 m, łuk do 9,8 m;
     na skrzyżowaniach i między filarami wychodzi sklepienie krzyżowe), komórki o tej samej płaszczyźnie łączone
     w prostokąty w blokach 8 m; nawigacja osobno, rzadka (kwadraty 1 m, pokoje 8 m = do 128 trójkątów).
usage: kanaly_siec.py --ziarno N [--rozmiar M] --plan plik.png      (sam układ i plan, bez plików obszaru)
       kanaly.py --config <ts> [--podglad plik.png] [--modul]        (mapy\<ts>.json z KANAL: {"ziarno": N, ...})"""
import argparse, json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding='utf-8')
import kanaly as K

CELL = 0.5                           # m: komórka planu
BLOK = 16                            # komórek = 8 m: łączenie prostokątów i pokoje nawigacji
CHODNIK = K.CHODNIK_Z
ZEJSCIE = K.ZEJSCIE_Z
WODA_Z = K.WODA_Z
SKALA = dict(K.SKALA, arc_schodek_02=1.0, arc_schodek_03=1.0, arc_murjasny_01=2.5, mur_kanal_03=3.0)
PASY = K.PASY
PASY_SCIAN = [('mur_kanal_02', -1.0, 2.1), ('mur_kanal_01', 2.1, 5.2), ('mur_kanal', 5.2, 99.0)]
# sklepienie: wysokość od odległości od ściany (profil gl04: ściana do 6,3, gzyms 1,1 m, łuk do 9,8 na osi 12,4 m)
SKLEP_D = [0.0, 1.1, 1.4, 2.2, 3.3, 4.8, 6.2, 12.0]
SKLEP_Z = [6.3, 6.3, 7.0, 8.1, 9.0, 9.6, 9.8, 11.5]
GZYMS_D = 1.25                       # do tej odległości sklepienie ma teksturę ściany (mur_kanal), dalej mur_stdw_02
# rodzaje tuneli: pasy w poprzek (W chodnik / C kanał, szerokość m) od lewej (mniejsze y / x) i strop maks.
RODZAJE = {
    'szeroki': ([('W', 3.0), ('C', 6.0), ('W', 3.0)], 10.0),
    'jednostronny': ([('W', 3.0), ('C', 5.0)], 9.0),
    'zalany': ([('C', 6.0)], 7.5),
    'kolektor': ([('W', 4.0), ('C', 10.0), ('W', 4.0)], 11.5),
    'waski': ([('W', 4.0)], 6.5),           # wejście: 3 m / strop 5 m = kamera w skale i blokada przy starcie (test)
}
OBUSTRONNE = ('szeroki', 'kolektor')             # chodniki po obu stronach kanału
STROP_KOMORY = 11.5
OBRZEZE = 3.0                        # m: chodnik wokół basenu komory
DRZWI_SZER, DRZWI_GL, DRZWI_STROP = 3.0, 1.5, 3.6
NISZA_STROP = 4.2
ROZMIARY = {'S': (3, 3, 3), 'M': (4, 5, 7), 'L': (5, 6, 10)}     # rzędy, kolumny, pomieszczenia boczne
NAZWY_KOMOR = {
    'basen': ['Komora rozdzielcza', 'Komora zbiorcza', 'Piaskownik', 'Przelew burzowy', 'Komora rozdzielcza'],
    'filary': ['Osadnik', 'Zbiornik retencyjny', 'Komora retencyjna', 'Wielki osadnik'],
    'sucha': ['Komora rewizyjna', 'Śluza wodna', 'Komora rewizyjna'],
}
NAZWY_POMIESZCZEN = ['Warsztat konserwacyjny', 'Magazyn narzędzi', 'Maszynownia', 'Pomieszczenie mechanizmów śluz',
                     'Magazyn lamp i oleju', 'Wartownia', 'Pomieszczenie pracowników', 'Skład beczek',
                     'Kryjówka przemytników', 'Magazyn kontrabandy', 'Stara krypta', 'Legowisko ghuli',
                     'Zapomniana komora', 'Stara studnia']
LAMPY_MAX = 20
DZWIEKI_MAX = 10
# krok 3: okna pod sklepieniem (wnęka z kratą jak krata1 w gl04: parapet 5,2 m, szerokość 2 m, krata do 7,9 m),
# schody do wody (3 stopnie po 0,2 m w dół, spocznik, 3 w górę), ubytki w ścianach (mur_kanal_03 na dolnym pasie)
OKNO_Z, OKNO_STROP, OKNO_SZER, OKNO_GL = 5.2, 8.2, 2.0, 2.0
SCHODY = [0.6, 0.4, 0.2, 0.05, 0.05, 0.05, 0.05, 0.2, 0.4, 0.6]
SKOK_MAX = 1.2                       # m: wyżej silnik nie skacze (gl04: chodnik 1,01 nad dnem -0,03)
TYP_OKNO = 3
GRUPA_SCHODY = 100


# ================================================================ 1. układ
def pasy(e):
    """pasy tunelu w poprzek osi: [(W/C, od, do)] względem osi, szerokość, strop"""
    lanes, cap = RODZAJE[e['typ']]
    if e.get('strona'):
        lanes = lanes[::-1]
    w = sum(l for _, l in lanes)
    out, off = [], -w / 2
    for k, l in lanes:
        out.append((k, off, off + l))
        off += l
    return out, w, cap


def uklad(ziarno, rozmiar='M'):
    """-> {'wezly': {id: {'p': [x, y], 'kom': None|{...}}}, 'krawedzie': [...], 'wejscie', 'start', 'kier'}"""
    rng = np.random.default_rng(ziarno)
    nr, nc, _ = ROZMIARY[rozmiar]
    ys = np.concatenate([[0], np.cumsum(rng.integers(18, 26, nr - 1) * 2)]).astype(float)
    xs = np.concatenate([[0], np.cumsum(rng.integers(14, 23, nc - 1) * 2)]).astype(float)
    W = {(r, c): {'p': [xs[c], ys[r]], 'kom': None} for r in range(nr) for c in range(nc)}
    r_wej = int(rng.integers(nr))
    dziury = set()
    for _ in range(int(rng.integers(0, nr * nc // 6 + 1))):
        dziury.add((int(rng.integers(nr)), int(rng.integers(1, nc))))
    kand = []
    for (r, c) in W:
        if (r, c) in dziury:
            continue
        if (r, c + 1) in W and (r, c + 1) not in dziury:
            kand.append(((r, c), (r, c + 1), 'x'))
        if (r + 1, c) in W and (r + 1, c) not in dziury:
            kand.append(((r, c), (r + 1, c), 'y'))
    par = {}

    def f(a):
        while par.get(a, a) != a:
            a = par[a]
        return a
    waga = [rng.random() * (0.5 if o == 'x' else 1.0) for _, _, o in kand]
    kraw, reszta = [], []
    for i in np.argsort(waga):
        a, b, o = kand[i]
        if f(a) != f(b):
            par[f(a)] = f(b)
            kraw.append(kand[i])
        else:
            reszta.append(kand[i])
    for k in reszta:
        if rng.random() < (0.65 if k[2] == 'x' else 0.4):
            kraw.append(k)
    # tylko składowa z wejściem
    sas = {}
    for a, b, _ in kraw:
        sas.setdefault(a, []).append(b)
        sas.setdefault(b, []).append(a)
    wej = (r_wej, 0)
    seen, st = {wej}, [wej]
    while st:
        for q in sas.get(st.pop(), []):
            if q not in seen:
                seen.add(q)
                st.append(q)
    kraw = [k for k in kraw if k[0] in seen]
    W = {k: v for k, v in W.items() if k in seen}
    glowny = int(rng.integers(nr))
    typ_r = {r: ('kolektor' if r == glowny and rozmiar != 'S' else
                 str(rng.choice(['szeroki', 'szeroki', 'jednostronny']))) for r in range(nr)}
    strona_r = {r: int(rng.integers(2)) for r in range(nr)}     # chodnik tunelu jednostronnego: ta sama strona w rzędzie
    E = []
    for a, b, o in kraw:
        if o == 'x':
            t = typ_r[a[0]]
            if t != 'kolektor' and rng.random() < 0.15:
                t = 'jednostronny' if t == 'szeroki' else 'szeroki'
        else:
            t = str(rng.choice(['zalany', 'jednostronny', 'szeroki'], p=[0.35, 0.3, 0.35]))
        E.append({'a': a, 'b': b, 'os': o, 'typ': t, 'strona': strona_r[a[0]] if o == 'x' else int(rng.integers(2))})

    def dl(e):
        return abs(W[e['a']]['p'][0] - W[e['b']]['p'][0]) + abs(W[e['a']]['p'][1] - W[e['b']]['p'][1])
    # komory w połowie długich poprzecznych tuneli (jak w gl04)
    for e in list(E):
        if e['os'] == 'y' and dl(e) >= 36 and rng.random() < 0.5:
            pa, pb = W[e['a']]['p'], W[e['b']]['p']
            m = ('m', len(W))
            ym = float(round((pa[1] + pb[1]) / 2))
            rodz = str(rng.choice(['basen', 'basen', 'filary'] + (['sucha'] if e['typ'] in OBUSTRONNE else [])))
            w_ = pasy(e)[1] + 2 * int(rng.integers(4, 8))
            h_ = min(2 * int(rng.integers(7, 11)), dl(e) - 18)
            W[m] = {'p': [pa[0], ym], 'kom': {'rodzaj': rodz, 'w': float(w_), 'h': float(h_)}}
            E.remove(e)
            E.append(dict(e, b=m))
            E.append(dict(e, a=m))
    inc = {k: [] for k in W}
    for e in E:
        inc[e['a']].append(e)
        inc[e['b']].append(e)
    odst_x = np.diff(xs).min() if nc > 1 else 40.0
    odst_y = np.diff(ys).min() if nr > 1 else 40.0
    # komory w skrzyżowaniach
    for k, nd in W.items():
        es = inc[k]
        if len(es) >= 3 and nd['kom'] is None and k != wej and rng.random() < 0.3:
            hx = max([pasy(e)[1] / 2 for e in es if e['os'] == 'y'], default=3.0)
            hy = max([pasy(e)[1] / 2 for e in es if e['os'] == 'x'], default=3.0)
            mozna_suche = all(e['typ'] in OBUSTRONNE for e in es)     # inaczej część komory bez chodnika
            rodz = str(rng.choice(['basen', 'filary'] + (['sucha'] if mozna_suche else [])))
            w_ = min(2 * hx + 2 * int(rng.integers(4, 8)), odst_x - 12)
            h_ = min(2 * hy + 2 * int(rng.integers(4, 8)), odst_y - 12)
            if w_ >= 2 * hx + 4 and h_ >= 2 * hy + 4:
                nd['kom'] = {'rodzaj': rodz, 'w': float(w_), 'h': float(h_)}
    # wejście: wąski suchy korytarz od zachodu; tunele przy węźle wejścia z chodnikiem (inaczej korytarz kończy się
    # o wodę bez zejścia)
    for e in inc[wej]:
        if e['typ'] in ('zalany', 'jednostronny'):
            e['typ'] = 'szeroki'
    pw = W[wej]['p']
    W['wej'] = {'p': [pw[0] - 14.0, pw[1]], 'kom': None}
    E.append({'a': 'wej', 'b': wej, 'os': 'x', 'typ': 'waski', 'strona': 0})
    # wylot z basenem: na wschodnim brzegu, najdalej od wejścia
    wsch = [k for k in W if isinstance(k, tuple) and len(k) == 2 and k[1] == nc - 1 and k != wej]
    if wsch:
        k = max(wsch, key=lambda q: math.hypot(W[q]['p'][0] - pw[0], W[q]['p'][1] - pw[1]))
        typ_w = next((e['typ'] for e in inc[k] if e['os'] == 'x'), 'szeroki')
        bw, bh = 2 * int(rng.integers(11, 14)), 2 * int(rng.integers(10, 13))
        W['wyl'] = {'p': [W[k]['p'][0] + 16.0 + bw / 2, W[k]['p'][1]],
                    'kom': {'rodzaj': 'basen', 'w': float(bw), 'h': float(bh), 'nazwa': 'Kanał zrzutowy'}}
        E.append({'a': k, 'b': 'wyl', 'os': 'x', 'typ': 'kolektor' if typ_w == 'kolektor' else 'szeroki',
                  'strona': 0})
    # ślepe zalane odnogi na zewnątrz brzegów kratownicy
    for k in list(W):
        if not (isinstance(k, tuple) and len(k) == 2 and isinstance(k[0], (int, np.integer))):
            continue
        r, c = k
        for dx, dy, brzeg in ((0, -1, r == 0), (0, 1, r == nr - 1), (1, 0, c == nc - 1), (-1, 0, c == 0)):
            if not brzeg or k == wej or rng.random() > 0.15:
                continue
            if any(e for e in E if k in (e['a'], e['b']) and
                   np.sign(np.array(W[e['b'] if e['a'] == k else e['a']]['p']) - W[k]['p']).tolist() == [dx, dy]):
                continue
            L = float(2 * int(rng.integers(6, 10)))
            s = ('s', len(W))
            W[s] = {'p': [W[k]['p'][0] + dx * L, W[k]['p'][1] + dy * L], 'kom': None, 'odnoga': True}
            E.append({'a': k, 'b': s, 'os': 'x' if dx else 'y', 'typ': 'zalany', 'strona': 0})
    # nazwy komór; najdalsza komora z basenem / filarami = gniazdo utopców
    kom = [k for k, nd in W.items() if nd['kom'] and 'nazwa' not in nd['kom']]
    pule = {r: [] for r in NAZWY_KOMOR}
    for k in kom:                                       # bez powtórzeń, póki starczy nazw
        nd = W[k]
        r = nd['kom']['rodzaj']
        if not pule[r]:
            pule[r] = [str(q) for q in rng.permutation(sorted(set(NAZWY_KOMOR[r])))]
        nd['kom']['nazwa'] = pule[r].pop()
    dalekie = [k for k in kom if W[k]['kom']['rodzaj'] != 'sucha']
    if dalekie:
        k = max(dalekie, key=lambda q: math.hypot(W[q]['p'][0] - pw[0], W[q]['p'][1] - pw[1]))
        W[k]['kom']['nazwa'] = 'Gniazdo utopców'
    # środek układu w (0, 0), współrzędne całkowite (siatka 1 m = 2 komórki)
    P = np.array([nd['p'] for nd in W.values()])
    c0 = np.round((P.min(0) + P.max(0)) / 2)
    for nd in W.values():
        nd['p'] = [float(nd['p'][0] - c0[0]), float(nd['p'][1] - c0[1])]
    return {'wezly': W, 'krawedzie': E, 'wejscie': 'wej', 'ziarno': ziarno, 'rozmiar': rozmiar,
            'pomieszczen': ROZMIARY[rozmiar][2]}


# ================================================================ 2. plan na siatce
class Plan:
    def __init__(s, H):
        s.H = float(H)
        s.n = int(round(2 * H / CELL))
        s.typ = np.zeros((s.n, s.n), np.int8)        # 0 skała, 1 chodnik, 2 kanał, 3 okno (wnęka pod sklepieniem)
        s.lvl = np.full((s.n, s.n), CHODNIK)
        s.cap = np.zeros((s.n, s.n))
        # grupa wysokości: rogi komórki uśredniają się tylko z sąsiadami tej samej grupy, między grupami jest pionowy
        # stopień (krawężnik pod kątem prostym jak w gl04, stopnie schodów, ściana pod oknem)
        s.grupa = np.zeros((s.n, s.n), np.int16)
        s.okno_n = np.zeros((s.n, s.n, 2), np.int8)     # okno: normalna do wnętrza kanału (oś, znak)
        s.okno_s0 = np.zeros((s.n, s.n))                 # okno: początek wnęki wzdłuż ściany (m)

    def ix(s, x):
        return int(round((x + s.H) / CELL))

    def sl(s, r):
        x0, x1, y0, y1 = r
        i0, i1 = sorted((s.ix(x0), s.ix(x1)))
        j0, j1 = sorted((s.ix(y0), s.ix(y1)))
        return slice(max(j0, 0), min(j1, s.n)), slice(max(i0, 0), min(i1, s.n))

    def maluj(s, r, typ, cap=None, ustaw=False):
        sj, si = s.sl(r)
        if typ is not None:
            s.typ[sj, si] = typ
            s.lvl[sj, si] = 0.0 if typ == 2 else (OKNO_Z if typ == TYP_OKNO else CHODNIK)
            s.grupa[sj, si] = typ
        if cap is not None:
            s.cap[sj, si] = cap if ustaw else np.maximum(s.cap[sj, si], cap)

    def wolne(s, r, m):
        x0, x1, y0, y1 = r
        rr = (min(x0, x1) - m, max(x0, x1) + m, min(y0, y1) - m, max(y0, y1) + m)
        if rr[0] < -s.H + 2 or rr[1] > s.H - 2 or rr[2] < -s.H + 2 or rr[3] > s.H - 2:
            return False
        sj, si = s.sl(rr)
        return not s.typ[sj, si].any()

    def xy(s, i, j):
        return -s.H + i * CELL, -s.H + j * CELL


def _rect(os_, s0, s1, c0, c1):
    """prostokąt (x0, x1, y0, y1) z zakresu wzdłuż osi (s) i w poprzek (c)"""
    return (min(s0, s1), max(s0, s1), min(c0, c1), max(c0, c1)) if os_ == 'x' else \
        (min(c0, c1), max(c0, c1), min(s0, s1), max(s0, s1))


def _przecina(a, b):
    return a[0] < b[1] and b[0] < a[1] and a[2] < b[3] and b[2] < a[3]


def rasteryzuj(U):
    """układ -> Plan + opis (pasy chodników, pomieszczenia, nisze, zejścia, lampy, etykiety)"""
    rng = np.random.default_rng(U['ziarno'] * 7919 + 13)
    W, E = U['wezly'], U['krawedzie']
    P_ = np.array([nd['p'] for nd in W.values()])
    H = math.ceil((np.abs(P_).max() + 40.0) / 32.0) * 32.0
    P = Plan(H)
    inc = {k: [] for k in W}
    for ei, e in enumerate(E):
        inc[e['a']].append(ei)
        inc[e['b']].append(ei)

    def os_wsp(e):
        """(oś, współrzędna osi w poprzek, s węzła a, s węzła b)"""
        pa, pb = W[e['a']]['p'], W[e['b']]['p']
        return (pa[1], pa[0], pb[0]) if e['os'] == 'x' else (pa[0], pa[1], pb[1])
    pasy_ch = []                                        # pasy chodników: zejścia, drzwi, nisze
    sciany_wody = []                                    # ściany stojące w wodzie (pajęczyny, odblaski)
    prost_kraw = []                                     # cały prostokąt tunelu (filary go omijają)
    prost_kanal = []
    # ---- przejście 1: chodniki, pola węzłów, komory
    for ei, e in enumerate(E):
        lanes, w, cap = pasy(e)
        c, sa, sb = os_wsp(e)
        prost_kraw.append(_rect(e['os'], sa, sb, c - w / 2, c + w / 2))
        P.maluj(prost_kraw[-1], None, cap)
        for k, lo, hi in lanes:
            if k == 'W':
                P.maluj(_rect(e['os'], sa, sb, c + lo, c + hi), 1, cap)
                out = -1 if abs(lo + w / 2) < 1e-6 else (1 if abs(hi - w / 2) < 1e-6 else 0)
                if e['typ'] != 'waski':
                    pasy_ch.append({'os': e['os'], 's': (min(sa, sb), max(sa, sb)), 'c': (c + lo, c + hi),
                                    'out': out, 'kraw': ei})
            else:
                out = -1 if abs(lo + w / 2) < 1e-6 else (1 if abs(hi - w / 2) < 1e-6 else 0)
                if out:
                    sciany_wody.append({'os': e['os'], 's': (min(sa, sb), max(sa, sb)), 'c': (c + lo, c + hi),
                                        'out': out, 'kraw': ei})
    for k, nd in W.items():
        x, y = nd['p']
        es = [E[q] for q in inc[k]]
        prosty = (len(es) == 2 and es[0]['os'] == es[1]['os'] and es[0]['typ'] == es[1]['typ'] and
                  es[0]['strona'] == es[1]['strona'])
        nd['box'] = None
        if es and not prosty:
            dflt = 3.0 if len(es) == 1 else 1.5
            hx = max([pasy(e)[1] / 2 for e in es if e['os'] == 'y'], default=dflt)
            hy = max([pasy(e)[1] / 2 for e in es if e['os'] == 'x'], default=dflt)
            ma_w = any(kk == 'W' for e in es for kk, _, _ in pasy(e)[0])
            if len(es) == 1 and not ma_w:              # koniec zalanej odnogi: kanał do ściany
                hx, hy = (0.0, hy) if es[0]['os'] == 'x' else (hx, 0.0)
            nd['box'] = (x - hx, x + hx, y - hy, y + hy)
            P.maluj(nd['box'], 1 if ma_w else 2, max(pasy(e)[2] for e in es))
        km = nd['kom']
        if km:
            km['rect'] = (x - km['w'] / 2, x + km['w'] / 2, y - km['h'] / 2, y + km['h'] / 2)
            P.maluj(km['rect'], 1, STROP_KOMORY)
            if km['rodzaj'] != 'sucha':                 # obrzeże komory: pasy do zejść i drzwi
                x0, x1, y0, y1 = km['rect']
                pasy_ch += [{'os': 'x', 's': (x0, x1), 'c': (y0, y0 + OBRZEZE), 'out': -1, 'kraw': None},
                            {'os': 'x', 's': (x0, x1), 'c': (y1 - OBRZEZE, y1), 'out': 1, 'kraw': None},
                            {'os': 'y', 's': (y0, y1), 'c': (x0, x0 + OBRZEZE), 'out': -1, 'kraw': None},
                            {'os': 'y', 's': (y0, y1), 'c': (x1 - OBRZEZE, x1), 'out': 1, 'kraw': None}]
    # ---- przejście 2: kanały (z przedłużeniem do drugiego brzegu kanału poprzecznego) i baseny komór
    for ei, e in enumerate(E):
        lanes, w, cap = pasy(e)
        c, sa, sb = os_wsp(e)
        for k, lo, hi in lanes:
            if k != 'C':
                continue
            s_ = []
            for kon, s_wl, s_dr in (('a', sa, sb), ('b', sb, sa)):
                n = e[kon]
                zakresy = [(lo2, hi2) for q in inc[n] if E[q]['os'] != e['os']
                           for k2, lo2, hi2 in pasy(E[q])[0] if k2 == 'C']
                ext = s_wl
                if zakresy:
                    ext = s_wl + (min(z[0] for z in zakresy) if s_dr > s_wl else max(z[1] for z in zakresy))
                elif (W[n]['box'] is not None and len(inc[n]) == 2 and
                      all(any(k2 == 'C' for k2, _, _ in pasy(E[q])[0]) for q in inc[n])):
                    ext = s_wl + (-1.5 if s_dr > s_wl else 1.5)    # zmiana przekroju w linii: kanały zachodzą
                s_.append(ext)
            r = _rect(e['os'], s_[0], s_[1], c + lo, c + hi)
            prost_kanal.append(r)
            P.maluj(r, 2)
    for k, nd in W.items():
        km = nd['kom']
        if km and km['rodzaj'] != 'sucha':
            x0, x1, y0, y1 = km['rect']
            km['basen'] = (x0 + OBRZEZE, x1 - OBRZEZE, y0 + OBRZEZE, y1 - OBRZEZE)
            P.maluj(km['basen'], 2)
    if U.get('luki', True):
        _zaokraglij(P, U, inc)
    # ---- przejście 3: filary
    for k, nd in W.items():
        km = nd['kom']
        if not km:
            continue
        x, y = nd['p']
        filary = []
        if km['rodzaj'] == 'filary':
            bx0, bx1, by0, by1 = km['basen']
            for fx in np.arange(bx0 + 2.5, bx1 - 2.0, 5.0):
                for fy in np.arange(by0 + 2.5, by1 - 2.0, 5.0):
                    filary.append((float(fx), float(fx) + 1.0, float(fy), float(fy) + 1.0))
            filary = [f for f in filary if not any(_przecina(f, r) for r in prost_kanal)]
        elif km['rodzaj'] == 'sucha':
            x0, x1, y0, y1 = km['rect']
            for fx, fy in ((x0 + 2.5, y0 + 2.5), (x1 - 4.0, y0 + 2.5), (x0 + 2.5, y1 - 4.0), (x1 - 4.0, y1 - 4.0)):
                f = (fx, fx + 1.5, fy, fy + 1.5)
                if not any(_przecina(f, r) for r in prost_kraw):
                    filary.append(f)
        for f in filary:
            P.maluj(f, 0)
        km['filary'] = len(filary)
    opis = {'pasy': pasy_ch, 'pomieszczenia': [], 'nisze': [], 'zejscia': [], 'okna': [],
            'sciany_wody': sciany_wody}
    _pomieszczenia(P, opis, rng, U['pomieszczen'])
    _zejscia(P, opis, rng)
    _nisze(P, opis, rng)
    _okna(P, opis, rng)
    return P, opis


def _pas_komorki(P, p):
    """indeksy komórek pasa: (wzdłuż i0, i1, w poprzek j0, j1) w układzie (oś wzdłuż = kolumny dla 'x')"""
    a0, a1 = P.ix(p['s'][0]), P.ix(p['s'][1])
    c0, c1 = P.ix(p['c'][0]), P.ix(p['c'][1])
    return a0, a1, c0, c1


def _widok(P, arr, p):
    """tablica w układzie pasa: wiersze = w poprzek, kolumny = wzdłuż"""
    return arr if p['os'] == 'x' else arr.T


def _pomieszczenia(P, opis, rng, ile):
    nazwy = list(rng.permutation(NAZWY_POMIESZCZEN))
    pasy_ = [p for p in opis['pasy'] if p['out'] != 0 and p['kraw'] is not None]
    for _ in range(ile * 40):
        if len(opis['pomieszczenia']) >= ile or not pasy_:
            break
        p = pasy_[int(rng.integers(len(pasy_)))]
        s0, s1 = p['s']
        if s1 - s0 < 16:
            continue
        t = float(round(rng.uniform(s0 + 6, s1 - 6 - DRZWI_SZER)))
        rw = float(2 * int(rng.integers(3, 7)))
        rd = float(2 * int(rng.integers(3, 5)))
        off = float(round(rng.uniform(1.0, max(1.0, rw - DRZWI_SZER - 1.0))))
        sciana = p['c'][1] if p['out'] > 0 else p['c'][0]
        o = p['out']
        drzwi = _rect(p['os'], t, t + DRZWI_SZER, sciana, sciana + o * DRZWI_GL)
        pok = _rect(p['os'], t - off, t - off + rw, sciana + o * DRZWI_GL, sciana + o * (DRZWI_GL + rd))
        if not (P.wolne(drzwi, 0.0) and P.wolne(pok, 1.5)):
            continue
        # chodnik przy drzwiach musi być chodnikiem (nie przecięty kanałem)
        a0, a1 = P.ix(t), P.ix(t + DRZWI_SZER)
        cc = P.ix(sciana) - (1 if o > 0 else 0)
        V = _widok(P, P.typ, p)
        if not (V[cc, a0:a1] == 1).all():
            continue
        strop = float(rng.choice([4.5, 5.0, 5.5]))
        P.maluj(drzwi, 1, DRZWI_STROP, ustaw=True)
        _luk(P, drzwi, p['os'], t + DRZWI_SZER / 2, DRZWI_SZER, DRZWI_STROP - 1.0, 1.0)
        P.maluj(pok, 1, strop, ustaw=True)
        opis['pomieszczenia'].append({'nazwa': nazwy.pop(), 'rodzaj': 'pomieszczenie', 'rect': pok, 'drzwi': drzwi})


def _nisze(P, opis, rng):
    for p in opis['pasy']:
        if p['out'] == 0 or p['kraw'] is None:        # obrzeża komór bez nisz (tam idą zejścia)
            continue
        s0, s1 = p['s']
        t = s0 + float(rng.uniform(3, 9))
        o = p['out']
        sciana = p['c'][1] if o > 0 else p['c'][0]
        while t < s1 - 6:
            sz = float(rng.choice([2.0, 3.0]))
            gl = float(rng.choice([1.0, 1.5]))
            r = _rect(p['os'], round(t), round(t) + sz, sciana, sciana + o * gl)
            a0, a1 = P.ix(round(t)), P.ix(round(t) + sz)
            cc = P.ix(sciana) - (1 if o > 0 else 0)
            V = _widok(P, P.typ, p)
            Lv = _widok(P, P.lvl, p)
            r_marg = _rect(p['os'], round(t) - 0.5, round(t) + sz + 0.5, sciana + o * 0.01, sciana + o * (gl + 0.5))
            if ((V[cc, a0 - 1:a1 + 1] == 1).all() and (np.abs(Lv[cc, a0 - 1:a1 + 1] - CHODNIK) < 1e-6).all() and
                    P.wolne(r_marg, 0.0)):
                P.maluj(r, 1, NISZA_STROP, ustaw=True)
                _luk(P, r, p['os'], round(t) + sz / 2, sz, NISZA_STROP - 1.2, 1.2)
                opis['nisze'].append({'rect': r, 'os': p['os'], 'out': o})
            t += float(rng.uniform(10, 18))


def _zejscia_waga(P, p):
    """dla każdej pozycji wzdłuż pasa: czy da się tam zrobić zejście (cały przekrój chodnikiem na 0,8, za ścianą
    skała, po drugiej stronie kanał)"""
    a0, a1, c0, c1 = _pas_komorki(P, p)
    T = _widok(P, P.typ, p)
    Lv = _widok(P, P.lvl, p)
    zew, wew = (c1, c0 - 1) if p['out'] > 0 else (c0 - 1, c1)
    if min(zew, wew) < 0 or max(zew, wew) >= T.shape[0]:
        return a0, np.zeros(0, bool)
    ok = ((T[c0:c1, a0:a1] == 1).all(0) & (np.abs(Lv[c0:c1, a0:a1] - CHODNIK) < 1e-6).all(0) &
          (T[zew, a0:a1] == 0) & (T[wew, a0:a1] == 2))
    return a0, ok


def _poloz_zejscie(P, p, a, L, schody=False):
    a0, a1, c0, c1 = _pas_komorki(P, p)
    Lv = _widok(P, P.lvl, p)
    if schody:                                          # stopnie: każdy poziom osobną grupą (ostre krawędzie)
        Gv = _widok(P, P.grupa, p)
        for k, z in enumerate(SCHODY):
            Lv[c0:c1, a + k] = z
            Gv[c0:c1, a + k] = GRUPA_SCHODY + int(round(z * 20))
        return
    prof = np.interp(np.arange(L) + 0.5, [0, L / 3, 2 * L / 3, L], [CHODNIK, ZEJSCIE, ZEJSCIE, CHODNIK])
    Lv[c0:c1, a:a + L] = prof[None, :]


def _luk(P, r, os_, srodek, szer, podst, wys):
    """strop komórek prostokąta r jako łuk w poprzek przejścia: podst + wys * sqrt(1 - (odl / (szer/2))^2)"""
    sj, si = P.sl(r)
    jj, ii = np.mgrid[sj, si]
    x, y = -P.H + (ii + 0.5) * CELL, -P.H + (jj + 0.5) * CELL
    off = (x if os_ == 'x' else y) - srodek
    P.cap[sj, si] = podst + wys * np.sqrt(np.clip(1 - (off / (szer / 2)) ** 2, 0, 1))


def _okna(P, opis, rng):
    """okna pod sklepieniem nad chodnikami (jak w gl04): wnęka OKNO_SZER x OKNO_GL w ścianie od OKNO_Z do OKNO_STROP,
    co 18-40 m; z nich wpada światło (smuga, jasna plama)"""
    for p in opis['pasy']:
        if p['out'] == 0:
            continue
        s0, s1 = p['s']
        t = s0 + float(rng.uniform(6, 16))
        o = p['out']
        sciana = p['c'][1] if o > 0 else p['c'][0]
        while t < s1 - 6:
            r = _rect(p['os'], round(t), round(t) + OKNO_SZER, sciana, sciana + o * OKNO_GL)
            a0, a1 = P.ix(round(t)), P.ix(round(t) + OKNO_SZER)
            cc = P.ix(sciana) - (1 if o > 0 else 0)
            V = _widok(P, P.typ, p)
            r_marg = _rect(p['os'], round(t) - 1.0, round(t) + OKNO_SZER + 1.0, sciana + o * 0.01,
                           sciana + o * (OKNO_GL + 1.0))
            if (V[cc, a0:a1] == 1).all() and P.wolne(r_marg, 0.0):
                P.maluj(r, TYP_OKNO, OKNO_STROP, ustaw=True)
                sj_, si_ = P.sl(r)
                P.okno_n[sj_, si_] = (0, -o) if p['os'] == 'x' else (-o, 0)
                P.okno_s0[sj_, si_] = round(t)
                srodek = round(t) + OKNO_SZER / 2
                xy = (srodek, sciana) if p['os'] == 'x' else (sciana, srodek)
                nrm = (0.0, -float(o)) if p['os'] == 'x' else (-float(o), 0.0)     # do wnętrza kanału
                opis['okna'].append({'xy': xy, 'n': nrm, 'os': p['os']})
            t += float(rng.uniform(18, 40))


def _zaokraglij(P, U, inc):
    """zakręty L (dwa tunele prostopadłe tego samego rodzaju) zaokrąglone: w kwadracie zakrętu typ komórki według
    odległości od wewnętrznego narożnika (ściana zewnętrzna po łuku, kanał i chodniki łukiem)"""
    W, E = U['wezly'], U['krawedzie']
    for k, nd in W.items():
        es = [E[q] for q in inc[k]]
        if len(es) != 2 or es[0]['os'] == es[1]['os'] or nd['kom'] or es[0]['typ'] != es[1]['typ']:
            continue
        if es[0]['typ'] not in ('szeroki', 'kolektor', 'zalany'):
            continue
        lanes, w, cap = pasy(es[0])
        h = w / 2
        x, y = nd['p']
        ex = next(e for e in es if e['os'] == 'x')
        ey = next(e for e in es if e['os'] == 'y')
        dx = np.sign(W[ex['b'] if ex['a'] == k else ex['a']]['p'][0] - x)
        dy = np.sign(W[ey['b'] if ey['a'] == k else ey['a']]['p'][1] - y)
        ix_, iy_ = x + dx * h, y + dy * h               # wewnętrzny narożnik
        sj, si = P.sl((x - h, x + h, y - h, y + h))
        jj, ii = np.mgrid[sj, si]
        cx, cy = -P.H + (ii + 0.5) * CELL, -P.H + (jj + 0.5) * CELL
        r = np.hypot(cx - ix_, cy - iy_)
        # pasy od ściany wewnętrznej (odległość u od narożnika): w osi x tunelu wewnątrz jest strona dy
        lan = lanes if dy < 0 else lanes[::-1]
        typ = np.zeros(r.shape, np.int8)
        u0 = 0.0
        for kk, lo, hi in lan:
            l = hi - lo
            typ[(r >= u0) & (r < u0 + l)] = 1 if kk == 'W' else 2
            u0 += l
        P.typ[sj, si] = typ
        P.grupa[sj, si] = typ
        P.lvl[sj, si] = np.where(typ == 2, 0.0, CHODNIK)
        P.cap[sj, si] = np.where(typ > 0, np.maximum(P.cap[sj, si], cap), P.cap[sj, si])
        nd['luk'] = True


def _zejscia(P, opis, rng):
    """zejścia do wody: z każdego kawałka chodnika co najmniej jedno (+1 na każde ~70 m pasów)"""
    from scipy import ndimage
    lab, nlab = ndimage.label(P.typ == 1)
    srodki = []
    for proba in range(2):
        L = 18 if proba == 0 else 12
        for comp in range(1, nlab + 1):
            pasy_c = []
            for p in opis['pasy']:
                a0, a1, c0, c1 = _pas_komorki(P, p)
                V = _widok(P, lab, p)
                if a1 > a0 and c1 > c0 and (V[c0:c1, a0:a1] == comp).mean() > 0.5:
                    pasy_c.append(p)
            if not pasy_c:
                continue
            juz = sum(1 for z in opis['zejscia'] if z['comp'] == comp)
            dlug = sum(p['s'][1] - p['s'][0] for p in pasy_c)
            chce = (1 + int(dlug // 70)) if proba == 0 else (1 if juz == 0 else 0)
            for _ in range(chce * 6):
                if sum(1 for z in opis['zejscia'] if z['comp'] == comp) >= (juz + chce):
                    break
                p = pasy_c[int(rng.integers(len(pasy_c)))]
                a0, ok = _zejscia_waga(P, p)
                # pozycje startu: L kolejnych dobrych komórek
                if len(ok) < L:
                    continue
                cs = np.convolve(ok.astype(int), np.ones(L, int), 'valid') == L
                st = np.nonzero(cs)[0]
                if not len(st):
                    continue
                a = int(a0 + st[int(rng.integers(len(st)))])
                sm = (p['os'], a + L // 2, (P.ix(p['c'][0]) + P.ix(p['c'][1])) // 2)
                if any(math.hypot(*(np.array(P.xy(*_ij(sm))) - np.array(P.xy(*_ij(q))))) < 15
                       for q, cq in srodki if cq == comp):
                    continue
                schody = L >= len(SCHODY) and rng.random() < 0.45
                _poloz_zejscie(P, p, a, L, schody=schody)
                srodki.append((sm, comp))
                ii, jj = _ij(sm)
                opis['zejscia'].append({'comp': comp, 'xy': list(P.xy(ii + 0.5, jj + 0.5)), 'os': p['os'],
                                        'out': p['out'], 'schody': schody})


def _ij(sm):
    os_, a, c = sm
    return (a, c) if os_ == 'x' else (c, a)


# ================================================================ 3. siatka
def _scal(Kk):
    """zachłanne łączenie komórek o tym samym kluczu w prostokąty, w blokach BLOK x BLOK (żaden prostokąt nie
    przechodzi przez granicę bloku 8 m = pokoju nawigacji i kawałka modelu) -> [(j0, j1, i0, i1, klucz)]"""
    n = Kk.shape[0]
    out = []
    for bj in range(0, n, BLOK):
        for bi in range(0, n, BLOK):
            B = Kk[bj:bj + BLOK, bi:bi + BLOK]
            if (B < 0).all():
                continue
            Bl = B.tolist()
            h, w = len(Bl), len(Bl[0])
            used = [[False] * w for _ in range(h)]
            for j in range(h):
                row, urow = Bl[j], used[j]
                for i in range(w):
                    k = row[i]
                    if k < 0 or urow[i]:
                        continue
                    i1 = i + 1
                    while i1 < w and row[i1] == k and not urow[i1]:
                        i1 += 1
                    j1 = j + 1
                    while j1 < h and all(Bl[j1][q] == k and not used[j1][q] for q in range(i, i1)):
                        j1 += 1
                    for jj in range(j, j1):
                        for q in range(i, i1):
                            used[jj][q] = True
                    out.append((bj + j, bj + j1, bi + i, bi + i1, k))
    return out


def _klucze(tid, Z, valid, X0):
    """klucz komórki = (tekstura, płaszczyzna z wierzchołków Z); komórki niepłaskie dostają klucz własny"""
    z00, z10, z01, z11 = Z[:-1, :-1], Z[:-1, 1:], Z[1:, :-1], Z[1:, 1:]
    n = tid.shape[0]
    plaska = np.abs(z00 + z11 - z10 - z01) < 1e-6
    a = (z10 - z00) / CELL
    b = (z01 - z00) / CELL
    xs = X0 + np.arange(n) * CELL
    c = z00 - a * xs[None, :] - b * xs[:, None]
    R = np.stack([tid, np.round(a * 1e4), np.round(b * 1e4), np.round(c * 1e3)], -1).reshape(-1, 4)
    _, inv = np.unique(R, axis=0, return_inverse=True)
    Kk = inv.reshape(n, n).astype(np.int64)
    nk = Kk.max() + 1
    nie = valid & ~plaska
    Kk[nie] = nk + np.arange(nie.sum())
    Kk[~valid] = -1
    return Kk


def _uv(pts, tex, nrm):
    sk = SKALA[tex]
    if abs(nrm[2]) >= 0.7:
        return [(p[0] / sk, p[1] / sk) for p in pts]
    if abs(nrm[0]) >= abs(nrm[1]):
        return [(p[1] / sk, p[2] / sk) for p in pts]
    return [(p[0] / sk, p[2] / sk) for p in pts]


def _rogi(P):
    """wysokości 4 rogów każdej komórki (h00 = x0 y0, h10 = x1 y0, h01 = x0 y1, h11 = x1 y1): największy poziom
    sąsiadów tej samej grupy wokół rogu — pochylnie gładkie, między grupami pionowy stopień (krawężnik, schody)"""
    n = P.n
    op = P.typ > 0
    Lp = np.pad(np.where(op, P.lvl, -np.inf), 1, constant_values=-np.inf)
    Gp = np.pad(np.where(op, P.grupa, -1), 1, constant_values=-2)
    Lc = np.where(op, P.lvl, 0.0)
    out = {}
    for dj in (0, 1):
        for di in (0, 1):
            best = Lc.copy()
            for a in (dj - 1, dj):
                for b in (di - 1, di):
                    Ln = Lp[1 + a:1 + a + n, 1 + b:1 + b + n]
                    Gn = Gp[1 + a:1 + a + n, 1 + b:1 + b + n]
                    best = np.where(Gn == P.grupa, np.maximum(best, Ln), best)
            out[(dj, di)] = best
    return out[(0, 0)], out[(0, 1)], out[(1, 0)], out[(1, 1)]


def _klucze_rogi(tid, h00, h10, h01, h11, valid, X0):
    n = tid.shape[0]
    plaska = np.abs(h00 + h11 - h10 - h01) < 1e-6
    a = (h10 - h00) / CELL
    b = (h01 - h00) / CELL
    xs = X0 + np.arange(n) * CELL
    c = h00 - a * xs[None, :] - b * xs[:, None]
    R = np.stack([tid, np.round(a * 1e4), np.round(b * 1e4), np.round(c * 1e3)], -1).reshape(-1, 4)
    _, inv = np.unique(R, axis=0, return_inverse=True)
    Kk = inv.reshape(n, n).astype(np.int64)
    nk = Kk.max() + 1
    nie = valid & ~plaska
    Kk[nie] = nk + np.arange(nie.sum())
    Kk[~valid] = -1
    return Kk, a, b, c


def _przytnij_z(poly, z, dol):
    """wielokąt [(s, z)] przycięty półpłaszczyzną z >= z (dol) albo z <= z"""
    out = []
    for k in range(len(poly)):
        a, b = poly[k], poly[(k + 1) % len(poly)]
        ina = a[1] >= z - 1e-9 if dol else a[1] <= z + 1e-9
        inb = b[1] >= z - 1e-9 if dol else b[1] <= z + 1e-9
        if ina:
            out.append(a)
        if ina != inb and abs(b[1] - a[1]) > 1e-12:
            t = (z - a[1]) / (b[1] - a[1])
            out.append((a[0] + t * (b[0] - a[0]), z))
    # bez powtórzonych punktów (zdegenerowane krawędzie)
    czyste = []
    for p in out:
        if not czyste or abs(p[0] - czyste[-1][0]) > 1e-9 or abs(p[1] - czyste[-1][1]) > 1e-9:
            czyste.append(p)
    if len(czyste) > 1 and abs(czyste[0][0] - czyste[-1][0]) < 1e-9 and abs(czyste[0][1] - czyste[-1][1]) < 1e-9:
        czyste.pop()
    return czyste


def _ubytek(pion, lin, zn, blok):
    """czy odcinek ściany 3 m dostaje ubytek (stały, z położenia): ~7 % odcinków przy chodnikach"""
    h = (lin * 73856093) ^ (blok * 19349663) ^ ((2 if pion else 1) * 83492791) ^ ((zn + 2) * 2654435761)
    return (h % 100) < 7


def siatka(P):
    """Plan -> V, F, tex, uv, mat, prostokąty wody (x0, x1, y0, y1), nawigacja (nav_v, nav_f), wyspy (m2),
    strop w wierzchołkach, indeksy trójkątów skoku w nawigacji, punkty gruzu pod ubytkami"""
    from scipy import ndimage
    n, X0 = P.n, -P.H
    op = P.typ > 0
    okno = P.typ == TYP_OKNO
    h00, h10, h01, h11 = _rogi(P)
    L = np.pad(np.where(op, P.lvl, -np.inf), 1, constant_values=-np.inf)
    zf = np.maximum.reduce([L[:-1, :-1], L[:-1, 1:], L[1:, :-1], L[1:, 1:]])     # (n+1, n+1): zapas stropu
    zf[~np.isfinite(zf)] = 0.0
    opp = np.pad(op, 1, constant_values=False)
    wewn = opp[:-1, :-1] & opp[:-1, 1:] & opp[1:, :-1] & opp[1:, 1:]
    Cp = np.pad(np.where(op, P.cap, np.inf), 1, constant_values=np.inf)
    capv = np.minimum.reduce([Cp[:-1, :-1], Cp[:-1, 1:], Cp[1:, :-1], Cp[1:, 1:]])

    def odl(a):                                  # komórek do najbliższego wierzchołka przy ścianie, wzdłuż wiersza
        m_ = a.shape[1]
        idx = np.arange(m_)[None, :]
        lewo = np.maximum.accumulate(np.where(~a, idx, -10 ** 6), axis=1)
        prawo = np.minimum.accumulate(np.where(~a, idx, 10 ** 6)[:, ::-1], axis=1)[:, ::-1]
        return np.minimum(idx - lewo, prawo - idx)
    d = np.minimum(odl(wewn), odl(wewn.T).T) * CELL
    zc = np.minimum(np.interp(d, SKLEP_D, SKLEP_Z), capv)
    Op = np.pad(okno, 1, constant_values=False)
    przy_oknie = (Op[:-1, :-1].astype(int) + Op[:-1, 1:] + Op[1:, :-1] + Op[1:, 1:]) >= 2   # bez narożników wylotu
    zc = np.where(przy_oknie, np.maximum(zc, OKNO_STROP), zc)       # wnęka okna i luneta w sklepieniu
    zc = np.maximum(zc, zf + 2.5)
    TEX = ['pdg_kanal', 'arc_kanalbrzg', 'trn_dno_02b', 'mur_kanal', 'mur_stdw_02', 'arc_schodek_02',
           'arc_murjasny_01']
    C_ = P.typ == 2
    W_ = P.typ == 1
    schody = P.grupa >= GRUPA_SCHODY
    przy_kanale = W_ & ndimage.binary_dilation(C_) & ~schody         # kamień krawężnika
    tid = np.where(W_, np.where(schody, 5, np.where(przy_kanale, 1, 0)), np.where(okno, 4, 2))
    dsr = (d[:-1, :-1] + d[:-1, 1:] + d[1:, :-1] + d[1:, 1:]) / 4
    tid_s = np.where(okno, 4, np.where((dsr < GZYMS_D) & (P.cap >= 6.0), 3, 4))
    V, F, T, UV, M = [], [], [], [], []
    gruz = []

    def quad(pts, nrm_chce, tex, mat, uvf=None):
        p = np.array(pts, np.float64)
        nr = np.cross(p[1] - p[0], p[2] - p[0])
        if np.linalg.norm(nr) < 1e-9:
            nr = np.cross(p[2] - p[0], p[3] - p[0])
        if nr @ np.asarray(nrm_chce) < 0:
            p = p[::-1]
            nr = -nr
        nr = nr / max(np.linalg.norm(nr), 1e-12)
        uvs = _uv(p, tex, nr) if uvf is None else [uvf(q) for q in p]
        b = len(V)
        V.extend(p.tolist())
        for tri in [(0, k, k + 1) for k in range(1, len(p) - 1)]:
            q = p[list(tri)]
            if np.linalg.norm(np.cross(q[1] - q[0], q[2] - q[0])) < 1e-8:
                continue
            F.append((b + tri[0], b + tri[1], b + tri[2]))
            T.append(tex)
            UV.append([uvs[t] for t in tri])
            if callable(mat):
                fn = np.cross(q[1] - q[0], q[2] - q[0])
                fn /= np.linalg.norm(fn)
                M.append(mat(fn, q[:, 2].mean()))
            else:
                M.append(mat)

    def mat_podlogi(fn, cz):
        if fn[2] < 0.64:
            return K.MAT_SCIANA
        return K.MAT_BROD if cz < WODA_Z else K.MAT_PODLOGA

    # podłoga: płaskie komórki (pochylnie skośne), łączone w prostokąty o tej samej płaszczyźnie
    Kf, fa, fb, fc = _klucze_rogi(tid, h00, h10, h01, h11, op & ~okno | okno, X0)
    for j0, j1, i0, i1, k in _scal(Kf):
        x0, x1, y0, y1 = X0 + i0 * CELL, X0 + i1 * CELL, X0 + j0 * CELL, X0 + j1 * CELL
        # rogi prostokąta = dokładne rogi skrajnych komórek (te same liczby co u sąsiadów -> wspólne wierzchołki)
        z = (h00[j0, i0], h10[j0, i1 - 1], h11[j1 - 1, i1 - 1], h01[j1 - 1, i0])
        quad([(x0, y0, z[0]), (x1, y0, z[1]), (x1, y1, z[2]), (x0, y1, z[3])], (0, 0, 1), TEX[tid[j0, i0]],
             mat_podlogi)
    # sklepienie
    Kc = _klucze(tid_s, zc, op, X0)
    for j0, j1, i0, i1, k in _scal(Kc):
        x0, x1, y0, y1 = X0 + i0 * CELL, X0 + i1 * CELL, X0 + j0 * CELL, X0 + j1 * CELL
        quad([(x0, y0, zc[j0, i0]), (x1, y0, zc[j0, i1]), (x1, y1, zc[j1, i1]), (x0, y1, zc[j1, i0])], (0, 0, -1),
             TEX[tid_s[j0, i0]], K.MAT_SCIANA)

    def pion_quad(pion, c, s0, s1, lo0, lo1, hi0, hi1, nrm, rodzaj, ubytek=False, okno_tyl=False, okno_s0=0.0):
        """ściana / stopień na linii c (x = c gdy pion) od s0 do s1, dół lo, góra hi na obu końcach"""
        def pts(a0, a1, b0, b1):
            return ([(c, s0, a0), (c, s1, a1), (c, s1, b1), (c, s0, b0)] if pion else
                    [(s0, c, a0), (s1, c, a1), (s1, c, b1), (s0, c, b0)])
        if rodzaj in ('sciana', 'okno'):
            pasy_ = PASY_SCIAN if rodzaj == 'sciana' else [('arc_murjasny_01', -1.0, 99.0)]
            wiel = [(s0, lo0), (s1, lo1), (s1, hi1), (s0, hi0)]       # (wzdłuż, z)
            for tex, z0, z1 in pasy_:
                # pas = wielokąt ściany przycięty do z0..z1 (skośny wierzch przy drzwiach / oknach bez szpar)
                poly = _przytnij_z(_przytnij_z(wiel, z0, True), z1, False)
                if len(poly) < 3:
                    continue
                pp = [((c, s, z) if pion else (s, c, z)) for s, z in poly]
                if ubytek and tex == 'mur_kanal_02':      # ubytek: mur z dziurą i zaciekiem na cały odcinek 3 m
                    quad(pp, nrm, 'mur_kanal_03', K.MAT_SCIANA,
                         uvf=lambda q: (((q[1] if pion else q[0]) - s0) / max(s1 - s0, 1e-6), q[2] / 2.1))
                    continue
                if rodzaj == 'okno':
                    # atlas arc_murjasny_01 (v = 0 u góry pliku): v 0,5-1 i u 0,5-1 = biel nieba (tylna ściana),
                    # v 0,5-1 i u 0-0,5 = oświetlone cegły (boki); górna połowa = rysunek okna z kratą (nieużywany)
                    tyl = okno_tyl
                    u0_ = 0.52 if tyl else 0.02
                    quad(pp, nrm, tex, K.MAT_SCIANA,
                         uvf=lambda q, u0_=u0_: (u0_ + 0.46 * min(max(((q[1] if pion else q[0]) - okno_s0) / OKNO_SZER,
                                                                      0.0), 1.0),
                                                 0.52 + 0.46 * min(max((q[2] - OKNO_Z) / (OKNO_STROP - OKNO_Z), 0.0),
                                                                   1.0)))
                    continue
                pz0, hp = PASY[tex]
                sk = SKALA[tex]
                quad(pp, nrm, tex, K.MAT_SCIANA,
                     uvf=lambda q, sk=sk, pz0=pz0, hp=hp: ((q[1] if pion else q[0]) / sk, (q[2] - pz0) / hp))
        else:                                            # stopień: krawężnik albo schodek
            sk = SKALA[rodzaj]
            quad(pts(lo0, lo1, hi0, hi1), nrm, rodzaj, K.MAT_SCIANA,
                 uvf=lambda q, sk=sk: ((q[1] if pion else q[0]) / sk, q[2] / sk))

    def scal_jednostki(jednostki, emituj):
        """jednostki (linia, znak, wzdłuż, lo0, lo1, hi0, hi1, rodzaj, ubytek) posortowane; łączy płaskie ciągi"""
        k = 0
        while k < len(jednostki):
            l, zn, w0, lo0, lo1, hi0, hi1, rodz, ub = jednostki[k]
            w1 = w0 + 1
            plaska = abs(lo0 - lo1) < 1e-6 and abs(hi0 - hi1) < 1e-6
            k += 1
            while plaska and k < len(jednostki):
                l2, zn2, w2, a0, a1, b0, b1, r2, u2 = jednostki[k]
                if (l2 != l or zn2 != zn or w2 != w1 or w1 % BLOK == 0 or r2 != rodz or u2 != ub or
                        (ub and w1 % 6 == 0) or abs(a0 - lo0) > 1e-6 or abs(a1 - lo0) > 1e-6 or
                        abs(b0 - hi0) > 1e-6 or abs(b1 - hi0) > 1e-6):
                    break
                w1 = w2 + 1
                k += 1
            emituj(l, zn, w0, w1, lo0, lo1 if not plaska else lo0, hi0, hi1 if not plaska else hi0, rodz, ub)
    zc_ = zc
    for pion in (True, False):
        # ściany: komórka otwarta przy skale
        Dd = (op[:, 1:] != op[:, :-1]) if pion else (op[1:, :] != op[:-1, :])
        js, is_ = np.nonzero(Dd)
        jedn = []
        for j, i in zip(js.tolist(), is_.tolist()):
            if pion:                                     # komórki (j, i) i (j, i+1), linia i+1
                if op[j, i + 1]:
                    cj, ci, zn, b0, b1 = j, i + 1, 1, h00[j, i + 1], h01[j, i + 1]
                else:
                    cj, ci, zn, b0, b1 = j, i, -1, h10[j, i], h11[j, i]
                lin, wz = i + 1, j
                t0, t1 = zc_[j, i + 1], zc_[j + 1, i + 1]
            else:                                        # komórki (j, i) i (j+1, i), linia j+1
                if op[j + 1, i]:
                    cj, ci, zn, b0, b1 = j + 1, i, 1, h00[j + 1, i], h10[j + 1, i]
                else:
                    cj, ci, zn, b0, b1 = j, i, -1, h01[j, i], h11[j, i]
                lin, wz = j + 1, i
                t0, t1 = zc_[j + 1, i], zc_[j + 1, i + 1]
            rodz = 'okno' if okno[cj, ci] else 'sciana'
            if rodz == 'okno':                           # tylna ściana wnęki: normalna = normalna okna
                on = P.okno_n[cj, ci]
                tyl = (on[0] == zn and on[1] == 0) if pion else (on[1] == zn and on[0] == 0)
                rodz = ('okno_tyl' if tyl else 'okno_bok', float(P.okno_s0[cj, ci]))
            ub = (rodz == 'sciana' and P.typ[cj, ci] == 1 and P.grupa[cj, ci] == 1 and abs(b0 - CHODNIK) < 1e-6 and
                  abs(b1 - CHODNIK) < 1e-6 and _ubytek(pion, lin, zn, wz // 6))
            jedn.append((lin, zn, wz, float(b0), float(b1), float(t0), float(t1), rodz, bool(ub)))
        jedn.sort(key=lambda u: (u[0], u[1], u[2]))

        def em_sciana(l, zn, w0, w1, lo0, lo1, hi0, hi1, rodz, ub):
            c = X0 + l * CELL
            s0, s1 = X0 + w0 * CELL, X0 + w1 * CELL
            nrm = (zn, 0, 0) if pion else (0, zn, 0)
            if not (abs(lo0 - lo1) < 1e-6 and abs(hi0 - hi1) < 1e-6):
                jj = (w1, l) if pion else (l, w1)
                hi1 = zc_[jj]
            if isinstance(rodz, tuple):
                pion_quad(pion, c, s0, s1, lo0, lo1, hi0, hi1, nrm, 'okno', ub, okno_tyl=rodz[0] == 'okno_tyl',
                          okno_s0=rodz[1])
            else:
                pion_quad(pion, c, s0, s1, lo0, lo1, hi0, hi1, nrm, rodz, ub)
            if ub:
                sm = (s0 + s1) / 2
                gruz.append(((c + 0.6 * zn, sm) if pion else (sm, c + 0.6 * zn)))
        scal_jednostki(jedn, em_sciana)
        # stopnie: dwie otwarte komórki o różnej wysokości rogów na wspólnej krawędzi
        if pion:
            A = op[:, :-1] & op[:, 1:]
            hA0, hA1, hB0, hB1 = h10[:, :-1], h11[:, :-1], h00[:, 1:], h01[:, 1:]
        else:
            A = op[:-1, :] & op[1:, :]
            hA0, hA1, hB0, hB1 = h01[:-1, :], h11[:-1, :], h00[1:, :], h10[1:, :]
        rozne = A & ((np.abs(hA0 - hB0) > 1e-4) | (np.abs(hA1 - hB1) > 1e-4))
        js, is_ = np.nonzero(rozne)
        jedn = []
        for j, i in zip(js.tolist(), is_.tolist()):
            a0, a1, b0, b1 = hA0[j, i], hA1[j, i], hB0[j, i], hB1[j, i]
            ca, cb = ((j, i), (j, i + 1)) if pion else ((j, i), (j + 1, i))
            zn = -1 if (a0 + a1) < (b0 + b1) else 1      # normalna w stronę niższej komórki
            if okno[ca] or okno[cb]:
                rodz = 'sciana'
            elif P.grupa[ca] >= GRUPA_SCHODY or P.grupa[cb] >= GRUPA_SCHODY:
                rodz = 'arc_schodek_03'
            else:
                rodz = 'arc_kanalbrzg'
            lin, wz = (i + 1, j) if pion else (j + 1, i)
            jedn.append((lin, zn, wz, float(min(a0, b0)), float(min(a1, b1)), float(max(a0, b0)),
                         float(max(a1, b1)), rodz, False))
        jedn.sort(key=lambda u: (u[0], u[1], u[2]))

        def em_stopien(l, zn, w0, w1, lo0, lo1, hi0, hi1, rodz, ub):
            c = X0 + l * CELL
            s0, s1 = X0 + w0 * CELL, X0 + w1 * CELL
            pion_quad(pion, c, s0, s1, lo0, lo1, hi0, hi1, (zn, 0, 0) if pion else (0, zn, 0), rodz)
        scal_jednostki(jedn, em_stopien)
    V = np.array(V, np.float64)
    F = np.array(F, np.int64)
    uv = np.array(UV, np.float64)
    # spawanie wierzchołków (wspólne indeksy dla walkmesha)
    _, first, inv = np.unique(np.round(V * 1000).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    V = V[first]
    F = inv.ravel()[F]
    # woda: komórki kanału
    pod_woda = (C_ | ((W_ | schody) & (P.lvl < WODA_Z - 0.01)))      # tafla też nad dolnymi stopniami i pochylnią
    Kw = np.where(pod_woda, 0, -1).astype(np.int64)
    woda = [(X0 + i0 * CELL, X0 + i1 * CELL, X0 + j0 * CELL, X0 + j1 * CELL) for j0, j1, i0, i1, _ in _scal(Kw)]
    nav, wyspy, skoki = _nawigacja(P, h00, h10, h01, h11)
    return V, F, T, uv, np.array(M, np.int64), woda, nav, wyspy, zc, skoki, gruz


def _nawigacja(P, h00, h10, h01, h11):
    """nawigacja z kwadratów 1 m (2 x 2 komórki chodliwe o podobnej wysokości); wierzchołek wspólny dla kwadratów
    o rogach różniących się <= 0,35 m; tam, gdzie sąsiednie kwadraty dzieli stopień 0,35-1,2 m (krawężnik), pasek
    skoku jak w gl04: prawie pionowe trójkąty od górnej do dolnej krawędzi (niższa strona odsunięta o 5 cm), we
    flagach .wob = 0 (buduj() wpisuje to po zapisie) -> silnik odgrywa skok na chodnik / do wody"""
    from scipy import ndimage
    n, X0 = P.n, -P.H
    H = {(0, 0): h00, (0, 1): h10, (1, 0): h01, (1, 1): h11}
    rogi = np.stack([h00, h10, h01, h11])
    plaska = (rogi.max(0) - rogi.min(0)) <= 0.3
    chodl = ((P.typ == 1) | (P.typ == 2)) & plaska
    m = n // 2
    Q = chodl[:2 * m, :2 * m].reshape(m, 2, m, 2).all(axis=(1, 3))
    lv = P.lvl[:2 * m, :2 * m].reshape(m, 2, m, 2)
    Q &= (lv.max(axis=(1, 3)) - lv.min(axis=(1, 3))) <= 0.35
    lab, nl = ndimage.label(Q)
    wyspy = 0
    if nl > 1:
        ile = np.bincount(lab.ravel())
        ile[0] = 0
        duza = ile.argmax()
        wyspy = int(Q.sum() - ile[duza])
        Q = lab == duza
    qj, qi = np.nonzero(Q)
    nq = len(qj)
    qid = -np.ones((m, m), np.int64)
    qid[qj, qi] = np.arange(nq)
    rogi_q = [(0, 0), (0, 1), (1, 0), (1, 1)]
    pid = np.concatenate([(qj + dj) * (m + 1) + (qi + di) for dj, di in rogi_q])
    zz = np.concatenate([H[(dj, di)][2 * qj + dj, 2 * qi + di] for dj, di in rogi_q])
    order = np.lexsort((zz, pid))
    ps, zs = pid[order], zz[order]
    nowy = np.r_[True, (ps[1:] != ps[:-1]) | (zs[1:] - zs[:-1] > 0.35)]
    gid_s = np.cumsum(nowy) - 1
    start = np.nonzero(nowy)[0]
    vz = np.maximum.reduceat(zs, start)
    vp = ps[start]
    gid = np.empty_like(gid_s)
    gid[order] = gid_s
    vid = gid.reshape(4, nq)                         # vid[k, q] = wierzchołek rogu k kwadratu q
    nav_v = np.stack([X0 + (vp % (m + 1)) * 2 * CELL, X0 + (vp // (m + 1)) * 2 * CELL, vz], -1)
    v00, v10, v01, v11 = vid
    faces = [np.stack([v00, v10, v11], -1), np.stack([v00, v11, v01], -1)]
    skok, przes = [], np.zeros((len(nav_v), 2))
    srodek = np.stack([X0 + (qi + 0.5) * 2 * CELL, X0 + (qj + 0.5) * 2 * CELL], -1)
    for dj, di, eA, eB in ((0, 1, (1, 3), (0, 2)), (1, 0, (2, 3), (0, 1))):
        okA = Q.copy()
        if di:
            okA[:, -1] = False
        else:
            okA[-1, :] = False
        aj, ai = np.nonzero(okA)
        bj, bi = aj + dj, ai + di
        jest = Q[bj, bi]
        aj, ai, bj, bi = aj[jest], ai[jest], bj[jest], bi[jest]
        qa, qb = qid[aj, ai], qid[bj, bi]
        a0, a1 = vid[eA[0], qa], vid[eA[1], qa]
        b0, b1 = vid[eB[0], qb], vid[eB[1], qb]
        for A0, A1, B0, B1, ka, kb in zip(a0, a1, b0, b1, qa, qb):
            if A0 == B0 and A1 == B1:
                continue
            dz = max(abs(nav_v[A0, 2] - nav_v[B0, 2]), abs(nav_v[A1, 2] - nav_v[B1, 2]))
            if dz > SKOK_MAX:
                continue
            if A0 != B0 and A1 != B1:
                tri = [(A0, B0, B1), (A0, B1, A1)]
            elif A0 != B0:
                tri = [(A0, B0, A1)]
            else:
                tri = [(A0, B1, A1)]
            skok += tri
            for va, vb in ((A0, B0), (A1, B1)):
                if va == vb:
                    continue
                lo, lq = (va, ka) if nav_v[va, 2] < nav_v[vb, 2] else (vb, kb)
                przes[lo] += srodek[lq] - nav_v[lo, :2]
    dl = np.linalg.norm(przes, axis=1)
    ok = dl > 1e-9
    nav_v[ok, :2] += 0.05 * przes[ok] / dl[ok, None]
    nav_f = np.concatenate(faces + ([np.array(skok, np.int64)] if skok else []))
    skoki = list(range(2 * nq, 2 * nq + len(skok)))
    return (nav_v, nav_f), wyspy, skoki


def woda_mesh(woda, ts):
    """tafla dirty_water_ref + warstwa śmieci (jak w kroku 1) z prostokątów kanału"""
    from mdb_write import Mesh
    WV, WF = [], []
    for x0, x1, y0, y1 in woda:
        b = len(WV)
        WV += [(x0, y0, WODA_Z), (x1, y0, WODA_Z), (x1, y1, WODA_Z), (x0, y1, WODA_Z)]
        WF += [(b, b + 1, b + 2), (b, b + 2, b + 3)]
    WV = np.array(WV, np.float64)
    WF = np.array(WF, np.int64)
    lo, hi = WV[:, :2].min(0), WV[:, :2].max(0)
    uv0 = 0.01 + 0.98 * (WV[:, :2] - lo) / (hi - lo).max()
    w = Mesh('kan_woda', WV, np.tile([0, 0, 1.0], (len(WV), 1)), uv0, WV[:, :2] / 2.0, WF)
    w.shader = K.SHADER_WODY
    w.shader_textures = ('_shader_', 'rzeka')
    w.lightmap = ''
    w.plane = (0.0, 0.0, 1.0, -WODA_Z)
    w.fourcc = b'TRUG'
    w.render_list = 14
    out = [w]
    if K.SMIECI:
        q = math.radians(45.0)
        suv = np.stack([WV[:, 0] * math.cos(q) - WV[:, 1] * math.sin(q),
                        WV[:, 0] * math.sin(q) + WV[:, 1] * math.cos(q)], -1) / K.SMIECI_SKALA
        s = Mesh('kan_smieci', WV + np.array([0, 0, 0.003]), np.tile([0, 0, 1.0], (len(WV), 1)), uv0, suv, WF,
                 diffuse=K.SMIECI)
        s.fourcc = b'TRUG'
        s.render_list = 14
        s.transparency_hint = 1
        s.lightmap = f'{ts}_lm'
        out.append(s)
    return out


def _lampy_dzwieki(U, opis, rng):
    """lampy dynamiczne: wszystkie komory, wejście, część skrzyżowań i pomieszczeń (resztę zostawia ciemną);
    dźwięki amb_l04 przy części węzłów"""
    W = U['wezly']
    lampy = [(W['wej']['p'][0] + 2.0, W['wej']['p'][1], 3.5)]
    for nd in W.values():
        if nd['kom']:
            lampy.append((nd['p'][0], nd['p'][1], 5.5))
    wezly = [nd for k, nd in W.items() if nd['box'] and not nd['kom'] and k != 'wej' and not nd.get('odnoga')]
    for i in rng.permutation(len(wezly)):
        if rng.random() < 0.5:
            lampy.append((wezly[i]['p'][0], wezly[i]['p'][1], 4.5))
    for pm_ in opis['pomieszczenia']:
        if rng.random() < 0.6:
            r = pm_['rect']
            lampy.append(((r[0] + r[1]) / 2, (r[2] + r[3]) / 2, 3.0))
    lampy = lampy[:LAMPY_MAX]
    kand = [nd['p'] for k, nd in W.items() if k != 'wej']
    dz = [kand[i] for i in rng.permutation(len(kand))[:DZWIEKI_MAX]]
    return lampy, [(x, y, 3.0) for x, y in dz]


def buduj(ts, cfg, podglad=None):
    """mapy\\<ts>.json z KANAL {"ziarno", "rozmiar"} -> pliki obszaru w _obszary\\<ts> (+ plan z góry i podgląd)"""
    import podziemia_mapa as pm
    k = cfg.get('KANAL', {})
    U = uklad(int(k.get('ziarno', 1)), k.get('rozmiar', 'M'))
    U['luki'] = bool(k.get('luki', True))               # zaokrąglone zakręty (False = kanciaste)
    P, opis = rasteryzuj(U)
    V, F, tex, uv, mat, woda, nav, wyspy, zc, skoki, gruz = siatka(P)
    out = os.path.join(HERE, '_obszary', ts)
    os.makedirs(out, exist_ok=True)
    # kawałki modelu większe niż 48 m: szkielet gl39 ma 100 węzłów (7 tekstur x kawałki + 2 wody)
    pm.KAWAL = float(max(48.0, math.ceil(2 * P.H / 3 / 16) * 16))
    rng = np.random.default_rng(U['ziarno'] * 31 + 7)
    _, dzw = _lampy_dzwieki(U, opis, rng)
    # krok 3: detale z gl04, odblaski wody, lightmapa ze źródeł
    import kanaly_detale as D
    half = float(math.ceil((np.abs(V[:, :2]).max() + 1.0) / 32.0) * 32.0)       # jak w podziemia_mapa.zbuduj
    det, dinfo = detale(P, opis, U, zc, ts, np.random.default_rng(U['ziarno'] * 101 + 5))
    wzor_k = next(k for k in D.kawalki(wezly={'L04_caustic'}, tol=D.TOL) if k['tex'] == 'caustic')
    kaus = kaustyka(P, zc, _rogi(P), ts, half, LM_ROZM, wzor_k)
    lm_img = lightmapa(P, opis, U, dinfo, half, LM_ROZM)
    lampy = [(x + math.cos(a) * 0.3, y + math.sin(a) * 0.3, z_ + 0.2, 'fx_light_fire01')
             for x, y, z_, a in dinfo['pochodnie']][:14]
    lampy += [(q['xy'][0] + q['n'][0] * 2.5, q['xy'][1] + q['n'][1] * 2.5, 4.5, 'fx_light_04')
              for q in opis['okna'] if q.get('smuga')][:LAMPY_MAX + 4 - len(lampy)]
    krople, mgla = _krople_mgla(P, np.random.default_rng(U['ziarno'] * 57 + 3))
    off = np.asarray(pm.OFFSET, np.float64)

    def swiat(p):
        return [round(float(p[0] + off[0]), 3), round(float(p[1] + off[1]), 3), round(float(p[2]), 3)]
    etyk = _etykiety(U, opis)
    pom = [{'nr': i + 1, 'nazwa': n_, 'xy': swiat((x, y, 0))[:2]} for i, (n_, x, y) in enumerate(etyk)]
    for q in opis['pomieszczenia']:
        r = q['rect']
        q['srodek'] = swiat(((r[0] + r[1]) / 2, (r[2] + r[3]) / 2, CHODNIK))
    wej = U['wezly']['wej']['p']
    info_extra = {'siec': {'ziarno': U['ziarno'], 'rozmiar': U['rozmiar']},
                  'lampy': [swiat(p[:3]) + [p[3]] for p in lampy], 'dzwieki': [swiat(p) for p in dzw],
                  'pochodnie': [swiat(p[:3]) + [round(p[3], 4)] for p in dinfo['pochodnie']],
                  'krople': [swiat(p) for p in krople], 'mgla': [swiat(p) for p in mgla],
                  'etykiety': pom,
                  'pomieszczenia': [{'nazwa': q['nazwa'], 'srodek': q['srodek'],
                                     'rozmiar': [q['rect'][1] - q['rect'][0], q['rect'][3] - q['rect'][2]]}
                                    for q in opis['pomieszczenia']],
                  'nisze': [swiat(((q['rect'][0] + q['rect'][1]) / 2, (q['rect'][2] + q['rect'][3]) / 2, CHODNIK))
                            + [q['os'], q['out']] for q in opis['nisze']],
                  'zejscia': [swiat((z['xy'][0], z['xy'][1], ZEJSCIE)) + [bool(z.get('schody'))]
                              for z in opis['zejscia']],
                  'okna': [swiat((q['xy'][0], q['xy'][1], OKNO_Z)) + list(q['n']) for q in opis['okna']],
                  'gruz': [swiat((x, y, CHODNIK)) for x, y in gruz],
                  'wejscie': swiat((wej[0] - 1.0, wej[1], CHODNIK))}
    extra = woda_mesh(woda, ts) + det + ([kaus] if kaus is not None else [])
    st_gracza = start_gracza(P, U, opis, k.get('start'))          # okno „Kanały…”: wybór startu (domyślnie jak dotąd)
    # sciany biora lightmape 0,6 m przed soba (jak w kryptach po tescie 2026-11-24: przy cienkiej scianie rzut z gory
    # bral swiatlo z sasiedniego korytarza)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    nxy = fn[:, :2] / np.maximum(np.linalg.norm(fn[:, :2], axis=1, keepdims=True), 1e-12)
    lm_off = np.where((np.abs(fn[:, 2]) < 0.5)[:, None], nxy * 0.6, 0.0)
    pm.zbuduj(out, ts, V, F, tex, mat=mat, uv=uv, extra=extra, lm=lm_img,
              entry=st_gracza, face=(1.0, 0.0), normalne_w_wezle=True,
              info_extra=info_extra, nav=nav, room=8.0, lm_off=lm_off)
    _skoki_wob(os.path.join(out, f'{ts}.wob'), skoki)
    with open(os.path.join(out, f'{ts}_kaus.dds'), 'wb') as fh:      # lightmapa shadera odblasków
        fh.write(pm.dds_dxt1_bez_mip(lm_img))
    Image_lm = __import__('PIL.Image', fromlist=['Image'])
    Image_lm.fromarray(np.flipud(np.clip(lm_img * 2.5, 0, 255)).astype(np.uint8)).save(
        os.path.join(out, f'{ts}_lightmapa.png'))
    print(f'sieć {ts}: ziarno {U["ziarno"]} ({U["rozmiar"]}), węzłów {len(U["wezly"])}, tuneli {len(U["krawedzie"])}, '
          f'pomieszczeń {len(opis["pomieszczenia"])}, nisz {len(opis["nisze"])}, zejść {len(opis["zejscia"])}; '
          f'okien {len(opis["okna"])} (ze smugą {sum(1 for q in opis["okna"] if q.get("smuga"))}), '
          f'ubytków {len(gruz)}, rzygaczy {len(dinfo["rzygacze"])}, pochodni {len(dinfo["pochodnie"])}, '
          f'pajęczyn {dinfo["pajeczyny"]}, piany {len(dinfo["piana"])}, węzłów detali {len(det)}; nawigacja {len(nav[1])} trójkątów (skoki {len(skoki)}), '
          f'odcięte wysepki {wyspy} m2; lampy {len(lampy)}, dźwięki {len(dzw)}')
    # plan dla mapy obszaru i minimapy w stylu kanałów gry (mapa_obszaru, STYL_MAPY 'kanaly')
    pom = np.zeros(P.typ.shape, bool)
    for q in opis['pomieszczenia'] + opis['nisze']:
        sj_, si_ = P.sl(q['rect'])
        pom[sj_, si_] = True
    for q in opis['pomieszczenia']:
        sj_, si_ = P.sl(q['drzwi'])
        pom[sj_, si_] = True
    np.savez_compressed(os.path.join(out, f'{ts}_plan_mapa.npz'), typ=P.typ, pom=pom & (P.typ == 1), H=P.H, cell=CELL)
    import mapa_obszaru
    mapa_obszaru.build(ts)
    plan_png(P, U, opis, os.path.join(out, f'{ts}_plan.png'), start=st_gracza)
    if podglad:
        podglady(V, F, tex, uv, woda_mesh(woda, ts) + det, U, podglad, opis)
    return U, P, opis


def _start(P, U, odstep=1.0, cel=None):
    """punkt startu: chodnik w skrzyżowaniu za korytarzem wejścia (nie w wąskim korytarzu: kamera w skale), co
    najmniej odstep m od ściany i od krawężnika; cel (x, y): chodnik najbliżej tego miejsca"""
    from scipy import ndimage
    W = U['wezly']
    if cel is not None:
        x, y = cel
    else:
        e = next(e for e in U['krawedzie'] if 'wej' in (e['a'], e['b']))
        x, y = W[e['b'] if e['a'] == 'wej' else e['a']]['p']
    ok = (P.typ == 1) & (P.grupa == 1) & (np.abs(P.lvl - CHODNIK) < 1e-6)
    er = ndimage.binary_erosion(ok, iterations=int(odstep / CELL))
    jj, ii = np.nonzero(er if er.any() else ok)
    cx, cy = -P.H + (ii + 0.5) * CELL, -P.H + (jj + 0.5) * CELL
    k = int(np.argmin((cx - x) ** 2 + (cy - y) ** 2))
    return (float(cx[k]), float(cy[k]), CHODNIK)


def start_gracza(P, U, opis, nr=None):
    """start gracza wybrany w oknie „Kanały…” (KANAL.start): 0 / brak = za korytarzem wejścia (jak dotąd);
    nr >= 2 = miejsce o tym numerze na planie (komora, pomieszczenie): chodnik najbliżej niego"""
    etyk = _etykiety(U, opis)
    nr = int(nr or 0)
    if 2 <= nr <= len(etyk):
        return _start(P, U, cel=etyk[nr - 1][1:3])
    return _start(P, U)


def miejsca_startu(U, opis):
    """[(nr, nazwa)] do listy „Start gracza” w oknie: 0 = przy wejściu, potem miejsca z planu (bez wejścia)"""
    return [(0, 'przy wejściu (domyślnie)')] + [(i, f'{i}. {n}') for i, (n, x, y) in
                                                enumerate(_etykiety(U, opis), 1) if i >= 2]


def _skoki_wob(path, skoki):
    """trójkąty skoku: flaga 0 w ogonie .wob, a połączenia pokoi dotykające ich: ostatnie u32 dodatku = 1 (jak
    w gl04: 272 z 274 takich połączeń dotyka trójkątów z flagą 0)"""
    import struct, wob
    w = wob.Wob(open(path, 'rb').read())
    sk = set(skoki)
    for i in sk:
        w.flags[i] = 0
    wierz = {v for i in sk for v in w.nav_f[i][:3]}
    ile = 0
    for r in w.rooms:
        for c in r.conns:
            if any(v in wierz for v in c.verts):
                c.extra = bytes(12) + struct.pack('<I', 1)
                ile += 1
    w.write_navtail()
    open(path, 'wb').write(w.write())
    print(f'skoki: {len(sk)} trójkątów nawigacji z flagą 0, połączeń pokoi ze skokiem {ile}')


def _krople_mgla(P, rng, ile_kropli=14, ile_mgly=6):
    """krople z sufitu (fx_droprain01/02 jak w l04) nad chodnikiem lub wodą, mgła (fx_fog_new_04) nad wodą"""
    from scipy import ndimage
    wn = ndimage.binary_erosion(P.typ > 0, iterations=3)
    out = []
    for maska, ile, z in (((P.typ == 1) | (P.typ == 2)) & wn, ile_kropli, None), ((P.typ == 2) & wn, ile_mgly, 0.28):
        jj, ii = np.nonzero(maska)
        wyb = []
        for k in rng.permutation(len(jj)):
            x, y = P.xy(ii[k] + 0.5, jj[k] + 0.5)
            if _blisko(wyb, (x, y), 12.0):
                continue
            wyb.append((x, y, P.lvl[jj[k], ii[k]] if z is None else z))
            if len(wyb) >= ile:
                break
        out.append(wyb)
    return out


def podglady(V, F, tex, uv, woda, U, path, opis=None, extra=()):
    """podglądy z wnętrza: od wejścia w głąb, z największej komory, na schody do wody, na okno pod sklepieniem"""
    if opis:
        sch = [z for z in opis['zejscia'] if z.get('schody')]
        if sch:
            z = sch[0]
            x, y = z['xy']
            ox, oy = ((0.0, -3.0 * z['out']) if z['os'] == 'x' else (-3.0 * z['out'], 0.0))
            K.render(V, F, tex, uv, path.replace('.png', '_schody.png'), woda=woda,
                     kamera=(x + ox - (4.0 if z['os'] == 'x' else 0), y + oy - (4.0 if z['os'] == 'y' else 0), 2.6),
                     cel=(x, y, 0.4))
        if opis['okna']:
            q = opis['okna'][0]
            x, y = q['xy']
            nx, ny = q['n']
            K.render(V, F, tex, uv, path.replace('.png', '_okno.png'), woda=woda,
                     kamera=(x + nx * 6.0 + ny * 3.0, y + ny * 6.0 + nx * 3.0, 1.8), cel=(x, y, 6.5))
    W = U['wezly']
    wej = W['wej']['p']
    K.render(V, F, tex, uv, path, woda=woda, kamera=(wej[0] + 1.0, wej[1] + 0.6, 2.4),
             cel=(wej[0] + 30.0, wej[1] - 1.0, 2.0))
    kom = [nd for nd in W.values() if nd['kom']]
    if kom:
        nd = max(kom, key=lambda q: q['kom']['w'] * q['kom']['h'])
        x0, x1, y0, y1 = nd['kom']['rect']
        K.render(V, F, tex, uv, path.replace('.png', '_komora.png'), woda=woda,
                 kamera=(x0 + 1.5, y0 + 1.5, 3.0), cel=(x1, y1, 2.0))


# ================================================================ 4. detale z gry i światło (krok 3)
SMUGA_P = 0.7                        # część okien ze smugą światła (promyk_kanaly)
SWIATLO_TLO = (22.0, 26.0, 23.0)     # lightmapa poza źródłami: jak stała z kroku 1 (test: ~11 jak gl04 = czarno,
                                     # gl04 dokłada światła modelu, których nasz model nie ma)
LM_ROZM = 512                        # bok lightmapy obszaru (0,6 m na piksel przy 320 m)
ZRODLA = {                           # kolor (lightmapa 0-255) i zasięg m
    'okno': ((110.0, 125.0, 135.0), 12.0), 'okno_plama': ((70.0, 78.0, 84.0), 5.5),
    'pochodnia': ((150.0, 92.0, 40.0), 10.0), 'wejscie': ((60.0, 68.0, 72.0), 9.0)}
KAUSTYKA_ZASIEG = 3.0                # m od wody: ściany z odblaskami
POCHODNIA_OD = 0.72                  # m od sciany: model ob_torchwall01 wystaje do tylu (-x 0,73), jak w l09_g35_01
POCHODNIA_Z = 1.6                    # nad chodnikiem (l04: 2,56 przy chodniku ~1)


def _miejsca(P, p, rng, krok, szer, wew=None, poziom=True):
    """punkty co krok (min, max) m na ścianie pasa p, gdzie na szer m za ścianą jest lita skała (bez nisz, drzwi,
    okien), pas jest na całej szerokości chodnikiem 0,8 / wodą bez zejść, a za pasem (wew) jest woda (2) -> lista
    (a, xy ściany, normalna do wnętrza)"""
    a0, a1, c0, c1 = _pas_komorki(P, p)
    T = _widok(P, P.typ, p)
    Lv = _widok(P, P.lvl, p)
    G = _widok(P, P.grupa, p)
    zew, wewr = (c1, c0 - 1) if p['out'] > 0 else (c0 - 1, c1)
    if min(zew, wewr) < 0 or max(zew, wewr) >= T.shape[0]:
        return []
    h = int(szer / CELL / 2)
    sciana = p['c'][1] if p['out'] > 0 else p['c'][0]
    n = (0.0, -float(p['out'])) if p['os'] == 'x' else (-float(p['out']), 0.0)
    out = []
    a = a0 + h + int(rng.uniform(krok[0], krok[1]) / CELL / 2)
    while a < a1 - h:
        r = slice(a - h, a + h)
        typ_pasa = T[c0:c1, r]
        ok = (T[zew, r] == 0).all() and (typ_pasa == typ_pasa[0, 0]).all()
        if ok and poziom:
            ok = (G[c0:c1, r] == typ_pasa[0, 0]).all() and (np.abs(Lv[c0:c1, r] - Lv[c0, a]) < 1e-6).all()
        if ok and wew is not None:
            ok = (T[wewr, r] == wew).all()
        if ok:
            s = -P.H + a * CELL
            out.append((a, (s, sciana) if p['os'] == 'x' else (sciana, s), n))
            a += int(rng.uniform(krok[0], krok[1]) / CELL)
        else:
            a += 4
    return out


def _skaluj_n(k, p0, n0, s):
    """kawałek rozciągnięty wzdłuż normalnej ściany (struga rzygacza: w gl04 woda 3,5 m od ściany, u nas 3 m)"""
    k2 = dict(k)
    rel = k['V'] - p0
    a = rel @ n0
    k2['V'] = k['V'] + ((s - 1.0) * a)[:, None] * n0[None, :]
    return k2


def _blisko(lista, xy, r):
    return any((xy[0] - q[0]) ** 2 + (xy[1] - q[1]) ** 2 < r * r for q in lista)


def detale(P, opis, U, zc, ts, rng):
    """kawałki z gl04 rozstawione w naszej sieci -> (lista Mesh, info: rzygacze, pochodnie, okna ze smugą, piana)"""
    import kanaly_detale as D
    z = D.zestaw()
    zb = {}

    def dodaj(k, V, N):
        kl = D.klucz_materialu(k)
        if kl not in zb:
            zb[kl] = D.Zbior(k)
        zb[kl].dodaj(V, N, k)
    zajete = []
    info = {'rzygacze': [], 'pochodnie': [], 'piana': [], 'pajeczyny': 0}
    # okna: krata w każdym, smuga światła w większości
    for q in opis['okna']:
        n1 = np.array([q['n'][0], q['n'][1], 0.0])
        zajete.append(q['xy'])
        if z['kraty']:                                   # krata w wylocie wnęki, 15 cm w głąb
            o = z['kraty'][int(rng.integers(len(z['kraty'])))]
            p1 = np.array([q['xy'][0], q['xy'][1], 0.0]) - 0.15 * n1
            dodaj(o['k'], *D.przenies(o['k'], o['p0'], o['n0'], p1, n1, OKNO_Z - o['p0'][2]))
        q['smuga'] = bool(z['smugi']) and rng.random() < SMUGA_P
        if q['smuga']:                                   # góra smugi w środku wnęki, smuga opada do kanału
            o = z['smugi'][int(rng.integers(len(z['smugi'])))]
            p1 = np.array([q['xy'][0], q['xy'][1], 0.0]) - 1.0 * n1
            # wolna droga od okna do przeciwnej ściany: smuga z gl04 (~10,6 m) skrócona, żeby nie wchodziła w skałę
            wolne = 0.0
            while wolne < 30.0:
                xx, yy = q['xy'][0] + n1[0] * (wolne + 0.25), q['xy'][1] + n1[1] * (wolne + 0.25)
                if P.typ[min(max(P.ix(yy - 0.25), 0), P.n - 1), min(max(P.ix(xx - 0.25), 0), P.n - 1)] == 0:
                    break
                wolne += 0.25
            dl = float(((o['k']['V'] - o['p0'])[:, :2] @ o['n0'][:2]).max())
            k2 = D.skaluj_wzdluz(o['k'], o['p0'], o['n0'], min(1.0, (wolne - 0.6 + 1.0) / max(dl, 1e-3)))
            dodaj(k2, *D.przenies(k2, o['p0'], o['n0'], p1, n1, OKNO_Z + 2.05 - o['p0'][2]))
    pasy_w = [p for p in opis['pasy'] if p['out'] and p['kraw'] is not None]
    # rzygacze ze strugą przez chodnik do kanału (tylko pas chodnika 3 m z wodą za nim)
    if z['rzygacze']:
        for i in rng.permutation(len(pasy_w)):
            p = pasy_w[i]
            if abs((p['c'][1] - p['c'][0]) - 3.0) > 1e-6:
                continue
            for a, xy, n in _miejsca(P, p, rng, (30, 60), 5.0, wew=2):
                if _blisko(zajete, xy, 7.0):
                    continue
                r = z['rzygacze'][int(rng.integers(len(z['rzygacze'])))]
                p1 = np.array([xy[0], xy[1], 0.0])
                n1 = np.array([n[0], n[1], 0.0])
                for k in r['glowa']:
                    dodaj(k, *D.przenies(k, r['p0'], r['n0'], p1, n1))
                for k in r['woda']:
                    k2 = _skaluj_n(k, r['p0'], r['n0'], 3.0 / 3.5)
                    dodaj(k2, *D.przenies(k2, r['p0'], r['n0'], p1, n1))
                zajete.append(xy)
                info['rzygacze'].append((xy[0] + n[0] * 1.5, xy[1] + n[1] * 1.5))
    # pochodnie na ścianach chodników (też w komorach), z dala od okien
    pasy_p = [p for p in opis['pasy'] if p['out']]
    for i in rng.permutation(len(pasy_p)):
        p = pasy_p[i]
        for a, xy, n in _miejsca(P, p, rng, (22, 40), 2.0):
            if _blisko(zajete, xy, 8.0) or _blisko([q[:2] for q in info['pochodnie']], xy, 14.0):
                continue
            info['pochodnie'].append((xy[0] + n[0] * POCHODNIA_OD, xy[1] + n[1] * POCHODNIA_OD, CHODNIK + POCHODNIA_Z,
                                      math.atan2(n[1], n[0])))
    # pajęczyny i liny: górne na każdej ścianie, dolne tylko przy chodniku
    gorne = [q for q in z['pajeczyny'] if not q['dol']]
    dolne = [q for q in z['pajeczyny'] if q['dol']]
    zaj_p = list(zajete)
    for lista, pasy_, poziom in ((dolne, pasy_w, True), (gorne, pasy_p + opis['sciany_wody'], False)):
        if not lista:
            continue
        for p in pasy_:
            for a, xy, n in _miejsca(P, p, rng, (9, 20), 2.0, poziom=poziom):
                if _blisko(zaj_p, xy, 5.0):
                    continue
                q = lista[int(rng.integers(len(lista)))]
                k = q['k']
                p1 = np.array([xy[0], xy[1], 0.0])
                n1 = np.array([n[0], n[1], 0.0])
                V, N = D.przenies(k, q['p0'], q['n0'], p1, n1, q['dz'])
                # nie wyżej niż strop przy tej ścianie
                i_, j_ = P.ix(xy[0]), P.ix(xy[1])
                if V[:, 2].max() > zc[min(j_, P.n), min(i_, P.n)] - 0.1:
                    continue
                dodaj(k, V, N)
                zaj_p.append(xy)
                info['pajeczyny'] += 1
    # piana na wodzie w części węzłów z kanałem
    piany = [k for k in D.kawalki(tekstury={'fx_piana'}, tol=D.TOL)]
    for k_, nd in U['wezly'].items():
        if not piany or nd.get('box') is None or rng.random() > 0.35:
            continue
        x, y = nd['p']
        if P.typ[P.ix(y), P.ix(x)] != 2:
            continue
        k = piany[int(rng.integers(len(piany)))]
        c = k['srodek'].copy()
        kat = rng.uniform(0, 2 * math.pi)
        V, N = D.przenies(k, c, np.array([1.0, 0, 0]), np.array([x, y, 0.0]),
                          np.array([math.cos(kat), math.sin(kat), 0.0]), WODA_Z + 0.01 - c[2])
        dodaj(k, V, N)
        info['piana'].append((x, y))
    meshes = [zb[kl].mesh(f'kan_det_{i:02d}', ts) for i, kl in enumerate(zb)]
    return meshes, info


def kaustyka(P, zc, h, ts, half, px, wzor):
    """odblaski wody na ścianach (shader caustic z gl04) na ścianach do KAUSTYKA_ZASIEG m od wody, 2 cm przed
    ścianą, od 0,25 m do 6 m; lightmapa shadera = lightmapa obszaru (odblaski tylko tam, gdzie jasno)"""
    from scipy import ndimage
    from mdb_write import Mesh
    import podziemia_mapa as pm
    h00, h10, h01, h11 = h
    op = P.typ > 0
    blisko = ndimage.binary_dilation(P.typ == 2, iterations=int(KAUSTYKA_ZASIEG / CELL)) & ((P.typ == 1) | (P.typ == 2))
    X0 = -P.H
    VV, FF, UU = [], [], []
    for pion in (True, False):
        Dd = (op[:, 1:] != op[:, :-1]) if pion else (op[1:, :] != op[:-1, :])
        js, is_ = np.nonzero(Dd)
        for j, i in zip(js.tolist(), is_.tolist()):
            if pion:
                cj, ci, zn = (j, i + 1, 1) if op[j, i + 1] else (j, i, -1)
                b0, b1 = (h00[cj, ci], h01[cj, ci]) if zn > 0 else (h10[cj, ci], h11[cj, ci])
                t0, t1 = zc[j, i + 1], zc[j + 1, i + 1]
                c = X0 + (i + 1) * CELL + 0.02 * zn
                s0, s1 = X0 + j * CELL, X0 + (j + 1) * CELL
            else:
                cj, ci, zn = (j + 1, i, 1) if op[j + 1, i] else (j, i, -1)
                b0, b1 = (h00[cj, ci], h10[cj, ci]) if zn > 0 else (h01[cj, ci], h11[cj, ci])
                t0, t1 = zc[j + 1, i], zc[j + 1, i + 1]
                c = X0 + (j + 1) * CELL + 0.02 * zn
                s0, s1 = X0 + i * CELL, X0 + (i + 1) * CELL
            if not blisko[cj, ci]:
                continue
            lo0, lo1 = max(b0, 0.25), max(b1, 0.25)
            hi0, hi1 = min(t0 - 0.05, 6.0), min(t1 - 0.05, 6.0)
            if hi0 <= lo0 or hi1 <= lo1:
                continue
            pts = ([(c, s0, lo0), (c, s1, lo1), (c, s1, hi1), (c, s0, hi0)] if pion else
                   [(s0, c, lo0), (s1, c, lo1), (s1, c, hi1), (s0, c, hi0)])
            b = len(VV)
            VV += pts
            pp = np.array(pts)
            chce = np.array([zn, 0, 0] if pion else [0, zn, 0], np.float64)
            if np.cross(pp[1] - pp[0], pp[2] - pp[0]) @ chce >= 0:
                FF += [(b, b + 1, b + 2), (b, b + 2, b + 3)]
            else:
                FF += [(b, b + 2, b + 1), (b, b + 3, b + 2)]
            UU += [((p_[1] if pion else p_[0]) * 0.27, 0.072 * p_[2] + 0.55) for p_ in pts]
    if not VV:
        return None
    V = np.array(VV, np.float64)
    F = np.array(FF, np.int64)
    nr = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, F[:, k], nr)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    m = Mesh('kan_kaustyka', V, N, pm._rzut_lm(V, half, px), np.array(UU), F, diffuse='caustic')
    m.shader = [(f'texture lightmap {ts}_kaus' if s.startswith('texture lightmap') else s) for s in wzor['shader']]
    m.shader_textures = ('_shader_', 'caustic')
    m.lightmap = ''
    m.plane = (0.0, 0.0, -1.0, 0.0)
    m.plane_flag = 0
    m.fourcc = wzor['fourcc']
    m.render_list = wzor['lista']
    return m


def lightmapa(P, opis, U, info, half, px):
    """lightmapa obszaru (px x px, wiersz 0 = y -half): tło + źródła (okna: chłodne, z plamą pod smugą; pochodnie:
    ciepłe; wejście) z zasłanianiem przez skałę (widoczność po planie), skała dostaje wartość najbliższej podłogi
    (ściany i sklepienie biorą światło z rzutu z góry)"""
    from scipy import ndimage
    k = np.arange(px)
    wsp = -half + k * (2 * half) / (px - 1)
    X, Y = np.meshgrid(wsp, wsp)
    op = P.typ > 0
    oi = np.clip(np.round((X + P.H) / CELL - 0.5).astype(int), 0, P.n - 1)
    oj = np.clip(np.round((Y + P.H) / CELL - 0.5).astype(int), 0, P.n - 1)
    otw = op[oj, oi] & (P.typ[oj, oi] != TYP_OKNO)
    img = np.zeros((px, px, 3))
    img[:] = SWIATLO_TLO
    zr = []
    for q in opis['okna']:
        x, y = q['xy']
        nx, ny = q['n']
        zr.append((x + nx * 0.6, y + ny * 0.6, 'okno'))
        if q.get('smuga'):
            zr.append((x + nx * 4.0, y + ny * 4.0, 'okno_plama'))
    for x, y, z_, yaw in info['pochodnie']:
        zr.append((x + math.cos(yaw) * 0.4, y + math.sin(yaw) * 0.4, 'pochodnia'))
    w = U['wezly']['wej']['p']
    zr.append((w[0] - 1.0, w[1], 'wejscie'))
    for sx, sy, rodz in zr:
        kol, r = ZRODLA[rodz]
        m = (np.abs(X - sx) <= r) & (np.abs(Y - sy) <= r)
        jj, ii = np.nonzero(m)
        d = np.hypot(X[jj, ii] - sx, Y[jj, ii] - sy)
        sil = np.clip(1.0 - d / r, 0, 1) ** 2
        # widoczność: 16 próbek na odcinku źródło -> piksel, wszystkie w otwartych komórkach
        t = np.linspace(0.05, 0.95, 16)[:, None]
        px_ = sx + (X[jj, ii][None, :] - sx) * t
        py_ = sy + (Y[jj, ii][None, :] - sy) * t
        ci = np.clip(((px_ + P.H) / CELL).astype(int), 0, P.n - 1)
        cj = np.clip(((py_ + P.H) / CELL).astype(int), 0, P.n - 1)
        wid = op[cj, ci].all(0)
        img[jj, ii] += np.array(kol)[None, :] * (sil * wid)[:, None]
    # skała (ściany, sklepienie): wartość najbliższego otwartego piksela
    _, (jn, in_) = ndimage.distance_transform_edt(~otw, return_indices=True)
    img = img[jn, in_]
    img = ndimage.gaussian_filter(img, (0.8, 0.8, 0))
    return np.clip(img, 0, 255)


# ================================================================ podgląd planu z góry
def plan_png(P, U, opis, path, skala=2, start=None):
    """start (x, y, z): czerwony trójkąt startu gracza na planie"""
    from PIL import Image, ImageDraw, ImageFont
    from scipy import ndimage
    op = P.typ > 0
    sciana = ndimage.binary_dilation(op, iterations=2) & ~op
    img = np.zeros((P.n, P.n, 3), np.uint8)
    img[:] = (228, 216, 190)
    img[sciana] = (74, 64, 54)
    W_ = P.typ == 1
    kraw = W_ & ndimage.binary_dilation(P.typ == 2)
    img[W_] = (170, 162, 148)
    img[kraw] = (198, 192, 178)
    img[W_ & (P.lvl < CHODNIK - 1e-6)] = (120, 150, 165)
    C_ = P.typ == 2
    skos = C_ & ndimage.binary_dilation(W_)
    img[C_] = (40, 92, 148)
    img[skos] = (82, 120, 158)
    img[P.typ == TYP_OKNO] = (226, 236, 242)
    img[P.grupa >= GRUPA_SCHODY] = (150, 120, 90)
    jj, ii = np.nonzero(op)
    m = int(6 / CELL)
    j0, j1 = max(0, jj.min() - m), min(P.n, jj.max() + m)
    i0, i1 = max(0, ii.min() - m), min(P.n, ii.max() + m)
    img = img[j0:j1, i0:i1]
    im = Image.fromarray(np.flipud(img)).resize((img.shape[1] * skala, img.shape[0] * skala), Image.NEAREST)
    # etykiety
    etykiety = _etykiety(U, opis)
    pw = 380
    full = Image.new('RGB', (im.width + pw, max(im.height, 560)), (228, 216, 190))
    full.paste(im, (0, 0))
    dr = ImageDraw.Draw(full)
    try:
        font = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 15)
        fontb = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 22)
    except Exception:
        font = fontb = ImageFont.load_default()

    def px(x, y):
        return ((x + P.H) / CELL - i0) * skala, (j1 - (y + P.H) / CELL) * skala
    for nr, (nazwa, x, y) in enumerate(etykiety, 1):
        cx, cy = px(x, y)
        dr.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), fill=(250, 245, 230), outline=(40, 30, 20), width=2)
        dr.text((cx, cy), str(nr), fill=(20, 15, 10), font=font, anchor='mm')
    if start is not None:                                       # start gracza (jak na planie krypty)
        cx, cy = px(*start[:2])
        dr.polygon([(cx + 10, cy), (cx - 6, cy - 7), (cx - 6, cy + 7)], fill=(170, 30, 30), outline=(255, 255, 255))
    x0 = im.width + 16
    dr.text((x0, 16), 'Kanały', fill=(30, 20, 10), font=fontb)
    dr.text((x0, 46), f'ziarno {U["ziarno"]}, rozmiar {U["rozmiar"]}', fill=(60, 50, 40), font=font)
    for nr, (nazwa, x, y) in enumerate(etykiety, 1):
        dr.text((x0, 76 + 20 * (nr - 1)), f'{nr:2d}  {nazwa}', fill=(30, 20, 10), font=font)
    yl = 76 + 20 * len(etykiety) + 20
    for kol, opis_k in (((170, 162, 148), 'chodnik (z 0,8)'), ((198, 192, 178), 'krawężnik'),
                        ((120, 150, 165), 'zejście do wody'), ((150, 120, 90), 'schody do wody'),
                        ((226, 236, 242), 'okno pod sklepieniem'), ((40, 92, 148), 'kanał (woda)'),
                        ((74, 64, 54), 'ściana / filar')):
        dr.rectangle((x0, yl, x0 + 24, yl + 14), fill=kol)
        dr.text((x0 + 32, yl), opis_k, fill=(30, 20, 10), font=font)
        yl += 22
    # podziałka 20 m
    x1, y1 = 20, full.height - 24
    dr.rectangle((x1, y1, x1 + 20 / CELL * skala, y1 + 6), fill=(30, 20, 10))
    dr.text((x1, y1 - 18), '20 m', fill=(30, 20, 10), font=font)
    full.save(path)
    return path


def _etykiety(U, opis):
    W = U['wezly']
    out = [('Wejście', W['wej']['p'][0] - 1.0, W['wej']['p'][1])]
    kom = sorted([nd for nd in W.values() if nd['kom']], key=lambda nd: (nd['p'][0], nd['p'][1]))
    for nd in kom:
        out.append((nd['kom']['nazwa'], nd['p'][0], nd['p'][1]))
    for k, nd in W.items():
        if nd.get('odnoga'):
            out.append(('Ślepa odnoga (zalana)', nd['p'][0], nd['p'][1]))
    for pm_ in sorted(opis['pomieszczenia'], key=lambda q: (q['rect'][0], q['rect'][2])):
        r = pm_['rect']
        out.append((pm_['nazwa'], (r[0] + r[1]) / 2, (r[2] + r[3]) / 2))
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Kanały: generator sieci (sam plan z góry)')
    ap.add_argument('--ziarno', type=int, default=1)
    ap.add_argument('--rozmiar', default='M', choices=list(ROZMIARY))
    ap.add_argument('--plan', required=True)
    a = ap.parse_args()
    U = uklad(a.ziarno, a.rozmiar)
    P, opis = rasteryzuj(U)
    plan_png(P, U, opis, a.plan)
    print(f'plan {a.plan}: {P.n} x {P.n} komórek, H {P.H} m, węzłów {len(U["wezly"])}, tuneli {len(U["krawedzie"])}, '
          f'pomieszczeń {len(opis["pomieszczenia"])}, nisz {len(opis["nisze"])}, zejść {len(opis["zejscia"])}')
