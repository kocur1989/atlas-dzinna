# -*- coding: utf-8 -*-
r"""Krypty, droga B (KRYPTY_PLAN.md): generator krypty w stylu g35 z gry -> pliki obszaru (krok 2, 2026-11-24).

Wzór: krypta g35 (krypty\g35_plan.png, przekroje): korytarze ~6 m, ściany ~5 m, sklepienie odcinkowe do ~7 m,
pilastry, skrzyżowania z kopułą, sala z filarami, kaplice z niszami, wyjście schodami w górę. Tekstury g35
(mur_sciana_02 ściany, mur_kolumna_01 filary i pilastry, mur_kamien_11 nisze, pdg_kamien_11 / mur_strop_11 sklepienia,
pdg_posadzka_03 / pdg_posadzkac_01 posadzki, pdg_schody_01 schody), skala jak w g35 (ściany ~6 m na powtórzenie).

Jak (ta sama rura co kanały, kanaly_siec.py -> podziemia_mapa.zbuduj):
  1. układ z ziarna (rozmiar S/M/L): sale rozstawione bez nachodzenia — krypta halowa z siatką filarów co 5 m,
     kaplica z apsydą i podwyższeniem pod ołtarz, grobowiec z sarkofagiem, ossuarium z niszami po bokach;
     wejście = korytarz ze schodami w górę od zachodniej krawędzi (u góry powrót); sale połączone drzewem
     rozpinającym + pętlami, korytarze w L albo Z (szerokość 4/5/6 m), zakręty jako kwadratowe skrzyżowania,
     korytarze z pilastrami albo z niszami grobowymi (arcosolia), krótkie ślepe odnogi z grobem na końcu;
  2. plan na siatce komórek 0,5 m: skała / posadzka (poziom, grupa wysokości, tekstura posadzki i sklepienia,
     strop maks.), schody = osobna grupa na każdy stopień (pionowy stopień 0,2 m), nawigacja po gładkiej rampie;
  3. siatka jak w kanałach: podłoga z rogów komórek, ściany pionowe na granicy skała / posadzka, sklepienie
     z odległości od ściany liczonej osobno wzdłuż x i y (między filarami i na skrzyżowaniach wychodzi sklepienie
     krzyżowe, przy pilastrach gurty), wysokość sklepienia od poziomu posadzki pod nim; nawigacja rzadka: kwadraty
     1 m, pokoje 8 m;
  4. światło nierówne: pochodnie w salach i przy części wejść, ciemne odcinki korytarzy między nimi; lightmapa
     obszaru ze źródeł z zasłanianiem po planie; obiekty z krypt gry (sarkofagi, ołtarz, świece, kości) w info.
usage: krypty_siec.py --config <ts> [--podglad plik.png] [--modul]     (mapy\<ts>.json z KRYPTA: {"ziarno", "rozmiar"})
       krypty_siec.py --ziarno N [--rozmiar M] --plan plik.png          (sam układ i plan, bez plików obszaru)"""
import argparse, json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding='utf-8')
import kanaly_siec as KS

CELL = 0.5
BLOK = 16                            # komórek = 8 m: łączenie prostokątów, pokoje nawigacji
SCIANA_Z = 5.0                       # m: pionowa ściana do wezgłowia sklepienia (g35 ~6 przy 6 m korytarzu)
# sklepienie: wysokość nad posadzką od odległości od ściany; do 3 m łuk odcinkowy (cięciwa 6 m, strzałka 2 m:
# korytarz 6 m ma klucz 7 m jak g35), dalej łagodnie w górę (skrzyżowania, kaplice: kopuła)
PROF_D = [0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 6.0, 20.0]
PROF_Z = [5.0, 5.48, 5.83, 6.31, 6.63, 6.84, 6.96, 7.0, 7.6, 8.6, 9.5]
NISZA_STROP = 3.3                    # arcosolium: strop niszy nad posadzką
PORTAL_STROP = 4.4                   # przejście korytarz -> sala (nadproże)
SCHOD_H, SCHODY_N = 0.2, 15          # wejście: 15 stopni po 0,2 m na komórkę 0,5 m (3 m w górę, 22 st.)
PODEST_Z = SCHOD_H * SCHODY_N
TEX = ['pdg_posadzka_03', 'pdg_posadzkac_01', 'pdg_schody_01', 'pdg_skalapo_01',     # posadzki 0-3
       'pdg_kamien_11', 'mur_strop_11',                                                # sklepienia 4-5
       'mur_sciana_02', 'mur_kolumna_01', 'mur_kamien_11']                             # ściany 6-8
SKALA = {'pdg_posadzka_03': 4.0, 'pdg_posadzkac_01': 4.0, 'pdg_schody_01': 1.0, 'pdg_skalapo_01': 4.0,
         'pdg_kamien_11': 5.9, 'mur_strop_11': 7.9, 'mur_sciana_02': 6.0, 'mur_kolumna_01': 6.0,
         'mur_kamien_11': 3.0}
ROZMIARY = {'S': (56.0, 4, 1), 'M': (72.0, 6, 2), 'L': (96.0, 9, 3)}       # pół boku, sale, pętle
NAZWY = {'hala': ['Krypta halowa', 'Wielka krypta', 'Krypta kolumnowa'],
         'kaplica': ['Kaplica grobowa', 'Kaplica przodków', 'Kaplica opata', 'Kaplica Wiecznego Ognia'],
         'grobowiec': ['Grobowiec rodowy', 'Grobowiec rycerza', 'Grobowiec kapłana', 'Grobowiec bez imienia'],
         'ossuarium': ['Ossuarium', 'Kostnica', 'Komora kości']}
POCHODNIE_MAX = 28
CIEMNO_MAX = 16.0                    # m: dalej od światła żaden kawałek korytarza (test 1: ciemny korytarz)
LM_ROZM = 512
SWIATLO_TLO = (15.0, 15.0, 19.0)     # lightmapa poza źródłami (jaskinia: (14,14,18) po teście, kanały 22-26)
ZRODLA = {'pochodnia': ((150.0, 92.0, 40.0), 9.0), 'swieca': ((90.0, 62.0, 30.0), 4.0),
          'wejscie': ((50.0, 56.0, 62.0), 8.0)}
POCHODNIA_Z = 3.0                    # g35: pochodnie 3,4-4,8 m przy ścianach ~6 m
POCHODNIA_OD = 0.72                  # m od ściany: model ob_torchwall01 wystaje do tyłu (-x 0,73), jak w l09_g35_01


# ================================================================ 1. układ
def _sala(rodz, rng):
    """-> (szerokość, wysokość) wnętrza w m (wielokrotności 0,5) dla osi wzdłuż x"""
    if rodz == 'hala':
        nx, ny = int(rng.integers(4, 7)), int(rng.integers(3, 5))
        return 5.0 * nx, 5.0 * ny
    if rodz == 'kaplica':
        return float(rng.choice([11.0, 12.0, 14.0])), float(rng.choice([16.0, 18.0, 20.0]))
    if rodz == 'grobowiec':
        a = float(rng.choice([10.0, 11.0, 12.0, 13.0]))
        return a, a
    return float(rng.choice([21.0, 24.0, 27.0])), float(rng.choice([7.0, 8.0]))


def uklad(ziarno, rozmiar='M'):
    """-> U: sale (rect, rodzaj, nazwa, obrót), wejście, krawędzie grafu (pary sal)"""
    rng = np.random.default_rng(int(ziarno) * 7919 + 101)
    H, n_sal, petle = ROZMIARY[rozmiar]
    sale = []
    # skład: hala + po jednej kaplicy, grobowcu, ossuarium; druga hala od 6 sal; reszta losowo bez hal
    pula = ['kaplica', 'grobowiec', 'ossuarium'] + (['hala'] if n_sal >= 6 else [])
    while len(pula) < n_sal - 1:
        pula.append(str(rng.choice(['kaplica', 'grobowiec', 'ossuarium'], p=[0.35, 0.4, 0.25])))
    rodzaje = ['hala'] + [pula[i] for i in rng.permutation(len(pula))][:n_sal - 1]
    ye = float(np.round(rng.uniform(-H * 0.4, H * 0.4) * 2) / 2)
    wej = {'y': ye, 'x_podest': -H + 2.0, 'x_schody': -H + 5.0, 'x_dol': -H + 5.0 + SCHODY_N * CELL,
           'szer': 5.0}
    wej['x_wezel'] = wej['x_dol'] + 6.0
    zakaz = [(-H, wej['x_wezel'] + 6.0, ye - 10.0, ye + 10.0)]           # okolica schodów wejścia
    uzyte = {}
    for rodz in rodzaje:
        for _ in range(600):
            w, h = _sala(rodz, rng)
            obr = bool(rng.random() < 0.5) and rodz != 'hala'
            if obr:
                w, h = h, w
            x0 = float(np.round(rng.uniform(-H + 8, H - 8 - w) * 2) / 2)
            y0 = float(np.round(rng.uniform(-H + 8, H - 8 - h) * 2) / 2)
            r = (x0, x0 + w, y0, y0 + h)
            if rodz == 'hala' and not sale:                          # pierwsza hala bliżej środka
                if abs(x0 + w / 2) > H * 0.4 or abs(y0 + h / 2) > H * 0.4:
                    continue
            if any(KS._przecina(_rozszerz(r, 9.0), q['rect']) for q in sale) or \
                    any(KS._przecina(_rozszerz(r, 4.0), z) for z in zakaz):
                continue
            lista = NAZWY[rodz]
            k = uzyte.get(rodz, 0)
            uzyte[rodz] = k + 1
            nazwa = lista[k % len(lista)] + (f' {k // len(lista) + 2}' if k >= len(lista) else '')
            sale.append({'rect': r, 'rodzaj': rodz, 'nazwa': nazwa, 'obr': obr,
                         'c': ((r[0] + r[1]) / 2, (r[2] + r[3]) / 2)})
            break
    # graf: wejście (węzeł) + sale; drzewo rozpinające (Prim) + pętle z najkrótszych pozostałych
    pkt = [(wej['x_wezel'], ye)] + [s['c'] for s in sale]
    n = len(pkt)
    D = np.array([[math.hypot(a[0] - b[0], a[1] - b[1]) for b in pkt] for a in pkt])
    w_drzewie, kraw = {0}, []
    while len(w_drzewie) < n:
        a, b = min(((a, b) for a in w_drzewie for b in range(n) if b not in w_drzewie), key=lambda e: D[e])
        kraw.append((a, b))
        w_drzewie.add(b)
    reszta = sorted(((D[a, b], a, b) for a in range(1, n) for b in range(a + 1, n)
                     if (a, b) not in kraw and (b, a) not in kraw))
    kraw += [(a, b) for _, a, b in reszta[:petle]]
    return {'ziarno': int(ziarno), 'rozmiar': rozmiar, 'H': H, 'sale': sale, 'wej': wej, 'krawedzie': kraw,
            'rng_stan': int(rng.integers(1 << 30))}


