# -*- coding: utf-8 -*-
r"""Kreator obszarów — etap 2: stemple (budynki, skały, kępy drzew) i linie (płoty, palisady) z modeli gry.

Wszystko trafia do klucza OBIEKTY mapy (ten sam, który zapisuje panel Blendera i czyta
_assety\obiekty_do_modulu.py) z dodatkowym polem 'kreator' ('bud' | 'linia:<id>' | 'skala'), więc kreator wie,
które obiekty są jego. Nawigację pod budynkami i płotami wycina nowa_mapa (OBRYSY_Z_OBIEKTOW, obrys.json modelu),
pod głazami BLOKADY_OKRAGLE.

Katalogi:
  budynki  _eksperyment\budynki_gry\katalog.json (568 budynków z obszarów gry, szablony zb_<id>, bez makiet z tła)
  linie    proste odcinki z budynki_gry\ogrodzenia.py: zb_og01..05 (punkt = początek odcinka, oś +X)
  skały    szablony gry z wyposazenie_gry (ob_caverock07 głaz, ob_stone01-02 kamienie)"""
import json, math, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
if EKS not in __import__('sys').path:
    __import__('sys').path.insert(0, EKS)
import sciezki
BUD = os.path.join(EKS, 'budynki_gry')
Z_GRY = os.path.join(EKS, '_assety', 'z_gry', 'katalog.json')

LINIE_ID = ['og04', 'og01', 'og02', 'og03', 'og05']          # kolejność w oknie (palisada pierwsza)
SKALY = {                                                     # szablon: (nazwa, promień blokady przy skali 1, zakres skali)
    'ob_caverock07': ('Głaz (duży)', 2.3, (0.6, 1.3)),
    'ob_stone01': ('Kamień', 0.0, (1.0, 2.2)),
    'ob_stone02': ('Kamień mały', 0.0, (1.0, 2.0)),
}
WIEJSKIE = {'Podgrodzie', 'Wioska Odmęty', 'Pola', 'Grobla', 'Brzeg jeziora', 'Wyspa Rybitw'}
RODZAJE_DOMOW = {'Dom', 'Chałupa', 'Szopa', 'Drewniana zabudowa'}

_obrysy = {}


def quat(kat_deg):
    a = math.radians(kat_deg) / 2
    return [round(math.cos(a), 5), 0.0, 0.0, round(math.sin(a), 5)]


def kat(q):
    w, x, y, z = q
    return math.degrees(math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))


def obrys(bid):
    """obrys.json budynku / odcinka (id bez zb_): 'obrysy' w układzie modelu, 'drzwi', 'dlugosc' (linie)"""
    if bid not in _obrysy:
        p = sciezki.zasob('budynki_gry', 'gra', bid, 'obrys.json')
        _obrysy[bid] = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None
    return _obrysy[bid]


def budynki():
    """lista budynków do stempla: dict(id, nazwa, rodzaj, obszar, rozmiar, drzwi, miniatura)"""
    p_kat, p_zg = sciezki.zasob('budynki_gry', 'katalog.json'), sciezki.zasob('_assety', 'z_gry', 'katalog.json')
    if not os.path.exists(p_kat):                  # zasoby jeszcze nie przygotowane (zasoby_gry.py)
        return []
    kat_ = json.load(open(p_kat, encoding='utf-8'))
    zg = json.load(open(p_zg, encoding='utf-8')) if os.path.exists(p_zg) else {}
    out = []
    for bid, v in kat_.items():
        if v.get('makieta') or f'zb_{bid}' not in zg:
            continue
        mini = sciezki.zasob('budynki_gry', 'arkusze', v['obszar'], f'{bid}.png')
        out.append(dict(id=bid, nazwa=v['nazwa'], rodzaj=v['rodzaj'], obszar=v['obszar_pl'], rozmiar=v['rozmiar'],
                        drzwi=bool(v.get('z_drzwi')), miniatura=mini if os.path.exists(mini) else None))
    return sorted(out, key=lambda b: (b['obszar'], b['rodzaj'], b['id']))


def linie():
    """[(id, nazwa, dlugosc, wysokosc)] odcinków liniowych"""
    out = []
    for og in LINIE_ID:
        o = obrys(og)
        if o:
            out.append((og, o['nazwa'], float(o['dlugosc']), float(o.get('wysokosc', 2))))
    return out


