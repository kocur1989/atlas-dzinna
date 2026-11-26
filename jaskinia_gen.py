# -*- coding: utf-8 -*-
r"""Generator jaskini bez Blendera (2026-11-23, JASKINIE_PLAN.md droga B, punkty 1-3): układ -> bryła -> siatka.

Układ (mapy\<ts>.json, klucz JASKINIA; w oknie kreatora rysowany ręcznie):
  komory     [{pkt: [x, y], r: promień m, z: podłoga m, h: wysokość stropu nad środkiem m}]
  korytarze  [{pkt: [[x, y], ...], szer: m, z: [podłoga na początku, na końcu] (albo jedna liczba), h: m}]
  ziarno, krok (bok woksela m, domyślnie KROK)
Bryła: pole „wnętrza” na siatce wokseli. Każdy kształt ma PŁASKĄ podłogę (bez schodków: korytarz wpięty w komorę
dostaje na końcu jej wysokość) i sklepienie jak elipsa (pełna wysokość nad osią, niżej przy ścianach). Kształty
łączone miękko (smooth max), ściany i strop z szumem (nierówna skała), podłoga z bardzo małym szumem.
Siatka: „surface nets” (wierzchołek w każdej komórce przeciętej przez powierzchnię = średnia przecięć krawędzi,
czworokąt na każdej przeciętej krawędzi) — gładka, ze wspólnymi wierzchołkami (bez nich w grze była szachownica
światła, prototyp zt_jsk); normalne do środka jaskini; potem wygładzanie Taubina i spłaszczenie podłogi.
Ograniczenia z prototypu: strop >= 4 m nad podłogą tam, gdzie się chodzi (kamera), korytarze >= 3 m.
Wynik: _obszary\<ts>\<ts>_jaskinia_siatka.npz (V, F, podloga) — dalej podziemia_mapa.py (model, walkmesh, nawigacja).
usage: jaskinia_gen.py <ts> [--podglad]      (bez mapy z kluczem JASKINIA: układ próbny)"""
import json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.stdout.reconfigure(encoding='utf-8')

KROK = 0.6                       # m: woksel (prototyp: 0.636 w Blenderze zawiesił, 0.7 OK; tu numpy, ~kilka s)
MIEKKO = 1.2                     # m: zasięg miękkiego łączenia kształtów
SZUM_SCIAN, SZUM_SKALA = 0.9, 4.5    # m amplituda / m długość fali szumu ścian i stropu (test 2026-11-24: 0.55 / 3.5
                                     # = gładkie rury i kopuły)
SZUM_DROBNY, SZUM_DROBNY_SKALA = 0.25, 1.6   # drobne nierówności skały
SZUM_PODLOGI = 0.06              # m
OBRYS_FALA, OBRYS_KOMORA, OBRYS_KORYTARZ = 9.0, 0.22, 0.18   # falowanie obrysu: m fali / ułamek promienia
# 2026-11-24 po teście w D'jinni („tunele identyczne, wąskie, jednakowe; komory kuliste, płaska podłoga”):
GARBY, GARBY_FALA = 0.5, 7.0     # m: wspólne garby podłogi całej jaskini (te same w komorze i korytarzu = bez uskoków)
PLATY = (2, 4)                   # płaty boczne komory (nieregularny obrys, różne poziomy podłogi i stropu)
PLAT_DZ = 0.9                    # m: różnica podłogi płata bocznego (podłoga przechodzi płynnie, bez schodów)
KOR_SZER_ZM, KOR_WYS_ZM = 0.45, 0.3   # zmienność szerokości / wysokości wzdłuż korytarza (ułamek)
KOR_KRETY, KOR_FALA = 2.6, 11.0  # m: wicie się korytarza na boki / m fali
USYP, USYP_SZER = 0.9, 2.5        # m: usypisko pod ścianą (wysokość / szerokość pasa)
PRZEDSIONEK, PRZEDSIONEK_H = 4.5, 6.0   # m: poszerzenie przy wyjściu (promień / strop)
LEJEK, LEJEK_SZER, LEJEK_WYS = 4.5, 0.9, 0.45   # m zasięgu / poszerzenie / podwyższenie wylotu korytarza w komorze
MIN_STROP = 4.0                  # m: strop nad podłogą (kamera za plecami)
MIN_SZER = 3.8                   # m: najwęższe przejście (po falowaniu obrysu)
PODLOGA_NZ = 0.64                # jak jaskinia_mapa: podłoga (walkmesh 4 Stone), reszta 2 Obscuring
WYGLADZ = 6                      # iteracje Taubina

# ------------------------------------------------------------------ opis jaskini (2026-11-24, etap 1)
# Szablon opisu od użytkownika (JASKINIE_PLAN.md „Opis jaskini”) jako DODATEK: uklad['opis'] = cechy całej jaskini,
# komora / korytarz może mieć własne (te same klucze; brak = jak w opisie). Wszystko 'jak_dotad' (albo brak opisu)
# = dokładnie ta sama bryła i to samo losowanie co wcześniej.
OPIS = {
    'plan': [('jak_dotad', 'jak dotąd (ciąg pieczar)'), ('korytarzowy', 'korytarzowy'), ('rozgaleziony', 'rozgałęziony'),
             ('labiryntowy', 'labiryntowy'), ('szczelinowy', 'szczelinowy'), ('salowy', 'salowy')],
    'kierunek': [('we', 'wschód–zachód'), ('ns', 'północ–południe')],
    'przekroj': [('jak_dotad', 'jak dotąd (losowy)'), ('eliptyczny', 'eliptyczny'), ('prostokatny', 'prostokątny'),
                 ('trojkatny', 'trójkątny'), ('nieregularny', 'nieregularny')],
    'przebieg': [('jak_dotad', 'jak dotąd (lekko kręty)'), ('prosty', 'prosto'), ('meander', 'meandrując'),
                 ('luk', 'łukiem')],
    'przewezenia': [('brak', 'brak'), ('kilka', 'kilka'), ('duzo', 'dużo')],
    'nisze': [('brak', 'brak'), ('kilka', 'kilka'), ('duzo', 'dużo')],
    'rozszerzenia': [('brak', 'brak'), ('kilka', 'kilka'), ('duzo', 'dużo')],
    'sciany': [('jak_dotad', 'jak dotąd'), ('gladkie', 'gładkie'), ('szorstkie', 'szorstkie'),
               ('zlobione', 'ze żłobieniami')],
    'strop': [('jak_dotad', 'jak dotąd'), ('niski', 'niski'), ('kopulasty', 'kopulasty'), ('spekany', 'spękany')],
}
CECHY_KORYTARZA = ('przekroj', 'przebieg', 'przewezenia', 'nisze', 'rozszerzenia', 'sciany', 'strop')
CECHY_KOMORY = ('sciany', 'strop')
OPIS_LICZBY = ('dlugosc', 'szer_od', 'szer_do', 'wys_od', 'wys_do')    # 0 / brak = samo
SCIANY = {'jak_dotad': (SZUM_SCIAN, SZUM_DROBNY, 0.0),     # amplituda: szum ścian, drobny, żłobienia (m)
          'gladkie': (0.35, 0.06, 0.0), 'szorstkie': (1.2, 0.65, 0.0), 'zlobione': (0.5, 0.1, 0.45)}
ZLOB_FALA = 2.2                  # m: odstęp poziomych żłobień (woksel 0,6 m + wygładzanie: krótsze znikały)
SPEK = 1.4                       # m: głębokość spękań stropu (wąskie szczeliny w górę)
TROJKAT_PION = 2.4               # m: przekrój trójkątny stoi na pionowych ścianach tej wysokości (kamera przy ścianie)
MEANDER, MEANDER_FALA = 3.2, 13.0    # m: regularne wicie się korytarza (amplituda / fala)
LUK = 0.15                       # strzałka łuku (ułamek długości korytarza)
NISZA_DZ, NISZA_ZASIEG = 0.3, 6.0    # m: podłoga niszy nad korytarzem / jak daleko sięga od osi ponad szerokość
ROZSZ, PRZEW = 3.5, 0.42         # m: poszerzenie (do tylu w bok) / zwężenie (ułamek promienia, najwyżej do PRZEW_MIN)
PRZEW_MIN = 4.6                  # m: przewężenie najwyżej do tej szerokości (test 2026-11-24: przy 3,8 m usypiska i szum
                                 # ścian zostawiały ~2 m przejścia, Geralt omijał „przeszkodę”, choć wyglądało szeroko)


def _cecha(el, opis, k):
    """cecha elementu: własna, inaczej z opisu całej jaskini, inaczej 'jak_dotad'"""
    v = (el or {}).get(k)
    if v in (None, '', 'opis'):
        v = (opis or {}).get(k)
    return v or 'jak_dotad'


def _luk(P, strona):
    """oś korytarza „łukiem”: 2 punkty -> łuk (strzałka LUK długości), więcej -> łamana zaokrąglona (Chaikin)"""
    P = np.asarray(P, float)
    if len(P) == 2:
        a, b = P
        v = b - a
        L = max(float(np.linalg.norm(v)), 1e-9)
        nrm = np.array([-v[1], v[0]]) / L
        n = max(6, int(L / 3))
        return [(a + v * t + nrm * strona * LUK * L * 4 * t * (1 - t)).round(2).tolist() for t in np.linspace(0, 1, n + 1)]
    for _ in range(3):
        Q = [P[0]]
        for a, b in zip(P[:-1], P[1:]):
            Q += [a * 0.75 + b * 0.25, a * 0.25 + b * 0.75]
        Q.append(P[-1])
        P = np.array(Q)
    return P.round(2).tolist()