def _rozszerz(r, m):
    return (r[0] - m, r[1] + m, r[2] - m, r[3] + m)


# ================================================================ 2. plan
class Plan:
    def __init__(s, H):
        s.H = float(H)
        s.n = int(round(2 * H / CELL))
        sh = (s.n, s.n)
        s.typ = np.zeros(sh, np.int8)          # 0 skała, 1 posadzka (korytarz, sala, nisza, schody)
        s.lvl = np.zeros(sh)                   # poziom posadzki (schody: stopnie)
        s.baza = np.zeros(sh)                  # poziom gładki (nawigacja, podstawa sklepienia)
        s.grupa = np.zeros(sh, np.int16)       # grupa wysokości (_rogi: stopień między grupami)
        s.cap = np.full(sh, np.inf)            # strop maks. nad posadzką
        s.pod = np.zeros(sh, np.int8)          # tekstura posadzki (TEX 0-3)
        s.skl = np.full(sh, 4, np.int8)        # tekstura sklepienia (TEX 4-5)
        s.filar = np.zeros(sh, bool)           # skała-filar / pilaster (ściany: mur_kolumna_01)
        s.nisza = np.zeros(sh, bool)           # nisza grobowa (ściany: mur_kamien_11)
        s.sala = -np.ones(sh, np.int16)        # numer sali (mapa, sprawdzenie)
        s.korytarz = np.zeros(sh, bool)
        s.pilaster = np.zeros(sh, bool)        # skała-pilaster korytarza (strop: jak otwarte)
        s.fazka = np.zeros(sh, bool)           # skała ściętego narożnika (strop: jak otwarte)
        s.kopula = np.zeros(sh, bool)          # skrzyżowanie / rotunda: sklepienie wygładzone w kopułę
        s.skos = np.zeros(sh, np.int8)         # komórka ścięta po przekątnej: skała w rogu 1 LD, 2 PD, 3 PG, 4 LG

    def ix(s, x):
        return int(round((x + s.H) / CELL))

    def sl(s, r):
        x0, x1, y0, y1 = r
        i0, i1 = sorted((s.ix(x0), s.ix(x1)))
        j0, j1 = sorted((s.ix(y0), s.ix(y1)))
        return slice(max(j0, 0), min(j1, s.n)), slice(max(i0, 0), min(i1, s.n))

    def otworz(s, r, pod=0, skl=4, grupa=1, lvl=0.0):
        sj, si = s.sl(r)
        nowe = s.typ[sj, si] == 0
        s.typ[sj, si] = 1
        s.lvl[sj, si] = np.where(nowe, lvl, s.lvl[sj, si])
        s.baza[sj, si] = np.where(nowe, lvl, s.baza[sj, si])
        s.grupa[sj, si] = np.where(nowe, grupa, s.grupa[sj, si])
        s.pod[sj, si] = np.where(nowe, pod, s.pod[sj, si])
        s.skl[sj, si] = np.where(nowe, skl, s.skl[sj, si])
        s.skos[sj, si] = 0

    def sfazuj(s, r, c, rogi=(1, 2, 3, 4)):
        """ścięcie narożników prostokąta r pod 45 st. (przyprostokątna c m): komórki za skosem -> skała, na skosie
        -> komórka ścięta; tylko narożnik, który jest cały otwarty, a za nim (po przekątnej) lita skała"""
        sj, si = s.sl(r)
        j0, j1, i0, i1 = sj.start, sj.stop, si.start, si.stop
        k = int(round(c / CELL))
        if k < 1 or j1 - j0 < 2 * k + 2 or i1 - i0 < 2 * k + 2:
            return 0
        n = 0
        for rog in rogi:
            # (u, v) od narożnika do środka; komórka (j, i)
            def kom(u, v):
                i = i0 + u if rog in (1, 4) else i1 - 1 - u
                j = j0 + v if rog in (1, 2) else j1 - 1 - v
                return j, i
            tr = [kom(u, v) for u in range(k) for v in range(k) if u + v <= k - 1]
            if not all(s.typ[c_] > 0 and s.skos[c_] == 0 for c_ in tr):
                continue
            # wzdłuż ścinanych boków za ścianą lita skała (inaczej ścięcie zasłoniłoby wylot korytarza)
            boki = [kom(u, -1) for u in range(-1, k + 1)] + [kom(-1, v) for v in range(-1, k + 1)]
            if any(not (0 <= j_ < s.n and 0 <= i_ < s.n) or s.typ[j_, i_] > 0 for j_, i_ in boki):
                continue
            zj, zi = kom(-1, -1)
            if not (0 <= zj < s.n and 0 <= zi < s.n) or s.typ[zj, zi] > 0:
                continue
            for u in range(k):
                for v in range(k):
                    c_ = kom(u, v)
                    if u + v < k - 1:
                        s.typ[c_] = 0
                        s.filar[c_] = False
                        s.fazka[c_] = True
                    elif u + v == k - 1:
                        s.skos[c_] = rog
            n += 1
        return n

    def skala(s, r, filar=True):
        sj, si = s.sl(r)
        s.typ[sj, si] = 0
        s.filar[sj, si] = filar
        s.skos[sj, si] = 0

    def pelna_skala(s, r):
        sj, si = s.sl(r)
        return (s.typ[sj, si] == 0).all() and sj.stop - sj.start > 0 and si.stop - si.start > 0

    def xy(s, i, j):
        return -s.H + (i + 0.5) * CELL, -s.H + (j + 0.5) * CELL


def _boki(r):
    """boki prostokąta: (oś normalnej, znak, współrzędna boku, zakres wzdłuż)"""
    x0, x1, y0, y1 = r
    return [('x', -1, x0, (y0, y1)), ('x', 1, x1, (y0, y1)), ('y', -1, y0, (x0, x1)), ('y', 1, y1, (x0, x1))]


def _drzwi(sala, cel, rng, szer):
    """punkt drzwi na boku sali zwróconym do celu: (oś, znak, punkt na boku); hala: w środku przęsła"""
    r = sala['rect']
    cx, cy = sala['c']
    dx, dy = cel[0] - cx, cel[1] - cy
    boki = sorted(_boki(r), key=lambda b: -(dx * b[1] if b[0] == 'x' else dy * b[1]))
    out = []
    for os_, zn, c, (a0, a1) in boki:
        if a1 - a0 < szer + 2.0:
            continue
        if sala['rodzaj'] == 'hala':                  # środek przęsła: między filarami co 5 m
            srodki = [a0 + 2.5 + 5.0 * k for k in range(int(round((a1 - a0) / 5.0)))]
            s = float(rng.choice(srodki))
        else:
            m = szer / 2 + 1.0
            s = float(np.round(rng.uniform(a0 + m, a1 - m) * 2) / 2) if a1 - a0 > 2 * m else (a0 + a1) / 2
            if sala['rodzaj'] == 'kaplica':           # kaplica: wejście na osi, naprzeciw apsydy
                s = (a0 + a1) / 2
        p = (c, s) if os_ == 'x' else (s, c)
        out.append((os_, zn, p))
    return out


def _odcinek(a, b, w):
    """prostokąt korytarza między punktami a, b (oś x albo y), szerokość w"""
    if abs(a[1] - b[1]) < 1e-6:
        return (min(a[0], b[0]) - w / 2, max(a[0], b[0]) + w / 2, a[1] - w / 2, a[1] + w / 2)
    return (a[0] - w / 2, a[0] + w / 2, min(a[1], b[1]) - w / 2, max(a[1], b[1]) + w / 2)


def _trasa(pa, oa, pb, ob, w):
    """łamana od drzwi A (oś normalnej oa) do drzwi B: L gdy osie różne, Z gdy takie same"""
    out = 2.0 + w / 2                                 # pierwszy odcinek wychodzi prosto z drzwi
    a1 = (pa[0] + oa[1] * out, pa[1]) if oa[0] == 'x' else (pa[0], pa[1] + oa[1] * out)
    b1 = (pb[0] + ob[1] * out, pb[1]) if ob[0] == 'x' else (pb[0], pb[1] + ob[1] * out)
    if oa[0] != ob[0]:
        k = (b1[0], a1[1]) if oa[0] == 'x' else (a1[0], b1[1])
        return [pa, a1, k, b1, pb]
    if oa[0] == 'x':
        xm = float(np.round((a1[0] + b1[0]) / 2 * 2) / 2)
        return [pa, a1, (xm, a1[1]), (xm, b1[1]), b1, pb]
    ym = float(np.round((a1[1] + b1[1]) / 2 * 2) / 2)
    return [pa, a1, (a1[0], ym), (b1[0], ym), b1, pb]


