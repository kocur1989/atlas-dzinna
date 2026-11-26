# -*- coding: utf-8 -*-
r"""Kreator obszarów — etap 0: generator szkieletu lokacji (bez okna).

Rozmiar + typ + ziarno -> gotowy projekt mapy w tym samym formacie, którego używa panel Blendera i nowa_mapa.py:
  _eksperyment\mapy\<ts>.json                 konfiguracja (drogi, drzewa, trawa, strefy, wejście, moduł)
  _obszary\<ts>\<ts>_wysokosci.npy            teren (siatka STEP m, wiersz = y od -HALF)
  _obszary\<ts>\trawa\trawa_setXX.png         maski trawy (wiersz 0 = północ)
  _obszary\<ts>\kreator_podglad.png           podgląd z góry
Projekt można potem otworzyć w Blenderze (panel „Wiedźmin”, sekcja 4 „Wczytaj mapę”) albo od razu zbudować:
  --buduj   nowa_mapa.py (model, kolizja, nawigacja, lightmapy, mapa obszaru)
  --modul   + własny moduł <folder modułów gry>\<MODUL>.adv (modul\budowa_modulu.py)

Rozmiary (z pomiaru 47 obszarów gry, plan.md):
  maly    256 m mapy, ~180 m do chodzenia (dzielnice Wyzimy)
  sredni  512 m mapy, ~350 m do chodzenia (Odmęty)
  duzy   1024 m mapy, ~500 m do chodzenia (Podgrodzie)
Typy: polana (leśna polana z traktem przez las), wioska (to samo + domy z gry wzdłuż traktu drzwiami do drogi,
plac pośrodku, płoty przy części zagród, palisada dookoła z bramami na drogach), wzgorza (mocna rzeźba, głazy na
zboczach, sosny i zarośla), dolina (rzeka od brzegu do brzegu w dolinie, most tam, gdzie przecina ją droga, topole
i brzozy, trzcina nad wodą), bagno (bagno jak w grze: kępy i rozlewiska, drzewa z bagien, trzcina).
Proporcje: kwadrat albo 2:3 (poziomo / pionowo) — obszar gry wydłużony, trakt wzdłuż dłuższego boku.
Do chodzenia jest tylko obszar gry (nieregularny obrys) + pas wzdłuż dróg do brzegów mapy (strefy.py); reszta to
las na wzgórzach za „płotem”, budowany zgrubnie, żeby walkmesh mieścił się w limicie gry.

usage: generator.py --nazwa "Polana próbna" [--rozmiar maly|sredni|duzy] [--typ polana] [--ziarno 7]
                    [--buduj] [--modul]"""
import argparse, json, math, os, subprocess, sys, time, unicodedata
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
sys.path.insert(0, HERE)
import strefy
sys.stdout.reconfigure(encoding='utf-8')

MAPY = os.path.join(EKS, 'mapy')
OBSZARY = os.path.join(EKS, '_obszary')
os.makedirs(MAPY, exist_ok=True)
os.makedirs(OBSZARY, exist_ok=True)
import sciezki


def _w_grze(ts):
    """tileset zajęty w grze: luźne pliki w Data\\Meshes (inny kreator, warsztat, inny mod) — nie nadpisujemy"""
    try:
        m = os.path.join(sciezki.DATA, 'Meshes')
    except sciezki.BrakSciezki:
        return False
    return any(os.path.exists(os.path.join(m, ts + e)) for e in ('.wob', '.oct', '.mdb', '.set'))
WERSJA = 1

# rozmiar -> ustawienia nowa_mapa + promień obszaru gry (m) + skala rzeźby
ROZMIARY = {
    'maly':   dict(nazwa='Mały', HALF=128.0, STEP=1.0, TILE=64.0, LM_DENSITY=4, graj=88.0, s=1.0,
                   max_drzew=1500, wyjscia=2),
    'sredni': dict(nazwa='Średni', HALF=256.0, STEP=1.0, TILE=128.0, LM_DENSITY=4, graj=172.0, s=1.6,
                   max_drzew=3500, wyjscia=3),
    'duzy':   dict(nazwa='Duży', HALF=512.0, STEP=2.0, TILE=256.0, LM_DENSITY=2, graj=245.0, s=2.2,
                   max_drzew=6000, wyjscia=3),
}
TYPY = {'polana': 'Polana leśna', 'wioska': 'Wioska przy trakcie', 'wzgorza': 'Wzgórza',
        'dolina': 'Dolina z rzeką', 'bagno': 'Bagno', 'miasto': 'Miasto za murami', 'pola': 'Pola uprawne (zagony)',
        'pola_gra': 'Pola jak w grze (łąka i żyto)', 'bagna': 'Bagna jak w grze (tafla z wyspami)'}
# ukształtowanie terenu W OBSZARZE GRY (uwagi testerów 2026-11-23: w grze płasko, wzgórza były tylko w lesie poza
# obszarem gry): amp = typowa rozpiętość wzniesień (m, mała mapa; większe x sqrt(s)), dl = długość fali (m),
# grzbiety = udział ostrych grzbietów, polana = jak mocno spłaszczony jest środek (plac, polana)
UKSZTALTOWANIE = {
    'plaski':      dict(nazwa='Płaski', amp=1.0, dl=80.0, grzbiety=0.0, polana=1.0),
    'pofaldowany': dict(nazwa='Lekko pofałdowany', amp=4.0, dl=70.0, grzbiety=0.0, polana=0.85),
    'pagorkowaty': dict(nazwa='Pagórkowaty', amp=10.0, dl=60.0, grzbiety=0.25, polana=0.55),
    'gorzysty':    dict(nazwa='Górzysty', amp=22.0, dl=95.0, grzbiety=0.45, polana=0.35),
}
UKSZT_TYPU = {'polana': 'pofaldowany', 'wioska': 'pofaldowany', 'wzgorza': 'pagorkowaty', 'dolina': 'pagorkowaty',
              'bagno': 'plaski', 'miasto': 'plaski', 'pola': 'pofaldowany', 'pola_gra': 'pofaldowany', 'bagna': 'plaski'}
PROPORCJE = {'kwadrat': ('Kwadrat', 1.0, 1.0), 'poziomo': ('2:3 poziomo', 1.22, 0.82),
             'pionowo': ('2:3 pionowo', 0.82, 1.22)}

DROGA = {'droga': 5.0, 'sciezka': 3.0}        # typ -> szerokość (m), jak drogi.py
# drogi malowane w podłoże (drogi.STYLE -> podloze.py: nakładka = trójkąty terenu pod drogą, 4 mm wyżej): bez
# przebić terenu i przerw jak przy pasach (uwagi testerów 2026-11-23), skrzyżowania zlane w jedno
STYL_DOMYSLNY = {'droga': 'wiejska', 'sciezka': 'lesna'}


def style_drog(drogi):
    """drogi bez stylu (pasy, mapy sprzed 2026-11-23) -> styl malowany; -> ile zmienionych"""
    n = 0
    for d in drogi or []:
        if not d.get('styl') and d.get('pas', True) and 'srodek' not in d and 'brzeg' not in d:
            d['styl'] = STYL_DOMYSLNY.get(d.get('typ'), 'wiejska')
            n += 1
    return n

# gatunki SpeedTree (_obszary\baza\drzewa.json): (rodzina, waga); konkretny gatunek losowany z katalogu
LAS_GLEBOKI = [('l08_sosna', 78), ('df', 7), ('l24_brzoza', 15)]
LAS_SKRAJ = [('l08_sosna', 30), ('l08_sosenka', 25), ('l08_krzak', 25), ('l24_brzoza', 20)]
POLANA_SKRAJ = [('l08_sosenka', 30), ('l24_brzoza_m', 25), ('l08_krzak', 25), ('l24_brzoza', 20)]
SAMOTNE = [('l24_brzoza', 50), ('l08_sosna', 50)]
KRZEWY = ('l08_krzak', 'l24_brzoza_m', 'l08_zarosla', 'l17_krzak', 'l17_brzoza_m', 'l24_krzak', 'l09_krzak',
          'l25_krzak', 'l25_drzewko')         # mogą stać bliżej drogi
_RODZINY = None


def rodziny():
    """rodzina -> lista gatunków z katalogu drzew"""
    global _RODZINY
    if _RODZINY is None:
        kat = json.load(open(os.path.join(OBSZARY, 'baza', 'drzewa.json'), encoding='utf-8'))['drzewa']
        _RODZINY = {}
        for t in kat:
            _RODZINY.setdefault(t['rodzina'], []).append(t['spt'])
    return _RODZINY


def gatunek(lista, rng):
    """losowy gatunek z listy (rodzina, waga)"""
    w = np.array([x[1] for x in lista], float)
    rod = lista[rng.choice(len(lista), p=w / w.sum())][0]
    spt = rodziny().get(rod) or ['l08_sosna_01']
    return spt[rng.integers(len(spt))]


# ------------------------------------------------------------------ pomocnicze

def slug(t):
    t = t.replace('ł', 'l').replace('Ł', 'L')
    t = unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode().lower()
    return ''.join(c if c.isalnum() else '_' for c in t).strip('_') or 'mapa'


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


class Szum:
    """szum wartości (value noise) o stałej tablicy: próbkowanie w dowolnych punktach modelu"""

    def __init__(self, rng, half, dlugosc):
        self.L = float(dlugosc)
        self.half = half
        m = int(math.ceil(2 * half / self.L)) + 4
        self.t = rng.random((m, m)) * 2 - 1

    def __call__(self, x, y):
        gx = (np.asarray(x) + self.half) / self.L + 1
        gy = (np.asarray(y) + self.half) / self.L + 1
        ix, iy = np.floor(gx).astype(int), np.floor(gy).astype(int)
        fx, fy = gx - ix, gy - iy
        fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        t = self.t
        a = t[iy, ix] * (1 - fx) + t[iy, ix + 1] * fx
        b = t[iy + 1, ix] * (1 - fx) + t[iy + 1, ix + 1] * fx
        return a * (1 - fy) + b * fy


class Fbm:
    def __init__(self, rng, half, dlugosc, oktawy=4):
        self.o = [(Szum(rng, half, dlugosc / 2 ** k), 0.5 ** k) for k in range(oktawy)]
        self.norm = sum(w for _, w in self.o)

    def __call__(self, x, y):
        return sum(w * s(x, y) for s, w in self.o) / self.norm


def rozmyj(H, r, razy=2):
    """rozmycie pudełkowe (r komórek, kilka przejść ~ gauss): wygładza załamania pól odległości"""
    for _ in range(razy):
        for ax in (0, 1):
            p = np.pad(H, [(r, r) if a == ax else (0, 0) for a in (0, 1)], mode='edge')
            c = np.cumsum(p, axis=ax)
            c = np.concatenate([np.zeros_like(np.take(c, [0], axis=ax)), c], axis=ax)
            H = (np.take(c, range(2 * r + 1, c.shape[ax]), axis=ax) - np.take(c, range(0, c.shape[ax] - 2 * r - 1), axis=ax)) / (2 * r + 1)
    return H


def catmull(pts, krok):
    """krzywa Catmull-Rom przez punkty -> punkty co ~krok m"""
    p = np.asarray(pts, float)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        k = max(2, int(np.hypot(*(p2 - p1)) / 1.0))
        t = np.linspace(0, 1, k, endpoint=False)[:, None]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t ** 2 +
                          (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(p[-2][None])
    c = np.vstack(out)
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(c, axis=0).T))])
    s = np.linspace(0, d[-1], max(2, int(d[-1] / krok) + 1))
    return np.stack([np.interp(s, d, c[:, 0]), np.interp(s, d, c[:, 1])], -1)


def brzeg_mapy(kat, half):
    """punkt na brzegu kwadratowej mapy w kierunku kąta (1 m od krawędzi)"""
    dx, dy = math.cos(kat), math.sin(kat)
    r = (half - 1.0) / max(abs(dx), abs(dy))
    return np.array([dx * r, dy * r])


def wolny_tileset(area):
    taken, old = set(), None
    for fn in os.listdir(MAPY):
        if fn.endswith('.json'):
            try:
                with open(os.path.join(MAPY, fn), encoding='utf-8-sig') as fh:
                    c = json.load(fh)
            except ValueError:
                continue
            taken.add(c.get('TILESET', fn[:-5]))
            if c.get('AREA') == area:
                old = c
    if old:
        return old['TILESET'], old
    a = (area.replace('_', '') + 'xxx')[:3]
    return next(t for t in [f'zt_{a}'] + [f'zt_{a[:2]}{k}' for k in range(10)] +
                [f'zt_{a[0]}{k}{j}' for k in range(10) for j in range(10)] if t not in taken and not _w_grze(t)), None


# ------------------------------------------------------------------ generator