def _przygotuj(uklad):
    """korytarze z rozstrzygniętymi cechami (klucze '_przekroj' itd.), osią po „łuku” i zasięgiem w bok ('_zasieg':
    prostokąt do liczenia, pas nawigacji w sprawdz)"""
    opis = uklad.get('opis') or {}
    out = []
    for ki, k in enumerate(uklad.get('korytarze', [])):
        k2 = dict(k)
        for c in CECHY_KORYTARZA:
            k2['_' + c] = _cecha(k, opis, c)
        if k2['_przebieg'] == 'luk':
            k2['pkt'] = _luk(k['pkt'], 1 if int(k.get('los', ki)) % 2 else -1)
        k2['_krety'] = {'prosty': 0.0, 'meander': MEANDER, 'luk': 0.3 * KOR_KRETY}.get(k2['_przebieg'], KOR_KRETY)
        posz = ROZSZ * 1.6 if k2['_rozszerzenia'] in ('kilka', 'duzo') else 0.0
        k2['_zasieg'] = k['szer'] * (1 + KOR_SZER_ZM) / 2 + posz + k2['_krety'] + \
            (NISZA_ZASIEG if k2['_nisze'] in ('kilka', 'duzo') else 0.0)
        out.append(k2)
    return out


def _wzdluz(L, stozek, ile, rng, co=(30.0, 13.0)):
    """losowe miejsca wzdłuż korytarza (poza końcami w komorach): 'kilka' ~ co 30 m (co najmniej 1), 'duzo' ~ co 13 m"""
    if ile not in ('kilka', 'duzo'):
        return []
    ok = L[stozek > 0.5]
    if not len(ok):
        return []
    n = max(1 if ile == 'kilka' else 2, int(L[-1] / (co[0] if ile == 'kilka' else co[1])))
    return np.sort(rng.uniform(ok.min(), ok.max(), n)).tolist()

UKLAD_PROBNY = dict(
    komory=[dict(pkt=[0, 0], r=11, z=0.0, h=7), dict(pkt=[34, 8], r=9, z=-1.5, h=6),
            dict(pkt=[18, -28], r=13, z=-3.0, h=8), dict(pkt=[-26, -18], r=7, z=0.5, h=5.5)],
    korytarze=[dict(pkt=[[0, 0], [16, 6], [34, 8]], szer=4.0, h=4.6),
               dict(pkt=[[34, 8], [30, -14], [18, -28]], szer=3.6, h=4.4),
               dict(pkt=[[0, 0], [-12, -10], [-26, -18]], szer=3.4, h=4.3),
               dict(pkt=[[-26, -18], [-6, -30], [18, -28]], szer=3.2, h=4.2),
               dict(pkt=[[0, 0], [-4, 16], [-2, 30]], szer=3.6, h=4.5)],      # wyjście (koniec bez komory)
    ziarno=7)


# ------------------------------------------------------------------ szum
def _szum3(P, skala, ziarno):
    """gładki szum wartości 3D (-1..1), oktawy 1 + 1/2"""
    rng = np.random.default_rng(ziarno)
    out = np.zeros(P.shape[:-1])
    for okt, w in ((1.0, 0.67), (2.0, 0.33)):
        G = rng.uniform(-1, 1, (64, 64, 64))
        q = P / (skala / okt)
        i = np.floor(q).astype(np.int64)
        f = q - i
        f = f * f * (3 - 2 * f)
        acc = 0.0
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    g = G[(i[..., 0] + dx) % 64, (i[..., 1] + dy) % 64, (i[..., 2] + dz) % 64]
                    wx = f[..., 0] if dx else 1 - f[..., 0]
                    wy = f[..., 1] if dy else 1 - f[..., 1]
                    wz = f[..., 2] if dz else 1 - f[..., 2]
                    acc = acc + g * wx * wy * wz
        out += w * acc
    return out


# ------------------------------------------------------------------ układ -> kształty
def _korytarz_z(k, komory):
    """wysokości podłogi w punktach korytarza (k['pkt']): w komorze na końcu = jej podłoga, a pochylenie zaczyna
    się dopiero za brzegiem komory (liniowo od środka dawało na brzegu stopień promień x spadek, 2-3 m, i podłoga
    rwała się na kawałki — jak „garb na brzegu sali” w prototypie z Blendera)"""
    pkt = np.asarray(k['pkt'], float)
    z = k.get('z')
    z0, z1 = (z, z) if isinstance(z, (int, float)) else (z or [None, None])
    r0 = r1 = 0.0
    for end in (0, -1):
        for c in komory:
            if math.hypot(*(pkt[end] - np.asarray(c['pkt'], float))) <= c['r'] * 0.9:
                if end == 0:
                    z0, r0 = c['z'], c['r']
                else:
                    z1, r1 = c['z'], c['r']
    z0 = 0.0 if z0 is None else z0
    z1 = z0 if z1 is None else z1
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pkt, axis=0), axis=1))])
    # za NAJDALSZYM brzegiem komory (falowanie obrysu do +OBRYS_KOMORA promienia, 2026-11-23: przy 0.85 r pochylenie
    # zaczynało się jeszcze w komorze i podłoga rwała się na łączeniu)
    wyjscie = lambda r: r * (1 + OBRYS_KOMORA) + MIEKKO if r else 0.0
    a, b = min(wyjscie(r0), L[-1] * 0.45), max(L[-1] - wyjscie(r1), L[-1] * 0.55)
    return z0 + (z1 - z0) * np.clip((L - a) / max(b - a, 1e-9), 0, 1)


def _gesto(k, krok=2.0):
    """korytarz z punktami co ~krok m (wysokość podłogi liczona w każdym, _korytarz_z)"""
    pkt = np.asarray(k['pkt'], float)
    out = [pkt[0]]
    for a, b in zip(pkt[:-1], pkt[1:]):
        n = max(int(math.ceil(np.linalg.norm(b - a) / krok)), 1)
        out += [a + (b - a) * t for t in np.linspace(0, 1, n + 1)[1:]]
    return dict(k, pkt=np.array(out).tolist())


def _smax(a, b, k):
    h = np.clip(0.5 + 0.5 * (a - b) / k, 0, 1)
    return a * h + b * (1 - h) + k * h * (1 - h)


def _szum1(L, fala, rng):
    """gładki szum 1D wzdłuż długości L (m) -> -1..1"""
    n = int(L.max() / fala) + 3
    g = rng.uniform(-1, 1, n)
    q = L / fala
    i = np.floor(q).astype(int)
    f = q - i
    f = f * f * (3 - 2 * f)
    return g[i] * (1 - f) + g[np.minimum(i + 1, n - 1)] * f


def platy(c, i, ziarno):
    """komora -> płaty [(cx, cy, a, b, kąt, dz, h, wykładnik stropu)]: główny (elipsa) + 2-4 boczne; stałe dla komory
    (losowanie z c['los'] albo z ziarna i numeru), więc przesunięcie komory w edytorze nie zmienia jej kształtu"""
    rng = np.random.default_rng(int(c.get('los', ziarno * 1000 + i)))
    r, h = float(c['r']), float(c['h'])
    s = rng.uniform(1.0, 1.45)
    out = [(c['pkt'][0], c['pkt'][1], r * s ** 0.5, r / s ** 0.5, rng.uniform(0, math.pi), 0.0, h,
            rng.uniform(0.35, 0.7))]
    for _ in range(int(rng.integers(PLATY[0], PLATY[1] + 1))):
        kat, odl, rp = rng.uniform(0, 2 * math.pi), r * rng.uniform(0.45, 0.85), r * rng.uniform(0.35, 0.62)
        s = rng.uniform(1.0, 1.6)
        out.append((c['pkt'][0] + odl * math.cos(kat), c['pkt'][1] + odl * math.sin(kat), rp * s ** 0.5, rp / s ** 0.5,
                    rng.uniform(0, math.pi), rng.uniform(-PLAT_DZ, PLAT_DZ), max(h * rng.uniform(0.7, 1.25), MIN_STROP),
                    rng.uniform(0.3, 0.75)))
    return out


def _podloga_w(uklad, x, y):
    """podłoga (bez garbów) w punkcie: najbliższy punkt korytarza albo komora"""
    best, z = 1e9, 0.0
    for c in uklad.get('komory', []):
        d = math.hypot(x - c['pkt'][0], y - c['pkt'][1]) - c['r']
        if d < best:
            best, z = d, float(c['z'])
    for k in _przygotuj(uklad):
        kg = _gesto(k)
        zk = _korytarz_z(kg, uklad.get('komory', []))
        for p, zz in zip(kg['pkt'], zk):
            d = math.hypot(x - p[0], y - p[1])
            if d < best:
                best, z = d, float(zz)
    return z


def _q(XX, YY, p):
    """znormalizowany promień elipsy płata (1 = brzeg)"""
    cx, cy, a, b, kat = p[:5]
    u = (XX - cx) * math.cos(kat) + (YY - cy) * math.sin(kat)
    v = -(XX - cx) * math.sin(kat) + (YY - cy) * math.cos(kat)
    return np.sqrt((u / a) ** 2 + (v / b) ** 2)