def _czysc(lam):
    """bez powtórzonych punktów i punktów w środku prostych odcinków"""
    p = [lam[0]]
    for q in lam[1:]:
        if math.hypot(q[0] - p[-1][0], q[1] - p[-1][1]) > 1e-6:
            p.append(q)
    out = [p[0]]
    for k in range(1, len(p) - 1):
        a, b, c = out[-1], p[k], p[k + 1]
        if abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) > 1e-6:
            out.append(b)
    out.append(p[-1])
    return out


def rasteryzuj(U):
    """układ -> Plan + opis (korytarze, sale z wyposażeniem, nisze, pochodnie, świece, start, wyjście)"""
    rng = np.random.default_rng(U['rng_stan'])
    H = U['H']
    P = Plan(H)
    sale, wej = U['sale'], U['wej']
    opis = {'korytarze': [], 'nisze': [], 'sarkofagi': [], 'oltarze': [], 'swiece': [], 'kosci': [],
            'pochodnie': [], 'odnogi': [], 'pominiete': []}
    # sale
    for k, s in enumerate(sale):
        r = s['rect']
        rodz = s['rodzaj']
        P.otworz(r, pod=1 if rodz in ('hala', 'kaplica') else 0, skl=5 if rodz in ('hala', 'kaplica') else 4)
        sj, si = P.sl(r)
        P.sala[sj, si] = k
    # wejście: podest u góry (z PODEST_Z), schody w dół na wschód, korytarz do węzła
    ye, sz = wej['y'], wej['szer']
    P.otworz((wej['x_podest'], wej['x_schody'], ye - sz / 2, ye + sz / 2), pod=0, grupa=2, lvl=PODEST_Z)
    for k in range(SCHODY_N):
        x0 = wej['x_schody'] + k * CELL
        z = PODEST_Z - (k + 1) * SCHOD_H
        P.otworz((x0, x0 + CELL, ye - sz / 2, ye + sz / 2), pod=2, grupa=100 + k, lvl=z)
        sj, si = P.sl((x0, x0 + CELL, ye - sz / 2, ye + sz / 2))
        P.baza[sj, si] = PODEST_Z - (k + 0.5) * SCHOD_H          # rampa nawigacji przez środki stopni
    P.otworz((wej['x_dol'], wej['x_wezel'] + 4.0, ye - sz / 2, ye + sz / 2))
    P.korytarz[P.sl((wej['x_dol'], wej['x_wezel'] + 4.0, ye - sz / 2, ye + sz / 2))] = True
    P.otworz((wej['x_wezel'] - 4.0, wej['x_wezel'] + 4.0, ye - 4.0, ye + 4.0))          # skrzyżowanie wejścia
    # korytarze: krawędzie grafu (0 = węzeł wejścia)
    wezel_wej = {'rect': (wej['x_wezel'] - 4.0, wej['x_wezel'] + 4.0, ye - 4.0, ye + 4.0), 'rodzaj': 'wezel',
                 'c': (wej['x_wezel'], ye)}
    wszystkie = [wezel_wej] + sale
    pilnuj = [_rozszerz(s['rect'], 1.0) for s in sale]
    polozone = [((wej['x_dol'], wej['x_wezel'] + 4.0, ye - sz / 2, ye + sz / 2), sz)]
    wezly = [wezel_wej['rect']]
    def polacz(a, b):
        nonlocal polozone
        A, B = wszystkie[a], wszystkie[b]
        w = float(rng.choice([4.0, 5.0, 6.0], p=[0.3, 0.4, 0.3]))
        styl = str(rng.choice(['gladki', 'pilastry', 'nisze'], p=[0.3, 0.4, 0.3])) if w >= 5.0 else 'gladki'
        ok = None
        for da in _drzwi(A, B['c'], rng, w)[:3] if A['rodzaj'] != 'wezel' else \
                [('x', 1, (A['rect'][1], A['c'][1])), ('y', 1, (A['c'][0], A['rect'][3])),
                 ('y', -1, (A['c'][0], A['rect'][2]))]:
            for db in _drzwi(B, A['c'], rng, w)[:3]:
                lam = _czysc(_trasa(da[2], da[:2], db[2], db[:2], w))
                odc = [_odcinek(lam[k], lam[k + 1], w) for k in range(len(lam) - 1)]
                kol = False
                for k, r in enumerate(odc):
                    if r[0] < -H + 3 or r[1] > H - 3 or r[2] < -H + 3 or r[3] > H - 3:
                        kol = True
                        break
                    for q, s in zip(pilnuj, sale):
                        if s is A or s is B:
                            continue
                        if KS._przecina(r, q):
                            kol = True
                            break
                    if kol:
                        break
                    # korytarz nie może iść wzdłuż wnętrza własnej sali (tylko wejść prostopadle)
                    for s_, krancowy in ((A, 0), (B, len(odc) - 1)):
                        if s_['rodzaj'] != 'wezel' and k != krancowy and KS._przecina(r, _rozszerz(s_['rect'], 1.5)):
                            kol = True
                    # bez biegu równolegle tuż obok innego korytarza (skrzyżowanie wolno)
                    for q, wq in polozone:
                        qq = _rozszerz(q, 1.5)
                        ix = min(r[1], qq[1]) - max(r[0], qq[0])
                        iy = min(r[3], qq[3]) - max(r[2], qq[2])
                        if ix > 0 and iy > 0 and max(ix, iy) > max(w, wq) + 3.5:
                            kol = True
                            break
                    if kol:
                        break
                if not kol:
                    ok = (lam, odc)
                    break
            if ok:
                break
        if not ok:
            return False
        lam, odc = ok
        polozone += [(r, w) for r in odc]
        for r in odc:
            P.otworz(r)
            P.korytarz[P.sl(r)] |= P.sala[P.sl(r)] < 0
        for q in lam[1:-1]:                          # zakręty: skrzyżowanie ośmioboczne (kopuła z odległości)
            m = w / 2 + 2.0
            P.otworz((q[0] - m, q[0] + m, q[1] - m, q[1] + m))
            wezly.append((q[0] - m, q[0] + m, q[1] - m, q[1] + m))
        opis['korytarze'].append({'lam': lam, 'w': w, 'styl': styl, 'a': a, 'b': b})
        # portal: 1 m korytarza przed salą z niższym stropem (nadproże)
        for p, (os_, zn) in ((lam[0], (lam[1][0] - lam[0][0], lam[1][1] - lam[0][1])),
                             (lam[-1], (lam[-2][0] - lam[-1][0], lam[-2][1] - lam[-1][1]))):
            d = (np.sign(os_), np.sign(zn))
            r = (min(p[0], p[0] + d[0] * 1.0), max(p[0], p[0] + d[0] * 1.0), p[1] - w / 2, p[1] + w / 2) if d[0] \
                else (p[0] - w / 2, p[0] + w / 2, min(p[1], p[1] + d[1] * 1.0), max(p[1], p[1] + d[1] * 1.0))
            # nadproże przejścia (PORTAL_STROP) wyłączone po teście 2: obniżony strop łamał sklepienie w skośne fałdy
        return True

    zrobione = []
    for a, b in U['krawedzie']:
        if polacz(a, b):
            zrobione.append((a, b))
        else:
            opis['pominiete'].append((a, b))
    # sala bez połączenia (pominięta krawędź drzewa): do najbliższej połączonej
    for _ in range(len(wszystkie)):
        spoj = {0}
        zmiana = True
        while zmiana:
            zmiana = False
            for a, b in zrobione:
                if (a in spoj) != (b in spoj):
                    spoj |= {a, b}
                    zmiana = True
        sam = [k for k in range(len(wszystkie)) if k not in spoj]
        if not sam:
            break
        k = sam[0]
        for c in sorted(spoj, key=lambda c: math.hypot(wszystkie[c]['c'][0] - wszystkie[k]['c'][0],
                                                       wszystkie[c]['c'][1] - wszystkie[k]['c'][1])):
            if polacz(c, k):
                zrobione.append((c, k))
                break
        else:
            opis['odciete'] = opis.get('odciete', []) + [wszystkie[k].get('nazwa', '?')]
            zrobione.append((k, k))
            spoj.add(k)
    _wnetrza_sal(P, sale, opis, rng)
    for r in wezly:                                  # ścięte narożniki skrzyżowań (jak ośmioboki g35)
        P.kopula[P.sl(r)] = True
        P.sfazuj(r, 1.5 if r is wezly[0] else 2.0)
    _detale_korytarzy(P, opis, rng)
    _odnogi(P, opis, rng)
    _pochodnie(P, U, opis, rng)
    # start: u stóp schodów, przodem do krypty; wyjście (powrót) na podeście
    opis['start'] = (wej['x_dol'] + 2.0, ye, 0.0)
    opis['wyjscie'] = (wej['x_podest'] + 1.0, ye, PODEST_Z)
    return P, opis