def wielokaty(ob):
    """wpis OBIEKTY -> lista wielokątów (k, 2) w układzie mapy (obrys modelu przesunięty i obrócony)"""
    sz = ob['szablon']
    if not sz.startswith('zb_'):
        return []
    o = obrys(sz[3:])
    if not o:
        return []
    a = math.radians(kat(ob['quat']))
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    s = float(ob.get('skala', 1.0))
    return [(np.array(p, float) * s) @ R.T + np.array(ob['pos'][:2]) for p in o['obrysy']]


def drzwi_kierunek(bid):
    """kąt (stopnie, układ modelu) od środka budynku do pierwszych otwartych drzwi, None bez drzwi"""
    o = obrys(bid)
    if not o or not o.get('drzwi'):
        return None
    dd = [d for d in o['drzwi'] if 'zamkn' not in d.get('nazwa', '').lower()] or o['drzwi']
    c = o.get('srodek', [0, 0])
    return math.degrees(math.atan2(dd[0]['y'] - c[1], dd[0]['x'] - c[0]))


# ------------------------------------------------------------------ teren pod budynkiem
def maska_wielokatow(polys, X, Y):
    import strefy
    m = np.zeros(X.shape, bool)
    for p in polys:
        m |= strefy.in_poly(X, Y, p.tolist())
    return m


def splaszcz_pod(H, X, Y, step, polys, margines=5.0):
    """teren pod obrysami -> mediana wysokości pod budynkiem, łagodnie do zera na `margines` m; zwraca wysokość"""
    import strefy
    if not polys:
        return None
    allp = np.vstack(polys)
    lo, hi = allp.min(0) - margines - 2, allp.max(0) + margines + 2
    half = -X[0, 0]
    n = H.shape[0]
    c0, c1 = [int(np.clip((v + half) / step, 0, n - 1)) for v in (lo[0], hi[0])]
    r0, r1 = [int(np.clip((v + half) / step, 0, n - 1)) for v in (lo[1], hi[1])]
    sl = (slice(r0, r1 + 1), slice(c0, c1 + 1))
    m = maska_wielokatow(polys, X[sl], Y[sl])
    if not m.any():                                    # mały obiekt między węzłami siatki: środek
        cx, cy = allp.mean(0)
        m = np.hypot(X[sl] - cx, Y[sl] - cy) < step
    cel = float(np.median(H[sl][m]))
    d = strefy.distance(m, step, margines + 2)
    w = 1 - np.clip((d - 0.5) / margines, 0, 1)
    w = w * w * (3 - 2 * w)
    H[sl] += (cel - H[sl]) * w
    return cel


# ------------------------------------------------------------------ odległości
def odl_od_drog(P, drogi):
    """punkty (k, 2) -> (odległość od osi najbliższej drogi minus jej pół szerokości)"""
    P = np.asarray(P, float).reshape(-1, 2)
    best = np.full(len(P), np.inf)
    for d in drogi:
        p = np.asarray(d['pkt'], float)
        hw = float(d['szer']) / 2
        for a, b in zip(p[:-1], p[1:]):
            ab = b - a
            t = np.clip(((P - a) @ ab) / max(ab @ ab, 1e-9), 0, 1)
            best = np.minimum(best, np.hypot(*(P - (a + t[:, None] * ab)).T) - hw)
    return best


def wytnij_drzewa(drzewa, polys=None, punkty=None, promien=0.0):
    """drzewa w obrysach (z zapasem promien) albo w promieniu od punktów -> lista bez nich, liczba usuniętych"""
    import strefy
    if not drzewa:
        return drzewa, 0
    T = np.array([[t[1], t[2]] for t in drzewa])
    zle = np.zeros(len(T), bool)
    for p in polys or []:
        zle |= strefy.in_poly(T[:, 0], T[:, 1], p.tolist())
        if promien:
            for a, b in zip(p, np.roll(p, -1, 0)):
                ab = b - a
                t = np.clip(((T - a) @ ab) / max(ab @ ab, 1e-9), 0, 1)
                zle |= np.hypot(*(T - (a + t[:, None] * ab)).T) < promien
    if punkty is not None and len(punkty):
        P = np.asarray(punkty, float)
        for a, b in zip(P[:-1], P[1:]) if len(P) > 1 else [(P[0], P[0])]:
            ab = b - a
            t = np.clip(((T - a) @ ab) / max(ab @ ab, 1e-9), 0, 1)
            zle |= np.hypot(*(T - (a + t[:, None] * ab)).T) < promien
    return [t for t, z in zip(drzewa, zle) if not z], int(zle.sum())