def pole(uklad, krok=KROK):
    """-> (A wnętrze > 0, x0, y0, z0, krok): wartość ~ odległość w m do ściany (dodatnia w środku)"""
    komory, korytarze = uklad.get('komory', []), _przygotuj(uklad)
    opis = uklad.get('opis') or {}
    ziarno = int(uklad.get('ziarno', 1))
    # cechy komór z opisu: strop niski (= najniższy bezpieczny), kopulasty (wyżej, strzeliście), spękany
    st_kom = [_cecha(c, opis, 'strop') for c in komory]
    pl_kom = []
    for i, c in enumerate(komory):
        pk = platy(c, i, ziarno)
        if st_kom[i] == 'niski':
            pk = [p[:6] + (0.0,) + p[7:] for p in pk]
        elif st_kom[i] == 'kopulasty':
            pk = [p[:6] + (p[6] * 1.25, 0.8) for p in pk]
        pl_kom.append(pk)
    amp_kom = [SCIANY.get(_cecha(c, opis, 'sciany'), SCIANY['jak_dotad']) for c in komory]
    amp_kor = []
    for k in korytarze:
        a = SCIANY.get(k['_sciany'], SCIANY['jak_dotad'])
        if k['_przekroj'] == 'nieregularny' and k['_sciany'] == 'jak_dotad':
            a = (a[0] * 1.3, a[1] * 1.3, a[2])
        amp_kor.append(a)
    jedn = all(a == SCIANY['jak_dotad'] for a in amp_kom + amp_kor)      # bez opisu: dawna bryła co do bitu
    zlob = any(a[2] > 0 for a in amp_kom + amp_kor)
    pts = [np.asarray(p[:2], float) for pk in pl_kom for p in pk] + [np.asarray(p, float) for k in korytarze for p in k['pkt']]
    rr = [max(p[2], p[3]) for pk in pl_kom for p in pk] + [k['_zasieg'] for k in korytarze for _ in k['pkt']]
    pts += [np.asarray(w['pkt'], float) for w in uklad.get('wyjscia', [])]
    rr += [PRZEDSIONEK * (1 + OBRYS_KOMORA)] * len(uklad.get('wyjscia', []))
    P2 = np.array(pts)
    zs = [c['z'] for c in komory] + [float(v) for k in korytarze for v in _korytarz_z(_gesto(k), komory)]
    hs = [p[6] for pk in pl_kom for p in pk] + [k.get('h', 4.5) * (1 + KOR_WYS_ZM) * (1.25 if k['_strop'] == 'kopulasty' else 1)
                                                 for k in korytarze] + [PRZEDSIONEK_H, MIN_STROP + SZUM_SCIAN + SZUM_DROBNY]
    if 'spekany' in st_kom or any(k['_strop'] == 'spekany' for k in korytarze):
        hs.append(max(hs) + SPEK)
    if not jedn:
        hs.append(MIN_STROP + max(sum(a) for a in amp_kom + amp_kor))
    marg = max(rr) + 3
    x0, y0 = P2.min(0) - marg
    x1, y1 = P2.max(0) + marg
    z0, z1 = min(zs) - PLAT_DZ - GARBY - 2.5, max(zs) + PLAT_DZ + GARBY + max(hs) + 2.5
    nx, ny, nz = (int(math.ceil((b - a) / krok)) + 1 for a, b in ((x0, x1), (y0, y1), (z0, z1)))
    X = x0 + np.arange(nx) * krok
    Y = y0 + np.arange(ny) * krok
    Z = z0 + np.arange(nz) * krok
    XX, YY = np.meshgrid(X, Y, indexing='ij')                 # (nx, ny)
    A = np.full((nx, ny, nz), -1e3)
    ZZ = Z[None, None, :]
    # falowanie obrysu (komory nie są kołami, korytarze nie są rurami): szum 2D o długiej fali na promieniu
    N2 = _szum3(np.stack([XX, YY, np.zeros_like(XX)], -1), OBRYS_FALA, ziarno + 101)
    # wspólne garby podłogi (te same pod komorą i korytarzem: na łączeniu bez uskoku)
    NG = GARBY * _szum3(np.stack([XX, YY, np.full_like(XX, 3.3)], -1), GARBY_FALA, ziarno + 202)
    # podłoga komór: płynnie między poziomami płatów (wagi z odległości od środków płatów); Wk = 1 w komorze,
    # maleje do 0 za jej brzegiem — tam korytarz przechodzi z podłogi komory w swoje pochylenie
    num, den, Wk = np.zeros_like(XX), np.zeros_like(XX), np.zeros_like(XX)
    for c, pk in zip(komory, pl_kom):
        qmin = np.full_like(XX, 1e9)
        for p in pk:
            q = _q(XX, YY, p)
            w = np.exp(-2.0 * q * q)
            num += w * (c['z'] + p[5])
            den += w
            qmin = np.minimum(qmin, q)
        Wk = np.maximum(Wk, np.clip((1.0 + OBRYS_KOMORA + 0.35 - qmin) / 0.35, 0, 1))
    ZK = np.where(den > 1e-9, num / np.maximum(den, 1e-12), 0.0)
    # spękania stropu: wąskie linie (miejsca zerowe szumu 2D) wcinające się w górę
    K2 = None
    if 'spekany' in st_kom or any(k['_strop'] == 'spekany' for k in korytarze):
        K2 = np.clip(1 - np.abs(_szum3(np.stack([XX, YY, np.full_like(XX, 7.7)], -1), 6.0, ziarno + 404)) / 0.1, 0, 1) ** 1.5
    # amplitudy szumu ścian z cech elementów (mieszane wagą bliskości kształtu; bez opisu nieużywane)
    am_num, am_den = (np.zeros((3,) + XX.shape), np.zeros_like(XX)) if not jedn else (None, None)

    def wklad(t, amp, sub=(slice(None), slice(None))):
        if am_num is None:
            return
        w = np.clip(1.5 - t, 0, 1) ** 2
        for j in range(3):
            am_num[(j,) + sub] += w * amp[j]
        am_den[sub] += w

    def ksztalt(d, R, zf, h, wyk, fala=0.0, sub=(slice(None), slice(None)), par=None):
        """d odległość pozioma od osi, R promień (liczba / pole), zf podłoga, h strop nad osią, wyk kształt sklepienia
        (0.3 płaskie z pionowymi ścianami .. 0.75 strzeliste) -> (nx, ny, nz); par (opis jaskini): zapas (suma
        amplitud szumu ścian), profil 'trojkat', asym + sd (przekrój nieregularny), spek (spękany strop), usyp"""
        par = par or {}
        # najwęższe przejście po falowaniu obrysu: MIN_SZER (test 2026-11-24: korytarz zwężał się do ~2,5 m, usypiska
        # zjadały dno i nawigacja co 1 m urywała się w tunelu)
        R = np.maximum(R * (1 + fala * N2[sub]), MIN_SZER / 2)
        t = np.clip(d / R, 0, 1)
        # MIN_STROP po szumie ścian (test 2026-11-24: szum obniżał strop korytarza do 3,1 m — kamera w skale)
        h = np.maximum(h, MIN_STROP + par.get('zapas', SZUM_SCIAN + SZUM_DROBNY))
        if par.get('profil') == 'trojkat':                      # „A” na niskich pionowych ścianach
            strop = zf + np.minimum(h, TROJKAT_PION) + np.maximum(h - TROJKAT_PION, 0) * (1 - t)
        elif par.get('asym'):                                   # strop przechylony na jedną stronę
            strop = zf + np.maximum(h * (1 - t * t) ** wyk * (1 + par['asym'] * np.clip(par['sd'] / R, -1, 1)), 0.0)
        else:
            strop = zf + np.maximum(h * (1 - t * t) ** wyk, 0.0)
        if par.get('spek'):
            strop = strop + par['spek'] * K2[sub] * (1 - t * t)
        # usypisko pod ścianą: podłoga podnosi się na ostatnich USYP_SZER m (bez ostrej „listwy” ściana / podłoga)
        usz = np.minimum(USYP_SZER, 0.3 * R)                    # w wąskim korytarzu usypisko węższe (płaskie dno)
        zf = zf + USYP * par.get('usyp', 1.0) * np.minimum(usz / USYP_SZER, 1) * np.clip(1 - (R - d) / usz, 0, 1) ** 2
        bok = (R - d)[..., None]
        return np.minimum(np.minimum(bok, (ZZ - zf[..., None])), (strop[..., None] - ZZ))

    for ci, (c, pk) in enumerate(zip(komory, pl_kom)):
        zf = ZK + NG
        par = {}
        if amp_kom[ci] != SCIANY['jak_dotad']:
            par['zapas'] = sum(amp_kom[ci])
        if st_kom[ci] == 'spekany':
            par['spek'] = SPEK
        for p in pk:
            Rm = (p[2] + p[3]) / 2
            q = _q(XX, YY, p)
            d = q * Rm
            A = _smax(A, ksztalt(d, Rm, zf, p[6], p[7], OBRYS_KOMORA, par=par), MIEKKO)
            wklad(q, amp_kom[ci])
    for ki, k in enumerate(korytarze):
        rng = np.random.default_rng(int(k.get('los', ziarno * 7919 + ki)))
        rng2 = np.random.default_rng(int(k.get('los', ziarno * 7919 + ki)) + 9001)    # cechy z opisu (rng bez zmian)
        k = _gesto(k)
        pkt = np.asarray(k['pkt'], float)
        zk = _korytarz_z(k, komory)
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pkt, axis=0), axis=1))])
        # wicie na boki (zero w komorach na końcach), szerokość i wysokość zmienne wzdłuż
        konce = [0.0, 0.0]
        for e, idx in ((0, 0), (1, -1)):
            for c in komory:
                if math.hypot(*(pkt[idx] - np.asarray(c['pkt'], float))) <= c['r'] * 0.9:
                    konce[e] = c['r'] * (1 + OBRYS_KOMORA)
        stozek = np.clip(np.minimum(L - konce[0], L[-1] - konce[1] - L) / 6.0, 0, 1)
        styczna = np.gradient(pkt, axis=0)
        styczna /= np.maximum(np.linalg.norm(styczna, axis=1, keepdims=True), 1e-9)
        normal = np.stack([-styczna[:, 1], styczna[:, 0]], 1)
        wij = KOR_KRETY * _szum1(L, KOR_FALA, rng)
        if k['_przebieg'] == 'prosty':
            wij = wij * 0.0
        elif k['_przebieg'] == 'meander':
            wij = MEANDER * np.sin(2 * math.pi * L / MEANDER_FALA + rng2.uniform(0, 2 * math.pi))
        elif k['_przebieg'] == 'luk':
            wij = wij * 0.3
        pkt = pkt + normal * (wij * stozek)[:, None]
        Rk = np.maximum(k['szer'] * (1 + KOR_SZER_ZM * _szum1(L, 8.0, rng)), MIN_SZER) / 2
        Hk = np.maximum(k.get('h', 4.5) * (1 + KOR_WYS_ZM * _szum1(L, 9.0, rng)), MIN_STROP)
        # lejek przy komorze: ostatnie metry szersze i wyższe, wnęka przechodzi w sklepienie komory (test 2026-11-24:
        # wyloty wyglądały jak dwa identyczne łukowe otwory w pionowej ścianie)
        do_komory = np.minimum(np.where(konce[0] > 0, L - konce[0] + 2.0, 1e9),
                               np.where(konce[1] > 0, L[-1] - konce[1] + 2.0 - L, 1e9))
        lejek = np.exp(-np.maximum(do_komory, 0) / LEJEK)
        Rk = Rk * (1 + LEJEK_SZER * lejek * rng.uniform(0.6, 1.2))
        Hk = Hk * (1 + LEJEK_WYS * lejek * rng.uniform(0.6, 1.2))
        # opis: przewężenia (najwyżej do MIN_SZER), rozszerzenia, strop niski / kopulasty
        for Li in _wzdluz(L, stozek, k['_przewezenia'], rng2):
            Rk = np.maximum(Rk * (1 - PRZEW * np.exp(-((L - Li) / 3.0) ** 2)), np.minimum(Rk, PRZEW_MIN / 2))
        # rozszerzenia: osobne wybrzuszenia (elipsa wzdłuż osi, podłoga pochylona jak korytarz) — promień z najbliższego
        # odcinka osi ucinał duże poszerzenie prostą linią na zakrętach
        rozsz = [(Li, rng2.uniform(0.6, 1.0), rng2.uniform(-0.6, 0.6))
                 for Li in _wzdluz(L, stozek, k['_rozszerzenia'], rng2, (40.0, 20.0))]
        if k['_strop'] == 'niski':
            Hk = Hk * 0.0                                   # ksztalt podniesie do najniższego bezpiecznego
        elif k['_strop'] == 'kopulasty':
            Hk = Hk * 1.25
        # przedsionek przy wyjściu = rozszerzenie TEGO korytarza na wolnym końcu (osobny kształt dawał na łączeniu
        # stopień 0,4 m w poprzek korytarza = ściana w kolizji, test 2026-11-24); koniec bez ciasnej niszy
        for e, idx in ((0, 0), (1, -1)):
            if konce[e] == 0 and any(math.hypot(pkt[idx][0] - w['pkt'][0], pkt[idx][1] - w['pkt'][1]) < 8.0
                                     for w in uklad.get('wyjscia', [])):
                od_konca = L if e == 0 else L[-1] - L
                wpl = np.exp(-od_konca / 4.0)
                Rk = np.maximum(Rk, PRZEDSIONEK * wpl)
                Hk = np.maximum(Hk, PRZEDSIONEK_H * wpl)
        wyk = rng.uniform(0.3, 0.7)
        par = {}
        if amp_kor[ki] != SCIANY['jak_dotad']:
            par['zapas'] = sum(amp_kor[ki])
        if k['_przekroj'] == 'eliptyczny':
            wyk = 0.5
        elif k['_przekroj'] == 'prostokatny':
            wyk, par['usyp'] = 0.1, 0.5
        elif k['_przekroj'] == 'trojkatny':
            par['profil'] = 'trojkat'
        elif k['_przekroj'] == 'nieregularny':
            wyk, par['asym'] = rng2.uniform(0.25, 0.8), float(rng2.choice([-1, 1])) * 0.3
        if k['_strop'] == 'kopulasty' and k['_przekroj'] != 'trojkatny':
            wyk = 0.8
        if k['_strop'] == 'spekany':
            par['spek'] = SPEK
        # tylko prostokąt korytarza (+ zapas); odległość, podłoga, promień i strop z NAJBLIŻSZEGO odcinka
        zap = Rk.max() * (1 + OBRYS_KORYTARZ) + MIEKKO + krok
        i0, i1 = np.searchsorted(X, pkt[:, 0].min() - zap), np.searchsorted(X, pkt[:, 0].max() + zap)
        j0, j1 = np.searchsorted(Y, pkt[:, 1].min() - zap), np.searchsorted(Y, pkt[:, 1].max() + zap)
        xx, yy = XX[i0:i1, j0:j1], YY[i0:i1, j0:j1]
        d = np.full(xx.shape, 1e9)
        zf, R, H = np.zeros(xx.shape), np.ones(xx.shape), np.ones(xx.shape)
        sd = np.zeros(xx.shape) if par.get('asym') else None
        for s_ in range(len(pkt) - 1):
            a, b = pkt[s_], pkt[s_ + 1]
            ab = b - a
            t = np.clip(((xx - a[0]) * ab[0] + (yy - a[1]) * ab[1]) / max(ab @ ab, 1e-9), 0, 1)
            di = np.hypot(xx - (a[0] + t * ab[0]), yy - (a[1] + t * ab[1]))
            m = di < d
            d[m] = di[m]
            zf[m] = (zk[s_] + (zk[s_ + 1] - zk[s_]) * t)[m]
            R[m] = (Rk[s_] + (Rk[s_ + 1] - Rk[s_]) * t)[m]
            H[m] = (Hk[s_] + (Hk[s_ + 1] - Hk[s_]) * t)[m]
            if sd is not None:
                sd[m] = (np.sign((xx - a[0]) * ab[1] - (yy - a[1]) * ab[0]) * di)[m]
        sub = (slice(i0, i1), slice(j0, j1))
        w = Wk[sub]
        zf = w * ZK[sub] + (1 - w) * zf + NG[sub] * (0.5 + 0.5 * w)   # komora: podłoga i pełne garby; korytarz:
                                                                    # pochylenie i pół garbów (razem za stromo)
        if sd is not None:
            par['sd'] = sd
        A[sub] = _smax(A[sub], ksztalt(d, R, zf, H, wyk, OBRYS_KORYTARZ, sub, par), MIEKKO)
        wklad(d / R, amp_kor[ki], sub)
        par.pop('sd', None)
        par.pop('asym', None)                               # wybrzuszenia bez przechyłu stropu
        for Li, u_, przes in rozsz:
            i_ = int(np.argmin(np.abs(L - Li)))
            a_, b_ = Rk[i_] * 1.6 + ROZSZ * u_, Rk[i_] + ROZSZ * u_          # wzdłuż / w poprzek osi
            c_ = pkt[i_] + normal[i_] * przes * ROZSZ * u_                     # trochę na jedną stronę
            z_ = a_ * (1 + OBRYS_KORYTARZ) + MIEKKO + krok
            ia, ib = np.searchsorted(X, c_[0] - z_), np.searchsorted(X, c_[0] + z_)
            ja, jb = np.searchsorted(Y, c_[1] - z_), np.searchsorted(Y, c_[1] + z_)
            sn = (slice(ia, ib), slice(ja, jb))
            uu = (XX[sn] - c_[0]) * styczna[i_, 0] + (YY[sn] - c_[1]) * styczna[i_, 1]
            vv = -(XX[sn] - c_[0]) * styczna[i_, 1] + (YY[sn] - c_[1]) * styczna[i_, 0]
            qn = np.sqrt((uu / a_) ** 2 + (vv / b_) ** 2)
            i1 = min(i_ + 1, len(L) - 1)
            i0_ = max(i_ - 1, 0)
            spad = (zk[i1] - zk[i0_]) / max(L[i1] - L[i0_], 1e-6)
            w_ = Wk[sn]
            zfn = w_ * ZK[sn] + (1 - w_) * (zk[i_] + spad * uu) + NG[sn] * (0.5 + 0.5 * w_)
            A[sn] = _smax(A[sn], ksztalt(qn * b_, b_, zfn, Hk[i_] * 1.1, wyk, OBRYS_KORYTARZ, sn, par), MIEKKO)
            wklad(qn, amp_kor[ki], sn)
        # nisze: krótkie wnęki w bok ściany, podłoga trochę wyżej niż w korytarzu
        par.pop('asym', None)
        par.pop('profil', None)
        for Li in _wzdluz(L, stozek, k['_nisze'], rng2):
            i_ = int(np.argmin(np.abs(L - Li)))
            rn = rng2.uniform(1.9, 2.6)
            c_ = pkt[i_] + normal[i_] * float(rng2.choice([-1, 1])) * (Rk[i_] + rng2.uniform(0.6, 1.4))
            z_ = rn * (1 + OBRYS_KORYTARZ) + MIEKKO + krok
            ia, ib = np.searchsorted(X, c_[0] - z_), np.searchsorted(X, c_[0] + z_)
            ja, jb = np.searchsorted(Y, c_[1] - z_), np.searchsorted(Y, c_[1] + z_)
            sn = (slice(ia, ib), slice(ja, jb))
            dn = np.hypot(XX[sn] - c_[0], YY[sn] - c_[1])
            zfn = zk[i_] + NISZA_DZ + NG[sn] * 0.5
            A[sn] = _smax(A[sn], ksztalt(dn, rn, zfn, Hk[i_] * 0.8, 0.5, 0.15, sn, par), MIEKKO)
            wklad(dn / rn, amp_kor[ki], sn)
    # szum: ściany i strop mocno, podłoga prawie wcale (waga z odległości od podłogi lokalnej)
    P = np.stack(np.meshgrid(X, Y, Z, indexing='ij'), -1)
    if jedn:
        s = SZUM_SCIAN * _szum3(P, SZUM_SKALA, ziarno) + SZUM_DROBNY * _szum3(P, SZUM_DROBNY_SKALA, ziarno + 303)
    else:                                   # opis: ściany gładkie / szorstkie / ze żłobieniami w swoich miejscach
        dom = np.array(SCIANY['jak_dotad'])[:, None, None]
        am = np.where(am_den > 1e-9, am_num / np.maximum(am_den, 1e-12), dom)
        s = am[0][..., None] * _szum3(P, SZUM_SKALA, ziarno) + am[1][..., None] * _szum3(P, SZUM_DROBNY_SKALA, ziarno + 303)
        if zlob:                            # poziome żłobienia, lekko falujące
            fz = 0.8 * _szum3(np.stack([XX, YY, np.full_like(XX, 1.9)], -1), 5.0, ziarno + 505)
            s = s + am[2][..., None] * np.sin(2 * math.pi * (ZZ + fz[..., None]) / ZLOB_FALA)
    # waga szumu z wysokości nad PODŁOGĄ kolumny (pierwszy woksel wnętrza od dołu): bez szumu ścian do 0,3 m nad
    # podłogą, pełny od 1,8 m. Waga ze spadku pola (dawniej) myliła pochyłą podłogę ze ścianą: na podłodze rosły
    # strome garby do 1 m = małe ściany w kolizji, Geralt nie mógł przejść (test 2026-11-24), choć nawigacja była cała
    wn = A > 0
    ma = wn.any(axis=2)
    zpod = np.where(ma, Z[np.argmax(wn, axis=2)], 1e9)
    w = np.clip((ZZ - zpod[..., None] - 0.3) / 1.5, 0, 1)
    A = A + s * w + SZUM_PODLOGI * s / max(SZUM_SCIAN, 1e-9) * (1 - w)
    return A, (x0, y0, z0), krok