def ustaw_start(P, U, opis, nr=None, Q=None):
    """start gracza wybrany w oknie „Krypta…” (KRYPTA.start): 0 / brak = u stóp schodów (jak dotąd); nr = sala
    o tym numerze na planie: wolny kwadrat posadzki najbliżej środka sali, co najmniej 1,5 m od sarkofagów,
    ołtarzy i kości i 1 m od ścian (opis['start'] dostaje nowe miejsce, wyjście zostaje na podeście)"""
    nr = int(nr or 0)
    if not 1 <= nr <= len(U['sale']):
        return opis['start']
    from scipy import ndimage
    if Q is None:
        _, _, Q = nawigacja(P)
    Qe = ndimage.binary_erosion(Q, iterations=1)
    jj, ii = np.nonzero(Qe if Qe.any() else Q)
    kw = 2 * CELL
    cx, cy = -P.H + (ii + 0.5) * kw, -P.H + (jj + 0.5) * kw
    ok = np.ones(len(cx), bool)
    for lista in ('sarkofagi', 'oltarze', 'kosci'):
        for o in opis.get(lista, []):
            ok &= (cx - o[0]) ** 2 + (cy - o[1]) ** 2 >= 1.5 ** 2
    if ok.any():
        jj, ii, cx, cy = jj[ok], ii[ok], cx[ok], cy[ok]
    sx, sy = U['sale'][nr - 1]['c']
    k = int(np.argmin((cx - sx) ** 2 + (cy - sy) ** 2))
    z = float(P.baza[2 * jj[k]:2 * jj[k] + 2, 2 * ii[k]:2 * ii[k] + 2].mean())
    opis['start'] = (float(cx[k]), float(cy[k]), round(z, 3))
    return opis['start']


def miejsca_startu(U):
    """[(nr, nazwa)] do listy „Start gracza” w oknie: 0 = u stóp schodów, potem sale z planu"""
    return [(0, 'u stóp schodów (domyślnie)')] + [(i, f'{i}. {s["nazwa"]}') for i, s in enumerate(U['sale'], 1)]


def _wnetrza_sal(P, sale, opis, rng):
    for k, s in enumerate(sale):
        x0, x1, y0, y1 = s['rect']
        rodz = s['rodzaj']
        cx, cy = s['c']
        dlugi_x = (x1 - x0) >= (y1 - y0)
        if rodz == 'hala':                            # filary 1 x 1 m w węzłach siatki co 5 m
            for xf in np.arange(x0 + 5.0, x1 - 1.0, 5.0):
                for yf in np.arange(y0 + 5.0, y1 - 1.0, 5.0):
                    P.skala((xf - 0.5, xf + 0.5, yf - 0.5, yf + 0.5))
            # pilastry przyścienne na liniach filarów (gurty sklepienia krzyżowego), tylko pod pełną ścianą
            for xf in np.arange(x0 + 5.0, x1 - 1.0, 5.0):
                for yw, zn in ((y0, 1), (y1, -1)):
                    pil = (xf - 0.5, xf + 0.5, min(yw, yw + 0.5 * zn), max(yw, yw + 0.5 * zn))
                    if P.pelna_skala((xf - 0.5, xf + 0.5, min(yw, yw - 1.0 * zn), max(yw, yw - 1.0 * zn))):
                        P.skala(pil)
            for yf in np.arange(y0 + 5.0, y1 - 1.0, 5.0):
                for xw, zn in ((x0, 1), (x1, -1)):
                    pil = (min(xw, xw + 0.5 * zn), max(xw, xw + 0.5 * zn), yf - 0.5, yf + 0.5)
                    if P.pelna_skala((min(xw, xw - 1.0 * zn), max(xw, xw - 1.0 * zn), yf - 0.5, yf + 0.5)):
                        P.skala(pil)
            for _ in range(int(rng.integers(0, 3))):  # sarkofag w środku przęsła
                bx = x0 + 2.5 + 5.0 * int(rng.integers(0, int((x1 - x0) / 5)))
                by = y0 + 2.5 + 5.0 * int(rng.integers(0, int((y1 - y0) / 5)))
                opis['sarkofagi'].append((bx, by, 0.0, 0.0 if dlugi_x else math.pi / 2, 'ob_sarc00'))
        elif rodz == 'kaplica':                       # apsyda na krótszym boku, podwyższenie 0,3 m, ołtarz
            if dlugi_x:
                zn = 1 if rng.random() < 0.5 else -1
                xa = x1 if zn > 0 else x0
                aps = (min(xa, xa + 3.0 * zn), max(xa, xa + 3.0 * zn), cy - 2.5, cy + 2.5)
                dais = (min(xa, xa - 4.0 * zn), max(xa, xa - 4.0 * zn), y0, y1)
                oltarz = (xa + 1.2 * zn, cy, -zn * math.pi / 2)
                przed = (xa - 6.5 * zn, cy, math.pi / 2)
            else:
                zn = 1 if rng.random() < 0.5 else -1
                ya = y1 if zn > 0 else y0
                aps = (cx - 2.5, cx + 2.5, min(ya, ya + 3.0 * zn), max(ya, ya + 3.0 * zn))
                dais = (x0, x1, min(ya, ya - 4.0 * zn), max(ya, ya - 4.0 * zn))
                oltarz = (cx, ya + 1.2 * zn, 0.0 if zn > 0 else math.pi)
                przed = (cx, ya - 6.5 * zn, 0.0)
            if P.pelna_skala(_rozszerz(aps, 0.0)):
                P.otworz(aps, pod=1, skl=5, grupa=3, lvl=0.3)
                sj, si = P.sl(aps)
                P.sala[sj, si] = k
                # apsyda: pół ośmioboku (ścięte dwa narożniki od strony skały)
                rogi = ((2, 3) if zn > 0 else (1, 4)) if dlugi_x else ((3, 4) if zn > 0 else (1, 2))
                P.sfazuj(aps, 1.0, rogi)
            sj, si = P.sl(dais)
            otw = P.typ[sj, si] > 0
            P.lvl[sj, si] = np.where(otw, 0.3, P.lvl[sj, si])
            P.baza[sj, si] = np.where(otw, 0.3, P.baza[sj, si])
            P.grupa[sj, si] = np.where(otw, 3, P.grupa[sj, si])
            opis['oltarze'].append((oltarz[0], oltarz[1], 0.3, oltarz[2], 'ob_altar02'))
            opis['swiece'] += [(oltarz[0] + dx, oltarz[1] + dy, 0.3) for dx, dy in ((1.6, 1.6), (-1.6, -1.6))]
            opis['sarkofagi'].append((przed[0], przed[1], 0.0, przed[2], 'ob_crypt15'))
        elif rodz == 'grobowiec':                     # rotunda (ośmiobok), sarkofag na środku, płyty, świece
            P.sfazuj(s['rect'], round((x1 - x0) * 0.29 * 2) / 2)
            P.kopula[P.sl(s['rect'])] = True
            kat = 0.0 if rng.random() < 0.5 else math.pi / 2
            opis['sarkofagi'].append((cx, cy, 0.0, kat, str(rng.choice(['ob_crypt01', 'ob_crypt02', 'ob_sarc00']))))
            opis['swiece'] += [(cx + 2.2, cy + 2.2, 0.0), (cx - 2.2, cy - 2.2, 0.0)]
            for _ in range(int(rng.integers(1, 3))):
                opis['sarkofagi'].append((float(rng.uniform(x0 + 1.5, x1 - 1.5)), float(rng.uniform(y0 + 1.5, y1 - 1.5)),
                                          0.0, kat, 'ob_crypt15'))
        else:                                         # ossuarium: nisze wzdłuż dłuższych ścian
            _nisze_wzdluz(P, opis, rng, s['rect'], dlugi_x, krok=3.0, sala=k, kosci=True)


def _nisze_wzdluz(P, opis, rng, r, wzdluz_x, krok, sala=-1, kosci=False):
    """nisze grobowe 2,5 x 1,5 m za dłuższymi ścianami prostokąta r (tylko gdzie za ścianą lita skała)"""
    x0, x1, y0, y1 = r
    a0, a1 = (x0, x1) if wzdluz_x else (y0, y1)
    n = 0
    for s in np.arange(a0 + 1.5, a1 - 2.5 - 1.0 + 1e-6, krok):
        for zn in (-1, 1):
            if wzdluz_x:
                yw = y1 if zn > 0 else y0
                nr = (s, s + 2.5, min(yw, yw + 1.5 * zn), max(yw, yw + 1.5 * zn))
                spr = (s - 0.5, s + 3.0, min(yw, yw + 2.0 * zn), max(yw, yw + 2.0 * zn))
                c = (s + 1.25, yw + 0.75 * zn)
                kat = 0.0
            else:
                xw = x1 if zn > 0 else x0
                nr = (min(xw, xw + 1.5 * zn), max(xw, xw + 1.5 * zn), s, s + 2.5)
                spr = (min(xw, xw + 2.0 * zn), max(xw, xw + 2.0 * zn), s - 0.5, s + 3.0)
                c = (xw + 0.75 * zn, s + 1.25)
                kat = math.pi / 2
            if not P.pelna_skala(spr):
                continue
            P.otworz(nr, pod=3, skl=4)
            sj, si = P.sl(nr)
            P.nisza[sj, si] = True                     # strop: płaski na wysokości ściany (strop(): nisza = skała)
            P.sala[sj, si] = sala
            n += 1
            # w niszy: szkielet albo kości i czaszki (ossuarium), co trzecia sarkofag
            if not kosci and rng.random() < 0.35:
                opis['sarkofagi'].append((c[0], c[1], 0.0, kat + math.pi / 2, 'ob_sarc00'))
            elif rng.random() < 0.7:
                opis['kosci'].append((c[0], c[1], 0.0, kat, 'ob_skelevar02' if rng.random() < 0.5 else 'ob_skelevar01'))
                for _ in range(int(rng.integers(1, 4)) if kosci else 1):
                    opis['kosci'].append((c[0] + float(rng.uniform(-0.8, 0.8)), c[1] + float(rng.uniform(-0.3, 0.3)),
                                          0.0, float(rng.uniform(0, 6.28)), 'ob_skullvar02'))
            opis['nisze'].append((c[0], c[1]))
    return n