# ------------------------------------------------------------------ linie
BRAMA = 'br01'                    # brama na drodze przez linię (budynki_gry\ogrodzenia.BRAMY)
Z_BRAMA = ('og04',)               # linie z bramą (brama 6 m pasuje do palisady; niskie płoty dostają przerwę)
SKALA_ODC = (0.8, 1.25)           # dopuszczalne rozciągnięcie odcinka, żeby bok wypełnił się bez zakładek i szpar
POCHYL_MAX = 15.0                 # stopnie: do tylu odcinek pochyla się wzdłuż zbocza, wyżej stoi poziomo
WARIANTY = tuple(round(0.30 + 0.05 * i, 2) for i in range(20))   # warianty długości (budynki_gry\ogrodzenia.py)


def wariant(og, f):
    """najbliższy zbudowany wariant długości odcinka og dla ułamka f przęsła z gry -> (id, f wariantu).
    Warianty zamiast ModelScale (test 2026-11-23 #3): skala zmieniała też wysokość, więc belki sąsiednich boków
    spotykały się na słupku na różnych wysokościach."""
    for fv in sorted(WARIANTY, key=lambda v: abs(v - f)):
        vid = og if abs(fv - 1.0) < 1e-6 else f'{og}_{int(round(fv * 100)):03d}'
        if obrys(vid):
            return vid, fv
    return og, 1.0


def baza(og):
    """og01_085 -> og01"""
    return og.split('_')[0]


def _qmul(a, b):
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return [w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
            w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2]


def quat_pochyl(yaw_deg, pochyl_deg):
    """obrót o yaw wokół z, potem pochylenie: lokalne +x w górę o pochyl (kąt dodatni = koniec x wyżej)"""
    a = math.radians(-pochyl_deg) / 2                  # obrót wokół +y o -kąt podnosi +x
    q = _qmul(quat(yaw_deg), [math.cos(a), 0.0, math.sin(a), 0.0])
    return [round(float(v), 5) for v in q]


def _grubosc(o):
    """pół grubości linii (m) z obrysu odcinka (rozpiętość y), do zakładki w rogach"""
    ys = [p[1] for poly in o.get('obrysy', []) for p in poly]
    return min(0.4, max(0.1, (max(ys) - min(ys)) / 2)) if ys else 0.2


def _przedzialy_drog(a, e, dl, drogi, zapas=0.4):
    """odcinki [s0, s1] boku a + e*s (0..dl), które leżą na drodze (z zapasem)"""
    if not drogi or dl <= 0:
        return []
    s = np.arange(0.0, dl + 1e-6, 0.2)
    na = odl_od_drog(a + np.outer(s, e), drogi) < zapas
    out, start = [], None
    for si, v in zip(s, na):
        if v and start is None:
            start = si
        if not v and start is not None:
            out.append((start, si))
            start = None
    if start is not None:
        out.append((start, dl))
    return out


def _boki(P):
    out, sg = [], 0.0
    for A, B in zip(P[:-1], P[1:]):
        dl = float(np.hypot(*(B - A)))
        if dl >= 0.05:
            out.append((A, (B - A) / dl, dl, sg))
            sg += dl
    return out, sg


def _punkt(boki, s):
    for A, e, dl, s0 in boki:
        if s <= s0 + dl + 1e-9:
            return A + e * max(0.0, s - s0)
    A, e, dl, s0 = boki[-1]
    return A + e * dl


def _przeciecia(boki, drogi):
    """przecięcia linii z drogami wzdłuż całej linii: [[s0, s1]] (stykające się na narożniku scalone)"""
    przec = []
    for A, e, dl, s0 in boki:
        for d0, d1 in _przedzialy_drog(A, e, dl, drogi):
            if przec and abs(przec[-1][1] - (s0 + d0)) < 0.3:
                przec[-1][1] = s0 + d1
            else:
                przec.append([s0 + d0, s0 + d1])
    return przec