class Polana:
    """leśna polana: nieregularny obszar gry w lesie na wzgórzach, trakt przez las od brzegu do brzegu przez polanę,
    przy średniej/dużej mapie boczna ścieżka do trzeciego wyjścia"""

    TEREN = dict(baza_amp=2.6, baza_dl=70.0, wzg_amp=11.0, gory=16.0, polana=0.75)
    UKSZT = 'pofaldowany'                          # domyślne ukształtowanie typu
    CHARAKTER = dict(ampl=1.0, dl=1.0, grzbiety=1.0)    # mnożniki ukształtowania typu
    LISTY = dict(gleboki=LAS_GLEBOKI, skraj=LAS_SKRAJ, polana=POLANA_SKRAJ, samotne=SAMOTNE)
    TRAWY = [('trawa_set06', 'niska', 1.2), ('trawa_set07', 'wysoka', 0.6), ('trawa_set01', 'paproc', 0.5)]
    KEPY = 0.32                                    # próg szumu kęp drzew na polanie (mniej = więcej kęp)

    def __init__(self, rozmiar, ziarno, proporcje='kwadrat', uksztaltowanie=None):
        self.R = R = ROZMIARY[rozmiar]
        self.rozmiar, self.ziarno, self.proporcje = rozmiar, ziarno, proporcje
        self.uksz = uksztaltowanie if uksztaltowanie in UKSZTALTOWANIE else self.UKSZT
        ax, ay = PROPORCJE[proporcje][1:]
        self.woda, self.obiekty, self.linie = None, [], []
        self.rng = rng = np.random.default_rng(ziarno)
        self.half, self.step, s = R['HALF'], R['STEP'], R['s']
        half = self.half
        # obszar gry: nieregularny obrys wokół środka
        self.graj = R['graj']
        k = np.linspace(0, 2 * np.pi, 96, endpoint=False)
        fal = sum(rng.uniform(0.5, 1.0) * a * np.cos(n * k + rng.uniform(0, 2 * np.pi))
                  for n, a in ((2, .16), (3, .13), (4, .08), (6, .05), (9, .025)))
        r = self.graj * np.clip(1 + fal, 0.68, 1.25)
        P = np.stack([r * np.cos(k) * ax, r * np.sin(k) * ay], -1)
        lim = half - 22 * s                                       # las do brzegu mapy
        P *= np.minimum(1.0, lim / np.maximum(np.abs(P).max(1), 1e-6))[:, None]
        self.obrys = P
        # polana
        self.c = rng.uniform(-0.22, 0.22, 2) * self.graj * np.array([ax, ay])
        self.rc = 0.33 * self.graj
        # wyjścia: kąty od środka, trakt = wyjście 0 -> polana -> wyjście 1
        if proporcje == 'kwadrat':
            e0 = rng.uniform(0, 2 * np.pi)
            katy = [e0, e0 + np.pi + rng.uniform(-0.6, 0.6)]
        else:                                                     # trakt wzdłuż dłuższego boku
            e0 = (0.0 if proporcje == 'poziomo' else np.pi / 2) + rng.choice([0, np.pi]) + rng.uniform(-0.3, 0.3)
            katy = [e0, e0 + np.pi + rng.uniform(-0.3, 0.3)]
        if R['wyjscia'] > 2:
            strona = rng.choice([-1, 1])
            katy.append(e0 + strona * (np.pi / 2 + rng.uniform(-0.4, 0.4)))
        self.katy = katy
        self.drogi = []
        self.wyjscia = []
        for i, kat in enumerate(katy):
            typ = 'droga' if i < 2 else 'sciezka'
            e = brzeg_mapy(kat, half)
            self.wyjscia.append({'nazwa': f'wyjście {i + 1}', 'punkt': [round(float(e[0]), 1), round(float(e[1]), 1)],
                                 'kat': round(math.degrees(kat) % 360, 1), 'droga': typ})
        trakt = self._odcinek(katy[0])[::-1] + [self.c.tolist()] + self._odcinek(katy[1])
        self.drogi.append({'nazwa': 'Leśny trakt', 'typ': 'droga', 'szer': DROGA['droga'], 'styl': 'wiejska',
                           'pkt': np.round(catmull(trakt, 4.0), 2).tolist()})
        if len(katy) > 2:
            sc = [self.c.tolist()] + self._odcinek(katy[2], start=0.35)
            self.drogi.append({'nazwa': 'Ścieżka', 'typ': 'sciezka', 'szer': DROGA['sciezka'], 'styl': 'lesna',
                               'pkt': np.round(catmull(sc, 4.0), 2).tolist()[2:]})
        # wejście: na trakcie, 30 m od brzegu mapy
        p = np.array(self.drogi[0]['pkt'])
        d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        j = int(np.searchsorted(d, 30.0 * s))
        self.entry = p[j]
        self.entry_dir = p[min(j + 3, len(p) - 1)] - p[j]

    def _promien_obrysu(self, kat):
        k = np.arctan2(self.obrys[:, 1], self.obrys[:, 0])
        r = np.hypot(self.obrys[:, 0], self.obrys[:, 1])
        i = np.argmin(np.abs(np.angle(np.exp(1j * (k - kat)))))
        return r[i]

    def _odcinek(self, kat, start=0.0):
        """punkty kontrolne od polany do brzegu mapy w kierunku kąta (bez samej polany)"""
        rng, half = self.rng, self.half
        e = brzeg_mapy(kat, half)
        rb = self._promien_obrysu(kat)
        b = np.array([math.cos(kat), math.sin(kat)]) * rb
        prost = np.array([-math.sin(kat), math.cos(kat)])
        pts = []
        for t in (0.35, 0.7):
            if t < start:
                continue
            m = self.c + (b - self.c) * t + prost * rng.uniform(-0.2, 0.2) * self.graj
            pts.append(m.tolist())
        pts.append((b + prost * rng.uniform(-0.06, 0.06) * self.graj).tolist())
        f = b + (e - b) * 0.5 + prost * rng.uniform(-0.15, 0.15) * np.hypot(*(e - b))
        pts.append(f.tolist())
        pts.append(e.tolist())
        return pts

    # -------------------------------------------------------------- teren
    def teren(self):
        half, step, s, rng = self.half, self.step, self.R['s'], self.rng
        n = int(round(2 * half / step)) + 1
        c = np.linspace(-half, half, n)
        X, Y = np.meshgrid(c, c)
        self.n, self.X, self.Y = n, X, Y
        wewn = strefy.in_poly(X, Y, self.obrys.tolist())
        self.d_out = strefy.distance(wewn, step, 4 * half)          # odległość od obszaru gry (0 w środku)
        self.d_in = strefy.distance(~wewn, step, 4 * half)          # odległość od brzegu obszaru gry (wewnątrz)
        droga = np.zeros_like(wewn)
        pts, hw = strefy.road_samples(self.drogi, half)
        strefy._stamp(droga, -half, step, pts, hw)
        self.d_road = strefy.distance(droga, step, 4 * half)
        self.wewn = wewn
        # rzeźba
        T = self.TEREN
        U, Ch = UKSZTALTOWANIE[self.uksz], self.CHARAKTER
        amp = U['amp'] * Ch['ampl'] * math.sqrt(s)
        # rzeźba w CAŁEJ mapie (także w obszarze gry): fbm ~ ±0.5 amp, plus ostre grzbiety; przy drogach łagodniej
        # (budowa i tak wyrównuje podłoże pod drogą: drogi.carve)
        f1 = Fbm(rng, half, U['dl'] * Ch['dl'] * s, 4)(X, Y)
        f2 = Fbm(rng, half, U['dl'] * Ch['dl'] * s * 1.3, 3)(X, Y)
        grzb = (1 - np.clip(np.abs(f2) * 3.0, 0, 1)) ** 2
        hwm0 = DROGA['droga'] / 2
        lagodnie = 0.3 + 0.7 * smooth(hwm0 + 2, hwm0 + 26 * s, self.d_road)
        baza = (f1 * 1.5 + U['grzbiety'] * Ch['grzbiety'] * grzb) * amp * lagodnie
        wzg = (Fbm(rng, half, 55 * s, 3)(X, Y) * 0.5 + 0.5) * T['wzg_amp'] * s
        las = smooth(0, 30 * s, self.d_out)
        brzeg = half - (np.abs(X) ** 6 + np.abs(Y) ** 6) ** (1 / 6)      # zaokrąglony kwadrat: bez ukośnych grzbietów
        gory = (T['gory'] * s + 0.6 * amp) * smooth(45 * s, 0, brzeg)      # obrzeże wyżej niż wzgórza w środku
        hwm = DROGA['droga'] / 2
        korytarz = 0.2 + 0.8 * smooth(hwm + 3, hwm + 28 * s, self.d_road)   # drogi przez las dolinami
        H = baza + (wzg * las + gory) * korytarz
        # polana spłaszczona
        dc = np.hypot(X - self.c[0], Y - self.c[1])
        wc = smooth(self.rc, self.rc * 0.45, dc) * T['polana'] * U['polana']
        hc = float(H.flat[np.argmin(dc)])
        H = H - wc * (H - hc)
        H = self._teren_typu(H)
        H = rozmyj(H, max(1, int(round(3 / step))))
        H -= H.min()
        self.H = H
        return H

    def _teren_typu(self, H):
        return H

    def _wyklucz(self, x, y):
        """punkty, gdzie drzewo nie może stać (woda) -> maska"""
        return np.zeros(np.shape(x), bool)

    def _maski_typu(self, X, Y, maski):
        pass

    def _kolor_typu(self, kol):
        return kol

    # -------------------------------------------------------------- drzewa
    def drzewa(self):
        half, step, s, rng = self.half, self.step, self.R['s'], self.rng
        kat = json.load(open(os.path.join(OBSZARY, 'baza', 'drzewa.json'), encoding='utf-8'))['drzewa']
        promien = {t['spt']: t['promien'] for t in kat}

        def pole(a, x, y):
            n = self.n
            gx = np.clip(np.round((x + half) / step).astype(int), 0, n - 1)
            gy = np.clip(np.round((y + half) / step).astype(int), 0, n - 1)
            return a[gy, gx]

        def losuj(lista):
            return gatunek(lista, rng)

        ile = int((2 * half) ** 2 / 9)
        P = rng.uniform(-half + 1, half - 1, (ile, 2))
        x, y = P[:, 0], P[:, 1]
        dout, din, droad = pole(self.d_out, x, y), pole(self.d_in, x, y), pole(self.d_road, x, y)
        dc = np.hypot(x - self.c[0], y - self.c[1])
        dent = np.hypot(x - self.entry[0], y - self.entry[1])
        hwm = DROGA['droga'] / 2
        # rodzaj miejsca i odstęp
        las = dout > 0
        skraj_lasu = las & (dout < 14 * s)
        skraj_pol = ~las & (din < 14)
        gest = Fbm(rng, half, 40, 3)(x, y)                            # gęstsze i rzadsze płaty lasu
        kepy = Fbm(rng, half, 22, 2)(x, y)                            # kępy drzew na polanie
        r = np.where(las, (6.0 + 7.0 * smooth(0, 70 * s, dout)) * (1.0 - 0.35 * gest),
                     np.where(skraj_pol, 7.0, np.where(kepy > self.KEPY, 6.0, 14.0)))
        prob = np.where(las, np.where((gest < -0.45) & (dout > 10), 0.15, 1.0),
                        np.where(skraj_pol, 0.6 * (1 - din / 14) + 0.3 * (kepy > 0.25),
                                 np.where(kepy > self.KEPY, 0.7, 0.01)))
        ok = (rng.random(ile) < prob) & (droad > hwm + 1.5) & (dc > self.rc * 0.8) & (dent > 9) & ~self._wyklucz(x, y)
        idx = np.nonzero(ok)[0]
        idx = idx[np.argsort(r[idx], kind='stable')]                 # gęste miejsca najpierw
        cell = 6.0
        siatka = {}
        wynik = []
        for i in idx:
            px, py, ri = x[i], y[i], r[i]
            L = self.LISTY
            if las[i] and not skraj_lasu[i]:
                lista = L['gleboki']
            elif las[i]:
                lista = L['skraj']
            elif skraj_pol[i]:
                lista = L['polana']
            else:
                lista = L['samotne']
            spt = losuj(lista)
            krzew = spt.startswith(KRZEWY)
            if not krzew and droad[i] < hwm + 3.5:
                continue
            gx, gy = int((px + half) // cell), int((py + half) // cell)
            zasieg = int(math.ceil(ri / cell))
            blisko = False
            for ax in range(gx - zasieg, gx + zasieg + 1):
                for ay in range(gy - zasieg, gy + zasieg + 1):
                    for qx, qy, qr in siatka.get((ax, ay), ()):
                        if (qx - px) ** 2 + (qy - py) ** 2 < min(ri, qr) ** 2:
                            blisko = True
                            break
                    if blisko:
                        break
                if blisko:
                    break
            if blisko:
                continue
            siatka.setdefault((gx, gy), []).append((px, py, ri))
            wynik.append([spt, round(float(px), 2), round(float(py), 2), round(float(rng.uniform(-180, 180)), 1),
                          float(dout[i])])
        if len(wynik) > self.R['max_drzew']:                          # przerzedź najgłębszy las
            wynik.sort(key=lambda t: t[4])
            wynik = wynik[:self.R['max_drzew']]
        self.lista_drzew = [t[:4] for t in wynik]
        return self.lista_drzew

    # -------------------------------------------------------------- trawa
    def trawa(self, ts):
        from PIL import Image
        half, rng = self.half, self.rng
        res = 512
        c = (np.arange(res) + 0.5) / res * 2 * half - half
        X, Y = np.meshgrid(c, c[::-1])                               # wiersz 0 = północ
        n, step = self.n, self.step
        gx = np.clip(np.round((X + half) / step).astype(int), 0, n - 1)
        gy = np.clip(np.round((Y + half) / step).astype(int), 0, n - 1)
        dout, din, droad = self.d_out[gy, gx], self.d_in[gy, gx], self.d_road[gy, gx]
        sz = Fbm(rng, half, 30)(X, Y) * 0.5 + 0.5
        sz2 = Fbm(rng, half, 18)(X, Y) * 0.5 + 0.5
        hw = DROGA['droga'] / 2
        poza_droga = smooth(hw * 0.6, hw + 1.0, droad)
        otwarte = (dout <= 0) | (droad < hw + 6)
        dc = np.hypot(X - self.c[0], Y - self.c[1])
        niska = np.where(otwarte, 0.55 + 0.45 * sz, 0.35) * poza_droga
        wysoka = smooth(0.5, 0.7, sz2) * smooth(self.rc * 1.1, self.rc * 0.6, dc) * poza_droga
        paproc = smooth(14, 0, np.where(dout > 0, 0, din)) * 0.5 + smooth(0, 10, dout) * 0.6
        paproc = paproc * smooth(0.35, 0.6, sz) * poza_droga
        maski = {'niska': niska, 'wysoka': wysoka, 'paproc': paproc, 'poza_droga': poza_droga, 'szum': sz,
                 'gx': gx, 'gy': gy}
        self._maski_typu(X, Y, maski)
        katalog = os.path.join(OBSZARY, ts, 'trawa')
        os.makedirs(katalog, exist_ok=True)
        for fn in os.listdir(katalog):                           # maski poprzedniego typu tej mapy
            if fn.startswith('trawa_') and fn.endswith('.png'):
                os.remove(os.path.join(katalog, fn))
        warstwy = []
        for zestaw, rola, gest in self.TRAWY:
            maska = maski[rola]
            p = os.path.join(katalog, f'{zestaw}.png')
            Image.fromarray(np.clip(maska * 255, 0, 255).astype(np.uint8), 'L').save(p)
            warstwy.append({'zestaw': zestaw, 'gestosc': gest, 'maska': f'_obszary/{ts}/trawa/{zestaw}.png'})
        return {'rozdzielczosc': res, 'warstwy': warstwy}

    # -------------------------------------------------------------- podgląd
    def podglad(self, path, tytul, linie):
        from PIL import Image, ImageDraw, ImageFont
        half, H = self.half, self.H
        W = 900
        gy, gx = np.gradient(H, self.step)
        sw = np.clip(0.75 + (-gx * 0.6 + gy * 0.6) * 0.9, 0.35, 1.25)       # światło z północnego zachodu
        las = smooth(0, 6, self.d_out)
        kol = np.stack([150 - 95 * las, 175 - 80 * las, 95 - 55 * las], -1)
        hw = DROGA['droga'] / 2
        kol = np.where((self.d_road < hw)[..., None], np.array([170, 140, 95]), kol)
        kol = self._kolor_typu(kol)
        img = np.clip(kol * sw[..., None], 0, 255).astype(np.uint8)[::-1]
        im = Image.fromarray(img, 'RGB').resize((W, W), Image.BILINEAR)
        d = ImageDraw.Draw(im)
        m = lambda x, y: ((x + half) / (2 * half) * W, (half - y) / (2 * half) * W)
        sk = W / (2 * half)
        for spt, x, y, _ in self.lista_drzew:
            rr = max(1.5, (1.2 if spt.startswith(KRZEWY) else 2.6) * sk)
            px, py = m(x, y)
            d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=(30, 60, 30) if not spt.startswith(KRZEWY) else (70, 95, 45))
        maluj_wode(d, self.woda, m, sk)
        for o in getattr(self, 'obiekty', []):
            import obiekty as ob
            if ob.baza(o['szablon'][3:]) in ob.LINIE_ID:
                L = float(ob.obrys(o['szablon'][3:])['dlugosc']) * float(o.get('skala', 1))
                a = math.radians(ob.kat(o['quat']))
                x0, y0 = o['pos'][:2]
                d.line([m(x0, y0), m(x0 + L * math.cos(a), y0 + L * math.sin(a))],
                       fill=(105, 75, 45) if ob.baza(o['szablon'][3:]) == 'og04' else (200, 175, 125), width=3)
            elif o['szablon'] in ob.SKALY:
                rr = max(2.5, (ob.SKALY[o['szablon']][1] or 0.6) * float(o.get('skala', 1)) * sk)
                px, py = m(*o['pos'][:2])
                d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=(150, 148, 142), outline=(60, 60, 60))
            else:
                for poly in ob.wielokaty(o):
                    d.polygon([m(*q) for q in poly], fill=(158, 112, 78), outline=(60, 40, 25))
        d.line([m(*p) for p in self.obrys.tolist() + [self.obrys[0].tolist()]], fill=(250, 220, 90), width=2)
        for w in self.wyjscia:
            px, py = m(*w['punkt'])
            d.ellipse([px - 7, py - 7, px + 7, py + 7], fill=(210, 40, 40), outline=(255, 255, 255))
        px, py = m(*self.entry)
        d.polygon([(px, py - 9), (px + 8, py + 6), (px - 8, py + 6)], fill=(255, 255, 255), outline=(0, 0, 0))
        try:
            f1 = ImageFont.truetype(r'C:\Windows\Fonts\segoeuib.ttf', 22)
            f2 = ImageFont.truetype(r'C:\Windows\Fonts\segoeui.ttf', 16)
        except OSError:
            f1 = f2 = ImageFont.load_default()
        pas = Image.new('RGB', (W, 34 + 22 * len(linie)), (24, 24, 24))
        dp = ImageDraw.Draw(pas)
        dp.text((12, 4), tytul, font=f1, fill=(240, 240, 240))
        for i, l in enumerate(linie):
            dp.text((12, 34 + 22 * i), l, font=f2, fill=(200, 200, 200))
        out = Image.new('RGB', (W, W + pas.height))
        out.paste(pas, (0, 0))
        out.paste(im, (0, pas.height))
        # podziałka 50 m
        d2 = ImageDraw.Draw(out)
        y0 = out.height - 18
        d2.line([(14, y0), (14 + 50 * sk, y0)], fill=(255, 255, 255), width=3)
        d2.text((18 + 50 * sk, y0 - 10), '50 m', font=f2, fill=(255, 255, 255))
        out.save(path)