def _detale_korytarzy(P, opis, rng):
    """pilastry (1 m szerokie, 0,5 m w głąb, co 5 m, parami) albo nisze grobowe co 4 m na prostych odcinkach"""
    for kor in opis['korytarze']:
        lam, w, styl = kor['lam'], kor['w'], kor['styl']
        if styl == 'gladki':
            continue
        for k in range(len(lam) - 1):
            a, b = lam[k], lam[k + 1]
            os_x = abs(a[1] - b[1]) < 1e-6
            s0, s1 = sorted((a[0], b[0]) if os_x else (a[1], b[1]))
            c = a[1] if os_x else a[0]
            s0, s1 = s0 + w / 2 + 1.5, s1 - w / 2 - 1.5       # z dala od zakrętów i drzwi
            if s1 - s0 < 4.0:
                continue
            if styl == 'nisze':
                r = (s0, s1, c - w / 2, c + w / 2) if os_x else (c - w / 2, c + w / 2, s0, s1)
                _nisze_wzdluz(P, opis, rng, r, os_x, krok=4.5)
                continue
            for s in np.arange(s0, s1 + 1e-6, 5.0):
                for zn in (-1, 1):
                    e = c + zn * w / 2                         # linia ściany
                    if os_x:
                        pil = (s - 0.5, s + 0.5, min(e, e - 0.5 * zn), max(e, e - 0.5 * zn))
                        za = (s - 0.5, s + 0.5, min(e, e + 1.0 * zn), max(e, e + 1.0 * zn))
                    else:
                        pil = (min(e, e - 0.5 * zn), max(e, e - 0.5 * zn), s - 0.5, s + 0.5)
                        za = (min(e, e + 1.0 * zn), max(e, e + 1.0 * zn), s - 0.5, s + 0.5)
                    sj, si = P.sl(pil)
                    if P.pelna_skala(za) and (P.typ[sj, si] > 0).all() and not (P.sala[sj, si] >= 0).any():
                        P.skala(pil)
                        P.pilaster[sj, si] = True


def _odnogi(P, opis, rng):
    """1-3 krótkie ślepe odnogi z grobem na końcu (z prostych odcinków korytarzy, w litą skałę)"""
    ile = int(rng.integers(1, 4))
    kand = []
    for kor in opis['korytarze']:
        lam, w = kor['lam'], kor['w']
        for k in range(len(lam) - 1):
            a, b = lam[k], lam[k + 1]
            os_x = abs(a[1] - b[1]) < 1e-6
            dl = abs(b[0] - a[0]) + abs(b[1] - a[1])
            if dl > 16:
                kand.append((a, b, w, os_x))
    for i in rng.permutation(len(kand)):
        if len(opis['odnogi']) >= ile:
            break
        a, b, w, os_x = kand[i]
        t = float(rng.uniform(0.35, 0.65))
        p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        p = (round(p[0] * 2) / 2, round(p[1] * 2) / 2)
        L = float(rng.choice([8.0, 10.0, 12.0]))
        wo = 4.0
        for zn in (1, -1) if rng.random() < 0.5 else (-1, 1):
            if os_x:
                e = p[1] + zn * w / 2
                r = (p[0] - wo / 2, p[0] + wo / 2, min(e, e + L * zn), max(e, e + L * zn))
                spr = (p[0] - wo / 2 - 1.5, p[0] + wo / 2 + 1.5, min(e + 0.5 * zn, e + (L + 2) * zn),
                       max(e + 0.5 * zn, e + (L + 2) * zn))
                kon = (p[0], e + (L - 1.6) * zn, 0.0, 0.0)
            else:
                e = p[0] + zn * w / 2
                r = (min(e, e + L * zn), max(e, e + L * zn), p[1] - wo / 2, p[1] + wo / 2)
                spr = (min(e + 0.5 * zn, e + (L + 2) * zn), max(e + 0.5 * zn, e + (L + 2) * zn),
                       p[1] - wo / 2 - 1.5, p[1] + wo / 2 + 1.5)
                kon = (e + (L - 1.6) * zn, p[1], 0.0, math.pi / 2)
            if not P.pelna_skala(spr):
                continue
            P.otworz(r)
            P.korytarz[P.sl(r)] = True
            opis['odnogi'].append(r)
            opis['sarkofagi'].append((kon[0], kon[1], 0.0, kon[3], 'ob_sarc00'))
            opis['swiece'].append((kon[0] + 1.3, kon[1] + 1.3, 0.0))
            break


def _sciany_przy(P, x, y, zasieg=6.0):
    """najbliższy punkt ściany od (x, y) w 4 kierunkach -> (xs, ys, normalna do wnętrza) albo None"""
    best = None
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        for k in range(1, int(zasieg / CELL) + 1):
            qx, qy = x + dx * k * CELL, y + dy * k * CELL
            i, j = int((qx + P.H) / CELL), int((qy + P.H) / CELL)
            if not (0 <= i < P.n and 0 <= j < P.n):
                break
            if P.typ[j, i] == 0:
                d = k * CELL
                if best is None or d < best[0]:      # punkt na ścianie: krawędź komórki skały
                    xs = (-P.H + (i + (0 if dx > 0 else 1)) * CELL) if dx else x
                    ys = (-P.H + (j + (0 if dy > 0 else 1)) * CELL) if dy else y
                    best = (d, xs, ys, (-dx, -dy), bool(P.filar[j, i]))
                break
    return best


def _pochodnie(P, U, opis, rng):
    """pochodnie na ścianach: przy wejściu, w salach (2-4, nie na filarach), w części skrzyżowań; korytarze
    w większości ciemne (wymóg: światło nierówne jak w kanałach i jaskiniach gry)"""
    out = []

    def dodaj(x, y, z=0.0):
        sc = _sciany_przy(P, x, y)
        if sc is None or sc[4]:
            return False
        _, xs, ys, n, _ = sc
        if any(math.hypot(xs - q[0], ys - q[1]) < 7.0 for q in out):
            return False
        out.append((xs + n[0] * POCHODNIA_OD, ys + n[1] * POCHODNIA_OD, z + POCHODNIA_Z, math.atan2(n[1], n[0])))
        return True
    w = U['wej']
    dodaj(w['x_dol'] + 1.0, w['y'] + w['szer'] / 2 - 0.5)
    dodaj(w['x_podest'] + 1.5, w['y'] - w['szer'] / 2 + 0.5, PODEST_Z)
    for s in U['sale']:
        x0, x1, y0, y1 = s['rect']
        ile = {'hala': 3, 'kaplica': 2, 'grobowiec': 1, 'ossuarium': 2}[s['rodzaj']]
        kand = [((x0 + x1) / 2, y0 + 0.8), ((x0 + x1) / 2, y1 - 0.8), (x0 + 0.8, (y0 + y1) / 2), (x1 - 0.8, (y0 + y1) / 2),
                (x0 + 0.8, y0 + 2.0), (x1 - 0.8, y1 - 2.0), (x0 + 2.0, y1 - 0.8), (x1 - 2.0, y0 + 0.8)]
        n = 0
        for i in rng.permutation(len(kand)):
            if n >= ile:
                break
            n += dodaj(*kand[i])
    # korytarze: najdalszy od światła punkt dostaje pochodnię, aż wszystko jest bliżej niż CIEMNO_MAX
    # (półmrok między pochodniami zostaje: światło nierówne, ale bez czarnych odcinków)
    jj, ii = np.nonzero((P.typ > 0) & P.korytarz)
    jj, ii = jj[::4], ii[::4]
    cx, cy = -P.H + (ii + 0.5) * CELL, -P.H + (jj + 0.5) * CELL
    zle = np.zeros(len(cx), bool)
    while len(out) < POCHODNIE_MAX and len(cx):
        zr = np.array([(q[0], q[1]) for q in out] + [(q[0], q[1]) for q in opis['swiece']])
        d = np.min(np.hypot(cx[:, None] - zr[None, :, 0], cy[:, None] - zr[None, :, 1]), axis=1)
        d[zle] = 0
        k = int(np.argmax(d))
        if d[k] <= CIEMNO_MAX:
            break
        if not dodaj(cx[k], cy[k]):
            zle[np.hypot(cx - cx[k], cy - cy[k]) < 2.0] = True
    opis['pochodnie'] = out[:POCHODNIE_MAX]


# ================================================================ 3. siatka
def _odl(a):
    m_ = a.shape[1]
    idx = np.arange(m_)[None, :]
    lewo = np.maximum.accumulate(np.where(~a, idx, -10 ** 6), axis=1)
    prawo = np.minimum.accumulate(np.where(~a, idx, 10 ** 6)[:, ::-1], axis=1)[:, ::-1]
    return np.minimum(idx - lewo, prawo - idx)