# ------------------------------------------------------------------ surface nets
def surface_nets(A, org, krok):
    """A (nx, ny, nz): wnętrze > 0 -> (V (n, 3), F (m, 3)) z normalnymi trójkątów do wnętrza"""
    nx, ny, nz = A.shape
    ins = A > 0
    # komórki (nx-1, ny-1, nz-1) z mieszanymi znakami
    c = np.zeros((nx - 1, ny - 1, nz - 1), np.int8)
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                c += ins[dx:nx - 1 + dx, dy:ny - 1 + dy, dz:nz - 1 + dz]
    aktywne = (c > 0) & (c < 8)
    idx = -np.ones(c.shape, np.int64)
    ci = np.argwhere(aktywne)
    idx[aktywne] = np.arange(len(ci))
    # wierzchołek komórki = średnia punktów przecięcia 12 krawędzi
    acc = np.zeros((len(ci), 3))
    cnt = np.zeros(len(ci))
    kraw = [((0, 0, 0), (1, 0, 0)), ((0, 1, 0), (1, 1, 0)), ((0, 0, 1), (1, 0, 1)), ((0, 1, 1), (1, 1, 1)),
            ((0, 0, 0), (0, 1, 0)), ((1, 0, 0), (1, 1, 0)), ((0, 0, 1), (0, 1, 1)), ((1, 0, 1), (1, 1, 1)),
            ((0, 0, 0), (0, 0, 1)), ((1, 0, 0), (1, 0, 1)), ((0, 1, 0), (0, 1, 1)), ((1, 1, 0), (1, 1, 1))]
    for p, q in kraw:
        va = A[ci[:, 0] + p[0], ci[:, 1] + p[1], ci[:, 2] + p[2]]
        vb = A[ci[:, 0] + q[0], ci[:, 1] + q[1], ci[:, 2] + q[2]]
        m = (va > 0) != (vb > 0)
        t = np.clip(va / np.where(np.abs(va - vb) > 1e-12, va - vb, 1e-12), 0, 1)
        pt = np.array(p, float)[None] + (np.array(q, float) - np.array(p, float))[None] * t[:, None]
        acc[m] += pt[m]
        cnt[m] += 1
    V = (ci + acc / np.maximum(cnt, 1)[:, None]) * krok + np.array(org)
    # czworokąty: krawędź siatki (punkt -> sąsiad w osi) ze zmianą znaku łączy 4 komórki wokół niej
    F = []
    for ax in range(3):
        o1, o2 = [a for a in range(3) if a != ax]
        sl_a = [slice(None)] * 3
        sl_b = [slice(None)] * 3
        sl_a[ax] = slice(0, A.shape[ax] - 1)
        sl_b[ax] = slice(1, A.shape[ax])
        zm = ins[tuple(sl_a)] != ins[tuple(sl_b)]
        e = np.argwhere(zm)
        # krawędź na brzegu siatki (brak 4 komórek) pomijamy
        ok = (e[:, o1] >= 1) & (e[:, o2] >= 1) & (e[:, o1] <= A.shape[o1] - 2) & (e[:, o2] <= A.shape[o2] - 2)
        e = e[ok]
        wew_a = ins[tuple(e.T)]                                # True: punkt początkowy w środku jaskini
        quads = []
        for d1, d2 in ((0, 0), (1, 0), (1, 1), (0, 1)):
            cc = e.copy()
            cc[:, o1] -= d1
            cc[:, o2] -= d2
            quads.append(idx[cc[:, 0], cc[:, 1], cc[:, 2]])
        Q = np.stack(quads, 1)
        Q = Q[(Q >= 0).all(1)]
        wew = wew_a[(np.stack(quads, 1) >= 0).all(1)]
        # orientacja: normalna do wnętrza; dla osi ax i par (o1, o2) cykliczność zależna od osi
        odwr = wew if ax != 1 else ~wew
        Q = np.where(odwr[:, None], Q[:, ::-1], Q)
        F.append(np.concatenate([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]]]))
    F = np.concatenate(F)
    return V, F


