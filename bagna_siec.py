"""Układ bagien z ziarna (BAGNA_PLAN.md, krok 1): tafla z wyspami i kępami, dno, ścieżki z kładkami, wejście przez las.

Wynik to plan 2D na rastrze: wysokość terenu względem lustra wody (m) i elementy do postawienia. Krok 2 zrobi z niego
mapę kreatora (teren, tafla swamp_rtref, kolizja z warstwą 17 na lustrze, trawa wodna, drzewa w wodzie).

    python bagna_siec.py --ziarno 3 [--rozmiar maly|sredni|duzy] [--woda 0.5] [--png bagna\\uklad.png]

Wzór: gl25 „Las na Bagnach” zmierzony bagna_gry.py (BAGNA_PLAN.md, „Co jest w grze”). Metry, x na wschód, y na północ,
środek mapy = (0, 0), z = 0 to lustro wody.
1. obszar gry i trakt z generatora (Polana); obrys powiększony, bagno sięga lasu;
2. wejście: trakt od brzegu mapy do suchego lasu przy bagnie (strefa bez wody, miejsce na osadę z pomostem);
3. woda: szum w kilku skalach progowany tak, żeby tafla zajmowała zadany udział obszaru gry (gl25 ~ 50 %);
   brzeg obszaru gry wznosi się do lasu, więc woda tam nie dochodzi;
4. wysokość: ląd wg profilu brzegu z gry (0,35 m na 2-4 m od wody, 0,9 na 4-8, 1,6 na 8-16, 3,2 na 16-32 m),
   dno: półka -0,36 m od 2 m od lądu, rynny -1,0..-1,3 m tam, gdzie do lądu jest ponad 8 m;
5. kępy: małe wysepki 0,7-2 m w wodzie (gl25: ~27 na ha tafli);
6. ścieżki od wejścia do największych wysp (najtańsza droga: ląd tani, woda droga); odcinek przez wodę dłuższy
   niż BROD_MAX to kładka, krótszy płytki to bród;
7. drzewa: las l25 na lądzie (~350/ha) i w płytkiej wodzie (~150/ha), krzaki na kępach.
"""
import argparse
import heapq
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (HERE, os.path.join(HERE, 'kreator_obszarow')):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from miasto_siec import wygladz, dlugosci

ROZMIARY = {'maly': dict(half=128.0, res=0.5, obrys=1.15),
            'sredni': dict(half=256.0, res=0.5, obrys=1.18),
            'duzy': dict(half=512.0, res=1.0, obrys=1.2)}
# profil brzegu z gl25: (odległość od wody m, wysokość lądu nad lustrem m), mediany
PROFIL_LADU = [(0.0, 0.03), (3.0, 0.35), (6.0, 0.9), (12.0, 1.6), (24.0, 3.2), (40.0, 4.6), (80.0, 6.0)]
POLKA = -0.36                 # m: płaskie dno (połowa tafli gl25)
POLKA_OD = 1.5                # m od lądu: tu dno już jest na półce
RYNNA = (-0.75, -1.05)        # m: głębsze dno daleko od lądu (gl25 do -1,3; test 2026-11-24: Geralt prawie po
                              # szyję w wodzie zbyt często -> płycej)
RYNNA_OD = (9.0, 20.0)        # m od lądu: przejście półka -> rynna (rzadziej niż gl25 6-14 m)
KEPY_NA_HA = 40.0             # kęp stawianych na ha tafli (gl25: 213 kęp < 10 m² na 7,9 ha; część się zlewa z lądem)
DRZEWA_LAD = 0.035            # drzew na m² lądu (gl25: ~400/ha z krzakami)
DRZEWA_WODA = 0.015           # w wodzie do 0,7 m (gl25: ~200/ha, mniej przy rynnach)
SZER_SCIEZKI = 2.5
SZER_KLADKI = 2.0
BROD_MAX = 0.0                # m wody na ścieżce: dłużej = kładka (test 2026-11-24: ścieżka urwana schodkiem w brodzie
                              # - nakładka podłoża nie rysuje się pod wodą; każde przejście przez wodę to kładka)
WEJSCIE_R = 0.30              # promień suchej strefy wejścia (część promienia obszaru gry)
SKRAJ = 14.0                  # m: pas przy brzegu obszaru gry, który wznosi się do lasu
# rodziny drzew l25 (drzewa.py: l25_drzewo, l25_krzak, l25_drzewko, drz_l25_gaj, l25_drz_grube), udziały z gl25
DRZEWA_NA_LADZIE = [('l25_drzewo', 38), ('l25_krzak', 34), ('l25_drzewko', 20), ('l25_krzakiblok', 4),
                    ('drz_l25_gaj', 2), ('l25_drz_grube', 2)]