def _kierunek_drogi(p, drogi):
    best, kier = np.inf, np.array([1.0, 0.0])
    for d in drogi:
        q = np.asarray(d['pkt'], float)
        for a, b in zip(q[:-1], q[1:]):
            ab = b - a
            t = float(np.clip(((p - a) @ ab) / max(ab @ ab, 1e-9), 0, 1))
            dd = float(np.hypot(*(p - (a + t * ab))))
            if dd < best:
                best, kier = dd, ab / max(float(np.hypot(*ab)), 1e-9)
    return kier


def odcinki_linii(linia, drogi, hsample, zamknieta=False):
    """linia {'id', 'rodzaj': og.., 'punkty'} -> wpisy OBIEKTY.
    Każdy bok wypełniony całą liczbą odcinków jednego wariantu długości (WARIANTY, skala ~1); palisada: w rogach
    zakładka o grubość linii, na zboczu pionowo schodkami (krótsze odcinki); płoty ze słupkami: słupek A na początku
    każdego odcinka, słupek <og>s na końcu biegu, na zboczu pochylenie do 8°. Palisada na drodze: linia skręca lokalnie tak, żeby brama z gry
    (rama + skrzydła-drzwi) stała prostopadle do drogi na własnym prostym kawałku; niskie płoty: przerwa.
    -> (wpisy, liczba bram i przerw)"""
    o = obrys(linia['rodzaj'])
    L = float(o['dlugosc'])
    br = obrys(BRAMA) if linia['rodzaj'] in Z_BRAMA else None
    Lb = float(br['dlugosc']) if br else 0.0
    zb = float(br.get('zapas', 0.4)) if br else 0.0
    slupki = bool(o.get('slupki'))                  # płot ze słupkami: boki dzielą słupek, bez zakładki w rogu
    gr = 0.0 if slupki else _grubosc(o)
    slupek = obrys(linia['rodzaj'] + 's') if slupki else None
    pochyl_max = 8.0 if slupki else POCHYL_MAX      # słupki nie powinny się widocznie przechylać
    zamk = bool(zamknieta or linia.get('zamknieta'))
    P = [np.array(p, float) for p in linia['punkty']]
    out, bramy = [], 0
    tag = f'linia:{linia["id"]}'
    if len(P) < 2:
        return out, 0
    if zamk:                                        # start zamkniętej linii jak najdalej od dróg
        if drogi and len(P) > 2:
            k = int(np.argmax(odl_od_drog(np.array(P), drogi)))
            P = P[k:] + P[:k]
        P = P + [P[0]]
    boki, sg = _boki(P)
    if not boki:
        return out, 0
    przec = _przeciecia(boki, drogi)
    bramy = len(przec)
    zajete_g = []                                   # zajęte przedziały wzdłuż linii (globalnie)
    if br and przec:                                # palisada: wstaw proste kawałki pod bramy
        nowe, bram_pkt = [], []
        s_prev = 0.0
        for g0, g1 in przec:
            c = (g0 + g1) / 2
            C = _punkt(boki, c)
            r = _kierunek_drogi(C, drogi)
            ax = np.array([-r[1], r[0]])
            el = _punkt(boki, min(sg, c + 0.5)) - _punkt(boki, max(0.0, c - 0.5))
            if ax @ el < 0:
                ax = -ax
            eln = el / max(float(np.hypot(*el)), 1e-9)
            Rk = abs(float(ax @ eln)) * (Lb / 2 + zb) + 2.0    # rzut słupa na linię + dojście: bez zygzaka
            a0, a1 = max(s_prev, c - Rk), min(sg, c + Rk)
            nowe.append((s_prev, a0))
            G0, G1 = C - ax * (Lb / 2 + zb), C + ax * (Lb / 2 + zb)
            bram_pkt.append((G0, G1, C - ax * Lb / 2, ax))
            nowe.append(('brama', len(bram_pkt) - 1))
            s_prev = a1
        nowe.append((s_prev, sg))
        P2 = []                                     # nowa linia: oryginał poza przecięciami + proste pod bramy
        for kaw in nowe:
            if kaw[0] == 'brama':
                G0, G1, _, _ = bram_pkt[kaw[1]]
                P2 += [G0, G1]
            else:
                a_, b_ = kaw
                if b_ <= a_:
                    continue
                pts = [_punkt(boki, a_)] + [A for A, e, dl, s0 in boki if a_ < s0 < b_] + [_punkt(boki, b_)]
                P2 += pts
        P2 = [p for i, p in enumerate(P2) if i == 0 or float(np.hypot(*(p - P2[i - 1]))) > 0.05]
        boki, sg = _boki(P2)
        for G0, G1, H0, ax in bram_pkt:             # brama + zajęty kawałek linii pod nią
            ha, hb = float(hsample(*H0)), float(hsample(*(H0 + ax * Lb)))
            out.append({'szablon': f'zb_{BRAMA}', 'nazwa': f'{BRAMA} brama',
                        'pos': [round(float(H0[0]), 3), round(float(H0[1]), 3), round(min(ha, hb) - 0.03, 3)],
                        'quat': quat(math.degrees(math.atan2(ax[1], ax[0]))), 'skala': 1.0, 'kreator': tag,
                        'brama': True})
            for A, e, dl, s0 in boki:               # bok G0 -> G1
                if float(np.hypot(*(A - G0))) < 0.02 and abs(dl - (Lb + 2 * zb)) < 0.05:
                    zajete_g.append((s0, s0 + dl))
    else:
        zajete_g = [(g0, g1) for g0, g1 in przec]   # niskie płoty: przerwa na drodze

    def odcinek(pa, pb, vid, k):
        d = pb - pa
        ln = float(np.hypot(*d))
        ha, hb = float(hsample(pa[0], pa[1])), float(hsample(pb[0], pb[1]))
        yaw = math.degrees(math.atan2(d[1], d[0]))
        kat_z = math.degrees(math.atan2(abs(hb - ha), ln))
        if slupki and kat_z <= pochyl_max:          # płot ze słupkami: pochylony wzdłuż zbocza, słupek zawsze na
            q, z = quat_pochyl(yaw, math.copysign(kat_z, hb - ha)), ha - 0.03   # początku (bez odwracania: test
        else:                                       # 2026-11-23 #3 - odwrócony gubił słupek na łączeniu)
            # palisada (i stromy płot) pionowo, schodkami, najniższy punkt pod odcinkiem w ziemi: pochylona palisada
            # (4 m) przechylała górę o 30-40 cm wzdłuż linii i po niższej stronie bramy wchodziła w jej prześwit
            hmin = min([ha, hb] + [float(hsample(*(pa + d * t))) for t in (0.25, 0.5, 0.75)])
            q, z = quat(yaw), hmin - 0.05
        out.append({'szablon': f'zb_{vid}', 'nazwa': f'{linia["rodzaj"]} {o["nazwa"]}',
                    'pos': [round(float(pa[0]), 3), round(float(pa[1]), 3), round(z, 3)],
                    'quat': q, 'skala': round(float(k), 3), 'kreator': tag})

    def wypelnij(a, e, s0, s1, twardy_poczatek=False, twardy_koniec=False):
        """kawałek s0..s1 boku: n odcinków jednego wariantu długości (skala tylko ~±2,5 %). Luka krótsza niż
        najkrótszy wariant: ten wariant odsunięty od bramy (dawniej 0,8 wyśrodkowane wchodziło w bramę)."""
        dl = s1 - s0
        if dl < 0.15:
            return
        n = max(1, int(round(dl / L)))
        while n > 1 and dl / (n * L) < SKALA_ODC[0]:
            n -= 1
        while dl / (n * L) > SKALA_ODC[1]:
            n += 1
        if not slupki and dl > 0.5:                 # palisada schodkami: na zboczu krótsze odcinki (stopień <= 0,3 m)
            ss = np.linspace(s0, s1, max(3, int(dl / 0.5) + 1))
            hh = np.array([float(hsample(*(a + e * t))) for t in ss])
            spad = float(np.abs(np.diff(hh)).max() / (ss[1] - ss[0]))
            n_min = int(math.ceil(dl * spad / 0.3))
            n = max(n, min(n_min, int(dl / (WARIANTY[0] * L))))
        f = dl / (n * L)
        vid, fv = wariant(linia['rodzaj'], f)
        k = f / fv if 0.94 <= f / fv <= 1.06 else 1.0   # poza tym zakresem: luka krótsza niż najkrótszy wariant
        dk = fv * k * L                             # długość jednego odcinka
        if n * dk > dl + 1e-3:                      # najkrótszy wariant dłuższy niż luka
            if twardy_poczatek and not twardy_koniec:
                pass                                # od bramy w stronę sąsiada
            elif twardy_koniec and not twardy_poczatek:
                s0 = s1 - n * dk
            else:
                s0 = s0 + (dl - n * dk) / 2
        for j in range(n):
            pa = a + e * (s0 + j * dk)
            odcinek(pa, pa + e * dk, vid, k)
        if slupek is not None:                      # słupek zamykający bieg (kolejny bieg / róg ma swój słupek A)
            pk = a + e * (s0 + n * dk)
            konce.append((pk, e))

    konce = []
    for bi, (A, e, dl, s0) in enumerate(boki):
        przed = gr if (bi > 0 or zamk) else 0.0     # zakładka w rogach (nie na wolnych końcach linii)
        po = gr if (bi < len(boki) - 1 or zamk) else 0.0
        zaj = sorted((max(z0 - s0, -przed), min(z1 - s0, dl + po)) for z0, z1 in zajete_g
                     if z1 > s0 - przed and z0 < s0 + dl + po)
        if any(z0 <= -przed + 0.01 and z1 >= dl + po - 0.01 for z0, z1 in zaj):
            continue                                # bok w całości zajęty (brama)
        for z0, z1 in zaj:                          # obok bramy bez zakładki (słup ramy domyka)
            if abs(z1 - dl - po) < 0.02 or z1 >= dl:
                po = 0.0
            if z0 <= 0.0:
                przed = 0.0
        a = A - e * przed
        wolne, s, tw = [], 0.0, False
        for z0, z1 in zaj:
            z0, z1 = z0 + przed, z1 + przed
            if z0 > s:
                wolne.append((s, z0, tw, True))
            s, tw = max(s, z1), True
        wolne.append((s, dl + przed + po, tw, False))
        for w0, w1, t0, t1 in wolne:
            if w1 > w0:
                wypelnij(a, e, w0, w1, t0 and bool(br), t1 and bool(br))
    if slupek is not None:                          # słupek na końcu biegu, jeśli żaden odcinek tam nie zaczyna
        slupy = [np.array(o_['pos'][:2]) for o_ in out          # słupek A = początek każdego odcinka
                 if baza(o_['szablon'][3:]) == linia['rodzaj'] and not o_['szablon'].endswith('s')]
        for pk, e_ in konce:
            if any(float(np.hypot(*(q - pk))) < 0.05 for q in slupy):
                continue
            out.append({'szablon': f'zb_{linia["rodzaj"]}s', 'nazwa': f'{linia["rodzaj"]} słupek',
                        'pos': [round(float(pk[0]), 3), round(float(pk[1]), 3),
                                round(float(hsample(pk[0], pk[1])) - 0.03, 3)],
                        'quat': quat(math.degrees(math.atan2(e_[1], e_[0]))), 'skala': 1.0,
                        'kreator': tag})
    return out, bramy