class Wioska(Polana):
    """Polana + zabudowa: domy z gry (wiejskie, z drzwiami) po obu stronach dróg, drzwiami do drogi, wolny plac
    pośrodku, płoty przy części zagród, palisada wzdłuż obszaru gry (bramy tam, gdzie wychodzą drogi)"""

    def hsample(self, x, y):
        n, half, step, H = self.n, self.half, self.step, self.H
        gx = float(np.clip((x + half) / step, 0, n - 1.0001))
        gy = float(np.clip((y + half) / step, 0, n - 1.0001))
        ix, iy = int(gx), int(gy)
        fx, fy = gx - ix, gy - iy
        return float((H[iy, ix] * (1 - fx) + H[iy, ix + 1] * fx) * (1 - fy) +
                     (H[iy + 1, ix] * (1 - fx) + H[iy + 1, ix + 1] * fx) * fy)

    def d_in_w(self, P):
        """odległość punktów od brzegu obszaru gry (wewnątrz > 0, na zewnątrz 0)"""
        P = np.asarray(P, float).reshape(-1, 2)
        gx = np.clip(np.round((P[:, 0] + self.half) / self.step).astype(int), 0, self.n - 1)
        gy = np.clip(np.round((P[:, 1] + self.half) / self.step).astype(int), 0, self.n - 1)
        return np.where(self.d_out[gy, gx] > 0, 0.0, self.d_in[gy, gx])

    def zabudowa(self):
        import obiekty as ob
        rng = np.random.default_rng(self.ziarno + 7)
        domy = [b for b in ob.budynki() if b['obszar'] in ob.WIEJSKIE and b['rodzaj'] in ob.RODZAJE_DOMOW
                and b['drzwi'] and 4 <= min(b['rozmiar'][:2]) and max(b['rozmiar'][:2]) <= 17
                and ob.drzwi_kierunek(b['id']) is not None]
        self.obiekty, self.linie, polys_all, kola = [], [], [], []
        if not domy:
            return
        for dr in self.drogi:
            p = np.array(dr['pkt'], float)
            hw = dr['szer'] / 2
            dl = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
            for strona in (1, -1):
                sdist = 0.0
                while sdist < dl[-1] - 5:
                    b = domy[rng.integers(len(domy))]
                    r = max(b['rozmiar'][:2]) / 2
                    s_c = sdist + r
                    if s_c > dl[-1]:
                        break
                    i = min(int(np.searchsorted(dl, s_c)), len(p) - 2)
                    t = p[i + 1] - p[i]
                    t = t / (np.hypot(*t) or 1)
                    nrm = np.array([-t[1], t[0]]) * strona
                    srodek = np.array([np.interp(s_c, dl, p[:, 0]), np.interp(s_c, dl, p[:, 1])])
                    pos = srodek + nrm * (hw + 3.0 + r * 0.75)
                    do_drogi = math.degrees(math.atan2(-nrm[1], -nrm[0]))
                    yaw = do_drogi - ob.drzwi_kierunek(b['id'])
                    o = {'szablon': f'zb_{b["id"]}', 'nazwa': f'{b["id"]} {b["nazwa"]}',
                         'pos': [round(float(pos[0]), 3), round(float(pos[1]), 3), 0.0], 'quat': ob.quat(yaw),
                         'skala': 1.0, 'kreator': 'bud'}
                    polys = ob.wielokaty(o)
                    V = np.vstack(polys) if polys else pos[None]
                    ok = (self.d_in_w(V).min() > 4.0 and np.hypot(*(pos - self.c)) > 14.0
                          and ob.odl_od_drog(V, self.drogi).min() > 1.0
                          and all(np.hypot(*(pos - q)) > r + rq + 2.0 for q, rq in kola))
                    if not ok:
                        sdist += 4.0
                        continue
                    z = ob.splaszcz_pod(self.H, self.X, self.Y, self.step, polys)
                    o['pos'][2] = round(float(z), 3)
                    self.obiekty.append(o)
                    polys_all += polys
                    kola.append((pos, r))
                    # zagroda z płotem za domem (co trzeci-czwarty dom)
                    if rng.random() < 0.35:
                        self._zagroda(o, b, polys, nrm, polys_all, kola, rng)
                    sdist += 2 * r + rng.uniform(4.0, 9.0)
        # palisada wzdłuż obszaru gry, 5 m do środka (co trzeci punkt obrysu)
        P = self.obrys[::3]
        rr = np.hypot(P[:, 0], P[:, 1])
        Pin = P * ((rr - 5.0) / rr)[:, None]
        self.linie.append({'id': len(self.linie) + 1, 'rodzaj': 'og04', 'punkty': np.round(Pin, 2).tolist(),
                           'zamknieta': True})
        for ln in self.linie:
            nowe, _ = ob.odcinki_linii(ln, self.drogi, self.hsample)
            self.obiekty += nowe
        # drzewa: nie w budynkach i zagrodach, środek wioski przerzedzony
        self.lista_drzew, _ = ob.wytnij_drzewa(self.lista_drzew, polys=polys_all, promien=2.5)
        for ln in self.linie:
            pts = ln['punkty'] + ([ln['punkty'][0]] if ln.get('zamknieta') else [])
            self.lista_drzew, _ = ob.wytnij_drzewa(self.lista_drzew, punkty=pts, promien=1.8)
        T = np.array([[t[1], t[2]] for t in self.lista_drzew]) if self.lista_drzew else np.zeros((0, 2))
        srodek = self.d_in_w(T) > 10 if len(T) else np.zeros(0, bool)
        self.lista_drzew = [t for t, w in zip(self.lista_drzew, srodek) if not w or rng.random() < 0.3]

    def _zagroda(self, o, b, polys, nrm, polys_all, kola, rng):
        """płot w kształcie U za domem (od strony przeciwnej do drogi)"""
        import obiekty as ob
        V = np.vstack(polys)
        pos = np.array(o['pos'][:2])
        tyl = nrm                                                   # nrm: od drogi do domu
        bok = np.array([-tyl[1], tyl[0]])
        rel = V - pos
        szer = float(np.abs(rel @ bok).max()) + 2.0
        za = float((rel @ tyl).max())
        gl = rng.uniform(7.0, 12.0)
        start = tyl * (za * 0.35)                                   # płot zaczyna się przy bokach domu, nie przy drodze
        A = pos + bok * szer + start
        B = pos + bok * szer + tyl * (za + gl)
        Cc = pos - bok * szer + tyl * (za + gl)
        D = pos - bok * szer + start
        pts = np.array([A, B, Cc, D])
        if self.d_in_w(pts).min() < 3.0 or ob.odl_od_drog(pts, self.drogi).min() < 1.0:
            return
        for q, rq in kola[:-1]:
            if np.min(np.hypot(*(pts - q).T)) < rq + 0.5:
                return
        rodzaj = ['og01', 'og05', 'og03'][rng.integers(3)]
        self.linie.append({'id': len(self.linie) + 1, 'rodzaj': rodzaj, 'punkty': np.round(pts, 2).tolist()})
        ramka = np.array([A, B, Cc, D])
        polys_all.append(ramka)
        kola.append(((A + Cc) / 2, float(np.hypot(*(A - Cc))) / 2))