def taubin(V, F, n=WYGLADZ, lam=0.5, mu=-0.53, maska=None):
    from scipy.sparse import coo_matrix
    i = np.concatenate([F[:, 0], F[:, 1], F[:, 2], F[:, 1], F[:, 2], F[:, 0]])
    j = np.concatenate([F[:, 1], F[:, 2], F[:, 0], F[:, 0], F[:, 1], F[:, 2]])
    W = coo_matrix((np.ones(len(i)), (i, j)), shape=(len(V), len(V))).tocsr()
    W.data[:] = 1
    deg = np.maximum(np.asarray(W.sum(1)).ravel(), 1)[:, None]
    V = V.copy()
    for _ in range(n):
        for f in (lam, mu):
            d = (W @ V) / deg - V
            if maska is not None:
                d[~maska] = 0
            V += f * d
    return V


def normalne_trojkatow(V, F):
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def zbuduj(uklad, krok=KROK):
    A, org, krok = pole(uklad, krok)
    V, F = surface_nets(A, org, krok)
    V = taubin(V, F)
    n = normalne_trojkatow(V, F)
    # orientacja kontrolna: normalne mają patrzeć do wnętrza — podłoga (dół wnętrza) ma normalną w górę
    if (n[:, 2] > 0.5).sum() < (n[:, 2] < -0.5).sum() * 0.5:
        F = F[:, ::-1]
        n = -n
    podloga = n[:, 2] >= PODLOGA_NZ
    return V, F, podloga, dict(woksele=A.shape, krok=krok)


def podglad(V, F, path, widok='gora', W=900, H=700):
    """render: 'gora' (rzut z góry, kolor = wysokość) albo 'srodek' (kamera w pierwszej komorze)"""
    from PIL import Image
    n = normalne_trojkatow(V, F)
    T = V[F]
    if widok == 'gora':
        lo, hi = V.min(0), V.max(0)
        s = min((W - 20) / (hi[0] - lo[0]), (H - 20) / (hi[1] - lo[1]))
        sx = (T[..., 0] - lo[0]) * s + 10
        sy = H - 10 - (T[..., 1] - lo[1]) * s
        sel = n[:, 2] > 0.2                                   # tylko podłoga i zbocza (strop zasłaniałby)
        zc = T[..., 2].mean(1)
        z_ = (zc - zc[sel].min()) / max(np.ptp(zc[sel]), 1e-6)
        col = np.stack([90 + 120 * z_, 100 + 80 * z_, 120 - 40 * z_], 1) * (0.5 + 0.5 * n[:, 2:3])
        img = np.full((H, W, 3), 20.0)
        zb = np.full((H, W), -1e9)
        order = np.nonzero(sel)[0]
        depth = zc
        cmp = lambda a, b: a > b
    else:                                                     # widok = (oko xyz, cel xyz)
        eye, look = (np.asarray(v, float) for v in widok)
        zz = look - eye; zz /= np.linalg.norm(zz)
        xx = np.cross(zz, [0, 0, 1.0]); xx /= np.linalg.norm(xx); yy = np.cross(xx, zz)
        P = T - eye
        cx, cy, cz = P @ xx, P @ yy, P @ zz
        f = W * 0.5
        vis = (cz > 0.15).all(1)
        sx = W / 2 + f * cx / np.maximum(cz, 0.15); sy = H / 2 - f * cy / np.maximum(cz, 0.15)
        do_oka = -(T.mean(1) - eye); do_oka /= np.linalg.norm(do_oka, axis=1, keepdims=True)
        lam = np.clip((n * do_oka).sum(1), 0, 1)                     # latarka przy oku
        dist = np.linalg.norm(T.mean(1) - eye, axis=1)
        jas = lam / (1 + (dist / 14) ** 2)
        kol = np.where((n[:, 2] >= PODLOGA_NZ)[:, None], [[150, 140, 120]], [[125, 125, 130]])
        col = kol * (0.15 + 0.85 * jas[:, None])
        img = np.full((H, W, 3), 5.0)
        zb = np.full((H, W), 1e9)
        order = np.nonzero(vis & ((n * do_oka).sum(1) > 0))[0]       # tylko ściany zwrócone do oka (od środka)
        depth = cz.mean(1)
        cmp = lambda a, b: a < b
    for k in order:
        xs, ys = sx[k], sy[k]
        x0, x1 = int(max(0, xs.min())), int(min(W - 1, xs.max())); y0, y1 = int(max(0, ys.min())), int(min(H - 1, ys.max()))
        if x1 < x0 or y1 < y0:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        d = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
        if abs(d) < 1e-12:
            continue
        a = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / d
        b = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / d
        m = (a >= -1e-6) & (b >= -1e-6) & (1 - a - b >= -1e-6)
        sub = zb[y0:y1 + 1, x0:x1 + 1]
        m &= cmp(depth[k], sub)
        sub[m] = depth[k]
        img[y0:y1 + 1, x0:x1 + 1][m] = col[k]
    Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(path)