def strop(P):
    """wysokość sklepienia w wierzchołkach siatki (n+1, n+1): poziom posadzki + profil od odległości od ściany"""
    op = P.typ > 0
    B = np.pad(np.where(op, P.baza, -np.inf), 1, constant_values=-np.inf)
    bv = np.maximum.reduce([B[:-1, :-1], B[:-1, 1:], B[1:, :-1], B[1:, 1:]])
    L = np.pad(np.where(op, P.lvl, -np.inf), 1, constant_values=-np.inf)
    zf = np.maximum.reduce([L[:-1, :-1], L[:-1, 1:], L[1:, :-1], L[1:, 1:]])
    bv[~np.isfinite(bv)] = 0.0
    zf[~np.isfinite(zf)] = 0.0
    bv = np.maximum(bv, zf)
    # odległość od ściany z obrysu uproszczonego (test 2: sufit „za bardzo pofałdowany”): pilastry korytarzy i ścięte
    # narożniki jak otwarte (sklepienie gładkie, pilaster i skos dochodzą do niego), nisze jak skała (płaski strop
    # niszy na wysokości ściany, bez wgniecenia sklepienia nad wylotem); filary hal zostają (sklepienia krzyżowe)
    maska = (op | P.pilaster | P.fazka) & ~P.nisza
    opp = np.pad(maska, 1, constant_values=False)
    wewn = opp[:-1, :-1] & opp[:-1, 1:] & opp[1:, :-1] & opp[1:, 1:]
    d = np.minimum(_odl(wewn), _odl(wewn.T).T) * CELL
    Cp = np.pad(np.where(op, P.cap, np.inf), 1, constant_values=np.inf)
    capv = np.minimum.reduce([Cp[:-1, :-1], Cp[:-1, 1:], Cp[1:, :-1], Cp[1:, 1:]])
    zc = bv + np.minimum(np.interp(d, PROF_D, PROF_Z), capv)
    # skrzyżowania i rotunda: ostre krawędzie „piramidy” z odległości wygładzone w kopułę (test 2: za dużo fałd);
    # brzegi (ściana, d = 0) stoją, wygładzane tylko wierzchołki w środku kopuły
    Kp = np.pad(P.kopula, 1, constant_values=False)
    w_kop = Kp[:-1, :-1] & Kp[:-1, 1:] & Kp[1:, :-1] & Kp[1:, 1:] & wewn
    if w_kop.any():
        for _ in range(12):
            sr = zc.copy()
            sr[1:-1, 1:-1] = (zc[:-2, 1:-1] + zc[2:, 1:-1] + zc[1:-1, :-2] + zc[1:-1, 2:]) / 4
            zc = np.where(w_kop, np.maximum(sr, zc - 0.6), zc)
    return np.maximum(zc, zf + 2.4)


