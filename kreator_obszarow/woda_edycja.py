# -*- coding: utf-8 -*-
r"""Edytor wody w kreatorze obszarów (etap 2, 2026-11-23): dane narzędzia „Woda” w okno.py.

Elementy wody z WODA (format w woda.py):
  * rzeka / strumień = wpis w WODA "rzeki" (albo stary pojedynczy "strumien"; przy pierwszej zmianie zamienia się
    na wpis w "rzeki" o tym samym id, a jego okrągłe jezioro na wpis w "zbiorniki")
  * jezioro / staw / rozlewisko = wpis w WODA "zbiorniki" (obrys = punkty, przez które idzie gładki brzeg)
Uchwyty rzeki: "kontrolne": [[x, y, szerokość, kierunek|null], ...] (kierunek = stopnie od +x; null = sam z
sąsiednich punktów). Z nich liczone są "pkt" (co KROK m) i "szerokosci", które czyta woda.py (klucz "kontrolne"
woda.py pomija). Rzeki bez "kontrolne" (z generatora, wpisane ręcznie) dostają uchwyty z uproszczonej linii.
Końce: koniec rzeki w innej wodzie = "do", początek w innej wodzie = "z" (bez pętli); koniec na brzegu mapy =
rzeka wypływa z mapy, początek na brzegu = wpływa pełną szerokością."""
import math
import numpy as np

import generator as gen

KROK = 2.5                     # m: co ile zapisywać punkty rzeki
DOMYSLNE = {                   # rodzaj z okna -> (typ, ustawienia nowego elementu)
    'Rzeka': ('rzeka', {'szerokosc': 6.0, 'glebokosc': 1.2, 'nurt': 'wolny'}),
    'Strumień': ('rzeka', {'szerokosc': 2.5, 'glebokosc': 0.45, 'nurt': 'szybki'}),
    'Jezioro': ('zbiornik', {'rodzaj': 'jezioro'}),
    'Staw': ('zbiornik', {'rodzaj': 'staw'}),
    'Rozlewisko': ('zbiornik', {'rodzaj': 'rozlewisko'}),
}
NAZWY_ZB = {'jezioro': 'Jezioro', 'staw': 'Staw', 'rozlewisko': 'Rozlewisko'}
STARE_KLUCZE = ('szerokosc', 'szerokosci', 'poczatek', 'koniec', 'most', 'wodospad', 'tekstura', 'tekstura_px',
                'kontrolne')
KRAWEDZ = 2.0                  # m od brzegu mapy: koniec / początek „na brzegu” (woda.Woda: half - 2)
PRZYCIAG = 3.0                 # m: punkt końcowy tak blisko brzegu mapy przyciąga się do niego


# ---------------------------------------------------------------------------------------------- geometria
def krzywa(K, krok=KROK):
    """uchwyty [[x, y, w, kierunek|None], ...] -> (punkty (k, 2), szerokości (k,)) co ~krok m, z oboma końcami.
    Krzywa Hermite'a przez uchwyty; styczne jak w Catmull-Rom, chyba że uchwyt ma własny kierunek"""
    P = np.array([[k[0], k[1]] for k in K], float)
    W = np.array([float(k[2]) for k in K])
    if len(P) < 2:
        return P, W
    M = styczne(K)
    pts, ws = [], []
    for i in range(len(P) - 1):
        m = max(4, int(np.hypot(*(P[i + 1] - P[i])) / 0.25))
        t = np.linspace(0, 1, m, endpoint=False)[:, None]
        t2, t3 = t * t, t * t * t
        pts.append((2 * t3 - 3 * t2 + 1) * P[i] + (t3 - 2 * t2 + t) * M[i] + (-2 * t3 + 3 * t2) * P[i + 1]
                   + (t3 - t2) * M[i + 1])
        s_ = t[:, 0] * t[:, 0] * (3 - 2 * t[:, 0])
        ws.append(W[i] + (W[i + 1] - W[i]) * s_)
    pts.append(P[-1][None])
    ws.append(W[-1:])
    Q, Wq = np.vstack(pts), np.concatenate(ws)
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(Q, axis=0).T))])
    si = np.linspace(0, s[-1], max(2, int(round(s[-1] / krok)) + 1))
    return np.stack([np.interp(si, s, Q[:, 0]), np.interp(si, s, Q[:, 1])], -1), np.interp(si, s, Wq)