DRZEWA_W_WODZIE = [('l25_drzewo', 40), ('l25_krzak', 36), ('l25_drzewko', 24)]
# parametry okna „Bagna…” (klucz mapy BAGNA, BAGNA_PLAN krok 5); domyślne = układ jak dotąd (bajt w bajt)
PARAMETRY = {'woda': 0.5,            # udział tafli w obszarze gry
             'wyspy': 1.0,           # skala szumu: < 1 drobniejsze wyspy i kanały, > 1 większe wyspy i lustra
             'kepy': 1.0,            # ile kęp (x KEPY_NA_HA)
             'rynny': 1.05,          # m: najgłębsze rynny (gl25 1,3; test 1: 1,05)
             'drzewa': 1.0,          # gęstość drzew na lądzie (x DRZEWA_LAD)
             'drzewa_w_wodzie': 1.0, # gęstość drzew w wodzie (x DRZEWA_WODA)
             'sciezki': 1.0,         # ile ścieżek do wysp (x liczba celów rozmiaru)
             'osada': True}          # chaty i pomost przy wejściu
# gl25 (bagna_gry.py) do porównania w statystyce
GL25 = dict(woda_od_ladu=(4.5, 7.2, 11.3), lad_od_wody=(8.0, 17.9, 38.2), wysp=266, kep=213, tafla_ha=7.9,
            dno=(-1.29, -0.39, -0.36))