def siatka(P):
    """Plan -> V, F, tex, uv, zc (strop w wierzchołkach)"""
    n, X0 = P.n, -P.H
    op = P.typ > 0
    diag = P.skos > 0
    h00, h10, h01, h11 = KS._rogi(P)
    zc = strop(P)
    V, F, T, UV = [], [], [], []

    def quad(pts, nrm_chce, tex, uvf):
        p = np.array(pts, np.float64)
        nr = np.cross(p[1] - p[0], p[2] - p[0])
        if np.linalg.norm(nr) < 1e-9:
            nr = np.cross(p[2] - p[0], p[3] - p[0])
        if nr @ np.asarray(nrm_chce, np.float64) < 0:
            p = p[::-1]
        uvs = [uvf(q) for q in p]
        b = len(V)
        V.extend(p.tolist())
        for tri in [(0, k, k + 1) for k in range(1, len(p) - 1)]:
            q = p[list(tri)]
            if np.linalg.norm(np.cross(q[1] - q[0], q[2] - q[0])) < 1e-8:
                continue
            F.append((b + tri[0], b + tri[1], b + tri[2]))
            T.append(tex)
            UV.append([uvs[t] for t in tri])

    def uv_poziom(tex):
        sk = SKALA[tex]
        return lambda q: (q[0] / sk, q[1] / sk)
    def uv_nachyl(tex, pts):
        """sklepienie: rzut tekstury według nachylenia (strome części łuku z boku, nie z góry: bez smug)"""
        sk = SKALA[tex]
        p = np.asarray(pts, np.float64)
        nr = np.cross(p[1] - p[0], p[2] - p[0]) + (np.cross(p[2] - p[0], p[3] - p[0]) if len(p) > 3 else 0)
        nr = nr / max(np.linalg.norm(nr), 1e-12)
        if abs(nr[2]) >= 0.6:
            return lambda q: (q[0] / sk, q[1] / sk)
        if abs(nr[0]) >= abs(nr[1]):
            return lambda q: (q[1] / sk, q[2] / sk)
        return lambda q: (q[0] / sk, q[2] / sk)
    # posadzka: płaskie komórki łączone w prostokąty o tej samej płaszczyźnie i teksturze
    tid = P.pod.astype(np.int64)
    Kf, _, _, _ = KS._klucze_rogi(tid, h00, h10, h01, h11, op & ~diag, X0)
    for j0, j1, i0, i1, k in KS._scal(Kf):
        x0, x1, y0, y1 = X0 + i0 * CELL, X0 + i1 * CELL, X0 + j0 * CELL, X0 + j1 * CELL
        z = (h00[j0, i0], h10[j0, i1 - 1], h11[j1 - 1, i1 - 1], h01[j1 - 1, i0])
        t = TEX[tid[j0, i0]]
        quad([(x0, y0, z[0]), (x1, y0, z[1]), (x1, y1, z[2]), (x0, y1, z[3])], (0, 0, 1), t, uv_poziom(t))
    # sklepienie
    tid_s = P.skl.astype(np.int64)
    Kc = KS._klucze(tid_s, zc, op & ~diag, X0)
    for j0, j1, i0, i1, k in KS._scal(Kc):
        x0, x1, y0, y1 = X0 + i0 * CELL, X0 + i1 * CELL, X0 + j0 * CELL, X0 + j1 * CELL
        t = TEX[tid_s[j0, i0]]
        pts = [(x0, y0, zc[j0, i0]), (x1, y0, zc[j0, i1]), (x1, y1, zc[j1, i1]), (x0, y1, zc[j1, i0])]
        quad(pts, (0, 0, -1), t, uv_nachyl(t, pts))
    # komórki ścięte: trójkąt posadzki, trójkąt sklepienia, ściana po przekątnej
    for j, i in zip(*np.nonzero(diag)):
        rog = int(P.skos[j, i])
        x0, x1, y0, y1 = X0 + i * CELL, X0 + (i + 1) * CELL, X0 + j * CELL, X0 + (j + 1) * CELL
        # rogi komórki: (x, y, wysokość posadzki, wierzchołek sklepienia)
        R = {'00': (x0, y0, h00[j, i], zc[j, i]), '10': (x1, y0, h10[j, i], zc[j, i + 1]),
             '01': (x0, y1, h01[j, i], zc[j + 1, i]), '11': (x1, y1, h11[j, i], zc[j + 1, i + 1])}
        skala_r, otw, kon, nrm = {1: ('00', ('10', '11', '01'), ('10', '01'), (1, 1)),
                                  2: ('10', ('00', '11', '01'), ('00', '11'), (-1, 1)),
                                  3: ('11', ('00', '10', '01'), ('10', '01'), (-1, -1)),
                                  4: ('01', ('00', '10', '11'), ('00', '11'), (1, -1))}[rog]
        tp, tsk = TEX[int(P.pod[j, i])], TEX[int(P.skl[j, i])]
        quad([(R[c][0], R[c][1], R[c][2]) for c in otw], (0, 0, 1), tp, uv_poziom(tp))
        pts = [(R[c][0], R[c][1], R[c][3]) for c in otw]
        quad(pts, (0, 0, -1), tsk, uv_nachyl(tsk, pts))
        a, b = R[kon[0]], R[kon[1]]
        tw = TEX[8] if P.nisza[j, i] else TEX[6]
        sk = SKALA[tw]
        kier = (1, -1) if rog in (1, 3) else (1, 1)
        quad([(a[0], a[1], a[2]), (b[0], b[1], b[2]), (b[0], b[1], b[3]), (a[0], a[1], a[3])], (nrm[0], nrm[1], 0), tw,
             lambda q, sk=sk, kier=kier: ((q[0] * kier[0] + q[1] * kier[1]) / 1.41421356 / sk, q[2] / sk))

    def emituj(jedn, pion):
        """jednostki (linia, znak, wzdłuż, lo0, lo1, hi0, hi1, tekstura) posortowane -> ściany scalone w ciągi"""
        k = 0
        while k < len(jedn):
            l, zn, w0, lo0, lo1, hi0, hi1, tex = jedn[k]
            w1 = w0 + 1
            plaska = abs(lo0 - lo1) < 1e-6 and abs(hi0 - hi1) < 1e-6
            k += 1
            while plaska and k < len(jedn):
                l2, zn2, w2, a0, a1, b0, b1, t2 = jedn[k]
                if (l2 != l or zn2 != zn or w2 != w1 or w1 % BLOK == 0 or t2 != tex or abs(a0 - lo0) > 1e-6 or
                        abs(a1 - lo0) > 1e-6 or abs(b0 - hi0) > 1e-6 or abs(b1 - hi0) > 1e-6):
                    break
                w1 = w2 + 1
                k += 1
            c = X0 + l * CELL
            s0, s1 = X0 + w0 * CELL, X0 + w1 * CELL
            if plaska:
                lo1, hi1 = lo0, hi0
            pts = ([(c, s0, lo0), (c, s1, lo1), (c, s1, hi1), (c, s0, hi0)] if pion else
                   [(s0, c, lo0), (s1, c, lo1), (s1, c, hi1), (s0, c, hi0)])
            sk = SKALA[tex]
            quad(pts, (zn, 0, 0) if pion else (0, zn, 0), tex,
                 lambda q, sk=sk: ((q[1] if pion else q[0]) / sk, q[2] / sk))
    for pion in (True, False):
        # ściany: granica skała / posadzka
        Dd = (op[:, 1:] != op[:, :-1]) if pion else (op[1:, :] != op[:-1, :])
        js, is_ = np.nonzero(Dd)
        jedn = []
        for j, i in zip(js.tolist(), is_.tolist()):
            if pion:
                if op[j, i + 1]:
                    oc, rc, zn, b0, b1 = (j, i + 1), (j, i), 1, h00[j, i + 1], h01[j, i + 1]
                else:
                    oc, rc, zn, b0, b1 = (j, i), (j, i + 1), -1, h10[j, i], h11[j, i]
                lin, wz = i + 1, j
                t0, t1 = zc[j, i + 1], zc[j + 1, i + 1]
                if P.skos[oc] in ((1, 4) if oc[1] == i + 1 else (2, 3)):      # bok skały komórki ściętej
                    continue
            else:
                if op[j + 1, i]:
                    oc, rc, zn, b0, b1 = (j + 1, i), (j, i), 1, h00[j + 1, i], h10[j + 1, i]
                else:
                    oc, rc, zn, b0, b1 = (j, i), (j + 1, i), -1, h01[j, i], h11[j, i]
                lin, wz = j + 1, i
                t0, t1 = zc[j + 1, i], zc[j + 1, i + 1]
                if P.skos[oc] in ((1, 2) if oc[0] == j + 1 else (3, 4)):
                    continue
            tex = TEX[7] if P.filar[rc] else (TEX[8] if P.nisza[oc] else TEX[6])
            jedn.append((lin, zn, wz, float(b0), float(b1), float(t0), float(t1), tex))
        jedn.sort(key=lambda u: (u[0], u[1], u[2]))
        emituj(jedn, pion)
        # stopnie: sąsiednie posadzki o różnej wysokości rogów na wspólnej krawędzi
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
            zn = -1 if (a0 + a1) < (b0 + b1) else 1
            tex = TEX[2] if (P.pod[ca] == 2 or P.pod[cb] == 2 or P.grupa[ca] == 3 or P.grupa[cb] == 3) else TEX[6]
            lin, wz = (i + 1, j) if pion else (j + 1, i)
            jedn.append((lin, zn, wz, float(min(a0, b0)), float(min(a1, b1)), float(max(a0, b0)), float(max(a1, b1)),
                         tex))
        jedn.sort(key=lambda u: (u[0], u[1], u[2]))
        emituj(jedn, pion)
    V = np.array(V, np.float64)
    F = np.array(F, np.int64)
    uv = np.array(UV, np.float64)
    _, first, inv = np.unique(np.round(V * 1000).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    V = V[first]
    F = inv.ravel()[F]
    return V, F, T, uv, zc


def nawigacja(P):
    """kwadraty 1 m (2 x 2 komórki posadzki) z wysokością gładkiej rampy (P.baza): schody bez skoków;
    największy spójny kawałek -> (nav_v, nav_f), odcięte m2"""
    from scipy import ndimage
    n, X0 = P.n, -P.H
    m = n // 2
    op = ((P.typ > 0) & (P.skos == 0))[:2 * m, :2 * m].reshape(m, 2, m, 2)
    Q = op.all(axis=(1, 3))
    bz = P.baza[:2 * m, :2 * m].reshape(m, 2, m, 2)
    Q &= (bz.max(axis=(1, 3)) - bz.min(axis=(1, 3))) <= 0.45
    lab, nl = ndimage.label(Q)
    odciete = 0
    if nl > 1:
        ile = np.bincount(lab.ravel())
        ile[0] = 0
        odciete = int(Q.sum() - ile.max())
        Q = lab == ile.argmax()
    qz = bz.mean(axis=(1, 3))
    qj, qi = np.nonzero(Q)
    # wierzchołek siatki (m+1)^2: średnia wysokość przylegających kwadratów
    sz = np.zeros((m + 1, m + 1))
    sn = np.zeros((m + 1, m + 1))
    for dj in (0, 1):
        for di in (0, 1):
            np.add.at(sz, (qj + dj, qi + di), qz[qj, qi])
            np.add.at(sn, (qj + dj, qi + di), 1)
    vid = -np.ones((m + 1, m + 1), np.int64)
    uz = sn > 0
    vid[uz] = np.arange(uz.sum())
    vj, vi = np.nonzero(uz)
    nav_v = np.stack([X0 + vi * 2 * CELL, X0 + vj * 2 * CELL, sz[uz] / sn[uz]], -1)
    v00, v10 = vid[qj, qi], vid[qj, qi + 1]
    v01, v11 = vid[qj + 1, qi], vid[qj + 1, qi + 1]
    nav_f = np.concatenate([np.stack([v00, v10, v11], -1), np.stack([v00, v11, v01], -1)])
    return (nav_v, nav_f), odciete, Q


def sprawdz(P, U, Q, zc):
    """każda sala osiągalna nawigacją; strop nad nawigacją >= 3 m (kamera)"""
    uwagi = []
    m = Q.shape[0]
    for k, s in enumerate(U['sale']):
        sj, si = P.sl(s['rect'])
        qs = Q[sj.start // 2:sj.stop // 2, si.start // 2:si.stop // 2]
        if not qs.any():
            uwagi.append(f'sala {s["nazwa"]} poza nawigacją')
    zq = np.minimum.reduce([zc[:-1:2, :-1:2][:m, :m], zc[2::2, 2::2][:m, :m]]) - \
        P.baza[:2 * m, :2 * m].reshape(m, 2, m, 2).max(axis=(1, 3))
    nisko = Q & (zq < 3.0)
    if nisko.any():
        uwagi.append(f'strop niżej niż 3 m nad nawigacją: {int(nisko.sum())} m2')
    return uwagi


# ================================================================ 4. światło
def lightmapa(P, opis, half, px):
    """lightmapa obszaru (px x px, wiersz 0 = y -half): tło + pochodnie, świece, poświata z wyjścia; zasłanianie
    po planie; skała dostaje wartość najbliższej posadzki (ściany i sklepienie z rzutu z góry)"""
    from scipy import ndimage
    k = np.arange(px)
    wsp = -half + k * (2 * half) / (px - 1)
    X, Y = np.meshgrid(wsp, wsp)
    op = P.typ > 0
    oi = np.clip(((X + P.H) / CELL).astype(int), 0, P.n - 1)
    oj = np.clip(((Y + P.H) / CELL).astype(int), 0, P.n - 1)
    otw = op[oj, oi]
    img = np.zeros((px, px, 3))
    img[:] = SWIATLO_TLO
    zr = [(x + math.cos(a) * 0.4, y + math.sin(a) * 0.4, 'pochodnia') for x, y, z_, a in opis['pochodnie']]
    zr += [(x, y, 'swieca') for x, y, z_ in opis['swiece']]
    zr.append((opis['wyjscie'][0], opis['wyjscie'][1], 'wejscie'))
    for sx, sy, rodz in zr:
        kol, r = ZRODLA[rodz]
        mm = (np.abs(X - sx) <= r) & (np.abs(Y - sy) <= r)
        jj, ii = np.nonzero(mm)
        d = np.hypot(X[jj, ii] - sx, Y[jj, ii] - sy)
        sil = np.clip(1.0 - d / r, 0, 1) ** 2
        t = np.linspace(0.05, 0.95, 16)[:, None]
        px_ = sx + (X[jj, ii][None, :] - sx) * t
        py_ = sy + (Y[jj, ii][None, :] - sy) * t
        ci = np.clip(((px_ + P.H) / CELL).astype(int), 0, P.n - 1)
        cj = np.clip(((py_ + P.H) / CELL).astype(int), 0, P.n - 1)
        wid = op[cj, ci].all(0)
        img[jj, ii] += np.array(kol)[None, :] * (sil * wid)[:, None]
    _, (jn, in_) = ndimage.distance_transform_edt(~otw, return_indices=True)
    img = img[jn, in_]
    img = ndimage.gaussian_filter(img, (0.8, 0.8, 0))
    return np.clip(img, 0, 255)


# ================================================================ budowa
def buduj(ts, cfg, podglad=None):
    """mapy\\<ts>.json z KRYPTA {"ziarno", "rozmiar"} -> pliki obszaru w _obszary\\<ts> (+ plan i podglądy)"""
    import podziemia_mapa as pm
    k = cfg.get('KRYPTA', {})
    U = uklad(int(k.get('ziarno', 1)), k.get('rozmiar', 'M'))
    P, opis = rasteryzuj(U)
    V, F, tex, uv, zc = siatka(P)
    nav, odciete, Q = nawigacja(P)
    uwagi = sprawdz(P, U, Q, zc)
    ustaw_start(P, U, opis, k.get('start'), Q)          # okno „Krypta…”: wybór startu (domyślnie jak dotąd)
    out = os.path.join(HERE, '_obszary', ts)
    os.makedirs(out, exist_ok=True)
    pm.KAWAL = float(max(48.0, math.ceil(2 * P.H / 3 / 16) * 16))
    half = float(math.ceil((np.abs(V[:, :2]).max() + 1.0) / 32.0) * 32.0)
    lm_img = lightmapa(P, opis, half, LM_ROZM)
    off = np.asarray(pm.OFFSET, np.float64)

    def swiat(p):
        return [round(float(p[0] + off[0]), 3), round(float(p[1] + off[1]), 3), round(float(p[2]), 3)]
    lampy = [swiat((x + math.cos(a) * 0.3, y + math.sin(a) * 0.3, z_ + 0.2)) + ['fx_light_fire01']
             for x, y, z_, a in opis['pochodnie']]
    rng = np.random.default_rng(U['ziarno'] * 31 + 7)
    kand = [s['c'] for s in U['sale']] + [q for kor in opis['korytarze'] for q in kor['lam'][1:-1]]
    dzw = [kand[i] for i in rng.permutation(len(kand))[:7]]
    obiekty = []
    for lista in ('sarkofagi', 'oltarze', 'kosci'):
        for x, y, z_, kat, szablon in opis[lista]:
            obiekty.append(swiat((x, y, z_)) + [round(float(kat), 4), szablon])
    for x, y, z_ in opis['swiece']:
        obiekty.append(swiat((x, y, z_)) + [0.0, 'ob_candlesim02'])
    info_extra = {'krypta': {'ziarno': U['ziarno'], 'rozmiar': U['rozmiar']},
                  'lampy': lampy, 'dzwieki': [swiat((x, y, 3.0)) for x, y in dzw],
                  'pochodnie': [swiat(p[:3]) + [round(p[3], 4)] for p in opis['pochodnie']],
                  'obiekty': obiekty,
                  'etykiety': [{'nr': i + 1, 'nazwa': s['nazwa'], 'xy': swiat((s['c'][0], s['c'][1], 0))[:2]}
                               for i, s in enumerate(U['sale'])],
                  'wejscie': swiat(opis['wyjscie'])}
    st = opis['start']
    # ściany biorą lightmapę 0,6 m przed sobą (normalna do wnętrza): przy cienkiej ścianie rzut z góry trafiał
    # w sąsiedni korytarz — światło „zza ściany” i czarne płaty ścian w jasnej sali (test 2)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    pion = np.abs(fn[:, 2]) < 0.5
    nxy = fn[:, :2] / np.maximum(np.linalg.norm(fn[:, :2], axis=1, keepdims=True), 1e-12)
    lm_off = np.where(pion[:, None], nxy * 0.6, 0.0)
    pm.zbuduj(out, ts, V, F, tex, uv=uv, lm=lm_img, entry=st, face=(1.0, 0.0), normalne_w_wezle=True,
              info_extra=info_extra, nav=nav, room=8.0, lm_off=lm_off)
    from PIL import Image
    Image.fromarray(np.flipud(np.clip(lm_img * 2.5, 0, 255)).astype(np.uint8)).save(
        os.path.join(out, f'{ts}_lightmapa.png'))
    np.savez_compressed(os.path.join(out, f'{ts}_plan_mapa.npz'), typ=P.typ, pom=P.sala >= 0, H=P.H, cell=CELL,
                        pod=P.pod, tekstury=np.array(TEX[:4]))      # mapa_obszaru: styl 'krypta'
    import mapa_obszaru
    mapa_obszaru.build(ts)
    plan_png(P, U, opis, os.path.join(out, f'{ts}_plan.png'))
    print(f'krypta {ts}: ziarno {U["ziarno"]} ({U["rozmiar"]}), sal {len(U["sale"])} '
          f'({", ".join(s["nazwa"] for s in U["sale"])}), korytarzy {len(opis["korytarze"])}'
          f'{" (pominięte połączenia " + str(opis["pominiete"]) + ")" if opis["pominiete"] else ""}, '
          f'nisz {len(opis["nisze"])}, odnóg {len(opis["odnogi"])}, pochodni {len(opis["pochodnie"])}, '
          f'obiektów {len(obiekty)}; siatka {len(F)} trójkątów, nawigacja {len(nav[1])} trójkątów, '
          f'odcięte {odciete} m2')
    for u in uwagi:
        print('UWAGA:', u)
    if podglad:
        podglady(V, F, tex, uv, U, opis, podglad)
    return U, P, opis


def podglady(V, F, tex, uv, U, opis, path):
    import kanaly as K
    st = opis['start']
    K.render(V, F, tex, uv, path, kamera=(st[0] - 1.5, st[1] + 0.8, 2.3), cel=(st[0] + 20.0, st[1] - 1.0, 2.5))
    w = U['wej']
    K.render(V, F, tex, uv, path.replace('.png', '_schody.png'), kamera=(w['x_dol'] + 5.0, w['y'] - 1.0, 2.0),
             cel=(w['x_podest'], w['y'], PODEST_Z + 2.0))
    for rodz in ('hala', 'kaplica', 'ossuarium', 'grobowiec'):
        s = next((q for q in U['sale'] if q['rodzaj'] == rodz), None)
        if s:
            x0, x1, y0, y1 = s['rect']
            K.render(V, F, tex, uv, path.replace('.png', f'_{rodz}.png'),
                     kamera=(x0 + 0.22 * (x1 - x0), y0 + 0.22 * (y1 - y0), 2.2), cel=(x1, y1, 3.0))
    kor = next((k for k in opis['korytarze'] if len(k['lam']) > 2), None)
    if kor:                                           # skrzyżowanie ośmioboczne na zakręcie
        a, b = kor['lam'][0], kor['lam'][1]
        dl = math.hypot(b[0] - a[0], b[1] - a[1])
        t = max(0.0, 1.0 - 9.0 / max(dl, 1e-6))
        K.render(V, F, tex, uv, path.replace('.png', '_skrzyzowanie.png'),
                 kamera=(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, 2.0), cel=(b[0], b[1], 4.5))
    kor = next((k for k in opis['korytarze'] if k['styl'] == 'pilastry'), None)
    if kor:
        a, b = kor['lam'][0], kor['lam'][1]
        K.render(V, F, tex, uv, path.replace('.png', '_pilastry.png'), kamera=(a[0], a[1], 2.0), cel=(b[0], b[1], 3.0))


def plan_png(P, U, opis, path, skala=2):
    from PIL import Image, ImageDraw, ImageFont
    from scipy import ndimage
    op = P.typ > 0
    sciana = ndimage.binary_dilation(op, iterations=2) & ~op
    img = np.zeros((P.n, P.n, 3), np.uint8)
    img[:] = (228, 216, 190)
    img[sciana] = (74, 64, 54)
    img[op] = (170, 162, 148)
    img[op & (P.sala >= 0)] = (190, 178, 150)
    img[op & P.nisza] = (140, 120, 100)
    img[op & (P.pod == 2)] = (150, 120, 90)
    img[op & (P.grupa == 3)] = (205, 190, 140)
    img[P.filar & ~op] = (40, 34, 30)
    jj, ii = np.nonzero(op)
    m = int(6 / CELL)
    j0, j1 = max(0, jj.min() - m), min(P.n, jj.max() + m)
    i0, i1 = max(0, ii.min() - m), min(P.n, ii.max() + m)
    img = img[j0:j1, i0:i1]
    im = Image.fromarray(np.flipud(img)).resize((img.shape[1] * skala, img.shape[0] * skala), Image.NEAREST)
    pw = 360
    full = Image.new('RGB', (im.width + pw, max(im.height, 520)), (228, 216, 190))
    full.paste(im, (0, 0))
    dr = ImageDraw.Draw(full)
    try:
        font = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 15)
        fontb = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 22)
    except Exception:
        font = fontb = ImageFont.load_default()

    def px(x, y):
        return ((x + P.H) / CELL - i0) * skala, (j1 - (y + P.H) / CELL) * skala
    for x, y, z_, a in opis['pochodnie']:
        cx, cy = px(x, y)
        dr.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill=(240, 150, 40))
    for nr, s in enumerate(U['sale'], 1):
        cx, cy = px(*s['c'])
        dr.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), fill=(250, 245, 230), outline=(40, 30, 20), width=2)
        dr.text((cx, cy), str(nr), fill=(20, 15, 10), font=font, anchor='mm')
    cx, cy = px(*opis['start'][:2])
    dr.polygon([(cx + 10, cy), (cx - 6, cy - 7), (cx - 6, cy + 7)], fill=(170, 30, 30))
    x0 = im.width + 16
    dr.text((x0, 16), 'Krypta', fill=(30, 20, 10), font=fontb)
    dr.text((x0, 46), f'ziarno {U["ziarno"]}, rozmiar {U["rozmiar"]}', fill=(60, 50, 40), font=font)
    for nr, s in enumerate(U['sale'], 1):
        dr.text((x0, 76 + 20 * (nr - 1)), f'{nr:2d}  {s["nazwa"]}', fill=(30, 20, 10), font=font)
    yl = 76 + 20 * len(U['sale']) + 20
    for kol, opis_k in (((170, 162, 148), 'korytarz'), ((190, 178, 150), 'sala'), ((205, 190, 140), 'podwyższenie'),
                        ((140, 120, 100), 'nisza grobowa'), ((150, 120, 90), 'schody do wyjścia'),
                        ((40, 34, 30), 'filar / pilaster'), ((240, 150, 40), 'pochodnia'), ((170, 30, 30), 'start')):
        dr.rectangle((x0, yl, x0 + 24, yl + 14), fill=kol)
        dr.text((x0 + 32, yl), opis_k, fill=(30, 20, 10), font=font)
        yl += 22
    x1, y1 = 20, full.height - 24
    dr.rectangle((x1, y1, x1 + 20 / CELL * skala, y1 + 6), fill=(30, 20, 10))
    dr.text((x1, y1 - 18), '20 m', fill=(30, 20, 10), font=font)
    full.save(path)
    return path