def styczne(K):
    """styczne krzywej w uchwytach (wektory, m)"""
    P = np.array([[k[0], k[1]] for k in K], float)
    M = np.zeros_like(P)
    if len(P) < 2:
        return M
    M[0], M[-1] = P[1] - P[0], P[-1] - P[-2]
    if len(P) > 2:
        M[1:-1] = (P[2:] - P[:-2]) / 2
    for i, k in enumerate(K):
        if len(k) > 3 and k[3] is not None:
            a = math.radians(float(k[3]))
            M[i] = max(float(np.hypot(*M[i])), 1.0) * np.array([math.cos(a), math.sin(a)])
    return M


def uprosc(P, tol):
    """Douglas-Peucker: indeksy punktów linii, które zostają"""
    P = np.asarray(P, float)
    keep = np.zeros(len(P), bool)
    keep[0] = keep[-1] = True
    stos = [(0, len(P) - 1)]
    while stos:
        a, b = stos.pop()
        if b - a < 2:
            continue
        ab = P[b] - P[a]
        L = float(np.hypot(*ab)) or 1e-9
        d = np.abs(ab[0] * (P[a + 1:b, 1] - P[a, 1]) - ab[1] * (P[a + 1:b, 0] - P[a, 0])) / L
        k = int(np.argmax(d))
        if d[k] > tol:
            keep[a + 1 + k] = True
            stos += [(a, a + 1 + k), (a + 1 + k, b)]
    return np.nonzero(keep)[0]


def odl_od_linii(Q, P):
    """odległości punktów Q (n, 2) od łamanej P -> (odległość, indeks odcinka, t na odcinku)"""
    Q = np.atleast_2d(np.asarray(Q, float))
    best = np.full(len(Q), np.inf)
    seg = np.zeros(len(Q), int)
    tt = np.zeros(len(Q))
    for i, (a, b) in enumerate(zip(P[:-1], P[1:])):
        ab = b - a
        t = np.clip(((Q - a) @ ab) / max(float(ab @ ab), 1e-9), 0, 1)
        d = np.hypot(*(Q - (a + t[:, None] * ab)).T)
        lep = d < best
        best = np.where(lep, d, best)
        seg = np.where(lep, i, seg)
        tt = np.where(lep, t, tt)
    return best, seg, tt