def przelicz_linie(cfg, hsample):
    """odcinki wszystkich linii od nowa (np. po zmianie dróg: bramy w nowych miejscach) -> liczba bram"""
    k = cfg.setdefault('KREATOR', {})
    zostaw = [o for o in cfg.get('OBIEKTY', []) if not str(o.get('kreator', '')).startswith('linia:')]
    bramy = 0
    for ln in k.get('linie', []):
        nowe, b = odcinki_linii(ln, cfg.get('DROGI', []), hsample)
        zostaw += nowe
        bramy += b
    cfg['OBIEKTY'] = zostaw
    return bramy


def ustaw_klucze(cfg):
    """klucze, z których korzystają nowa_mapa i budowa modułu, zgodnie z obiektami"""
    obs = cfg.get('OBIEKTY', [])
    if obs:
        cfg['OBRYSY_Z_OBIEKTOW'] = True
        po = cfg.setdefault('PO_MODULE', [])
        if '_assety/obiekty_do_modulu.py' not in po:
            po.append('_assety/obiekty_do_modulu.py')
    cfg['BLOKADY_OKRAGLE'] = [[o['pos'][0], o['pos'][1], round(SKALY[o['szablon']][1] * float(o.get('skala', 1)), 2)]
                              for o in obs if o.get('kreator') == 'skala' and SKALY.get(o['szablon'], ('', 0))[1] > 0]
    # przedmioty z własnym promieniem blokady (np. stogi i wozy z generatora pól)
    cfg['BLOKADY_OKRAGLE'] += [[o['pos'][0], o['pos'][1], round(float(o['blokada']) * float(o.get('skala', 1)), 2)]
                               for o in obs if o.get('kreator') != 'skala' and o.get('blokada')]
    return cfg