def zbuduj_modul(ts, cfg):
    """osobny moduł <MODUL>.adv z samą kryptą (start u stóp schodów)"""
    import kanaly as K
    K._uruchom([os.path.join(HERE, 'modul', 'budowa_modulu.py'), '--config', ts, '--nazwa', cfg['MODUL']])
    K._uruchom([os.path.join(HERE, 'modul', 'krypty_obszar.py'), '--config', ts])
    sys.path.insert(0, os.path.join(HERE, 'kreator_obszarow'))
    import napraw_modul
    from sciezki import MODULY
    napraw_modul.napraw(os.path.join(MODULY, cfg['MODUL'] + '.adv'), kopia=False)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--config')
    ap.add_argument('--podglad')
    ap.add_argument('--modul', action='store_true')
    ap.add_argument('--ziarno', type=int)
    ap.add_argument('--rozmiar', default='M')
    ap.add_argument('--plan')
    a = ap.parse_args()
    if a.config:
        c = json.load(open(os.path.join(HERE, 'mapy', a.config + '.json'), encoding='utf-8-sig'))
        buduj(c['TILESET'], c, a.podglad)
        if a.modul:
            zbuduj_modul(c['TILESET'], c)
    else:
        U = uklad(a.ziarno, a.rozmiar)
        P, opis = rasteryzuj(U)
        plan_png(P, U, opis, a.plan)
        print(f'sal {len(U["sale"])}, korytarzy {len(opis["korytarze"])}, pominięte {opis["pominiete"]}')