class Miasto(Wioska):
    """miasto za murami (MIASTA_PLAN.md, miasto_siec.py): płaski teren w murach, rynek, ulice brukowane, pierzeje
    z budynków z gry (miasto_budynki.py), palisada z bramami na traktach, podwórza z klepiskiem, las za miastem"""
    UKSZT = 'plaski'
    MARGINES = 28.0                                 # m obszaru gry za murem (podgrodzie, trakty)
    KLUCZ_OKNA = 'MIASTO'                           # parametry okna „Miasto…” zapisywane w mapie
    # promień muru (x obszar gry), bramy (0 = z ziarna), ulica podmurna ('auto' = z ziarna), budynki z gry
    PARAMETRY = {'promien': 0.78, 'bramy': 0, 'podmurna': 'auto', 'budynki': True}

    def __init__(self, rozmiar, ziarno, proporcje='kwadrat', uksztaltowanie=None, parametry=None):
        super().__init__(rozmiar, ziarno, 'kwadrat', uksztaltowanie)
        import miasto_siec as ms
        s, half = self.R['s'], self.half
        self.parametry = p = {**self.PARAMETRY, **{k: v for k, v in (parametry or {}).items() if k in self.PARAMETRY}}
        self.m = m = ms.Miasto(ziarno, half=half, promien=self.graj * float(p['promien']), bramy=int(p['bramy']) or None,
                               podmurna={'tak': True, 'nie': False}.get(p['podmurna']), budynki=bool(p['budynki']))
        k = np.linspace(0, 2 * np.pi, 96, endpoint=False)
        r = m._promien(k) + self.MARGINES * s
        P = np.stack([r * np.cos(k), r * np.sin(k)], -1)
        lim = half - 22 * s
        P *= np.minimum(1.0, lim / np.maximum(np.abs(P).max(1), 1e-6))[:, None]
        self.obrys = P
        self.c, self.rc = np.zeros(2), m.R
        nazwy = {'glowna': 'Ulica', 'podmurna': 'Ulica podmurna', 'boczna': 'Uliczka', 'zaulek': 'Zaułek',
                 'trakt': 'Trakt'}
        self.drogi, self.wyjscia, self.katy = [], [], []
        for u in m.ulice:
            self.drogi.append({'nazwa': nazwy[u['rodzaj']], 'typ': 'droga' if u['szer'] >= 5 else 'sciezka',
                               'szer': u['szer'], 'styl': ms.STYL[u['rodzaj']], 'pkt': np.round(u['pkt'], 2).tolist()})
            if u['rodzaj'] == 'trakt':
                e = u['pkt'][-1]
                kat = math.atan2(e[1], e[0])
                self.katy.append(kat)
                self.wyjscia.append({'nazwa': f'wyjście {len(self.wyjscia) + 1}',
                                     'punkt': [round(float(e[0]), 1), round(float(e[1]), 1)],
                                     'kat': round(math.degrees(kat) % 360, 1), 'droga': 'droga'})
        # wejście: na pierwszym trakcie, 30 m od brzegu mapy, przodem do miasta
        p = next(u['pkt'] for u in m.ulice if u['rodzaj'] == 'trakt')[::-1]
        d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        j = int(np.searchsorted(d, 30.0 * s))
        self.entry = p[j]
        self.entry_dir = p[min(j + 3, len(p) - 1)] - p[j]

    def _r_muru(self, X, Y):
        return self.m._promien(np.arctan2(Y, X))

    def _teren_typu(self, H):
        X, Y = self.X, self.Y
        rr = np.hypot(X, Y)
        rm = self._r_muru(X, Y)
        w = smooth(rm + 30 * self.R['s'], rm + 8, rr)            # 1 w murach, łagodne przejście za nimi
        hc = float(H[self.n // 2, self.n // 2])
        a = self.rng.uniform(0, 2 * np.pi)
        spad = (X * math.cos(a) + Y * math.sin(a)) * 0.012          # lekki spadek (1,2 cm/m), żeby nie było jak stół
        return H - w * (H - hc - spad)

    def drzewa(self):
        super().drzewa()
        rm = lambda x, y: float(self.m._promien(math.atan2(y, x)))
        self.lista_drzew = [t for t in self.lista_drzew if math.hypot(t[1], t[2]) > rm(t[1], t[2]) + 7.0]

    def zabudowa(self):
        import obiekty as ob
        self.obiekty, self.linie = [], []
        for o in self.m.obiekty:
            o = dict(o, pos=list(o['pos']))
            polys = ob.wielokaty(o)
            if polys:
                o['pos'][2] = round(float(ob.splaszcz_pod(self.H, self.X, self.Y, self.step, polys)), 3)
            self.obiekty.append(o)
        if ob.obrys('mg01') and ob.obrys('mm080'):
            # mur kamienny z basztami i bramami (budynki_gry/mury_miejskie.py; palisada dawała wieś - test 2026-11-24)
            for e in self.m.mur_kamienny():
                x, y = e['xy']
                if e['szablon'].startswith('zb_mm'):
                    a = math.radians(e['yaw'])
                    z = min(self.hsample(x + math.cos(a) * e['dl'] * f, y + math.sin(a) * e['dl'] * f)
                            for f in (0.0, 0.5, 1.0))
                else:
                    z = min(self.hsample(x + e['r'] * math.cos(k), y + e['r'] * math.sin(k))
                            for k in np.linspace(0, 2 * np.pi, 8, endpoint=False))
                self.obiekty.append({'szablon': e['szablon'], 'nazwa': e['nazwa'],
                                     'pos': [round(float(x), 3), round(float(y), 3), round(float(z) - 0.05, 3)],
                                     'quat': ob.quat(e['yaw']), 'skala': 1.0, 'kreator': 'mur'})
        else:
            # zasoby bez murów miejskich (stary krok zasobów): palisada po obwodzie, bramy na traktach
            self.linie.append({'id': 1, 'rodzaj': 'og04', 'punkty': np.round(self.m.mur[::3], 2).tolist(),
                               'zamknieta': True})
            for ln in self.linie:
                nowe, _ = ob.odcinki_linii(ln, self.drogi, self.hsample)
                self.obiekty += nowe
        rm = lambda x, y: float(self.m._promien(math.atan2(y, x)))
        self.lista_drzew = [t for t in self.lista_drzew if math.hypot(t[1], t[2]) > rm(t[1], t[2]) + 7.0]

    def trawa(self, ts):
        """trawa jak w polanie, ale w murach tylko niska na podwórzach; podłoże: klepisko na podwórzach,
        bruk na rynku (ulice malują się same jako drogi brukowane)"""
        from PIL import Image, ImageFilter
        wynik = super().trawa(ts)
        m = self.m
        res = wynik['rozdzielczosc']
        w_mur = Image.fromarray((m.wnetrze[::-1] * 255).astype(np.uint8), 'L').filter(ImageFilter.MaxFilter(9))
        podworza = m.wnetrze & ~m.m_ulice & ~m.m_rynek
        p_im = Image.fromarray((podworza[::-1] * 255).astype(np.uint8), 'L').filter(ImageFilter.MinFilter(5))
        w_mur = np.asarray(w_mur.resize((res, res), Image.BILINEAR), np.float32) / 255
        p_g = np.asarray(p_im.resize((res, res), Image.BILINEAR), np.float32) / 255
        for war in wynik['warstwy']:
            path = os.path.join(EKS, war['maska'])
            M = np.asarray(Image.open(path).convert('L'), np.float32) / 255
            M = M * (1 - w_mur) + M * w_mur * p_g * (0.45 if war['zestaw'] == 'trawa_set06' else 0.0)
            Image.fromarray(np.clip(M * 255, 0, 255).astype(np.uint8), 'L').save(path)
        # podłoże: maski w _obszary/<ts>/podloze (wiersz 0 = północ)
        kat = os.path.join(OBSZARY, ts, 'podloze')
        os.makedirs(kat, exist_ok=True)
        warstwy = []
        for tex, maska, rozm, sila in (('trn_ziemia_02', podworza, 3, 0.85), ('trn_brukszar_01', m.m_rynek, 1, 1.0)):
            im = Image.fromarray((maska[::-1] * 255 * sila).astype(np.uint8), 'L')
            im = im.filter(ImageFilter.GaussianBlur(rozm))
            p = os.path.join(kat, f'miasto_{tex}.png')
            im.save(p)
            warstwy.append({'tekstura': tex, 'skala': 4.0, 'maska': f'_obszary/{ts}/podloze/miasto_{tex}.png'})
        self.podloze = {'px_na_m': 16, 'warstwy': warstwy}
        return wynik


KOLOR_WODY = (70, 110, 150)
KOLOR_ZBIORNIKA = {'jezioro': (70, 110, 150), 'staw': (76, 114, 136), 'rozlewisko': (98, 132, 140)}


def krzywa_rzeki(r):
    """rzeka (wpis z WODA "rzeki" albo stary WODA ze "strumien") -> (punkty ~co 1 m, szerokości wody w nich):
    ta sama gładka krzywa przez punkty i te same szerokości co woda.Ciek"""
    import woda as wd
    pts = np.asarray(r.get('pkt') or r.get('strumien'), float)
    if len(pts) < 2:
        return pts, np.full(len(pts), 4.0)
    P = wd._catmull(pts, 1.0)
    if len(P) < 2 or np.hypot(*(P[-1] - pts[-1])) > 1e-6:
        P = np.vstack([P, pts[-1]])
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(P, axis=0).T))])
    if r.get('szerokosci'):
        rs = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
        w = np.interp(s / max(s[-1], 1e-9), rs / max(rs[-1], 1e-9), np.asarray(r['szerokosci'], float))
    else:
        w0, w1 = r.get('szerokosc', [2.5, 4.5])
        w = w0 + (w1 - w0) * s / max(s[-1], 1e-9)
    return P, w


def obrys_zbiornika(z, krok=1.0):
    """zbiornik (WODA "zbiorniki") -> obrys brzegu, jak w woda.Zbiornik (gładki przez punkty albo wielokąt)"""
    import woda as wd
    ob = np.asarray(z['obrys'], float)
    return wd._catmull_zamkniety(ob, krok) if z.get('gladki', True) and len(ob) >= 3 else ob


def _bagna(woda):
    b = woda.get('bagno')
    return b if isinstance(b, list) else [b] if b else []


def rysuj_wode(woda):
    """WODA -> elementy do narysowania: ('pas', pkt, szerokości) rzeka, ('wielokat', pkt, kolor),
    ('most', [a, b], szer)"""
    out = []
    if not woda:
        return out
    for z in woda.get('zbiorniki') or []:
        out.append(('wielokat', obrys_zbiornika(z).tolist(), KOLOR_ZBIORNIKA.get(z.get('rodzaj'), KOLOR_WODY)))
    if woda.get('jezioro'):
        j = woda['jezioro']
        k = np.linspace(0, 2 * np.pi, 40)
        out.append(('wielokat', np.stack([j['srodek'][0] + j['promien'] * np.cos(k),
                                          j['srodek'][1] + j['promien'] * np.sin(k)], -1).tolist(), KOLOR_WODY))
    for r in ([woda] if woda.get('strumien') else []) + list(woda.get('rzeki') or []):
        P, w = krzywa_rzeki(r)
        out.append(('pas', P.tolist(), w.tolist()))
    for b in _bagna(woda):
        if b.get('maska'):                               # bagno z maski (typ 'bagna'): obraz wody na całą mapę
            out.append(('maska', b['maska'], float(b['pol'])))
            for k in b.get('kladki') or []:              # kładki i pomost
                a = math.radians(k['azymut'])
                e = np.array([math.cos(a), math.sin(a)]) * k['dlugosc'] / 2
                c = np.array(k['pkt'])
                out.append(('most', [(c - e).tolist(), (c + e).tolist()], k['szerokosc']))
            continue
        out.append(('wielokat', b['obrys'], (96, 118, 82)))
        if b.get('lustro'):
            out.append(('wielokat', b['lustro'], (70, 100, 110)))
    for r in [woda] + list(woda.get('rzeki') or []):
        mosty = r.get('most') or []
        for m_ in mosty if isinstance(mosty, list) else [mosty]:
            a = math.radians(m_['azymut'])
            e = np.array([math.cos(a), math.sin(a)]) * m_['dlugosc'] / 2
            c = np.array(m_['pkt'])
            out.append(('most', [(c - e).tolist(), (c + e).tolist()], m_['szerokosc']))
    return out


def maluj_wode(d, woda, m, sk):
    """WODA na obrazku PIL (d = ImageDraw, m(x, y) -> piksele, sk = piksele na metr)"""
    for wz in rysuj_wode(woda):
        if wz[0] == 'pas':                                # zmienna szerokość: odcinki + kółka w punktach
            P, w = wz[1], wz[2]
            q = [m(*p) for p in P]
            for i in range(len(q) - 1):
                d.line([q[i], q[i + 1]], fill=KOLOR_WODY, width=max(2, int(round(0.5 * (w[i] + w[i + 1]) * sk))))
            for i in range(0, len(q), 2):
                rr = max(1.0, 0.5 * w[i] * sk)
                d.ellipse([q[i][0] - rr, q[i][1] - rr, q[i][0] + rr, q[i][1] + rr], fill=KOLOR_WODY)
        elif wz[0] == 'wielokat':
            d.polygon([m(*q) for q in wz[1]], fill=wz[2])
        elif wz[0] == 'maska':
            from PIL import Image
            p = wz[1] if os.path.isabs(wz[1]) else os.path.join(EKS, wz[1])
            if not os.path.exists(p):
                continue
            x0, y0 = m(-wz[2], wz[2])
            x1, y1 = m(wz[2], -wz[2])
            w, h = int(round(x1 - x0)), int(round(y1 - y0))
            if w < 2 or h < 2:
                continue
            a = Image.open(p).convert('L').resize((w, h), Image.BILINEAR).point(lambda v: 210 if v > 127 else 0)
            kol = Image.new('RGB', (w, h), (70, 112, 122))
            d._image.paste(kol, (int(round(x0)), int(round(y0))), a)
        elif wz[0] == 'most':
            d.line([m(*q) for q in wz[1]], fill=(120, 85, 50), width=max(3, int(wz[2] * sk)))


def _mosty_rzeki(P, W, drogi):
    """mosty tam, gdzie drogi przecinają krzywą rzeki P (szerokości W w punktach); rachunek na całych tablicach"""
    mosty = []
    c, s_ = P[:-1], np.diff(P, axis=0)
    for d in drogi:
        p = np.asarray(d['pkt'], float)
        for a, b in zip(p[:-1], p[1:]):
            r_ = b - a
            den = r_[0] * s_[:, 1] - r_[1] * s_[:, 0]
            ok = np.abs(den) > 1e-9
            den = np.where(ok, den, 1.0)
            t = ((c - a)[:, 0] * s_[:, 1] - (c - a)[:, 1] * s_[:, 0]) / den
            u = ((c - a)[:, 0] * r_[1] - (c - a)[:, 1] * r_[0]) / den
            for k in np.nonzero(ok & (t >= 0) & (t <= 1) & (u >= 0) & (u <= 1))[0]:
                pt = a + t[k] * r_
                if all(math.hypot(*(np.array(m_['pkt']) - pt)) > 10 for m_ in mosty):
                    az = math.degrees(math.atan2(r_[1], r_[0]))
                    sin_k = abs(math.sin(math.atan2(r_[1], r_[0]) - math.atan2(s_[k, 1], s_[k, 0])))
                    w = float(W[k] + (W[k + 1] - W[k]) * u[k])
                    mosty.append({'pkt': [round(float(pt[0]), 2), round(float(pt[1]), 2)], 'azymut': round(az, 1),
                                  'dlugosc': round(w / max(sin_k, 0.5) + 6.0, 2), 'szerokosc': float(d['szer']) + 1.0,
                                  'z': None})
    return mosty


def przelicz_mosty(woda, drogi, szer_rzeki=None):
    """most w każdym miejscu, gdzie droga przecina rzekę (WODA "strumien" i każdą z "rzeki") -> liczba mostów
    (nadpisuje "most" każdej rzeki)"""
    if not woda:
        return 0
    n = 0
    for r in woda.get('rzeki') or []:
        if len(r.get('pkt') or []) < 2:
            continue
        mosty = _mosty_rzeki(*krzywa_rzeki(r), drogi)
        if mosty:
            r['most'] = mosty
        else:
            r.pop('most', None)
        n += len(mosty)
    if not woda.get('strumien'):
        return n
    rz = np.asarray(woda['strumien'], float)
    w = szer_rzeki or float(np.mean(woda.get('szerokosci') or woda.get('szerokosc') or [6]))
    mosty = []
    for d in drogi:
        p = np.asarray(d['pkt'], float)
        for a, b in zip(p[:-1], p[1:]):
            for c, e in zip(rz[:-1], rz[1:]):
                r_, s_ = b - a, e - c
                den = r_[0] * s_[1] - r_[1] * s_[0]
                if abs(den) < 1e-9:
                    continue
                t = ((c - a)[0] * s_[1] - (c - a)[1] * s_[0]) / den
                u = ((c - a)[0] * r_[1] - (c - a)[1] * r_[0]) / den
                if 0 <= t <= 1 and 0 <= u <= 1:
                    pt = a + t * r_
                    if all(math.hypot(*(np.array(m_['pkt']) - pt)) > 10 for m_ in mosty):
                        az = math.degrees(math.atan2(r_[1], r_[0]))
                        # most dłuższy, gdy droga przecina rzekę ukośnie
                        sin_k = abs(math.sin(math.atan2(r_[1], r_[0]) - math.atan2(s_[1], s_[0])))
                        mosty.append({'pkt': [round(float(pt[0]), 2), round(float(pt[1]), 2)], 'azymut': round(az, 1),
                                      'dlugosc': round(w / max(sin_k, 0.5) + 6.0, 2), 'szerokosc': float(d['szer']) + 1.0,
                                      'z': None})
    if mosty:
        woda['most'] = mosty
    else:
        woda.pop('most', None)
    return n + len(mosty)