# ------------------------------------------------------------------ losowy układ i sprawdzenie
ROZMIARY = {'maly': dict(nazwa='mała', bok=(64, 40), komory=4), 'sredni': dict(nazwa='średnia', bok=(100, 60), komory=7),
            'duzy': dict(nazwa='duża', bok=(106, 74), komory=10)}


def _przecina(a, b, c, d):
    """odcinki ab i cd przecinają się (bez wspólnych końców)"""
    def orient(p, q, r_):
        return np.sign((q[0] - p[0]) * (r_[1] - p[1]) - (q[1] - p[1]) * (r_[0] - p[0]))
    return orient(a, b, c) != orient(a, b, d) and orient(c, d, a) != orient(c, d, b)


def _linie_przecinaja(A, B):
    """łamane A i B (listy punktów) przecinają się poza wspólnymi końcami"""
    for a, b in zip(A[:-1], A[1:]):
        for c, d in zip(B[:-1], B[1:]):
            if min(np.linalg.norm(np.subtract(x, y)) for x in (a, b) for y in (c, d)) < 1e-6:
                continue
            if _przecina(a, b, c, d):
                return True
    return False


SPADEK_LOS = 22.0                # stopnie: najbardziej strome pochylenie korytarza w losowym układzie


# typy planu z opisu (losowanie): węzły = komory, krawędzie = korytarze; 'jak_dotad' = dawny ciąg pieczar co do ziarna
PLANY = {
    'korytarzowy': dict(r=(4.5, 7.5), glowne=1.0, gap=(14, 24), fala_y=0.25, petle=(0, 1), kom_h=(5.0, 7.0),
                        punkty=(2, 5), zakret=0.1, szer=(3.8, 5.2), kor_h=(4.3, 5.3)),
    'rozgaleziony': dict(r=(6, 11), glowne=0.5, extra=2, gap=(8, 14), fala_y=0.15, odnogi_z_odnog=True, petle=(0, 1),
                         kom_h=(5.5, 8.5), punkty=(1, 4), zakret=0.12, szer=(3.6, 6.5), kor_h=(4.3, 6.0)),
    'szczelinowy': dict(r=(4.5, 7), glowne=0.8, gap=(10, 18), fala_y=0.3, petle=(0, 2), kom_h=(8, 11), punkty=(1, 3),
                        zakret=0.2, szer=(3.8, 4.4), kor_h=(8, 11), przekroj='trojkatny'),
    'salowy': dict(r=(13, 19), r_maly=(10, 14), n_mnoz=0.5, glowne=1.0, gap=(11, 18), fala_y=0.2, petle=(0, 2),
                   kom_h=(9, 13), punkty=(0, 2), zakret=0.08, szer=(6, 9), kor_h=(5.5, 7)),
    'labiryntowy': dict(siatka=24.0, r=(4.2, 5.5), petle_ulamek=(0.3, 0.5), petla_dl=1.35, kom_h=(4.8, 6.0),
                        punkty=(0, 2), zakret=0.06, szer=(3.8, 4.8), kor_h=(4.3, 5.0)),
}


def _wezly_ciag(rng, n, bx, by, pp, dlugosc=None):
    """ciąg komór od lewej ku prawej (odstęp = promienie + przerwa) aż do długości (z opisu albo ~bok rozmiaru) +
    odnogi w bok (ich liczba z rozmiaru i udziału ciągu głównego)"""
    n_all = max(3, int(round(n * pp.get('n_mnoz', 1.0))))
    odnogi = int(round(n_all * (1 - pp['glowne']))) + pp.get('extra', 0)
    dlugosc = dlugosc or bx * 1.15
    faza = rng.uniform(0, 2 * math.pi)
    P, r, rodzic = [], [], []
    x = 0.0
    i = 0
    while True:
        ri = rng.uniform(*pp['r'])
        if i:
            x += r[-1] + ri + rng.uniform(*pp['gap'])
        if i >= 2 and x + ri > dlugosc:
            break
        y = pp['fala_y'] * by * math.sin(faza + i * rng.uniform(0.8, 1.4)) + rng.uniform(-0.08, 0.08) * by
        P.append([x, y])
        r.append(ri)
        rodzic.append(i - 1)
        i += 1
        if i >= 40:
            break
    m = len(P)
    sx = (P[0][0] + P[-1][0]) / 2
    for p in P:
        p[0] -= sx
    for _ in range(odnogi):
        for _proba in range(40):
            gdzie = range(1, len(P)) if pp.get('odnogi_z_odnog') else range(1, m)
            j = int(rng.choice(list(gdzie)))
            rr = rng.uniform(*pp['r']) * rng.uniform(0.7, 1.0)
            kat = rng.choice([-1, 1]) * math.pi / 2 + rng.uniform(-0.6, 0.6)
            odl = r[j] + rr + rng.uniform(*pp['gap']) * 1.2
            x, y = P[j][0] + odl * math.cos(kat), P[j][1] + odl * math.sin(kat)
            krzyz = any(_przecina(P[j], (x, y), P[q], P[rodzic[q]]) for q in range(1, len(P)) if j not in (q, rodzic[q]))
            if all(math.hypot(x - a, y - b) > rr + rb + 7 for (a, b), rb in zip(P, r)) and not krzyz                     and abs(y) < by * 0.8:
                P.append([x, y])
                r.append(rr)
                rodzic.append(j)
                break
    krok_x = (P[m - 1][0] - P[0][0]) / max(m - 1, 1)
    return P, r, rodzic, m, krok_x