def gladko(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def los(rng, pary):
    nazwy, w = zip(*pary)
    w = np.asarray(w, float)
    return nazwy[int(rng.choice(len(nazwy), p=w / w.sum()))]


class Bagna:
    def __init__(self, ziarno, rozmiar='sredni', udzial_wody=0.5, obrys=None, drogi=None, half=None, parametry=None):
        self.P = P = {**PARAMETRY, 'woda': float(udzial_wody), **(parametry or {})}
        self.ziarno, self.rozmiar, self.udzial = ziarno, rozmiar, float(P['woda'])
        self.C = C = ROZMIARY[rozmiar]
        self.half = half or C['half']
        self.res = C['res']
        self.n = int(round(2 * self.half / self.res))
        self.rng = np.random.default_rng(ziarno + 211)
        jj, ii = np.meshgrid(np.arange(self.n), np.arange(self.n))
        self.X = (jj + 0.5) * self.res - self.half
        self.Y = (ii + 0.5) * self.res - self.half
        self.trakt = None
        if obrys is None or drogi is None:
            obrys, drogi = self._z_generatora()
        self.obrys = np.asarray(obrys, float)
        self.drogi = [dict(d) for d in drogi]
        self.sciezki, self.drzewa, self.osada = [], [], []
        self._raster_bazowy()
        self._wejscie()
        self._woda()
        self._wysokosc()
        self._kepy()
        self._sciezki()
        self._drzewa()

    # ------------------------------------------------------------ raster
    def px(self, P):
        P = np.asarray(P, float).reshape(-1, 2)
        return [((x + self.half) / self.res, (y + self.half) / self.res) for x, y in P]

    def wielokat(self, P):
        im = Image.new('L', (self.n, self.n), 0)
        ImageDraw.Draw(im).polygon(self.px(P), fill=1)
        return np.asarray(im, bool)

    def linia(self, P, szer):
        im = Image.new('L', (self.n, self.n), 0)
        d = ImageDraw.Draw(im)
        pts = self.px(P)
        w = max(1, int(round(szer / self.res)))
        d.line(pts, fill=1, width=w, joint='curve')
        r = w / 2
        for x, y in (pts[0], pts[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=1)
        return np.asarray(im, bool)

    def ij(self, P):
        P = np.asarray(P, float).reshape(-1, 2)
        i = np.clip(((P[:, 1] + self.half) / self.res).astype(int), 0, self.n - 1)
        j = np.clip(((P[:, 0] + self.half) / self.res).astype(int), 0, self.n - 1)
        return i, j

    def wys(self, P):
        """wysokość planu względem lustra w punktach (dwuliniowo)"""
        P = np.asarray(P, float).reshape(-1, 2)
        return ndimage.map_coordinates(self.h, [(P[:, 1] + self.half) / self.res - 0.5,
                                                (P[:, 0] + self.half) / self.res - 0.5], order=1, mode='nearest')

    def _szum(self, dl, rng=None):
        rng = rng or self.rng
        a = ndimage.gaussian_filter(rng.standard_normal((self.n, self.n)), dl / self.res, mode='wrap')
        return a / (a.std() + 1e-12)

    # ------------------------------------------------------------ obszar gry, trakt, wejście
    def _z_generatora(self):
        import generator as g
        p = g.Polana(self.rozmiar, self.ziarno)
        P = p.obrys * self.C['obrys']
        lim = p.half - 22 * p.R['s']
        P *= np.minimum(1.0, lim / np.maximum(np.abs(P).max(1), 1e-6))[:, None]
        self.graj = p.graj
        self.trakt = np.asarray(p.drogi[0]['pkt'], float)
        return P, p.drogi

    def _raster_bazowy(self):
        self.gra = self.wielokat(self.obrys)
        self.do_skraju = ndimage.distance_transform_edt(self.gra) * self.res        # od brzegu obszaru gry do środka
        if not hasattr(self, 'graj'):
            self.graj = float(np.median(np.hypot(*self.obrys.T)))
        if self.trakt is None:
            self.trakt = np.asarray(self.drogi[0]['pkt'], float)

    def _wejscie(self):
        """trakt od brzegu mapy do pierwszego punktu 'głęboko' w obszarze gry: tam sucha strefa wejścia"""
        T = self.trakt
        i, j = self.ij(T)
        w = self.do_skraju[i, j]
        k0 = int(np.argmax(w > 0))                         # wejście w obszar gry
        dl = dlugosci(T)
        R = WEJSCIE_R * self.graj
        k1 = int(np.searchsorted(dl, dl[k0] + 0.8 * R))    # koniec traktu: w suchej strefie
        k1 = min(k1, len(T) - 1)
        self.trakt = T[:k1 + 1]
        self.wejscie = T[min(k0 + 3, k1)]
        self.osada_srodek = T[k1]
        kier = T[k1] - T[max(k1 - 4, 0)]
        self.kier_wejscia = kier / (np.hypot(*kier) or 1.0)
        # sucha strefa: koło wokół końca traktu i pas wzdłuż niego
        d = np.hypot(self.X - self.osada_srodek[0], self.Y - self.osada_srodek[1])
        self.sucho = gladko(R * 1.1, R * 0.6, d)                       # 1 = na pewno ląd
        pas = ndimage.distance_transform_edt(~self.linia(self.trakt, 2.0)) * self.res
        self.sucho = np.maximum(self.sucho, gladko(16.0, 6.0, pas))

    # ------------------------------------------------------------ woda
    def _woda(self):
        rng = self.rng
        # skale dobrane do gl25 (woda od lądu p50 ~5 m): duża daje otwarte lustra i większe wyspy, drobne labirynt
        # kanałów i wysepek; skraj obszaru gry wznosi się do lasu nierówno (miejscami woda dochodzi bliżej)
        sk = float(self.P['wyspy'])
        W = 0.7 * self._szum(50.0 * sk) + 0.25 * self._szum(14.0 * sk) + 0.6 * self._szum(6.0 * sk) + 0.3 * self._szum(3.0 * sk)
        W = W - 3.0 * self.sucho - 2.5 * gladko(SKRAJ * 1.6, 0.0, self.do_skraju) * np.clip(0.6 + 0.6 * self._szum(40.0), 0, 1.2)
        W[~self.gra] = -9
        wolne = self.gra & (self.sucho < 0.5)
        prog = np.quantile(W[wolne], 1 - self.udzial * self.gra.sum() / max(wolne.sum(), 1))
        woda = (W > prog) & self.gra
        # porządki: bez kałuż (woda < 40 m²) i bez skrawków lądu < 6 m² (kępy robi _kepy)
        lab, nl = ndimage.label(woda)
        if nl:
            pole = ndimage.sum(np.ones_like(lab), lab, range(1, nl + 1)) * self.res ** 2
            woda &= np.isin(lab, 1 + np.nonzero(pole >= 40.0)[0])
        lab, nl = ndimage.label(~woda)
        if nl:
            pole = ndimage.sum(np.ones_like(lab), lab, range(1, nl + 1)) * self.res ** 2
            woda |= np.isin(lab, 1 + np.nonzero(pole < 6.0)[0])
        self.woda = ndimage.binary_opening(woda, iterations=1) | (woda & ndimage.binary_erosion(woda, iterations=3))
        self.W = W

    # ------------------------------------------------------------ wysokość względem lustra
    def _wysokosc(self):
        r = self.res
        dl = ndimage.distance_transform_edt(~self.woda) * r            # ląd: odległość od wody
        dw = ndimage.distance_transform_edt(self.woda) * r              # woda: odległość od lądu
        x, y = zip(*PROFIL_LADU)
        a = self._szum(30.0)
        lad = np.interp(dl, x, y) * np.clip(1 + 0.22 * a, 0.6, 1.4) + 0.08 * self._szum(3.0) * gladko(1.0, 4.0, dl)
        # poza obszarem gry: wyżej do lasu
        poza = ndimage.distance_transform_edt(~self.gra) * r
        lad = lad + 0.06 * poza
        g = float(self.P['rynny']) / 1.05
        rynna = RYNNA[0] * g + (RYNNA[1] - RYNNA[0]) * g * np.clip(0.5 + 0.35 * self._szum(18.0), 0, 1)
        dno = POLKA * gladko(0.0, POLKA_OD, dw) + (rynna - POLKA) * gladko(*RYNNA_OD, dw)
        dno = dno + 0.04 * self._szum(2.0) * gladko(1.0, 3.0, dw)
        self.h = np.where(self.woda, np.minimum(dno, -0.02), np.maximum(lad, 0.02)).astype(np.float32)
        self.dl, self.dw = dl, dw

    def _kepy(self):
        rng, r = self.rng, self.res
        pole_ha = self.woda.sum() * r * r / 1e4
        ile = int(rng.poisson(KEPY_NA_HA * float(self.P['kepy']) * pole_ha))
        kand = np.argwhere(self.woda & (self.dw > 2.0) & (self.dw < 14.0))
        self.kepy = []
        if not len(kand) or not ile:
            return
        wyb = kand[rng.choice(len(kand), min(ile * 3, len(kand)), replace=False)]
        pts = np.column_stack([(wyb[:, 1] + 0.5) * r - self.half, (wyb[:, 0] + 0.5) * r - self.half])
        ok = []
        for p in pts:
            if all(np.hypot(*(p - q)) > 4.0 for q in ok[-300:]):
                ok.append(p)
            if len(ok) >= ile:
                break
        for p in ok:
            rk = float(rng.uniform(0.7, 2.0))
            hk = float(rng.uniform(0.15, 0.4))
            d = np.hypot(self.X - p[0], self.Y - p[1])
            s = d < rk * 1.6
            # kopułka; brzeg schodzi pod wodę
            z = hk * (1 - (d[s] / (rk * 1.6)) ** 2) * 1.4 - 0.25 * (d[s] / (rk * 1.6))
            self.h[s] = np.maximum(self.h[s], z.astype(np.float32))
            self.kepy.append({'pos': [round(float(p[0]), 2), round(float(p[1]), 2)], 'r': round(rk, 2),
                              'z': round(hk, 2)})
        self.woda = self.gra & (self.h < 0)

    # ------------------------------------------------------------ ścieżki i kładki
    def _cele(self, ile):
        """cele ścieżek: punkty w głębi lądu (wyspy i dalsze części lądu przy wejściu), jak najdalej od siebie i od
        wejścia (najdalszy punkt; wnętrze lądu ma pierwszeństwo przed wąskimi groblami)"""
        lad = self.gra & ~self.woda & (self.dl > 2.5) & (self.do_skraju > 18.0)
        k = max(1, int(round(2.0 / self.res)))
        m = np.zeros_like(lad)
        m[::k, ::k] = lad[::k, ::k]
        kand = np.argwhere(m)
        if not len(kand):
            return []
        P = np.column_stack([self.X[kand[:, 0], kand[:, 1]], self.Y[kand[:, 0], kand[:, 1]]])
        wn = 0.4 + np.minimum(self.dl[kand[:, 0], kand[:, 1]], 8.0) / 8.0 * 0.6
        dmin = np.hypot(*(P - self.osada_srodek).T)
        cele = []
        while len(cele) < ile:
            sc = dmin * wn
            i = int(np.argmax(sc))
            if dmin[i] < 0.22 * self.graj:
                break
            cele.append(P[i])
            dmin = np.minimum(dmin, np.hypot(*(P - P[i]).T))
        return cele

    def _sciezki(self):
        """najtańsze drogi na rastrze 2 m od wejścia do wysp (Dijkstra z sieci), odcinki przez wodę -> bród / kładka"""
        k = max(1, int(round(2.0 / self.res)))
        h = self.h[k // 2::k, k // 2::k]
        gra = self.gra[k // 2::k, k // 2::k]
        n = h.shape[0]
        st = 2.0
        koszt = np.where(h >= 0, 1.0 + 1.5 * np.clip(np.abs(np.gradient(h)[0]) + np.abs(np.gradient(h)[1]), 0, 2),
                         np.where(h > -0.5, 7.0, 11.0))
        koszt = koszt + 4.0 * gladko(14.0, 4.0, self.do_skraju[k // 2::k, k // 2::k])   # nie wzdłuż skraju obszaru gry
        koszt[~gra] = np.inf
        cele = self._cele(int(round({'maly': 4, 'sredni': 7, 'duzy': 10}[self.rozmiar] * float(self.P['sciezki']))))
        siec = np.zeros((n, n), bool)
        ij = lambda p: (int(np.clip((p[1] + self.half) / st, 0, n - 1)), int(np.clip((p[0] + self.half) / st, 0, n - 1)))
        siec[ij(self.osada_srodek)] = True
        sasiedzi = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
                    (-1, -1, 1.414), (-1, 1, 1.414), (1, -1, 1.414), (1, 1, 1.414)]
        self.sciezki = []
        for c in sorted(cele, key=lambda c: np.hypot(*(c - self.osada_srodek))):
            s = ij(c)
            if siec[s]:
                continue
            dist = np.full((n, n), np.inf)
            prev = -np.ones((n, n), np.int64)
            dist[s] = 0
            q = [(0.0, s)]
            cel = None
            while q:
                dcur, (a, b) = heapq.heappop(q)
                if dcur > dist[a, b]:
                    continue
                if siec[a, b]:
                    cel = (a, b)
                    break
                for da, db, w in sasiedzi:
                    a2, b2 = a + da, b + db
                    if 0 <= a2 < n and 0 <= b2 < n and np.isfinite(koszt[a2, b2]):
                        nd = dcur + w * st * 0.5 * (koszt[a, b] + koszt[a2, b2])
                        if nd < dist[a2, b2]:
                            dist[a2, b2] = nd
                            prev[a2, b2] = a * n + b
                            heapq.heappush(q, (nd, (a2, b2)))
            if cel is None:
                continue
            droga = [cel]
            while droga[-1] != s:
                p = prev[droga[-1]]
                droga.append((int(p // n), int(p % n)))
            for a, b in droga:
                siec[a, b] = True
            P = np.array([[(b + 0.5) * st - self.half, (a + 0.5) * st - self.half] for a, b in droga[::-1]])
            self._dodaj_sciezke(P)
        # kopia ścieżek z rastra do maski (podgląd, drzewa omijają)
        self.maska_sciezek = self.linia(self.trakt, 5.0 + 3.6)        # trakt też (drzewo na środku drogi, test 1)
        for s in self.sciezki:
            self.maska_sciezek |= self.linia(s['pkt'], s['szer'] + 3.6)

    def _dodaj_sciezke(self, P):
        """ścieżka z rastra: wygładzona i pocięta na odcinki ląd / bród / kładka"""
        if len(P) < 2:
            return
        P = wygladz(P[::2] if len(P) > 6 else P, 1.0)
        z = self.wys(P)
        w = z < -0.03
        # odcinki wody
        i = 0
        while i < len(P):
            j = i
            while j + 1 < len(P) and w[j + 1] == w[i]:
                j += 1
            seg = P[max(i - 1, 0):j + 2]
            L = float(dlugosci(seg)[-1])
            if w[i]:
                if L > BROD_MAX:
                    # kładka sięga 1,5 m w ląd na obu końcach
                    d = seg[-1] - seg[0]
                    e = d / (np.hypot(*d) or 1.0) * 1.5
                    seg = np.vstack([seg[0] - e, seg, seg[-1] + e])
                    self.sciezki.append({'typ': 'kladka', 'szer': SZER_KLADKI, 'pkt': np.round(seg, 2).tolist(),
                                         'dlugosc': round(L + 3.0, 1), 'glebokosc': round(float(-z[i:j + 1].min()), 2)})
                else:
                    self.sciezki.append({'typ': 'brod', 'szer': SZER_SCIEZKI, 'pkt': np.round(seg, 2).tolist(),
                                         'dlugosc': round(L, 1)})
            elif L > 0.5:
                self.sciezki.append({'typ': 'sciezka', 'szer': SZER_SCIEZKI, 'pkt': np.round(seg, 2).tolist(),
                                     'dlugosc': round(L, 1)})
            i = j + 1

    # ------------------------------------------------------------ osada i drzewa
    def _drzewa(self):
        rng, r = self.rng, self.res
        # miejsca na chaty osady: suchy ląd przy końcu traktu, 6-25 m od wody, frontem do wody
        lad = self.gra & ~self.woda & ~self.maska_sciezek
        d_os = np.hypot(self.X - self.osada_srodek[0], self.Y - self.osada_srodek[1])
        kand = np.argwhere(lad & (self.dl > 6.0) & (self.dl < 25.0) & (d_os < WEJSCIE_R * self.graj) & (self.h < 2.5))
        self.osada = []
        if len(kand) and self.P['osada']:
            for a in kand[rng.permutation(len(kand))]:
                p = np.array([self.X[a[0], a[1]], self.Y[a[0], a[1]]])
                if all(np.hypot(*(p - q['pos'])) > 16.0 for q in self.osada):
                    gi = np.gradient(self.dl)
                    kier = -np.array([gi[1][a[0], a[1]], gi[0][a[0], a[1]]])           # w stronę wody
                    self.osada.append({'pos': p, 'yaw': round(math.degrees(math.atan2(kier[1], kier[0])), 1)})
                if len(self.osada) >= 3:
                    break
        # pomost: od brzegu najbliżej środka osady w głąb wody
        self.pomost = None
        brzeg = np.zeros((0, 2), int) if not self.P['osada'] else np.argwhere(self.woda & (self.dw < 1.0) & (d_os < WEJSCIE_R * self.graj * 1.4))
        if len(brzeg):
            b = brzeg[np.argmin(d_os[brzeg[:, 0], brzeg[:, 1]])]
            p0 = np.array([self.X[b[0], b[1]], self.Y[b[0], b[1]]])
            gi = np.gradient(self.dw)
            kier = np.array([gi[1][b[0], b[1]], gi[0][b[0], b[1]]])
            kier = kier / (np.hypot(*kier) or 1.0)
            self.pomost = {'pkt': [np.round(p0 - kier * 2, 2).tolist(), np.round(p0 + kier * 10, 2).tolist()], 'szer': 2.5}
        zajete = [q['pos'] for q in self.osada]
        # drzewa: rozrzut z minimalnym odstępem
        out = []
        for gdzie, maska, gest, pary, dmin in (
                ('lad', lad & (self.do_skraju > 0), DRZEWA_LAD * float(self.P['drzewa']), DRZEWA_NA_LADZIE, 3.0),
                ('woda', self.woda & (self.h > -0.75) & ~self.maska_sciezek,
                 DRZEWA_WODA * float(self.P['drzewa_w_wodzie']), DRZEWA_W_WODZIE, 3.5)):
            ile = int(maska.sum() * r * r * gest)
            kand = np.argwhere(maska)
            if not len(kand) or not ile:
                continue
            wyb = kand[rng.choice(len(kand), min(len(kand), ile * 2), replace=False)]
            pts = np.column_stack([(wyb[:, 1] + rng.random(len(wyb))) * r - self.half,
                                   (wyb[:, 0] + rng.random(len(wyb))) * r - self.half])
            if zajete:
                t = cKDTree(np.array(zajete))
                pts = pts[t.query(pts)[0] > 9.0]
            if self.pomost:
                a_, b_ = np.array(self.pomost['pkt'])
                ab = b_ - a_
                tt = np.clip(((pts - a_) @ ab) / (ab @ ab), 0, 1)
                pts = pts[np.hypot(*(pts - (a_ + tt[:, None] * ab)).T) > 3.0]
            # przerzedzanie: odstęp dmin
            tr = cKDTree(pts)
            keep = np.ones(len(pts), bool)
            for i_, js in enumerate(tr.query_ball_point(pts, dmin)):
                if keep[i_]:
                    for j_ in js:
                        if j_ > i_:
                            keep[j_] = False
            pts = pts[keep][:ile]
            for p in pts:
                out.append({'pos': [round(float(p[0]), 2), round(float(p[1]), 2)], 'rodzina': los(rng, pary),
                            'gdzie': gdzie})
        for kp in self.kepy:
            if rng.random() < 0.45:
                out.append({'pos': kp['pos'], 'rodzina': 'l25_krzak', 'gdzie': 'kepa'})
        self.drzewa = out

    # ------------------------------------------------------------ statystyka i podgląd
    def statystyka(self):
        r = self.res
        g = self.gra
        woda, lad = self.woda & g, ~self.woda & g
        lab, nl = ndimage.label(lad)
        edge = set(np.unique(lab[~ndimage.binary_erosion(g, iterations=2) & g])) - {0}
        pola = ndimage.sum(np.ones_like(lab), lab, range(1, nl + 1)) * r * r if nl else np.zeros(0)
        wyspy = [p for k, p in enumerate(pola) if k + 1 not in edge]
        dw = self.dw[woda] if woda.any() else np.zeros(1)
        dl = ndimage.distance_transform_edt(~self.woda) * r
        dl = dl[lad] if lad.any() else np.zeros(1)
        dno = self.h[woda] if woda.any() else np.zeros(1)
        typy = {}
        for s in self.sciezki:
            typy[s['typ']] = typy.get(s['typ'], 0.0) + s['dlugosc']
        return {'gra_ha': round(g.sum() * r * r / 1e4, 2), 'tafla_ha': round(woda.sum() * r * r / 1e4, 2),
                'udzial_wody': round(woda.sum() / g.sum(), 2),
                'wysp': len(wyspy), 'kep (<10 m2)': sum(1 for p in wyspy if p < 10),
                'wyspy 1000+ m2': sum(1 for p in wyspy if p >= 1000),
                'woda_od_ladu p50/75/90': tuple(float(x) for x in np.percentile(dw, [50, 75, 90]).round(1)),
                'lad_od_wody p50/75/90': tuple(float(x) for x in np.percentile(dl, [50, 75, 90]).round(1)),
                'dno p10/50/90': tuple(float(x) for x in np.percentile(dno, [10, 50, 90]).round(2)),
                'chodliwe (dno > -1.3)': round(float((dno > -1.31).mean()), 3),
                'sciezki m': {k: round(v) for k, v in typy.items()},
                'kladek': sum(1 for s in self.sciezki if s['typ'] == 'kladka'),
                'drzewa': {g_: sum(1 for t in self.drzewa if t['gdzie'] == g_) for g_ in ('lad', 'woda', 'kepa')},
                'chaty': len(self.osada)}

    def podglad(self, path, tytul=None):
        res, half, n = self.res, self.half, self.n
        h = self.h
        kol = np.zeros((n, n, 3), np.float32)
        # woda: im głębiej, tym ciemniej
        t = np.clip(-h / 1.3, 0, 1)[..., None]
        kol[:] = np.where(self.woda[..., None], (1 - t) * np.array([92, 150, 160]) + t * np.array([24, 60, 96]), 0)
        # ląd: wilgotny brzeg -> ściółka -> wyżej
        lad = ~self.woda
        tl = np.clip(h / 4.0, 0, 1)[..., None]
        c_lad = np.where(h[..., None] < 0.15, np.array([96, 112, 64]),
                         (1 - tl) * np.array([120, 132, 70]) + tl * np.array([150, 128, 84]))
        kol = np.where(lad[..., None], c_lad, kol)
        kol[~self.gra] *= 0.55
        # cieniowanie
        gy, gx = np.gradient(h.astype(float), res)
        sh = np.clip(1 + 0.6 * (-gx - gy) / np.sqrt(2), 0.6, 1.4)
        kol *= np.where(lad, sh, 1.0)[..., None]
        img = Image.fromarray(np.clip(kol, 0, 255).astype(np.uint8)[::-1], 'RGB')
        W = 1000
        img = img.resize((W, W), Image.BILINEAR)
        d = ImageDraw.Draw(img)
        sk = W / (2 * half)
        m_ = lambda x, y: ((x + half) * sk, (half - y) * sk)
        d.line([m_(*p) for p in self.trakt.tolist()], fill=(196, 160, 104), width=max(3, int(5 * sk)))
        for s in self.sciezki:
            pts = [m_(*p) for p in s['pkt']]
            if s['typ'] == 'kladka':
                d.line(pts, fill=(70, 40, 20), width=max(4, int(s['szer'] * sk * 1.4)))
                d.line(pts, fill=(170, 120, 70), width=max(2, int(s['szer'] * sk * 0.8)))
            elif s['typ'] == 'brod':
                d.line(pts, fill=(150, 170, 150), width=max(2, int(s['szer'] * sk)))
            else:
                d.line(pts, fill=(196, 168, 120), width=max(2, int(s['szer'] * sk)))
        for t_ in self.drzewa:
            px, py = m_(*t_['pos'])
            rr = max(1.5, (1.4 if 'krzak' in t_['rodzina'] else 2.2) * sk)
            c = {'lad': (30, 62, 28), 'woda': (20, 80, 60), 'kepa': (60, 96, 40)}[t_['gdzie']]
            d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=c)
        for c in self.osada:
            px, py = m_(*c['pos'])
            a = math.radians(c['yaw'])
            u = np.array([math.cos(a), -math.sin(a)]) * 4 * sk
            v = np.array([math.sin(a), math.cos(a)]) * 3 * sk
            q = [(px + s1 * u[0] + s2 * v[0], py + s1 * u[1] + s2 * v[1]) for s1, s2 in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            d.polygon(q, fill=(150, 70, 50), outline=(60, 30, 20))
        if self.pomost:
            d.line([m_(*p) for p in self.pomost['pkt']], fill=(120, 80, 40), width=max(3, int(2.5 * sk)))
        d.line([m_(*p) for p in self.obrys.tolist() + [self.obrys[0].tolist()]], fill=(250, 220, 90), width=2)
        ex, ey = m_(*self.wejscie)
        d.ellipse([ex - 7, ey - 7, ex + 7, ey + 7], outline=(255, 255, 255), width=3)
        try:
            f1 = ImageFont.truetype(r'C:\Windows\Fonts\segoeuib.ttf', 22)
            f2 = ImageFont.truetype(r'C:\Windows\Fonts\segoeui.ttf', 15)
        except OSError:
            f1 = f2 = ImageFont.load_default()
        st = self.statystyka()
        linie = [
            f"tafla {st['tafla_ha']} ha z {st['gra_ha']} ha ({st['udzial_wody'] * 100:.0f} %) · wysp {st['wysp']} "
            f"(kęp < 10 m²: {st['kep (<10 m2)']}, dużych 1000+ m²: {st['wyspy 1000+ m2']}) · gl25: 7,9 ha, 266 wysp, 213 kęp",
            f"woda od lądu p50/75/90: {st['woda_od_ladu p50/75/90']} m (gl25 4,5 / 7,2 / 11,3) · ląd od wody: "
            f"{st['lad_od_wody p50/75/90']} m (gl25 8,0 / 17,9 / 38,2)",
            f"dno p10/50/90: {st['dno p10/50/90']} m (gl25 -1,29 / -0,39 / -0,36) · ścieżki "
            f"{st['sciezki m'].get('sciezka', 0)} m, kładki {st['kladek']} ({st['sciezki m'].get('kladka', 0)} m), "
            f"brody {st['sciezki m'].get('brod', 0)} m · drzewa: ląd {st['drzewa']['lad']}, woda {st['drzewa']['woda']}, "
            f"kępy {st['drzewa']['kepa']} · chaty {st['chaty']}"]
        pas = Image.new('RGB', (W, 44 + 20 * len(linie) + 30), (24, 24, 24))
        dp = ImageDraw.Draw(pas)
        dp.text((12, 4), tytul or f"Bagna, ziarno {self.ziarno}, mapa {2 * half:.0f} m", font=f1, fill=(240, 240, 240))
        for q, l in enumerate(linie):
            dp.text((12, 36 + 20 * q), l, font=f2, fill=(205, 205, 205))
        leg = [((24, 60, 96), 'rynna (do -1,3 m)'), ((92, 150, 160), 'półka (-0,36 m)'), ((96, 112, 64), 'brzeg / kępy'),
               ((135, 130, 77), 'ląd'), ((196, 168, 120), 'ścieżka'), ((170, 120, 70), 'kładka'),
               ((150, 170, 150), 'bród'), ((150, 70, 50), 'chaty'), ((20, 80, 60), 'drzewo w wodzie')]
        y = 36 + 20 * len(linie) + 4
        x = 12
        for c, t_ in leg:
            dp.rectangle([x, y + 3, x + 12, y + 15], fill=c)
            dp.text((x + 16, y), t_, font=f2, fill=(220, 220, 220))
            x += 16 + int(dp.textlength(t_, font=f2)) + 18
        out = Image.new('RGB', (W, W + pas.height))
        out.paste(pas, (0, 0))
        out.paste(img, (0, pas.height))
        d2 = ImageDraw.Draw(out)
        y0 = out.height - 18
        d2.line([(14, y0), (14 + 50 * sk, y0)], fill=(255, 255, 255), width=3)
        d2.text((18 + 50 * sk, y0 - 10), '50 m', font=f2, fill=(255, 255, 255))
        out.save(path)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--ziarno', type=int, default=3)
    ap.add_argument('--rozmiar', choices=list(ROZMIARY), default='sredni')
    ap.add_argument('--woda', type=float, default=0.5, help='udział tafli w obszarze gry (gl25 ~0,5)')
    ap.add_argument('--png')
    a = ap.parse_args()
    import time
    t0 = time.time()
    b = Bagna(a.ziarno, a.rozmiar, a.woda)
    print(f'ziarno {a.ziarno}, {a.rozmiar}: {time.time() - t0:.1f} s')
    for k, v in b.statystyka().items():
        print(f'  {k:26s} {v}')
    if a.png:
        os.makedirs(os.path.dirname(os.path.abspath(a.png)), exist_ok=True)
        b.podglad(a.png)
        print('->', a.png)


if __name__ == '__main__':
    main()