class Wzgorza(Polana):
    """mocna rzeźba w obszarze gry, głazy na zboczach, sosny, jodły i zarośla, chwasty z kamieniami na stokach"""
    TEREN = dict(baza_amp=9.0, baza_dl=42.0, wzg_amp=14.0, gory=18.0, polana=0.3)
    UKSZT = 'pagorkowaty'
    CHARAKTER = dict(ampl=1.1, dl=0.85, grzbiety=1.4)       # gęstsze wzgórza z wyraźnymi grzbietami
    LISTY = dict(gleboki=[('l08_sosna', 65), ('sosna', 20), ('df', 15)],
                 skraj=[('l08_sosna', 30), ('l08_zarosla', 25), ('l08_krzak', 25), ('l08_sosenka', 20)],
                 polana=[('l08_sosenka', 35), ('l08_krzak', 35), ('l08_zarosla', 30)],
                 samotne=[('l08_sosna', 60), ('df', 40)])
    TRAWY = [('trawa_set03', 'niska', 1.2), ('trawa_set11', 'stok', 0.9), ('trawa_set01', 'paproc', 0.5)]
    KEPY = 0.22

    def _maski_typu(self, X, Y, maski):
        gy, gx = np.gradient(self.H, self.step)
        nz = 1 / np.sqrt(1 + gx * gx + gy * gy)
        stok = smooth(0.97, 0.88, nz)[maski['gy'], maski['gx']]
        maski['stok'] = stok * maski['poza_droga']
        maski['niska'] = maski['niska'] * (1 - 0.6 * stok)

    def zabudowa(self):
        """głazy z gry na zboczach w obszarze gry (blokada nawigacji) i kilka kamieni"""
        import obiekty as ob
        rng = np.random.default_rng(self.ziarno + 11)
        gy, gx = np.gradient(self.H, self.step)
        nz = 1 / np.sqrt(1 + gx * gx + gy * gy)
        cel = int(10 * self.R['s'] ** 2)
        miejsca = []
        for _ in range(4000):
            if len(miejsca) >= cel:
                break
            p = self.obrys[rng.integers(len(self.obrys))] * rng.uniform(0.15, 1.05)
            i = np.clip(np.round((p + self.half) / self.step).astype(int), 0, self.n - 1)
            if not (0.70 < nz[i[1], i[0]] < 0.93):
                continue
            if self.drogi and ob.odl_od_drog([p], self.drogi)[0] < 5.0:
                continue
            if any(np.hypot(*(p - q)) < 14 for q in miejsca) or np.hypot(*(p - self.entry)) < 12:
                continue
            miejsca.append(p)
        for p in miejsca:
            for k, sz in enumerate(['ob_caverock07'] + ['ob_stone01'] * int(rng.integers(0, 3))):
                q = p + (rng.normal(0, 2.5, 2) if k else 0)
                sk = float(np.round(rng.uniform(*ob.SKALY[sz][2]), 2))
                z = float(self.H[int(np.clip(round((q[1] + self.half) / self.step), 0, self.n - 1)),
                                 int(np.clip(round((q[0] + self.half) / self.step), 0, self.n - 1))]) - 0.3 * sk
                self.obiekty.append({'szablon': sz, 'nazwa': ob.SKALY[sz][0],
                                     'pos': [round(float(q[0]), 3), round(float(q[1]), 3), round(z, 3)],
                                     'quat': ob.quat(float(rng.uniform(0, 360))), 'skala': sk, 'kreator': 'skala'})
        duze = [o for o in self.obiekty if o['szablon'] == 'ob_caverock07']
        self.lista_drzew, _ = ob.wytnij_drzewa(self.lista_drzew, punkty=[o['pos'][:2] for o in duze],
                                               promien=4.0) if duze else (self.lista_drzew, 0)


class Dolina(Polana):
    """rzeka od brzegu do brzegu mapy w dolinie, prostopadle do traktu; most tam, gdzie droga ją przecina"""
    TEREN = dict(baza_amp=2.0, baza_dl=70.0, wzg_amp=13.0, gory=16.0, polana=0.6)
    UKSZT = 'pagorkowaty'
    CHARAKTER = dict(ampl=0.9, dl=1.2, grzbiety=0.6)        # łagodne stoki opadające do rzeki
    LISTY = dict(gleboki=[('l08_sosna', 45), ('gr', 20), ('l17_drzewo', 20), ('l24_brzoza', 15)],
                 skraj=[('gr', 25), ('l17_brzoza', 25), ('l17_krzak', 25), ('l24_brzoza_m', 25)],
                 polana=[('l17_brzoza_m', 30), ('l17_krzak', 30), ('gr', 20), ('po', 20)],
                 samotne=[('gr', 40), ('po', 30), ('l24_drzewo', 30)])
    TRAWY = [('trawa_set06', 'niska', 1.2), ('trawa_set05', 'brzeg', 0.9), ('trawa_set07', 'wysoka', 0.6),
             ('trawa_set01', 'paproc', 0.5)]

    def __init__(self, rozmiar, ziarno, proporcje='kwadrat', uksztaltowanie=None):
        super().__init__(rozmiar, ziarno, proporcje, uksztaltowanie)
        rng, half, s = self.rng, self.half, self.R['s']
        self.szer_rzeki = round(6.0 * s, 1)
        p = np.array(self.drogi[0]['pkt'])
        i = int(np.argmin(np.hypot(p[:, 0] - self.c[0], p[:, 1] - self.c[1])))
        i = int(np.clip(i + rng.integers(-int(len(p) * 0.12), int(len(p) * 0.12) + 1), 2, len(p) - 3))
        P = p[i]
        t = p[i + 2] - p[i - 2]
        a = math.atan2(t[1], t[0]) + np.pi / 2 + rng.uniform(-0.35, 0.35)
        v = np.array([math.cos(a), math.sin(a)])
        prost = np.array([-v[1], v[0]])
        A, B = brzeg_mapy(a + np.pi, half), brzeg_mapy(a, half)
        # przez punkt P na trakcie; zakola: punkty co ~1/5 długości przesunięte w bok (P bez przesunięcia)
        la, lb = float(np.hypot(*(A - P))), float(np.hypot(*(B - P)))
        pts = [A]
        znak = rng.choice([-1, 1])
        for k_, f in enumerate((0.85, 0.6, 0.32)):                 # zakola na przemian w lewo / w prawo
            pts.append(P + (A - P) * f + prost * znak * (-1) ** k_ * rng.uniform(0.12, 0.26) * self.graj)
        pts.append(P)
        for k_, f in enumerate((0.32, 0.6, 0.85)):
            pts.append(P + (B - P) * f - prost * znak * (-1) ** k_ * rng.uniform(0.12, 0.26) * self.graj)
        pts.append(B)
        rz = catmull(pts, 4.0)
        lim = half - 0.5
        rz[0] = np.clip(rz[0], -lim, lim)
        rz[-1] = np.clip(rz[-1], -lim, lim)
        self.rzeka = rz
        self.woda = {'strumien': np.round(rz, 2).tolist(), 'szerokosc': [self.szer_rzeki, self.szer_rzeki],
                     'glebokosc': 1.2, 'spadek': 0.004, 'poczatek': 'krawedz', 'koniec': 'krawedz',
                     'tekstura': 'wzdluz'}
        przelicz_mosty(self.woda, self.drogi, self.szer_rzeki)
        self.v_rzeki = v

    def _d_rzeka(self, x, y):
        P = np.stack([np.ravel(x), np.ravel(y)], -1)
        best = np.full(len(P), np.inf)
        rz = self.rzeka[::2]
        for a, b in zip(rz[:-1], rz[1:]):
            ab = b - a
            t = np.clip(((P - a) @ ab) / max(ab @ ab, 1e-9), 0, 1)
            best = np.minimum(best, np.hypot(*(P - (a + t[:, None] * ab)).T))
        return best.reshape(np.shape(x))

    def _teren_typu(self, H):
        s = self.R['s']
        self.d_rz = self._d_rzeka(self.X, self.Y)
        w = self.szer_rzeki
        glebia = 4.0 * s + 0.5 * UKSZTALTOWANIE[self.uksz]['amp'] * self.CHARAKTER['ampl'] * math.sqrt(s)
        H = H - glebia * smooth(45.0 * s, w, self.d_rz)                 # dolina (głębsza przy mocniejszej rzeźbie)
        H = H - 0.004 * (np.stack([self.X, self.Y], -1) @ self.v_rzeki)   # spadek w dół rzeki
        return H

    def _wyklucz(self, x, y):
        return self._d_rzeka(x, y) < self.szer_rzeki / 2 + 3.0

    def _maski_typu(self, X, Y, maski):
        d = self.d_rz[maski['gy'], maski['gx']]
        w = self.szer_rzeki / 2
        maski['brzeg'] = smooth(w + 7.0, w + 0.5, d) * (d > w * 0.6) * maski['poza_droga']
        for k in ('niska', 'wysoka', 'paproc'):
            maski[k] = maski[k] * smooth(w, w + 2.0, d)


class Bagno(Polana):
    """bagno jak w grze (woda.Bagno: kępy i rozlewiska) w części obszaru gry z dala od dróg"""
    TEREN = dict(baza_amp=1.5, baza_dl=70.0, wzg_amp=9.0, gory=14.0, polana=0.5)
    UKSZT = 'plaski'
    CHARAKTER = dict(ampl=0.7, dl=1.4, grzbiety=0.3)        # nisko i płasko, szerokie płycizny
    LISTY = dict(gleboki=[('l25_drzewo', 45), ('l25_drz_grube', 10), ('drz_l25_gaj', 25), ('l08_sosna', 20)],
                 skraj=[('l25_krzak', 35), ('l25_drzewko', 25), ('l24_brzoza_m', 20), ('l25_drzewo', 20)],
                 polana=[('l25_krzak', 40), ('l25_drzewko', 30), ('l24_brzoza_m', 30)],
                 samotne=[('l25_drzewo', 60), ('l25_drz_grube', 40)])
    TRAWY = [('trawa_set06', 'niska', 0.8), ('trawa_set05', 'bagno', 1.0), ('trawa_set04', 'paproc', 0.6),
             ('trawa_set02', 'wysoka', 0.5)]
    KEPY = 0.25

    def _teren_typu(self, H):
        import obiekty as ob
        rng, s = self.rng, self.R['s']
        # środek bagna: miejsce w obszarze gry najdalej od dróg (z losowością)
        cand = []
        for _ in range(600):
            p = self.obrys[rng.integers(len(self.obrys))] * rng.uniform(0.2, 0.95)
            i = np.clip(np.round((p + self.half) / self.step).astype(int), 0, self.n - 1)
            cand.append((float(self.d_road[i[1], i[0]]) + rng.uniform(0, 10), p))
        S = max(cand, key=lambda c: c[0])[1]
        k = np.linspace(0, 2 * np.pi, 48, endpoint=False)
        fal = sum(rng.uniform(0.5, 1.0) * a * np.cos(n * k + rng.uniform(0, 2 * np.pi)) for n, a in ((2, .2), (3, .15), (5, .08)))
        R0 = 0.5 * self.graj
        for skala in np.linspace(1.0, 0.35, 14):                  # zmniejszaj, aż bagno nie dotyka dróg i brzegu mapy
            r = R0 * skala * np.clip(1 + fal, 0.6, 1.4)
            poly = S + np.stack([r * np.cos(k), r * np.sin(k)], -1)   # może wejść w las (tam jest dekoracją)
            if np.abs(poly).max() < self.half - 15 * s and ob.odl_od_drog(poly, self.drogi).min() > 6.0:
                break
        lustro = S + (poly - S) * 0.45 + rng.normal(0, 1.0, poly.shape)
        self.bagno = poly
        self.woda = {'bagno': {'obrys': np.round(poly, 2).tolist(), 'lustro': np.round(lustro, 2).tolist(),
                               'poziom': None, 'glebokosc': 1.3, 'ziarno': int(self.ziarno)}}
        m = strefy.in_poly(self.X, self.Y, poly.tolist())
        d = strefy.distance(m, self.step, 30)
        L = float(np.percentile(H[m], 30)) if m.any() else float(H.mean())
        w = smooth(10.0 * s, 0.0, d)
        return H - (H - L) * w * 0.85

    def _wyklucz(self, x, y):
        b = self.woda['bagno']
        lu = strefy.in_poly(np.ravel(x), np.ravel(y), b['lustro']).reshape(np.shape(x))
        w = strefy.in_poly(np.ravel(x), np.ravel(y), b['obrys']).reshape(np.shape(x))
        return lu | (w & (self.rng.random(np.shape(x)) < 0.75))

    def _maski_typu(self, X, Y, maski):
        w = strefy.in_poly(X, Y, self.woda['bagno']['obrys']).astype(float)
        w = rozmyj(w, 3, 2)
        maski['bagno'] = np.clip(w * 1.2, 0, 1) * maski['poza_droga']
        maski['niska'] = maski['niska'] * (1 - w)


# drzewa pól (POLA_PLAN.md): gruszki i drzewa z gl23 „Pola” (rodzina po), liściaste z Odmętów i Podgrodzia, topole
POLE_SAMOTNE = [('po', 40), ('l24_drzewo', 30), ('l09_drzewo', 30)]
POLE_ALEJA = [('pop', 55), ('l24_drzewo', 45)]
POLE_MIEDZA = [('po', 35), ('l24_krzak', 35), ('l09_krzak', 30)]
# przedmioty pól: nazwa, promień blokady (m, z modelu: stóg 1,7 m, wózek 2,1 x 0,8 m)
PRZEDMIOTY_POL = {'ob_hay01': ('Stóg siana', 1.5), 'ob_hay02': ('Siano', 0.0), 'ob_wagon01': ('Wóz', 0.9)}