def w_wielokacie(Q, poly):
    """punkty Q w wielokącie (parzystość przecięć)"""
    Q = np.atleast_2d(np.asarray(Q, float))
    p = np.asarray(poly, float)
    x, y = Q[:, 0], Q[:, 1]
    wyn = np.zeros(len(Q), bool)
    for (x0, y0), (x1, y1) in zip(p, np.roll(p, -1, 0)):
        if y0 == y1:
            continue
        c = ((y0 > y) != (y1 > y)) & (x < x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        wyn ^= c
    return wyn


# ---------------------------------------------------------------------------------------------- elementy
def lista(W):
    """elementy wody do edycji: dict(typ 'rzeka' | 'zbiornik' | 'stare_jezioro', id, nazwa, d, stara)"""
    out = []
    if not W:
        return out
    for z in W.get('zbiorniki') or []:
        out.append({'typ': 'zbiornik', 'id': str(z.get('id')), 'nazwa': nazwa_zb(z), 'd': z, 'stara': False})
    if W.get('strumien'):
        out.append({'typ': 'rzeka', 'id': str(W.get('id', 'rzeka')), 'nazwa': 'Rzeka (z generatora)', 'd': W,
                    'stara': True})
    if W.get('jezioro'):
        out.append({'typ': 'stare_jezioro', 'id': '__jezioro__', 'nazwa': 'Jezioro rzeki', 'd': W['jezioro'],
                    'stara': True})
    for r in W.get('rzeki') or []:
        out.append({'typ': 'rzeka', 'id': str(r.get('id')), 'nazwa': nazwa_rz(r), 'd': r, 'stara': False})
    return out


def znajdz(W, eid):
    return next((e for e in lista(W) if e['id'] == eid), None)


def nazwa_rz(r):
    rid = str(r.get('id', ''))
    return ('Strumień ' if float(np.mean(szerokosci_kontrolne(r))) < 3.5 else 'Rzeka ') + rid


def nazwa_zb(z):
    return f'{NAZWY_ZB.get(z.get("rodzaj"), "Zbiornik")} {z.get("id", "")}'


def szerokosci_kontrolne(r):
    if r.get('kontrolne'):
        return [k[2] for k in r['kontrolne']]
    return list(r.get('szerokosci') or r.get('szerokosc') or [4.0])


def nowe_id(W, przedrostek):
    zajete = {e['id'] for e in lista(W)}
    n = 1
    while f'{przedrostek}{n}' in zajete:
        n += 1
    return f'{przedrostek}{n}'


def punkty_rzeki(d):
    return d.get('pkt') if 'pkt' in d else d.get('strumien')


def uchwyty(e, cache=None):
    """uchwyty elementu: rzeka -> [[x, y, w, kierunek|None]], zbiornik -> [[x, y]], stare jezioro -> [środek]"""
    d = e['d']
    if e['typ'] == 'zbiornik':
        return [list(p) for p in d['obrys']]
    if e['typ'] == 'stare_jezioro':
        return [list(d['srodek'])]
    if d.get('kontrolne'):
        return [list(k) + [None] * (4 - len(k)) for k in d['kontrolne']]
    pts = np.asarray(punkty_rzeki(d), float)
    klucz = (e['id'], len(pts), tuple(pts[0]), tuple(pts[-1]))
    if cache is not None and klucz in cache:
        return [list(k) for k in cache[klucz]]
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
    if d.get('szerokosci'):
        w = np.asarray(d['szerokosci'], float)
        w = np.interp(s / max(s[-1], 1e-9), np.linspace(0, 1, len(w)), w) if len(w) != len(pts) else w
    else:
        w0, w1 = d.get('szerokosc', [2.5, 4.5])
        w = w0 + (w1 - w0) * s / max(s[-1], 1e-9)
    idx = np.arange(len(pts)) if len(pts) <= 16 else uprosc(pts, 0.75)
    K = [[round(float(pts[i, 0]), 2), round(float(pts[i, 1]), 2), round(float(w[i]), 2), None] for i in idx]
    if cache is not None:
        cache[klucz] = K
    return [list(k) for k in K]


# ---------------------------------------------------------------------------------------------- zapis
def na_nowy_format(W):
    """stary pojedynczy "strumien" (+ jego okrągłe "jezioro") -> wpis w "rzeki" (+ "zbiorniki"), to samo id"""
    if not W.get('strumien') and not W.get('jezioro'):
        return
    rid = str(W.pop('id', 'rzeka'))
    r = {'id': rid}
    for k in ('glebokosc', 'spadek', 'nurt', 'brzeg'):        # wspólne: zostają też domyślnymi dla innych rzek
        if k in W:
            r[k] = W[k]
    for k in STARE_KLUCZE:
        if k in W:
            r[k] = W.pop(k)
    j = W.pop('jezioro', None)
    if j:
        zid = nowe_id(W, 'jezioro')
        a = np.linspace(0, 2 * np.pi, 12, endpoint=False)
        R = float(j['promien'])
        W.setdefault('zbiorniki', []).append({
            'id': zid, 'rodzaj': j.get('rodzaj', 'jezioro'), 'glebokosc': float(j.get('glebokosc', 1.6)),
            'poziom': j.get('poziom'),
            'obrys': [[round(j['srodek'][0] + R * math.cos(t), 2), round(j['srodek'][1] + R * math.sin(t), 2)]
                      for t in a]})
        r['do'] = zid
        r.pop('koniec', None)
    st = W.pop('strumien', None)
    if st:
        r['pkt'] = st
        W.setdefault('rzeki', []).insert(0, r)
    return rid


def zapisz_rzeke(W, r, K, half):
    """uchwyty -> "kontrolne", "pkt", "szerokosci" + początek / koniec z położenia końców"""
    K = [[round(float(k[0]), 2), round(float(k[1]), 2), round(float(np.clip(k[2], 0.8, 60.0)), 2),
          None if k[3] is None else round(float(k[3]) % 360, 1)] for k in K]
    lim = half - 0.5
    for i in (0, -1):                                         # blisko brzegu mapy -> na brzeg
        x, y = K[i][0], K[i][1]
        if abs(x) > half - PRZYCIAG:
            K[i][0] = math.copysign(lim, x)
        if abs(y) > half - PRZYCIAG:
            K[i][1] = math.copysign(lim, y)
        K[i][0], K[i][1] = float(np.clip(K[i][0], -lim, lim)), float(np.clip(K[i][1], -lim, lim))
    P, w = krzywa(K)
    P = np.clip(P, -lim, lim)
    r['kontrolne'] = K
    r['pkt'] = np.round(P, 2).tolist()
    r['szerokosci'] = np.round(w, 2).tolist()
    r.pop('szerokosc', None)
    na_brzegu = lambda p: max(abs(p[0]), abs(p[1])) >= half - KRAWEDZ
    if not r.get('z') and na_brzegu(K[0]):
        r['poczatek'] = 'krawedz'
    elif not r.get('z'):
        r.pop('poczatek', None)
    r.pop('koniec', None)                                     # woda.Woda: na brzegu mapy wypływa, w środku = sadzawka
    if r.get('tekstura') == 'wzdluz' and not r.get('do') and not na_brzegu(K[-1]):
        r.pop('tekstura', None)                               # „wzdłuż” nie działa z sadzawką na końcu


def nowa_rzeka(W, K, rodzaj, half, ustawienia=None):
    typ, dom = DOMYSLNE[rodzaj]
    dom = dict(dom, **(ustawienia or {}))
    r = {'id': nowe_id(W, 'strumien' if rodzaj == 'Strumień' else 'rzeka'), 'glebokosc': dom['glebokosc'],
         'nurt': dom['nurt']}
    W.setdefault('rzeki', []).append(r)
    zapisz_rzeke(W, r, K, half)
    return r


def nowy_zbiornik(W, pts, rodzaj):
    r = DOMYSLNE[rodzaj][1]['rodzaj']
    z = {'id': nowe_id(W, r), 'rodzaj': r, 'obrys': [[round(float(x), 2), round(float(y), 2)] for x, y in pts]}
    W.setdefault('zbiorniki', []).append(z)
    return z


def usun(W, e):
    """usuwa element; rzeki, które do niego wpadały / z niego wypływały, tracą to połączenie -> ich nazwy"""
    if e['typ'] == 'rzeka' and e['stara']:
        W.pop('strumien', None)
        for k in STARE_KLUCZE + ('id',):
            W.pop(k, None)
    elif e['typ'] == 'stare_jezioro':
        W.pop('jezioro', None)
    elif e['typ'] == 'rzeka':
        W['rzeki'] = [r for r in W.get('rzeki') or [] if r is not e['d']]
    else:
        W['zbiorniki'] = [z for z in W.get('zbiorniki') or [] if z is not e['d']]
    for k in ('rzeki', 'zbiorniki'):
        if k in W and not W[k]:
            del W[k]
    odlaczone = []
    for r in W.get('rzeki') or []:
        for k in ('do', 'z'):
            if r.get(k) == e['id']:
                r.pop(k)
                odlaczone.append(nazwa_rz(r))
    return odlaczone


# ---------------------------------------------------------------------------------------------- łączenie
def zalezy(W, a, b):
    """czy woda a zależy (przez "do" / "z", także pośrednio) od wody b"""
    rz = {str(r.get('id')): r for r in W.get('rzeki') or []}
    stos, byly = [a], set()
    while stos:
        x = stos.pop()
        if x == b:
            return True
        if x in byly or x not in rz:
            continue
        byly.add(x)
        stos += [rz[x][k] for k in ('do', 'z') if rz[x].get(k)]
    return False


def woda_w_punkcie(W, x, y, tol=1.5, pomin=None):
    """woda pod punktem: (element, punkt przyciągnięcia) albo (None, None). Rzeka: najbliższy punkt jej osi;
    zbiornik: punkt w obrysie (wewnątrz zostaje, tuż za brzegiem - przesunięty do środka)"""
    q = np.array([[x, y]], float)
    best = (None, None, np.inf)
    for e in lista(W):
        if e['id'] == pomin or e['typ'] == 'stare_jezioro':
            continue
        if e['typ'] == 'zbiornik':
            ob = gen.obrys_zbiornika(e['d'])
            d, seg, t = odl_od_linii(q, np.vstack([ob, ob[:1]]))
            wew = w_wielokacie(q, ob)[0]
            if wew or d[0] < tol:
                if wew and d[0] >= 1.5:
                    p = q[0]
                else:                                         # do środka, 1,5 m za linię brzegu
                    c = ob.mean(0)
                    p = q[0]
                    for _ in range(40):
                        p = p + (c - p) / max(float(np.hypot(*(c - p))), 1e-6) * 0.5
                        if w_wielokacie(p[None], ob)[0] and odl_od_linii(p[None], ob)[0][0] >= 1.5:
                            break
                dd = -1.0 if wew else d[0]
                if dd < best[2]:
                    best = (e, p, dd)
        else:
            P, w = gen.krzywa_rzeki(e['d'])
            d, seg, t = odl_od_linii(q, P)
            hw = float(w[seg[0]]) / 2
            if d[0] < hw + tol and d[0] - hw < best[2]:
                a, b = P[seg[0]], P[seg[0] + 1]
                best = (e, a + t[0] * (b - a), d[0] - hw)
    return (best[0], None if best[1] is None else [round(float(best[1][0]), 2), round(float(best[1][1]), 2)])


def w_wodzie(e, x, y):
    """czy punkt leży w wodzie elementu (rzeka: w jej szerokości, zbiornik: w obrysie)"""
    q = np.array([[x, y]], float)
    if e['typ'] == 'zbiornik':
        return bool(w_wielokacie(q, gen.obrys_zbiornika(e['d']))[0])
    if e['typ'] != 'rzeka':
        return False
    P, w = gen.krzywa_rzeki(e['d'])
    d, seg, _ = odl_od_linii(q, P)
    return bool(d[0] < w[seg[0]] / 2)


def polacz_konce(W, r, half, tol=1.5):
    """koniec rzeki r w innej wodzie -> "do", początek -> "z" (punkt przyciągnięty do niej); bez pętli.
    -> lista komunikatów"""
    K = r['kontrolne']
    rid = str(r['id'])
    msg = []
    for i, klucz in ((-1, 'do'), (0, 'z')):
        cel, p = woda_w_punkcie(W, K[i][0], K[i][1], tol, pomin=rid)
        if cel is not None and zalezy(W, cel['id'], rid):
            msg.append(f'{nazwa_rz(r)}: nie da się połączyć z {cel["nazwa"]} (woda płynęłaby w kółko)')
            cel = None
        if cel is not None:
            if r.get(klucz) != cel['id']:
                msg.append(f'{nazwa_rz(r)} {"wpada do" if klucz == "do" else "wypływa z"}: {cel["nazwa"]}')
            r[klucz] = cel['id']
            K[i][0], K[i][1] = p
        elif r.get(klucz):
            msg.append(f'{nazwa_rz(r)}: rozłączona ({"koniec" if klucz == "do" else "początek"} poza wodą)')
            r.pop(klucz)
    zapisz_rzeke(W, r, K, half)
    return msg


def polacz_wolne_konce(W, half, cache=None):
    """wolny koniec / początek rzeki leży w innej wodzie (np. nowe jezioro narysowane na jej końcu) -> połącz"""
    msg = []
    for r in W.get('rzeki') or []:
        rid = str(r.get('id'))
        e = {'typ': 'rzeka', 'id': rid, 'd': r}
        K = None
        for i, klucz in ((-1, 'do'), (0, 'z')):
            if r.get(klucz):
                continue
            K = K or uchwyty(e, cache)
            cel, _ = woda_w_punkcie(W, K[i][0], K[i][1], 0.0, pomin=rid)
            if cel is not None and not zalezy(W, cel['id'], rid):
                if not r.get('kontrolne'):
                    zapisz_rzeke(W, r, K, half)
                msg += polacz_konce(W, r, half, tol=0.0)
                break
    return msg


def dopasuj_polaczenia(W, half, cache=None):
    """po zmianie kształtu wody: końce rzek połączonych z nią idą za nią (koniec ma leżeć w wodzie "do",
    początek w wodzie "z") -> komunikaty"""
    msg = []
    for r in W.get('rzeki') or []:
        for i, klucz in ((-1, 'do'), (0, 'z')):
            cid = r.get(klucz)
            if not cid:
                continue
            cel = znajdz(W, cid)
            if cel is None:
                r.pop(klucz)
                msg.append(f'{nazwa_rz(r)}: nie ma już wody {cid} — rozłączona')
                continue
            K = uchwyty({'typ': 'rzeka', 'id': str(r['id']), 'd': r}, cache)
            if w_wodzie(cel, K[i][0], K[i][1]):
                continue
            # koniec wyszedł z wody: na najbliższy punkt tej wody
            if cel['typ'] == 'zbiornik':
                ob = gen.obrys_zbiornika(cel['d'])
                d, seg, t = odl_od_linii(np.array([K[i][:2]]), np.vstack([ob, ob[:1]]))
                obz = np.vstack([ob, ob[:1]])
                q = obz[seg[0]] + t[0] * (obz[seg[0] + 1] - obz[seg[0]])
                _, p = woda_w_punkcie(W, q[0], q[1], 0.5, pomin=str(r['id']))
            else:
                P, w = gen.krzywa_rzeki(cel['d'])
                d, seg, t = odl_od_linii(np.array([K[i][:2]]), P)
                q = P[seg[0]] + t[0] * (P[seg[0] + 1] - P[seg[0]])
                p = [round(float(q[0]), 2), round(float(q[1]), 2)]
            if p is None:
                r.pop(klucz)
                msg.append(f'{nazwa_rz(r)}: rozłączona od {cel["nazwa"]}')
                continue
            K[i][0], K[i][1] = p
            zapisz_rzeke(W, r, K, half)
    return msg


def _hermite(P, M, i, t):
    t = np.asarray(t, float)[:, None]
    t2, t3 = t * t, t * t * t
    return ((2 * t3 - 3 * t2 + 1) * P[i] + (t3 - 2 * t2 + t) * M[i] + (-2 * t3 + 3 * t2) * P[i + 1]
            + (t3 - t2) * M[i + 1])


def indeks_wstawienia(e, K, x, y):
    """klik na rzece / przy brzegu zbiornika -> indeks, pod którym wstawić nowy uchwyt"""
    q = np.array([[x, y]], float)
    best, bi = np.inf, 1
    t = np.linspace(0, 1, 32)
    if e['typ'] == 'rzeka':
        P = np.array([[k[0], k[1]] for k in K], float)
        M = styczne(K)
        for i in range(len(K) - 1):
            d = odl_od_linii(q, _hermite(P, M, i, t))[0][0]
            if d < best:
                best, bi = d, i + 1
    else:
        p = np.asarray(K, float)
        n = len(p)
        for i in range(n):
            a, b, c, d_ = p[(i - 1) % n], p[i], p[(i + 1) % n], p[(i + 2) % n]
            tt = t[:, None]
            seg = 0.5 * (2 * b + (c - a) * tt + (2 * a - 5 * b + 4 * c - d_) * tt ** 2 + (3 * b - a - 3 * c + d_) * tt ** 3)
            d = odl_od_linii(q, seg)[0][0]
            if d < best:
                best, bi = d, i + 1
    return bi


def odwroc(r, half):
    """rzeka płynie w drugą stronę: uchwyty od końca, "do" <-> "z", kierunki obrócone"""
    K = [list(k) for k in reversed(r['kontrolne'])]
    for k in K:
        if k[3] is not None:
            k[3] = (k[3] + 180.0) % 360
    do, z = r.pop('do', None), r.pop('z', None)
    if z:
        r['do'] = z
    if do:
        r['z'] = do
    zapisz_rzeke(None, r, K, half)


def drogi_w_zbiornikach(W, drogi):
    """drogi, które wchodzą w jezioro / staw / rozlewisko (tam mostu nie będzie) -> [(droga, zbiornik)]"""
    out = []
    for z in (W or {}).get('zbiorniki') or []:
        ob = gen.obrys_zbiornika(z)
        for d in drogi:
            if w_wielokacie(np.asarray(d['pkt'], float), ob).any():
                out.append((d.get('nazwa', 'droga'), nazwa_zb(z)))
    return out


# ---------------------------------------------------------------------------------------------- drzewa
def wytnij_drzewa(drzewa, W, ids=None, zapas=2.0, krzew=None):
    """drzewa w wodzie (+ zapas m od brzegu; krzewy 1 m) usunięte -> (lista, ile usunięto)"""
    if not drzewa:
        return drzewa, 0
    T = np.array([[t[1], t[2]] for t in drzewa], float)
    zap = np.array([1.0 if krzew and t[0].startswith(krzew) else zapas for t in drzewa])
    usun = np.zeros(len(T), bool)
    for e in lista(W):
        if ids is not None and e['id'] not in ids or e['typ'] == 'stare_jezioro':
            continue
        if e['typ'] == 'zbiornik':
            ob = gen.obrys_zbiornika(e['d'])
            lo, hi = ob.min(0) - 3, ob.max(0) + 3
            blisko = np.all((T >= lo) & (T <= hi), 1) & ~usun
            if blisko.any():
                q = T[blisko]
                d = odl_od_linii(q, np.vstack([ob, ob[:1]]))[0]
                usun[np.nonzero(blisko)[0][w_wielokacie(q, ob) | (d < zap[blisko])]] = True
        else:
            P, w = gen.krzywa_rzeki(e['d'])
            P, w = P[::2], w[::2]
            lo, hi = P.min(0) - w.max(), P.max(0) + w.max()
            blisko = np.all((T >= lo) & (T <= hi), 1) & ~usun
            if blisko.any():
                q = T[blisko]
                d, seg, _ = odl_od_linii(q, P)
                usun[np.nonzero(blisko)[0][d < w[seg] / 2 + zap[blisko]]] = True
    return [t for t, u in zip(drzewa, usun) if not u], int(usun.sum())


# ---------------------------------------------------------------------------------------------- sprawdzenie
def sprawdz(W, H, half, step, ts='zt_xxx'):
    """woda.Woda na bieżącym terenie (bez budowy) -> (linie opisu, błąd albo None)"""
    import woda as wd
    from scipy import ndimage
    n = H.shape[0]

    def hsample(x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        return ndimage.map_coordinates(H, [np.clip((y.ravel() + half) / step, 0, n - 1),
                                           np.clip((x.ravel() + half) / step, 0, n - 1)],
                                       order=1, mode='nearest').reshape(x.shape)
    try:
        w = wd.Woda(W, ts, half, hsample)
    except (AssertionError, ValueError, KeyError) as ex:
        return [], str(ex)
    linie = []
    nazwy = {e['id']: e['nazwa'] for e in lista(W)}
    for c in w.cieki:
        g = hsample(c.P[:, 0], c.P[:, 1])
        k = slice(0, max(1, c.k_shore))
        wykop = float(np.max(g[k] - c.surf[k])) if c.k_shore else 0.0
        nad = float(np.max(c.surf[k] - g[k])) if c.k_shore else 0.0
        t = f'{nazwy.get(c.id, c.id)}: {c.s_mouth:.0f} m, spadek {c.surf[0] - c.L:.1f} m'
        if c.cel is not None:
            t += f' → {nazwy.get(c.cel.id, c.cel.id)}'
        if wykop > 3.0:
            t += f', wąwóz do {wykop:.0f} m'
        if nad > 0.6:
            t += f', wały do {nad:.1f} m'
        linie.append(t)
    for z in w.zbiorniki:
        linie.append(f'{nazwy.get(z.id, z.id)}: {z.area:.0f} m², poziom {z.L:.1f} m, głęb. {z.depth:.2f} m')
    return linie, None