def _wezly_siatka(rng, bx, by, pp, dlugosc=None):
    """labirynt: komory-skrzyżowania na lekko poruszonej siatce, drzewo przejść losowym DFS od lewej (numeracja w
    kolejności odwiedzin: rodzic zawsze wcześniej), reszta sąsiedztw siatki = kandydaci na pętle"""
    g = pp['siatka']
    cols = max(3, int(round((dlugosc or bx) / g)) + 1)
    rows = max(2, int(round(by / g)) + 1)
    poz = {(c, w): [(c - (cols - 1) / 2) * g + rng.uniform(-0.15, 0.15) * g,
                    (w - (rows - 1) / 2) * g + rng.uniform(-0.15, 0.15) * g] for c in range(cols) for w in range(rows)}
    start = (0, rows // 2)
    kol, rod, odw = [start], {start: None}, {start}
    stos = [start]
    while stos:
        c, w = stos[-1]
        sas = [(c + dc, w + dw) for dc, dw in ((1, 0), (-1, 0), (0, 1), (0, -1)) if (c + dc, w + dw) in poz
               and (c + dc, w + dw) not in odw]
        if not sas:
            stos.pop()
            continue
        nx_ = sas[int(rng.integers(len(sas)))]
        odw.add(nx_)
        rod[nx_] = (c, w)
        kol.append(nx_)
        stos.append(nx_)
    nr = {cw: i for i, cw in enumerate(kol)}
    P = [poz[cw] for cw in kol]
    r = [rng.uniform(*pp['r']) for _ in kol]
    rodzic = [nr[rod[cw]] if rod[cw] is not None else -1 for cw in kol]
    sasiedzi = sum(1 for c in range(cols) for w in range(rows) for dc, dw in ((1, 0), (0, 1)) if (c + dc, w + dw) in poz)
    return P, r, rodzic, len(P), g, max(1, int(round((sasiedzi - (len(P) - 1)) * rng.uniform(*pp['petle_ulamek']))))


def _obroc(uk):
    """północ–południe: (x, y) -> (y, -x) (wyjście z zachodu trafia na północ)"""
    f = lambda p: [round(float(p[1]), 1), round(float(-p[0]), 1)]
    for c in uk['komory']:
        c['pkt'] = f(c['pkt'])
    for k in uk['korytarze']:
        k['pkt'] = [f(p) for p in k['pkt']]
    for lst in ('wyjscia', 'ogniska'):
        for w in uk[lst]:
            w['pkt'] = f(w['pkt'])


def losuj_uklad(ziarno, rozmiar='sredni', opis=None):
    """bez opisu (plan 'jak_dotad'): ciąg pieczar od lewej ku prawej, stopniowo w dół (jak jaskinie gry, test
    2026-11-24), z odnogami w bok (ślepe pieczary) i 1-2 pętlami; korytarze kręte (2-4 punkty pośrednie), od wąskich
    przesmyków do szerokich przejść; wyjście z pierwszej (najwyższej) pieczary na lewo; ogniska w dwóch największych.
    opis (OPIS / OPIS_LICZBY): plan korytarzowy / rozgałęziony / labiryntowy / szczelinowy / salowy, kierunek, długość
    ciągu, zakres szerokości i wysokości korytarzy; przebieg 'prosty' / 'luk' = korytarze bez punktów pośrednich"""
    opis = dict(opis or {})
    plan = opis.get('plan') or 'jak_dotad'
    dlugosc = float(opis.get('dlugosc') or 0) or None
    rng = np.random.default_rng(ziarno)
    R = ROZMIARY[rozmiar]
    bx, by = R['bok']
    n = R['komory']
    pp = dict(dz_glowny=(0.6, 2.6), dz_odnoga=(-1.2, 1.2), petla_dl=2.2, kom_h=(5.5, 9.0), punkty=(1, 4), zakret=0.12,
              szer=None, kor_h=(4.3, 6.2), z_od_x=False)
    if plan == 'jak_dotad':
        if dlugosc:
            bx = max(dlugosc, (max(3, int(round(n * 0.62))) - 1) * 18.0)
        m = max(3, int(round(n * 0.62)))                         # pieczary ciągu głównego
        krok_x = bx / (m - 1)
        faza = rng.uniform(0, 2 * math.pi)
        P, r, z, rodzic = [], [], [], []
        for i in range(m):
            x = -bx / 2 + i * krok_x + rng.uniform(-0.15, 0.15) * krok_x
            y = by * 0.22 * math.sin(faza + i * rng.uniform(0.8, 1.4)) + rng.uniform(-0.08, 0.08) * by
            P.append((x, y))
            r.append(rng.uniform(8, 14) if rozmiar != 'maly' else rng.uniform(7, 11))
            rodzic.append(i - 1)
        for _ in range(n - m):                                   # odnogi: pieczara w bok od losowej pieczary ciągu
            for _proba in range(40):
                j = int(rng.integers(1, m))
                kier = rng.choice([-1, 1])
                x = P[j][0] + rng.uniform(-0.4, 0.4) * krok_x
                y = P[j][1] + kier * rng.uniform(0.35, 0.55) * by
                rr = rng.uniform(5.5, 10)
                krzyz = any(_przecina(P[j], (x, y), P[q], P[rodzic[q]]) for q in range(1, len(P)) if j not in (q, rodzic[q]))
                if all(math.hypot(x - a, y - b) > rr + rb + 7 for (a, b), rb in zip(P, r)) and abs(y) < by * 0.75 \
                        and not krzyz:
                    P.append((x, y))
                    r.append(rr)
                    rodzic.append(j)
                    break
        petle_n = None
    else:
        pp.update({k: v for k, v in PLANY[plan].items() if k in pp})
        pp['z_od_x'] = True
        if plan == 'labiryntowy':
            P, r, rodzic, m, krok_x, petle_n = _wezly_siatka(rng, bx, by, PLANY[plan], dlugosc)
            pp['dz_glowny'], pp['dz_odnoga'] = (0.2, 1.0), (-0.5, 0.5)
        else:
            q = dict(PLANY[plan])
            if rozmiar == 'maly' and 'r_maly' in q:
                q['r'] = q['r_maly']
            P, r, rodzic, m, krok_x = _wezly_ciag(rng, n, bx, by, q, dlugosc)
            petle_n = int(rng.integers(*PLANY[plan]['petle'])) if PLANY[plan]['petle'][1] > PLANY[plan]['petle'][0] else 0
            m = len(P) if plan in ('korytarzowy', 'salowy') else m
    if opis.get('przebieg') in ('prosty', 'luk'):
        pp['punkty'] = (0, 1)
    P = np.array(P, float)
    r = np.array(r)
    n = len(P)
    D = np.linalg.norm(P[:, None] - P[None], axis=2)

    def rampa(i, j):
        brzeg = lambda q: r[q] * (1 + OBRYS_KOMORA) + MIEKKO + 2.0
        return max(D[i, j] - brzeg(i) - brzeg(j), D[i, j] * 0.1)
    lim = lambda i, j: rampa(i, j) * math.tan(math.radians(SPADEK_LOS))
    z = np.zeros(n)
    for i in range(1, n):                                     # ciąg: w dół; odnogi: trochę w górę albo w dół
        j = rodzic[i]
        if pp['z_od_x']:
            dz = -rng.uniform(*pp['dz_glowny']) if P[i, 0] > P[j, 0] + 2 else rng.uniform(*pp['dz_odnoga'])
        else:
            dz = -rng.uniform(*pp['dz_glowny']) if i < m else rng.uniform(*pp['dz_odnoga'])
        z[i] = z[j] + float(np.clip(dz, -lim(i, j), lim(i, j)))
    krawedzie = [(rodzic[i], i) for i in range(1, n)]

    def przecina(a, b, c, d):
        def orient(p, q, r_):
            return np.sign((q[0] - p[0]) * (r_[1] - p[1]) - (q[1] - p[1]) * (r_[0] - p[0]))
        return orient(a, b, c) != orient(a, b, d) and orient(c, d, a) != orient(c, d, b)
    petle = int(rng.integers(1, 3)) if petle_n is None else petle_n
    for _, i, j in sorted((D[i, j], i, j) for i in range(n) for j in range(i + 1, n)
                          if (i, j) not in krawedzie and (j, i) not in krawedzie):
        if petle <= 0:
            break
        if D[i, j] > pp['petla_dl'] * krok_x or abs(z[i] - z[j]) > lim(i, j):
            continue
        if all(not przecina(P[i], P[j], P[a], P[b]) for a, b in krawedzie if len({a, b, i, j}) == 4):
            krawedzie.append((i, j))
            petle -= 1
    z = np.round(z - z.max() + 0.0, 2)
    komory = [dict(pkt=[round(float(x), 1), round(float(y), 1)], r=round(float(rr), 1), z=float(zz),
                   h=round(float(rng.uniform(*pp['kom_h'])), 1), los=int(rng.integers(1, 2 ** 31)))
              for (x, y), rr, zz in zip(P, r, z)]
    korytarze = []
    linie = []
    for e_i, (i, j) in enumerate(krawedzie):
        a, b = P[i], P[j]
        dl = np.linalg.norm(b - a)
        nrm = np.array([-(b - a)[1], (b - a)[0]]) / max(dl, 1e-9)
        # bez skrzyżowań korytarzy (skrzyżowanie = dwa poziomy, nawigacja gry ma jeden: niższy korytarz się urywał)
        for proba in range(12):
            k_pkt = int(rng.integers(*pp['punkty'])) if proba < 11 else 0
            pts = [a] + [a + (b - a) * t + nrm * rng.normal(0, pp['zakret'] * dl)
                         for t in np.sort(rng.uniform(0.2, 0.8, k_pkt))] + [b]
            if not any(_linie_przecinaja(pts, L) for L in linie):
                break
        else:
            if e_i >= n - 1:                                    # pętla: bez niej
                continue
        linie.append(pts)
        if pp['szer'] is None:
            szer = rng.uniform(6.0, 9.0) if rng.random() < 0.3 else rng.uniform(3.4, 6.0)
        else:
            szer = rng.uniform(*pp['szer'])
        korytarze.append(dict(pkt=[[round(float(v), 1) for v in q] for q in pts], szer=round(float(szer), 1),
                              h=round(float(rng.uniform(*pp['kor_h']) + (szer - 4) * 0.15), 1),
                              los=int(rng.integers(1, 2 ** 31))))
    # wyjście: z pierwszej pieczary ciągu (najwyżej) na lewo
    e = P[0] + np.array([-(r[0] + 14.0), rng.uniform(-4, 4)])
    korytarze.append(dict(pkt=[[round(float(v), 1) for v in P[0]], [round(float(v), 1) for v in e]], szer=4.2, h=4.8,
                          los=int(rng.integers(1, 2 ** 31))))
    wyjscia = [dict(pkt=[round(float(e[0] + 1.5), 1), round(float(e[1]), 1)])]
    duze = np.argsort(-r)[:2]
    ogniska = [dict(pkt=[round(float(P[i, 0]), 1), round(float(P[i, 1]), 1)]) for i in duze]
    uk = dict(komory=komory, korytarze=korytarze, wyjscia=wyjscia, ogniska=ogniska, ziarno=int(ziarno),
              rozmiar=rozmiar)
    # zakres szerokości / wysokości korytarzy z opisu (bez korytarza wyjścia)
    rng3 = np.random.default_rng(int(ziarno) + 31337)
    so, sd_ = float(opis.get('szer_od') or 0), float(opis.get('szer_do') or 0)
    wo, wd = float(opis.get('wys_od') or 0), float(opis.get('wys_do') or 0)
    for k in korytarze[:-1]:
        if so or sd_:
            a_, b_ = max(so or MIN_SZER, MIN_SZER), max(sd_ or so, so or MIN_SZER, MIN_SZER)
            k['szer'] = round(float(rng3.uniform(a_, b_)), 1)
        if wo or wd:
            a_, b_ = max(wo or MIN_STROP, MIN_STROP), max(wd or wo, wo or MIN_STROP, MIN_STROP)
            k['h'] = round(float(rng3.uniform(a_, b_)), 1)
    if opis.get('kierunek') == 'ns':
        _obroc(uk)
    if plan != 'jak_dotad' and PLANY[plan].get('przekroj') and _cecha(None, opis, 'przekroj') == 'jak_dotad':
        opis['przekroj'] = PLANY[plan]['przekroj']
    if opis:
        uk['opis'] = opis
    return uk


NAV_NZ = 0.72                    # jak podziemia_mapa: podłoga nawigacji
NAV_KROK, NAV_POKOJ = 1.0, 8.0      # m: siatka nawigacji / bok pokoju (8 m x 1 m = najwyżej 128 trójkątów, jak g31)
NAV_DZ = 0.95                        # m: największa różnica wysokości w kwadracie siatki (~44 st., jak NAV_NZ)


def nawigacja(V, F, n, krok=NAV_KROK):
    """rzadka nawigacja jak w plenerze: wysokość podłogi (trójkąty nz >= NAV_NZ) w węzłach siatki co krok m, kwadrat
    z czterema węzłami na podłodze i małą różnicą wysokości = 2 trójkąty (przeciwnie do wskazówek z góry), największy
    spójny kawałek. Granice pokoi (wielokrotności NAV_POKOJ) leżą wtedy na liniach siatki — proste przejścia.
    -> (nav_v, nav_f) w układzie modelu"""
    import nowa_mapa as nm
    pod = n[:, 2] >= NAV_NZ
    T = V[F[pod]]
    x0, y0 = np.floor(T[..., 0].min() / krok) * krok, np.floor(T[..., 1].min() / krok) * krok
    nx = int(np.ceil((T[..., 0].max() - x0) / krok)) + 2
    ny = int(np.ceil((T[..., 1].max() - y0) / krok)) + 2
    Z = np.full((nx, ny), np.nan)
    for t in T:
        lo = np.floor((t[:, :2].min(0) - [x0, y0]) / krok).astype(int)
        hi = np.ceil((t[:, :2].max(0) - [x0, y0]) / krok).astype(int)
        for i in range(max(lo[0], 0), min(hi[0], nx - 1) + 1):
            for j in range(max(lo[1], 0), min(hi[1], ny - 1) + 1):
                px, py = x0 + i * krok, y0 + j * krok
                (ax, ay, az), (bx, by, bz), (cx, cy, cz) = t
                d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
                if abs(d) < 1e-12:
                    continue
                u = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / d
                v = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / d
                w = 1 - u - v
                if u >= -1e-6 and v >= -1e-6 and w >= -1e-6:
                    z = u * az + v * bz + w * cz
                    if np.isnan(Z[i, j]) or z < Z[i, j]:      # najniższa: dno, nie półka na ścianie
                        Z[i, j] = z
    ok = ~np.isnan(Z)
    idx = -np.ones((nx, ny), np.int64)
    idx[ok] = np.arange(int(ok.sum()))
    I, J = np.nonzero(ok)
    nav_v = np.stack([x0 + I * krok, y0 + J * krok, Z[ok]], 1)
    f = []
    for i in range(nx - 1):
        for j in range(ny - 1):
            q = (idx[i, j], idx[i + 1, j], idx[i + 1, j + 1], idx[i, j + 1])
            if min(q) < 0:
                # pół kwadratu: trzy rogi na podłodze = jeden trójkąt (brzeg skosem zamiast schodków co 1 m — na ukośnym
                # wąskim przejściu schodki zjadały ~1 m i Geralt omijał niewidoczną „przeszkodę”, test 2026-11-24)
                ok3 = [v for v in q if v >= 0]
                if len(ok3) == 3:
                    zz = Z[[i, i + 1, i + 1, i], [j, j, j + 1, j + 1]]
                    zz = zz[~np.isnan(zz)]
                    if max(zz) - min(zz) <= NAV_DZ * krok:
                        f.append(tuple(ok3))
                continue
            zz = (Z[i, j], Z[i + 1, j], Z[i + 1, j + 1], Z[i, j + 1])
            if max(zz) - min(zz) > NAV_DZ * krok:
                continue
            if (i + j) % 2:
                f += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
            else:
                f += [(q[0], q[1], q[3]), (q[1], q[2], q[3])]
    nav_f = np.array(f, np.int64)
    comp = nm.components(nav_f)
    nav_f = nav_f[comp == np.bincount(comp).argmax()]
    used = np.unique(nav_f)
    remap = -np.ones(len(nav_v), np.int64)
    remap[used] = np.arange(len(used))
    return nav_v[used], remap[nav_f]


MAX_TROJKATOW = 120000           # walkmesh gry < 131 tys. (cała skorupa jest w walkmeshu)


def sprawdz(V, F, uklad):
    """-> (podłoga do chodzenia: trójkąty, kawałki, m²), ostrzeżenia [tekst]"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    n = normalne_trojkatow(V, F)
    nav = n[:, 2] >= 0.72
    Fn = F[nav]
    msg = []
    if len(F) > MAX_TROJKATOW:
        msg.append(f'za dużo trójkątów ({len(F)}, gra przyjmie do ~{MAX_TROJKATOW}): mniejsza jaskinia albo większy krok')
    if not len(Fn):
        return (0, 0, 0.0), msg + ['brak podłogi do chodzenia']
    A = coo_matrix((np.ones(len(Fn) * 3), (np.repeat(np.arange(len(Fn)), 3), Fn.ravel())), shape=(len(Fn), len(V))).tocsr()
    nk, lab = connected_components(A @ A.T, directed=False)
    pole_ = 0.5 * np.linalg.norm(np.cross(V[Fn[:, 1]] - V[Fn[:, 0]], V[Fn[:, 2]] - V[Fn[:, 0]]), axis=1)
    duze = np.bincount(lab, weights=pole_)
    # półki na ścianach (żłobienia, garby skały) to nie oderwana podłoga: kawałek wyżej niż dno pod nim się nie liczy
    c_ = V[Fn].mean(1)
    ij = np.floor(c_[:, :2]).astype(np.int64)
    ij -= ij.min(0)
    klucz = ij[:, 0] * (ij[:, 1].max() + 1) + ij[:, 1]
    dno = np.full(klucz.max() + 1, np.inf)
    np.minimum.at(dno, klucz, c_[:, 2])
    polka = np.bincount(lab, weights=(c_[:, 2] - dno[klucz] > 0.8) * pole_) > 0.5 * duze
    oderwane = int(((duze >= 4.0) & ~polka).sum()) - 1
    if oderwane > 0:
        msg.append(f'podłoga w {oderwane + 1} kawałkach — do części jaskini nie da się dojść (za stromy korytarz?)')
    kor = _przygotuj(uklad)
    for i, k in enumerate(kor):
        kg = _gesto(k)
        zk = _korytarz_z(kg, uklad.get('komory', []))
        pk = np.asarray(kg['pkt'], float)
        dl = np.linalg.norm(np.diff(pk, axis=0), axis=1)
        sp = np.abs(np.diff(zk)) / np.maximum(dl, 1e-6)
        if (sp > 0.7).any():
            msg.append(f'korytarz {i + 1}: spadek {math.degrees(math.atan(sp.max())):.0f}° — za stromo do chodzenia (do ~35°)')
    # skrzyżowanie korytarzy = dwa poziomy, a nawigacja gry ma jeden (niższy korytarz się urywa)
    for i in range(len(kor)):
        for j in range(i + 1, len(kor)):
            if _linie_przecinaja(kor[i]['pkt'], kor[j]['pkt']):
                msg.append(f'korytarze {i + 1} i {j + 1} krzyżują się — nawigacja gry ma jeden poziom (połącz je komorą)')
    # dojście po PRAWDZIWEJ nawigacji gry (rzadka, co NAV_KROK): każda komora i każde wyjście na największym kawałku
    try:
        nv, nf = nawigacja(V, F, n)
        c3 = nv[nf].mean(1)
        cele = [('komora %d' % (i + 1), c['pkt']) for i, c in enumerate(uklad.get('komory', []))] +                [('wyjście %d' % (i + 1), w['pkt']) for i, w in enumerate(uklad.get('wyjscia', []))]
        brak = [nazwa for nazwa, p in cele if np.min(np.hypot(c3[:, 0] - p[0], c3[:, 1] - p[1])) > 2.5]
        if brak:
            msg.append('nie da się dojść (nawigacja gry): ' + ', '.join(brak) + ' — za wąski albo za stromy korytarz')
        # każdy korytarz na całej długości: trójkąty nawigacji w pasie korytarza muszą tworzyć JEDEN spójny kawałek
        # obejmujący punkty wzdłuż niego (przerwa w pętli nie odcina komór, a jest błędem: test 2026-11-24)
        import nowa_mapa as _nm
        for i, k in enumerate(kor):
            P = np.asarray(_gesto(k, 1.0)['pkt'], float)
            pas = k['_zasieg'] + 1.5
            dseg = np.full(len(c3), 1e9)
            for a, b in zip(P[:-1], P[1:]):
                ab = b - a
                t = np.clip(((c3[:, 0] - a[0]) * ab[0] + (c3[:, 1] - a[1]) * ab[1]) / max(ab @ ab, 1e-9), 0, 1)
                dseg = np.minimum(dseg, np.hypot(c3[:, 0] - a[0] - t * ab[0], c3[:, 1] - a[1] - t * ab[1]))
            w_pasie = np.nonzero(dseg <= pas)[0]
            if not len(w_pasie):
                msg.append(f'korytarz {i + 1}: brak nawigacji')
                continue
            kom = _nm.components(nf[w_pasie])
            ost = []
            for p in P[1:-1] if len(P) > 2 else P:
                d = np.hypot(c3[w_pasie, 0] - p[0], c3[w_pasie, 1] - p[1])
                if d.min() < pas:
                    ost.append(kom[int(d.argmin())])
            if len(set(ost)) > 1:
                msg.append(f'korytarz {i + 1}: przerwa w nawigacji gry (za wąsko / za stromo)')
    except Exception as ex:
        msg.append(f'nawigacja: {ex!r}')
    lo, hi = V.min(0), V.max(0)
    if max(hi[0] - lo[0], hi[1] - lo[1]) > 160:
        msg.append(f'jaskinia ma {max(hi[0] - lo[0], hi[1] - lo[1]):.0f} m — gra była robiona do ~150 m')
    return (int(len(Fn)), int(nk), float(pole_.sum())), msg


def main(a):
    ts = a[0] if a and not a[0].startswith('--') else None
    uklad = UKLAD_PROBNY
    if ts:
        p = os.path.join(HERE, 'mapy', ts + '.json')
        if os.path.exists(p):
            uklad = json.load(open(p, encoding='utf-8-sig')).get('JASKINIA') or UKLAD_PROBNY
    import time
    t0 = time.time()
    V, F, podloga, info = zbuduj(uklad, uklad.get('krok', KROK))
    print(f'jaskinia: woksele {info["woksele"]} po {info["krok"]} m, {len(V)} wierzchołków, {len(F)} trójkątów, '
          f'podłoga {int(podloga.sum())}, {time.time() - t0:.1f} s; wymiary {np.round(V.max(0) - V.min(0), 1)} m')
    out = os.path.join(HERE, '_obszary', ts) if ts else os.path.join(HERE, '_obszary', '_jaskinia_proba')
    os.makedirs(out, exist_ok=True)
    np.savez_compressed(os.path.join(out, f'{ts or "proba"}_jaskinia_siatka.npz'), V=V, F=F, podloga=podloga)
    if '--podglad' in a:
        podglad(V, F, os.path.join(out, 'podglad_gora.png'))
        k0, k1 = uklad['komory'][0], (uklad.get('korytarze') or [dict(pkt=[[0, 0], [1, 0]])])[0]
        oko = [k0['pkt'][0], k0['pkt'][1], k0['z'] + 1.8]
        cel = list(k1['pkt'][1]) + [k0['z'] + 1.6]
        podglad(V, F, os.path.join(out, 'podglad_srodek.png'), (oko, cel))
        tyl = [2 * oko[0] - cel[0], 2 * oko[1] - cel[1], oko[2] + 0.4]
        podglad(V, F, os.path.join(out, 'podglad_srodek2.png'), (oko, tyl))
        print('podgląd:', out)


if __name__ == '__main__':
    main(sys.argv[1:])