class PolaUprawne(Polana):
    """pola (POLA_PLAN.md, pola_siec.py): obszar gry większy niż polana, las dookoła; styl 'zagony' = niwy z zagonami
    (żyto, żyto z makami i chabrami, orka ze skibami w kierunku zagonu, ugór), miedze, łąki i pastwiska ze stogami;
    styl 'gra' = jak gl23 „Pola”: łąka z plamami żyta z makami i chabrami, wysoka trawa przy drogach i lesie"""
    STYL = 'zagony'
    UKSZT = 'pofaldowany'
    # zestaw trawy, rola w pola_siec.maski_trawy (las_* = poza obszarem gry), gęstość (żyto jak w grze: 3,0 / 2,0)
    TRAWY = [('trawa_set08', 'zyto', 3.0), ('trawa_set13', 'zyto_kw', 2.0), ('trawa_set09', 'maki', 1.0),
             ('trawa_set07', 'wysoka', 1.5), ('trawa_set03', 'niska', 1.2), ('trawa_set02', 'chwasty', 0.8),
             ('trawa_set06', 'las_niska', 1.0), ('trawa_set01', 'las_paproc', 0.5)]
    hsample = Wioska.hsample
    KLUCZ_OKNA = 'POLA'                                              # parametry okna „Pola…” (pola_siec.PARAMETRY)

    def __init__(self, rozmiar, ziarno, proporcje='kwadrat', uksztaltowanie=None, parametry=None):
        super().__init__(rozmiar, ziarno, proporcje, uksztaltowanie)
        import pola_siec as ps
        self.parametry = {**ps.PARAMETRY, **{k: v for k, v in (parametry or {}).items() if k in ps.PARAMETRY}}
        s, half = self.R['s'], self.half
        P = self.obrys * ps.ROZMIARY[rozmiar]['obrys']               # pola do lasu
        lim = half - 22 * s
        P *= np.minimum(1.0, lim / np.maximum(np.abs(P).max(1), 1e-6))[:, None]
        self.obrys = P
        drogi = [{**d, 'nazwa': 'Trakt' if d['typ'] == 'droga' else 'Droga polna',
                  'styl': 'wiejska' if d['typ'] == 'droga' else 'ziemna'} for d in self.drogi]
        self.p = ps.Pola(ziarno, rozmiar, obrys=P, drogi=drogi, half=half, styl=self.STYL, parametry=self.parametry)
        self.drogi = [{k: v for k, v in d.items() if k != 'polna'} for d in self.p.drogi]
        self.rc = 0.2 * self.graj                                    # mniej spłaszczony środek: pola falują

    def drzewa(self):
        super().drzewa()
        rng, half, step = self.rng, self.half, self.step
        p = self.p

        def din(x, y):
            gx = int(np.clip(round((x + half) / step), 0, self.n - 1))
            gy = int(np.clip(round((y + half) / step), 0, self.n - 1))
            return self.d_in[gy, gx] if self.d_out[gy, gx] <= 0 else -1.0
        # z lasu i skraju zostaje to, co poza polami (najwyżej 5 m w głąb obszaru gry)
        wynik = [t for t in self.lista_drzew if din(t[1], t[2]) < 5.0]
        listy = {'miedza': POLE_MIEDZA, 'laka': POLE_SAMOTNE, 'aleja': POLE_ALEJA}
        aleje = {}
        for t in p.drzewa:
            x, y = t['pos']
            if t['rola'] == 'aleja':                                  # jedna rodzina drzew w alei
                rod = aleje.setdefault((round(x / 60), round(y / 60)), POLE_ALEJA[int(rng.random() < 0.45)][0])
                spt = gatunek([(rod, 1)], rng)
            else:
                spt = gatunek(listy[t['rola']], rng)
            wynik.append([spt, round(float(x), 2), round(float(y), 2), round(float(rng.uniform(-180, 180)), 1)])
        self.lista_drzew = [t[:4] for t in wynik]
        return self.lista_drzew

    def zabudowa(self):
        import obiekty as ob
        self.obiekty, self.linie = [], []
        for o in self.p.obiekty:
            x, y = o['pos']
            nazwa, blok = PRZEDMIOTY_POL[o['szablon']]
            z = min(self.hsample(x + dx, y + dy) for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))
            wpis = {'szablon': o['szablon'], 'nazwa': nazwa,
                    'pos': [round(float(x), 3), round(float(y), 3), round(float(z) - 0.05, 3)],
                    'quat': ob.quat(o['yaw']), 'skala': 1.0, 'kreator': 'pole'}
            if blok:
                wpis['blokada'] = blok
            self.obiekty.append(wpis)
        O = np.array([o['pos'][:2] for o in self.obiekty]) if self.obiekty else np.zeros((0, 2))
        if len(O):
            self.lista_drzew = [t for t in self.lista_drzew if np.hypot(O[:, 0] - t[1], O[:, 1] - t[2]).min() > 5.0]

    def trawa(self, ts):
        from PIL import Image
        half, p = self.half, self.p
        res = 1024
        c = (np.arange(res) + 0.5) / res * 2 * half - half
        X, Y = np.meshgrid(c, c[::-1])                               # wiersz 0 = północ
        n, step = self.n, self.step
        gx = np.clip(np.round((X + half) / step).astype(int), 0, n - 1)
        gy = np.clip(np.round((Y + half) / step).astype(int), 0, n - 1)
        dout, din, droad = self.d_out[gy, gx], self.d_in[gy, gx], self.d_road[gy, gx]
        hw = DROGA['droga'] / 2
        poza_droga = smooth(hw * 0.6, hw + 1.0, droad)
        sz = Fbm(self.rng, half, 30)(X, Y) * 0.5 + 0.5
        las = smooth(0, 3, dout)
        maski = {'las_niska': np.where(dout > 0, 0.35 + 0.3 * sz, 0.0) * poza_droga,
                 'las_paproc': smooth(0, 10, dout) * 0.6 * smooth(0.35, 0.6, sz) * poza_droga}
        gra = Image.fromarray((p.gra[::-1] * 255).astype(np.uint8), 'L').resize((res, res), Image.BILINEAR)
        gra = np.asarray(gra, np.float32) / 255 * (1 - las)
        for rola, M in p.maski_trawy().items():
            im = Image.fromarray(np.clip(M[::-1] * 255, 0, 255).astype(np.uint8), 'L')
            if im.size != (res, res):
                im = im.resize((res, res), Image.BILINEAR)
            maski[rola] = np.asarray(im, np.float32) / 255 * gra
        maski['wysoka'] = np.maximum(maski['wysoka'], smooth(14, 0, np.where(dout > 0, 0, din)) * 0.5 * (1 - las))
        katalog = os.path.join(OBSZARY, ts, 'trawa')
        os.makedirs(katalog, exist_ok=True)
        for fn in os.listdir(katalog):
            if fn.startswith('trawa_') and fn.endswith('.png'):
                os.remove(os.path.join(katalog, fn))
        warstwy = []
        for zestaw, rola, gest in self.TRAWY:
            M = maski[rola]
            if M.max() <= 0.01:
                continue
            path = os.path.join(katalog, f'{zestaw}.png')
            Image.fromarray(np.clip(M * 255, 0, 255).astype(np.uint8), 'L').save(path)
            warstwy.append({'zestaw': zestaw, 'gestosc': gest, 'maska': f'_obszary/{ts}/trawa/{zestaw}.png'})
        self._podloze_pol(ts)
        return {'rozdzielczosc': res, 'warstwy': warstwy}

    def _podloze_pol(self, ts):
        """orka i ziemia pod żytem: skiby w kierunku zagonu (warstwa na niwę, 'kat'), ugór suchą trawą; styl gra:
        sucha trawa pod plamami żyta. Wszystko z materiałem trawy (Grass 3), żeby rosło zboże i chwasty."""
        from PIL import Image, ImageFilter
        import pola_siec as ps
        p = self.p
        kat = os.path.join(OBSZARY, ts, 'podloze')
        os.makedirs(kat, exist_ok=True)
        for fn in os.listdir(kat):
            if fn.startswith('pole_') and fn.endswith('.png'):
                os.remove(os.path.join(kat, fn))
        warstwy = []

        def warstwa(nazwa, maska, tex, sila=1.0, rozmyj_px=1, **kw):
            if not maska.any():
                return
            im = Image.fromarray((maska[::-1] * 255 * sila).astype(np.uint8), 'L')
            if rozmyj_px:
                im = im.filter(ImageFilter.GaussianBlur(rozmyj_px))
            im.save(os.path.join(kat, f'pole_{nazwa}.png'))
            warstwy.append({'tekstura': tex, 'skala': kw.pop('skala', 4.0), 'material': 3,
                            'maska': f'_obszary/{ts}/podloze/pole_{nazwa}.png', **kw})
        u = p.uzytek
        if p.styl == 'gra':
            warstwa('sucha_trawa', p.miekkie['zyto_kw'] > 0.3, 'trn_trawa_14', 0.75, 4, skala=6.0)
        else:
            warstwa('ugor', u == ps.UGOR, 'trn_trawa_14', 0.9, 2, skala=6.0)
            nr_niwy = np.where(p.zagon >= 0, p.zagon // 1000, -1)
            for nr in np.unique(nr_niwy[nr_niwy >= 0]):
                w = nr_niwy == nr
                k = float(np.degrees(np.nanmedian(p.kat[w])))
                warstwa(f'{nr:02d}_zyto', w & np.isin(u, (ps.ZYTO, ps.ZYTO_KW)), 'trn_ziemskiby_03', 1.0, 1,
                        kat=round(k, 2))
                warstwa(f'{nr:02d}_orka', w & (u == ps.ORKA), 'trn_ziemskiby_01', 1.0, 1, kat=round(k, 2))
        px = 16 if self.half <= 256 else 8                            # duża mapa: 8 px/m (rozmiar nakładek)
        self.podloze = {'px_na_m': px, 'warstwy': warstwy}

    def _kolor_typu(self, kol):
        """podgląd generatora: plan pól (zagony, łąki, drogi polne) zamiast zieleni polany"""
        import pola_siec as ps
        p = self.p
        i = np.clip(((self.Y + self.half) / p.res).astype(int), 0, p.n - 1)
        j = np.clip(((self.X + self.half) / p.res).astype(int), 0, p.n - 1)
        u = p.uzytek[i, j]
        for k, c in ps.KOLORY.items():
            if k != ps.LAS:
                kol = np.where((u == k)[..., None], np.array(c, float), kol)
        return kol


class PolaJakWGrze(PolaUprawne):
    STYL = 'gra'


class BagnaJakWGrze(Polana):
    """bagna jak gl25 „Las na Bagnach” (BAGNA_PLAN.md, bagna_siec.py): cały obszar gry to płytka tafla swamp_rtref
    z wyspami i kępami, dno na półce 0,36 m i rynny do 1,3 m (prawie wszystko chodliwe), warstwa 17 na lustrze z trawą
    wodną (kożuch z gałązek, trzcina, duże zioła), drzewa l25 na lądzie i w wodzie, ścieżki z kładkami, wejście
    traktem przez las z osadą (chaty z Lasu na bagnach frontem do wody, pomost)"""
    UKSZT = 'plaski'
    PO_MODULE_TYPU = ('modul/bagna_obszar.py',)
    TEKSTURA_TERENU = 'trn_sciolka_04'   # ściółka wysp gl25 (4,5 ha); dno trn_dno_01 (woda.Bagno 'dno')
    POZIOM = 5.0                     # m: lustro bagna (teren obszaru gry = POZIOM + plan h)
    WODA_BROD = 1.4                  # m: chodliwe do tej głębokości (gl25: całe dno do 1,3 m)
    # zestaw, rola, gęstość (.set gl25), na lustrze (warstwa 17)
    TRAWY = [('trawa_set06', 'niska', 1.0, False), ('trawa_set01', 'paproc', 1.0, False),
             ('trawa_set02', 'suche', 1.0, False), ('trawa_set05', 'trzcina_brzeg', 1.0, False),
             ('trawa_set04', 'kozuch', 1.0, True), ('trawa_set05', 'trzcina_woda', 1.0, True),
             ('trawa_galonz', 'ziola_woda', 0.5, True)]
    CHATY = ['lb007', 'lb011', 'lb013', 'lb006', 'lb029', 'lb001']      # domy z Lasu na bagnach (gl25)
    SZOPY = ['lb002', 'lb024', 'lb030']
    hsample = Wioska.hsample

    def __init__(self, rozmiar, ziarno, proporcje='kwadrat', uksztaltowanie=None, udzial_wody=0.5, parametry=None):
        super().__init__(rozmiar, ziarno, proporcje, uksztaltowanie)
        import bagna_siec as bs
        self.parametry = {**bs.PARAMETRY, 'woda': float(udzial_wody), 'detale': True, **(parametry or {})}
        udzial_wody = self.parametry['woda']
        s, half = self.R['s'], self.half
        P = self.obrys * bs.ROZMIARY[rozmiar]['obrys']               # bagno do lasu
        lim = half - 22 * s
        P *= np.minimum(1.0, lim / np.maximum(np.abs(P).max(1), 1e-6))[:, None]
        self.obrys = P
        self.b = b = bs.Bagna(ziarno, rozmiar, udzial_wody, obrys=P, drogi=self.drogi, half=half,
                              parametry={k: v for k, v in self.parametry.items() if k in bs.PARAMETRY})
        b.graj = self.graj
        self.wyjscia = self.wyjscia[:1]                              # jedno wejście: trakt przez las
        self.drogi = [{'nazwa': 'Trakt', 'typ': 'droga', 'szer': DROGA['droga'], 'styl': 'wiejska',
                       'pkt': np.round(b.trakt, 2).tolist()}]
        for k, sc in enumerate(x for x in b.sciezki if x['typ'] == 'sciezka' and x['dlugosc'] > 3.0):
            self.drogi.append({'nazwa': f'Ścieżka {k + 1}', 'typ': 'sciezka', 'szer': sc['szer'], 'styl': 'lesna',
                               'pkt': sc['pkt']})
        self.c = np.array(b.osada_srodek, float)                    # „polana” = osada przy wejściu
        self.rc = 0.12 * self.graj
        self.woda = {'bagno': {'maska': None, 'pol': half, 'poziom': self.POZIOM, 'glebokosc': 1.3,
                               'dno': 'trn_dno_01', 'ziarno': int(ziarno), 'kladki': self._kladki()},
                     'brod': self.WODA_BROD}

    def _kladki(self):
        """kładki planu (łamane) -> proste odcinki dla woda.Bagno (pkt = środek, azymut, długość, szerokość) + pomost"""
        out = []

        def proste(P, tol=0.7):
            P = np.asarray(P, float)
            a, e = P[0], P[-1]
            d = e - a
            L = np.hypot(*d) or 1.0
            odch = np.abs((P[:, 0] - a[0]) * d[1] - (P[:, 1] - a[1]) * d[0]) / L
            k = int(np.argmax(odch))
            if odch[k] > tol and 0 < k < len(P) - 1:
                return proste(P[:k + 1], tol) + proste(P[k:], tol)
            return [(a, e)]
        for kl in self.b.sciezki:
            if kl['typ'] != 'kladka':
                continue
            for a, e in proste(kl['pkt']):
                d = e - a
                L = float(np.hypot(*d))
                if L < 1.0:
                    continue
                out.append({'pkt': np.round((a + e) / 2, 2).tolist(), 'azymut': round(math.degrees(math.atan2(d[1], d[0])), 2),
                            'dlugosc': round(L + 0.6, 2), 'szerokosc': kl['szer']})
        if self.b.pomost:
            a, e = np.array(self.b.pomost['pkt'], float)
            d = e - a
            out.append({'pkt': np.round((a + e) / 2, 2).tolist(), 'azymut': round(math.degrees(math.atan2(d[1], d[0])), 2),
                        'dlugosc': round(float(np.hypot(*d)), 2), 'szerokosc': self.b.pomost['szer'], 'pomost': True})
        return out

    def teren(self):
        """las dookoła z rzeźby polany, w obszarze gry teren z planu bagna (bez rozmycia: kępy i brzegi zostają)"""
        from scipy import ndimage
        Hlas = super().teren()                                       # ustawia też X, Y, d_out, d_in, d_road
        b, half = self.b, self.half
        hp = ndimage.map_coordinates(b.h.astype(np.float64), [(self.Y + half) / b.res - 0.5, (self.X + half) / b.res - 0.5],
                                     order=1, mode='nearest')
        gra = self.d_out <= 0
        brzeg = (self.d_out > 0) & (self.d_out < 10)
        Hlas = Hlas - float(np.median(Hlas[brzeg])) + self.POZIOM + 3.0       # las przy obszarze gry ~3 m nad lustrem
        Hb = self.POZIOM + hp
        w = smooth(0.0, 25.0 * self.R['s'], self.d_out)
        H = np.where(gra, Hb, Hb * (1 - w) + np.maximum(Hlas, Hb) * w)
        self.H = H
        return H

    def _wyklucz(self, x, y):
        return np.zeros(np.shape(x), bool)

    def drzewa(self):
        super().drzewa()
        rng = self.rng
        # las zostaje poza obszarem gry; w obszarze gry drzewa z planu (ląd, płytka woda, kępy)
        X0 = np.array([[t[1], t[2]] for t in self.lista_drzew]) if self.lista_drzew else np.zeros((0, 2))
        gx = np.clip(np.round((X0[:, 0] + self.half) / self.step).astype(int), 0, self.n - 1)
        gy = np.clip(np.round((X0[:, 1] + self.half) / self.step).astype(int), 0, self.n - 1)
        wynik = [t for t, d in zip(self.lista_drzew, self.d_out[gy, gx]) if d > 1.5]
        for t in self.b.drzewa:
            wynik.append([gatunek([(t['rodzina'], 1)], rng), t['pos'][0], t['pos'][1], round(float(rng.uniform(-180, 180)), 1)])
        if len(wynik) > 4800:                                        # gl25: 4755 drzew i krzaków
            wynik = wynik[:4800]
        self.lista_drzew = wynik
        return wynik

    def zabudowa(self):
        """osada przy wejściu: chaty z gl25 na miejscach z planu, frontem do wody (jeśli znamy front), szopa obok"""
        import obiekty as ob
        rng = np.random.default_rng(self.ziarno + 17)
        self.obiekty, self.linie = [], []
        znane = {b_['id']: b_ for b_ in ob.budynki()}
        polys_all = []
        chaty = [c for c in self.CHATY if c in znane]
        rng.shuffle(chaty)
        for k, miejsce in enumerate(self.b.osada):
            if not chaty:
                break
            bid = chaty[k % len(chaty)]
            front = ob.drzwi_kierunek(bid)
            yaw = miejsce['yaw'] - (front if front is not None else 0.0)
            x, y = miejsce['pos']
            o = {'szablon': f'zb_{bid}', 'nazwa': f'{bid} {znane[bid]["nazwa"]}', 'pos': [round(float(x), 3), round(float(y), 3), 0.0],
                 'quat': ob.quat(yaw), 'skala': 1.0, 'kreator': 'bud'}
            polys = ob.wielokaty(o)
            if polys and any(self.b.wys(np.vstack(polys)) < 0.15):
                continue                                             # nie w wodzie
            z = ob.splaszcz_pod(self.H, self.X, self.Y, self.step, polys)
            o['pos'][2] = round(float(z), 3)
            self.obiekty.append(o)
            polys_all += polys
        self.lista_drzew, _ = ob.wytnij_drzewa(self.lista_drzew, polys=polys_all, promien=2.5)
        for kl in self.woda['bagno']['kladki']:                     # drzewa nie na kładkach
            a = math.radians(kl['azymut'])
            e = np.array([math.cos(a), math.sin(a)]) * kl['dlugosc'] / 2
            c = np.array(kl['pkt'])
            pts = [(c - e).tolist(), c.tolist(), (c + e).tolist()]
            self.lista_drzew, _ = ob.wytnij_drzewa(self.lista_drzew, punkty=pts, promien=kl['szerokosc'] / 2 + 1.2)
        if self.parametry.get('detale', True):
            self._detale(rng)                                       # krok 3: konary, kłody, pnie, krzaki, mgła
        for dr in self.drogi:                                       # drzewa nie na trakcie i ścieżkach (test 2026-11-24:
            self.lista_drzew, _ = ob.wytnij_drzewa(self.lista_drzew, punkty=dr['pkt'],   # drzewo na środku drogi)
                                                   promien=dr['szer'] / 2 + 1.8)

    # krok 3 (BAGNA_PLAN.md): detale z gl25 (budynki_gry\detale_bagien.py, zasoby 'bagna'), na ha tafli / lądu
    DETALE_NA_HA = {'konar': 4.0, 'kloda': 1.0, 'pniak': 1.2, 'pien': 1.2}
    KRZAKI = ['ob_bush01', 'ob_bush02', 'ob_bush03', 'ob_bush05', 'ob_bush06', 'ob_bush09']   # krzaki l25 (110 na 11 ha)
    KRZAKI_W_WODZIE = ['ob_bush05', 'ob_bush06', 'ob_bush16']                                # jak gl12 / gl22
    EFEKTY = [('fx_fog_new_02', 'woda', 0.5, 0.3), ('fx_fly01', 'brzeg', 0.4, 1.0),          # mgła, muchy, ogniki (l25)
              ('fx_lightslives01', 'woda', 0.15, 0.8)]                                        # (szablon, gdzie, na ha, z)

    def _detale(self, rng):
        """konary w wodzie, kłody i pniaki przy brzegu, martwe pnie, krzaki (na lądzie i w płytkiej wodzie), mgła,
        muchy i ogniki nad wodą -> self.obiekty; drzewa wycięte przy nich. Bez gruzu i śmieci (zasada z kanałów)."""
        import obiekty as ob
        sys.path.insert(0, os.path.join(EKS, 'budynki_gry'))
        import detale_bagien as dbg
        b, r = self.b, self.b.res
        rodzaje = {}
        for d in dbg.lista():
            rodzaje.setdefault(d['detal_bagna'], []).append(d)
        if not rodzaje:
            print('detale bagien: brak (Zasoby z gry, krok „Detale bagien”) — mapa bez konarów i kłód')
        wolne = b.gra & ~b.maska_sciezek & (b.do_skraju > 4.0)
        maski = {'woda': wolne & b.woda & (b.h < -0.25) & (b.h > -1.1) & (b.dw > 2.5),
                 'brzeg': wolne & ~b.woda & (b.dl > 1.0) & (b.dl < 12.0),
                 'pien': wolne & (b.h > -0.45) & (b.h < 1.5),
                 'lad': wolne & ~b.woda & (b.dl > 1.0),
                 'plytko': wolne & b.woda & (b.h > -0.45)}
        ha_wody = float((b.woda & b.gra).sum()) * r * r / 1e4
        ha_ladu = float((~b.woda & b.gra).sum()) * r * r / 1e4
        zajete = [(np.array(o['pos'][:2]), 9.0) for o in self.obiekty]
        if b.pomost:
            zajete += [(np.array(p), 4.0) for p in b.pomost['pkt']]

        def miejsca(maska, ile, odstep):
            kand = np.argwhere(maska)
            out = []
            if not len(kand) or ile <= 0:
                return out
            for a in kand[rng.permutation(len(kand))[:ile * 30]]:
                p = np.array([b.X[a[0], a[1]], b.Y[a[0], a[1]]]) + rng.uniform(-r / 2, r / 2, 2)
                if all(np.hypot(*(p - q)) > max(odstep, rq) for q, rq in zajete):
                    out.append(p)
                    zajete.append((p, odstep))
                if len(out) >= ile:
                    break
            return out

        def z_terenu(p, rad):
            k = np.linspace(0, 2 * np.pi, 7)[:-1]
            return min([self.hsample(*p)] + [self.hsample(p[0] + rad * np.cos(a), p[1] + rad * np.sin(a)) for a in k])
        nowe = []
        for rodzaj, gdzie, ha in (('konar', 'woda', ha_wody), ('kloda', 'brzeg', ha_ladu), ('pniak', 'brzeg', ha_ladu),
                                  ('pien', 'pien', ha_wody + ha_ladu)):
            wzory = rodzaje.get(rodzaj) or []
            if not wzory:
                continue
            for p in miejsca(maski[gdzie], int(rng.poisson(self.DETALE_NA_HA[rodzaj] * ha)), 8.0 if rodzaj == 'konar' else 6.0):
                d = wzory[int(rng.integers(len(wzory)))]
                z = self.POZIOM if d.get('w_wodzie') else z_terenu(p, min(2.0, d['dlugosc'] / 4)) - 0.08
                nowe.append({'szablon': d['szablon'], 'nazwa': f'{d["id"]} {d["nazwa"]}',
                             'pos': [round(float(p[0]), 3), round(float(p[1]), 3), round(float(z), 3)],
                             'quat': ob.quat(float(rng.uniform(-180, 180))), 'skala': 1.0, 'kreator': 'detal_bagna',
                             '_r': d['dlugosc'] / 2})
        for szablony, gdzie, na_ha, ha in ((self.KRZAKI, 'lad', 8.0, ha_ladu), (self.KRZAKI_W_WODZIE, 'plytko', 3.0, ha_wody)):
            for p in miejsca(maski[gdzie], int(rng.poisson(na_ha * ha)), 3.0):
                nowe.append({'szablon': str(rng.choice(szablony)), 'nazwa': 'Krzak (bagna)',
                             'pos': [round(float(p[0]), 3), round(float(p[1]), 3), round(float(self.hsample(*p)) - 0.05, 3)],
                             'quat': ob.quat(float(rng.uniform(-180, 180))), 'skala': 1.0, 'kreator': 'krzak_bagna', '_r': 1.0})
        maski['woda_otwarta'] = maski['woda'] & (b.dw > 5.0)
        for szablon, gdzie, na_ha, dz in self.EFEKTY:
            m_ = maski['woda_otwarta'] if gdzie == 'woda' else maski['brzeg']
            for p in miejsca(m_, max(1, int(round(na_ha * ha_wody))), 12.0):
                nowe.append({'szablon': szablon, 'nazwa': szablon, 'kreator': 'efekt_bagna', '_r': 0.0,
                             'pos': [round(float(p[0]), 3), round(float(p[1]), 3), round(float(max(self.POZIOM, self.hsample(*p)) + dz), 3)],
                             'quat': ob.quat(0.0), 'skala': 1.0})
        for o in nowe:                                               # drzewa nie w konarach i kłodach
            if o['_r'] > 0:
                self.lista_drzew, _ = ob.wytnij_drzewa(self.lista_drzew, punkty=[o['pos'][:2]], promien=o['_r'] * 0.7 + 1.0)
            del o['_r']
        self.obiekty += nowe
        n = {}
        for o in nowe:
            n[o['kreator']] = n.get(o['kreator'], 0) + 1
        print('bagna, detale:', ', '.join(f'{k} {v}' for k, v in n.items()))

    def trawa(self, ts):
        from PIL import Image
        b, half = self.b, self.half
        k = max(1, int(round(1.0 / b.res)))                          # mapa trawy co 1 m (0,5 m: 15 MB .vgm)
        h = b.h[::-1][k // 2::k, k // 2::k]                          # wiersz 0 = północ
        gra = b.gra[::-1][k // 2::k, k // 2::k]
        dw = b.dw[::-1][k // 2::k, k // 2::k]
        res = h.shape[0]
        c = (np.arange(res) + 0.5) / res * 2 * half - half
        X, Y = np.meshgrid(c, c[::-1])
        sz = Fbm(self.rng, half, 18)(X, Y) * 0.5 + 0.5
        sz2 = Fbm(self.rng, half, 9)(X, Y) * 0.5 + 0.5
        n, step = self.n, self.step
        gx = np.clip(np.round((X + half) / step).astype(int), 0, n - 1)
        gy = np.clip(np.round((Y + half) / step).astype(int), 0, n - 1)
        droad = self.d_road[gy, gx]
        poza_droga = smooth(1.0, 2.5, droad)
        lad, woda = gra & (h > 0.06), gra & (h < -0.02)
        las = ~gra
        maski = {
            'niska': (np.where(lad, 0.45 + 0.5 * sz, 0.0) + np.where(las, 0.35 + 0.3 * sz, 0.0)) * poza_droga,
            'paproc': (np.where(lad & (h > 0.4), smooth(0.35, 0.6, sz2), 0.0) + np.where(las, 0.6 * smooth(0.4, 0.6, sz), 0.0)) * poza_droga,
            'suche': np.where(lad & (h > 0.6), 0.35 * smooth(0.5, 0.7, sz2), 0.0) * poza_droga,
            'trzcina_brzeg': np.where(gra & (h > -0.25) & (h < 0.35), 0.8 * (0.4 + 0.6 * sz2), 0.0) * poza_droga,
            'kozuch': np.where(woda, 0.45 + 0.55 * smooth(0.25, 0.55, sz), 0.0),
            'trzcina_woda': np.where(woda & (dw < 3.0), 0.9 * smooth(0.3, 0.55, sz2), 0.0),
            'ziola_woda': np.where(woda & (dw > 5.0), 0.7 * smooth(0.55, 0.75, sz2), 0.0),
        }
        katalog = os.path.join(OBSZARY, ts, 'trawa')
        os.makedirs(katalog, exist_ok=True)
        for fn in os.listdir(katalog):
            if fn.startswith('trawa_') and fn.endswith('.png'):
                os.remove(os.path.join(katalog, fn))
        warstwy = []
        for zestaw, rola, gest, lustro in self.TRAWY:
            M = maski[rola]
            if M.max() <= 0.01:
                continue
            nazwa = f'trawa_{zestaw[6:]}_{rola}.png' if zestaw.startswith('trawa_') else f'trawa_{zestaw}_{rola}.png'
            Image.fromarray(np.clip(M * 255, 0, 255).astype(np.uint8), 'L').save(os.path.join(katalog, nazwa))
            w = {'zestaw': zestaw, 'gestosc': gest, 'maska': f'_obszary/{ts}/trawa/{nazwa}'}
            if lustro:
                w['lustro'] = True
            warstwy.append(w)
        # maska wody bagna (biel = woda, wiersz 0 = północ) dla woda.Bagno
        Image.fromarray(((b.woda & b.gra)[::-1] * 255).astype(np.uint8), 'L').save(os.path.join(OBSZARY, ts, f'{ts}_bagno.png'))
        self.woda['bagno']['maska'] = f'_obszary/{ts}/{ts}_bagno.png'
        # podłoże: bez osobnej warstwy błota (test 2026-11-24: rozmyte przejścia); przy linii wody pas dna rysuje
        # woda.Bagno (mud), ścieżki są malowane; 16 px/m (przy 8 px/m ścieżki były rozmazane)
        self.podloze = {'px_na_m': 16, 'warstwy': []}
        return {'rozdzielczosc': res, 'warstwy': warstwy}

    def _kolor_typu(self, kol):
        """podgląd generatora: woda bagna i wyspy z planu"""
        b = self.b
        i = np.clip(((self.Y + self.half) / b.res).astype(int), 0, b.n - 1)
        j = np.clip(((self.X + self.half) / b.res).astype(int), 0, b.n - 1)
        h = b.h[i, j]
        wod = (h < 0) & b.gra[i, j]
        t = np.clip(-h / 1.3, 0, 1)[..., None]
        cw = (1 - t) * np.array([92, 150, 160]) + t * np.array([24, 60, 96])
        return np.where(wod[..., None], cw, kol)


# ------------------------------------------------------------------ zapis projektu + budowa

MAX_NAZWA = 16          # CResRef silnika: D'jinni „Graj” szuka modułu MODULES:<nazwa> po 16 znakach, dłuższej nazwy
                        # nie znajduje i w kółko pyta „Module must be saved…” (mapa_polana_probna, 2026-11-20)


def nazwa_modulu(area, stara=None):
    """nazwa pliku modułu (bez .adv), najwyżej 16 znaków; przedrostek mapa_/m_ = nigdy istniejąca przygoda"""
    if stara and len(stara) <= MAX_NAZWA:
        return stara
    kand = [k for k in (f'mapa_{area}', f'm_{area}') if len(k) <= MAX_NAZWA] or [f'm_{area}'[:MAX_NAZWA].rstrip('_')]
    kand += [kand[-1][:MAX_NAZWA - 2].rstrip('_') + f'_{i}' for i in range(1, 10)]
    for k in kand:                      # moduł o tej nazwie już jest w grze (warsztat, inny kreator): następna
        if not os.path.exists(os.path.join(sciezki.MODULY, k + '.adv')):
            return k
    return kand[-1]


KLASY = {'polana': Polana, 'wioska': Wioska, 'wzgorza': Wzgorza, 'dolina': Dolina, 'bagno': Bagno, 'miasto': Miasto,
         'pola': PolaUprawne, 'pola_gra': PolaJakWGrze, 'bagna': BagnaJakWGrze}


def generuj(nazwa, rozmiar='maly', typ='polana', ziarno=None, proporcje='kwadrat', uksztaltowanie=None, parametry=None):
    """parametry: ustawienia typu z jego okna (bagna: bagna_siec.PARAMETRY + 'detale'), zapisywane w mapie"""
    if ziarno is None:
        ziarno = int(time.time()) % 100000
    R = ROZMIARY[rozmiar]
    area = slug(nazwa)[:16]
    ts, stary = wolny_tileset(area)
    out = os.path.join(OBSZARY, ts)
    os.makedirs(out, exist_ok=True)
    g = KLASY[typ](rozmiar, ziarno, proporcje, uksztaltowanie, parametry=parametry) if parametry else         KLASY[typ](rozmiar, ziarno, proporcje, uksztaltowanie)
    H = g.teren()
    g.drzewa()
    if hasattr(g, 'zabudowa'):
        g.zabudowa()                                     # spłaszcza teren pod domami, wycina drzewa
    H = g.H
    drzewa = g.lista_drzew
    trawa = g.trawa(ts)
    half = R['HALF']
    np.save(os.path.join(out, f'{ts}_wysokosci.npy'), H)
    hw = DROGA['droga'] / 2
    cfg = {
        '_opis': f'{nazwa}: wygenerowana przez Kreator obszarów (kreator_obszarow\\generator.py), '
                 f'typ {TYPY[typ]}, rozmiar {R["nazwa"]}, ziarno {ziarno}. Teren w _obszary\\{ts}\\{ts}_wysokosci.npy '
                 f'(edycja: Blender, panel Wiedźmin, sekcja 4 „Wczytaj mapę”).',
        'TILESET': ts, 'AREA': area, 'NAME': nazwa.strip(),
        # mapy z wodą: 2x2 kafle (rzeka / brzegi / most mnożą węzły na kafel; powyżej 49 węzłów nowa_mapa bierze
        # szkielet gl39, a ten jest zepsuty w mdb_transplant - 2026-11-21)
        'HALF': half, 'STEP': R['STEP'], 'TILE': half if g.woda else R['TILE'], 'ROOM': 32.0,
        'LM_DENSITY': R['LM_DENSITY'],
        'MESH_ERR': 0.2, 'NAV_ERR': 0.4, 'SMOOTH': 0.0,
        'RIM_START': 9000.0, 'RIM_END': 9001.0, 'RIM_H': 0.0, 'NAV_RADIUS': 9000.0,
        'MAX_SLOPE_NZ': 0.72, 'NAV_RECT': [half - 3.0, half - 3.0],
        'ENTRY': [round(float(g.entry[0]), 2), round(float(g.entry[1]), 2)],
        'COLOR_TINT': 0.0, 'GRASS': getattr(g, 'TEKSTURA_TERENU', 'pdg_trawa_01'), 'ROCK': 'mg_rock01', 'TEX_REPEAT': 6.0, 'GODZINA': 12,
        'DROGI': g.drogi,
        'DRZEWA': drzewa,
        'TRAWA': trawa,
        **({'WODA': g.woda} if g.woda else {}),
        **({'PODLOZE': g.podloze} if getattr(g, 'podloze', None) else {}),
        'STREFY': {'tylko_drogi': True, 'pas': round(4.0 * R['s'], 1), 'blad': 1.0, 'zamkniete': [],
                   'otwarte': [np.round(g.obrys, 1).tolist()]},
        'MODUL': nazwa_modulu(area, (stary or {}).get('MODUL')),
        'KREATOR': {'wersja': WERSJA, 'typ': typ, 'rozmiar': rozmiar, 'ziarno': ziarno, 'proporcje': proporcje,
                    'uksztaltowanie': g.uksz,
                    'obszar_gry': np.round(g.obrys, 1).tolist(), 'wyjscia': g.wyjscia,
                    'polana': {'srodek': np.round(g.c, 1).tolist(), 'promien': round(g.rc, 1)},
                    'kierunek_wejscia': np.round(g.entry_dir / (np.hypot(*g.entry_dir) or 1), 3).tolist()},
    }
    for k in ('V_TRIGGER', 'V_ARRIVE', 'V_FACE'):        # miejsce przejścia w dolinie zostaje przy przebudowie
        if stary and k in stary:
            cfg[k] = stary[k]
    if g.obiekty:
        import obiekty as ob
        cfg['OBIEKTY'] = g.obiekty
        cfg['KREATOR']['linie'] = g.linie
        ob.ustaw_klucze(cfg)
    if isinstance(g, BagnaJakWGrze):                     # parametry okna „Bagna…” (ponowne generowanie z okna)
        cfg['BAGNA'] = {'ziarno': ziarno, **g.parametry}
    elif parametry and getattr(g, 'KLUCZ_OKNA', None):    # Miasto…, Pola…: tylko gdy mapę zrobiło okno
        cfg[g.KLUCZ_OKNA] = {'ziarno': ziarno, **g.parametry}
    for s_ in getattr(g, 'PO_MODULE_TYPU', ()):          # np. bagna: obszar jak l25 (mgła, dźwięki)
        po = cfg.setdefault('PO_MODULE', [])
        if s_ not in po:
            po.append(s_)
    with open(os.path.join(MAPY, f'{ts}.json'), 'w', encoding='utf-8') as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=1)
    # oszacowanie walkmesha (to samo co licznik w Blenderze)
    est = strefy.estimate(H, half, R['STEP'], cfg['MESH_ERR'], cfg['STREFY'], cfg['DROGI'], cfg['ENTRY'],
                          tile_cells=int(R['TILE'] / R['STEP']))
    graj_ha = float(g.wewn.sum()) * R['STEP'] ** 2 / 1e4
    linie = [f'{TYPY[typ]} · {R["nazwa"]} {2 * half:.0f} m · ziarno {ziarno} · model {ts}',
             f'obszar gry {graj_ha:.1f} ha · drzew {len(drzewa)} · dróg {len(g.drogi)} · wyjść {len(g.wyjscia)}'
             + (f' · domów {sum(1 for o in g.obiekty if o.get("kreator") == "bud")} · płotów {len(g.linie)}'
                if any(o.get('kreator') == 'bud' for o in g.obiekty) else '')
             + (f' · głazów {sum(1 for o in g.obiekty if o["szablon"] == "ob_caverock07")}'
                if any(o.get('kreator') == 'skala' for o in g.obiekty) else '')
             + (f' · rzeka {g.szer_rzeki:g} m, mostów {len(g.woda.get("most") or [])}' if isinstance(g, Dolina) else '')
             + (' · bagno' if isinstance(g, Bagno) else '')
             + (' · bagna: ' + ', '.join(f'{k} {v}' for k, v in g.b.statystyka().items()
                                         if k in ('tafla_ha', 'wysp', 'kladek', 'chaty'))
                if isinstance(g, BagnaJakWGrze) else '')
             + (f' · miasto: mur {g.m.R:.0f} m, bram {g.m.n_bram}, ulic {sum(1 for u in g.m.ulice if u["rodzaj"] != "trakt")}'
                if isinstance(g, Miasto) else '')
             + (' · pola: ' + ', '.join(f'{k} {v:g} ha' for k, v in g.p.statystyka()['ha'].items() if v >= 0.05)
                + f' · stogów {sum(1 for o in g.obiekty if o["szablon"] == "ob_hay01")}'
                if isinstance(g, PolaUprawne) else ''),
             f'walkmesh ok. {est["walkmesh"]:,} trójkątów (limit gry {strefy.LIMIT_GRY:,})'.replace(',', ' ')]
    g.podglad(os.path.join(out, 'kreator_podglad.png'), nazwa, linie)
    for l in linie:
        print(l)
    print(f'zapisano: mapy\\{ts}.json, _obszary\\{ts}\\ (podgląd kreator_podglad.png)')
    return ts, cfg


def _uruchom(args):
    import uruchom                      # python.exe albo kreator_konsola.exe --uruchom (exe)
    p = subprocess.run(uruchom.polecenie(*args), cwd=EKS, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=uruchom.srodowisko(), creationflags=uruchom.BEZ_OKNA)
    print(p.stdout[-3000:])
    if p.returncode != 0:
        print(p.stderr[-3000:])
        raise SystemExit(f'{os.path.basename(args[0])} nie powiódł się')


def buduj(ts, modul=False):
    out = os.path.join(OBSZARY, ts)
    t0 = time.time()
    p_cfg = os.path.join(MAPY, f'{ts}.json')
    cfg0 = json.load(open(p_cfg, encoding='utf-8-sig'))
    nd = style_drog(cfg0.get('DROGI'))
    n = nd
    if 'PODLOZE' not in cfg0:                              # 16 px/m = 6 cm: 4x mniej MB niż domyślne 32 px/m
        cfg0['PODLOZE'] = {'px_na_m': 16, 'warstwy': []}
        n += 1
    if (cfg0.get('KREATOR') or {}).get('linie'):           # płoty / palisady od nowa: aktualne moduły i bramy
        import obiekty as ob
        Hb = np.load(os.path.join(out, f'{ts}_wysokosci.npy'))
        hb_, sb_ = float(cfg0['HALF']), float(cfg0['STEP'])

        def hs_(x, y):
            gx = float(np.clip((x + hb_) / sb_, 0, Hb.shape[1] - 1.0001))
            gy = float(np.clip((y + hb_) / sb_, 0, Hb.shape[0] - 1.0001))
            ix, iy = int(gx), int(gy)
            fx, fy = gx - ix, gy - iy
            return float((Hb[iy, ix] * (1 - fx) + Hb[iy, ix + 1] * fx) * (1 - fy) +
                         (Hb[iy + 1, ix] * (1 - fx) + Hb[iy + 1, ix + 1] * fx) * fy)
        przed = json.dumps([o for o in cfg0.get('OBIEKTY', []) if str(o.get('kreator', '')).startswith('linia:')])
        bramy = ob.przelicz_linie(cfg0, hs_)
        ob.ustaw_klucze(cfg0)
        if json.dumps([o for o in cfg0['OBIEKTY'] if str(o.get('kreator', '')).startswith('linia:')]) != przed:
            n += 1
            print(f'płoty i palisady przeliczone (przecięcia z drogami: {bramy})')
    if n:                                                  # stare drogi-pasy -> malowane (zapis do pliku mapy)
        json.dump(cfg0, open(p_cfg, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        if nd:
            print(f'drogi: {nd} zamienione na malowane w podłoże')
    _uruchom([os.path.join(EKS, 'nowa_mapa.py'), out, '--config', ts, '--heights',
              os.path.join(out, f'{ts}_wysokosci.npy')])
    print(f'mapa zbudowana w {time.time() - t0:.0f} s')
    if modul:
        cfg = json.load(open(os.path.join(MAPY, f'{ts}.json'), encoding='utf-8'))
        _uruchom([os.path.join(EKS, 'modul', 'budowa_modulu.py'), '--config', ts, '--nazwa', cfg['MODUL']])
        for s in cfg.get('PO_MODULE', []):                 # np. obiekty (budynki, płoty, skały) do modułu
            _uruchom([os.path.join(EKS, s), '--config', ts])
        # wejścia do jaskiń (zb_wj*, budynki_gry\wejscia_jaskin.py) i krypty z gry (zb_cb047, zb_cw012: drzwi do g35):
        # obszar podziemia z gry za drzwiami
        sys.path.insert(0, os.path.join(EKS, 'modul'))
        import jaskinie_gry
        if any(jaskinie_gry.podziemie(str(o.get('szablon', ''))) for o in cfg.get('OBIEKTY', [])):
            _uruchom([os.path.join(EKS, 'modul', 'jaskinie_gry.py'), '--config', ts])
        # oct/wob MUSZĄ być w module (czysta gra nie czyta ich luzem); napraw sprawdza i dokłada brakujące
        sys.path.insert(0, HERE)
        import napraw_modul
        from sciezki import MODULY as katalog
        napraw_modul.napraw(os.path.join(katalog, cfg['MODUL'] + '.adv'), kopia=False)
        tmp = os.path.join(katalog, cfg['MODUL'] + '.adv.obszar')
        if os.path.exists(tmp):
            os.remove(tmp)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Kreator obszarów: generator szkieletu lokacji')
    ap.add_argument('--nazwa')
    ap.add_argument('--rozmiar', choices=list(ROZMIARY), default='maly')
    ap.add_argument('--typ', choices=list(TYPY), default='polana')
    ap.add_argument('--ziarno', type=int)
    ap.add_argument('--proporcje', choices=list(PROPORCJE), default='kwadrat')
    ap.add_argument('--uksztaltowanie', choices=list(UKSZTALTOWANIE), default=None,
                    help='rzeźba w obszarze gry (domyślnie według typu)')
    ap.add_argument('--parametry', help='ustawienia typu jako JSON (bagna: woda, wyspy, kepy, rynny, drzewa, ...)')
    ap.add_argument('--buduj', action='store_true')
    ap.add_argument('--modul', action='store_true')
    ap.add_argument('--projekt', help='zbuduj istniejący projekt (np. zt_pol) bez generowania od nowa')
    a = ap.parse_args()
    if a.projekt:
        buduj(a.projekt, a.modul)
    else:
        if not a.nazwa:
            ap.error('podaj --nazwa (nowa mapa) albo --projekt <tileset> (budowa istniejącej)')
        ts, cfg = generuj(a.nazwa, a.rozmiar, a.typ, a.ziarno, a.proporcje, a.uksztaltowanie,
                          parametry=json.loads(a.parametry) if a.parametry else None)
        if a.buduj or a.modul:
            buduj(ts, a.modul)
