"""Układ miasta z ziarna (MIASTA_PLAN.md, krok 1): mury, bramy, rynek, ulice, kwartały i działki.

Wynik to sam plan 2D (bez budynków). Krok 2 wstawi w działki budynki z gry, krok 3 zrobi z tego mapę kreatora.

    python miasto_siec.py --ziarno 3 [--rozmiar maly|sredni] [--promien 90] [--bramy 3] [--png plik.png]

Jak powstaje układ (wszystko w metrach, x na wschód, y na północ, środek mapy = (0, 0)):
1. mur: nieregularny owal (promień z kilkoma harmonicznymi), bramy rozstawione mniej więcej równo po obwodzie;
2. rynek: czworokąt 34-48 x 26-36 m z lekko przesuniętymi narożnikami, trochę obok środka;
3. ulice główne (7 m): od każdej bramy do boku rynku zwróconego ku bramie, lekko wygięte; trakt dalej za bramą
   do brzegu mapy;
4. ulica podmurna (4 m) wzdłuż muru od środka (nie zawsze);
5. kwartały: wolne pola między ulicami (raster 0,5 m); za duże są dzielone ulicą boczną (4,5 m) albo zaułkiem (3 m)
   poprzek dłuższej osi, aż każdy kwartał ma mniej niż A_MAX;
6. działki: wzdłuż każdej ulicy, po obu stronach, prostokąty szer. 6-12 m (przy rynku 8-14 m), głęb. 10-17 m,
   frontem do ulicy; gdy prostokąt nie mieści się w kwartale, próbuje płytszych, potem przesuwa się dalej.
   Co zostaje we wnętrzu kwartału, to podwórza i ogrody.
"""
import argparse
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (HERE, os.path.join(HERE, 'kreator_obszarow')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

RES = 0.5                                     # m na komórkę rastra
SZER = {'glowna': 6.0, 'podmurna': 3.5, 'boczna': 4.0, 'zaulek': 3.0, 'trakt': 5.0}   # ciasno jak w Wyzimie
STYL = {'glowna': 'bruk', 'podmurna': 'bruk', 'boczna': 'bruk', 'zaulek': 'ziemna', 'trakt': 'wiejska'}
ROZMIARY = {'maly': 128.0, 'sredni': 256.0}   # połowa boku mapy (jak generator.py)
DZIALKA = {'rynek': ((8.0, 14.0), (12.0, 18.0)),          # (szerokość, głębokość) frontu i w głąb
           'glowna': ((7.0, 12.0), (11.0, 17.0)),
           'podmurna': ((6.0, 10.0), (9.0, 13.0)),
           'boczna': ((6.0, 11.0), (10.0, 15.0)),
           'zaulek': ((5.0, 9.0), (8.0, 12.0))}
KOLEJNOSC = ('rynek', 'glowna', 'boczna', 'podmurna', 'zaulek')


# ---------------------------------------------------------------- geometria

def wygladz(pts, krok=2.0):
    """Catmull-Rom przez punkty, próbkowany co ~krok m"""
    P = np.asarray(pts, float)
    if len(P) < 3:
        n = max(2, int(np.hypot(*(P[-1] - P[0])) / krok) + 1)
        return np.linspace(P[0], P[-1], n)
    Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for i in range(1, len(Q) - 2):
        p0, p1, p2, p3 = Q[i - 1:i + 3]
        n = max(2, int(np.hypot(*(p2 - p1)) / krok) + 1)
        for t in np.linspace(0, 1, n, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(P[-1])
    return np.array(out)


def dlugosci(P):
    return np.concatenate([[0], np.cumsum(np.hypot(*np.diff(P, axis=0).T))])


def punkt_na(P, dl, s):
    """punkt i jednostkowa styczna na łamanej w odległości s od początku"""
    s = float(np.clip(s, 0, dl[-1]))
    i = min(int(np.searchsorted(dl, s, side='right')) - 1, len(P) - 2)
    i = max(i, 0)
    t = P[i + 1] - P[i]
    L = np.hypot(*t) or 1.0
    f = (s - dl[i]) / L
    return P[i] + t * f, t / L


class Raster:
    def __init__(self, half):
        self.half = half
        self.n = int(round(2 * half / RES))

    def ij(self, P):
        P = np.asarray(P, float).reshape(-1, 2)
        i = np.clip(((P[:, 1] + self.half) / RES).astype(int), 0, self.n - 1)
        j = np.clip(((P[:, 0] + self.half) / RES).astype(int), 0, self.n - 1)
        return i, j

    def px(self, P):
        P = np.asarray(P, float).reshape(-1, 2)
        return [((x + self.half) / RES, (y + self.half) / RES) for x, y in P]

    def wielokat(self, P):
        im = Image.new('L', (self.n, self.n), 0)
        ImageDraw.Draw(im).polygon(self.px(P), fill=1)
        return np.asarray(im, bool)

    def linia(self, P, szer):
        im = Image.new('L', (self.n, self.n), 0)
        d = ImageDraw.Draw(im)
        pts = self.px(P)
        w = max(1, int(round(szer / RES)))
        d.line(pts, fill=1, width=w, joint='curve')
        r = w / 2
        for x, y in (pts[0], pts[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=1)
        return np.asarray(im, bool)

    def srodki(self, maska):
        """współrzędne środków komórek maski (N, 2)"""
        i, j = np.nonzero(maska)
        return np.column_stack([(j + 0.5) * RES - self.half, (i + 0.5) * RES - self.half])


def prostokat(srodek_frontu, t, nrm, szer, gleb):
    """4 narożniki działki: front wzdłuż t, w głąb wzdłuż nrm"""
    a = srodek_frontu - t * szer / 2
    b = srodek_frontu + t * szer / 2
    return np.array([a, b, b + nrm * gleb, a + nrm * gleb])


def punkty_prostokata(R, krok=0.4):
    a, b, c, d = R
    u = np.linspace(0, 1, max(2, int(np.hypot(*(b - a)) / krok) + 1))
    v = np.linspace(0, 1, max(2, int(np.hypot(*(d - a)) / krok) + 1))
    U, V = np.meshgrid(u, v)
    U, V = U.ravel()[:, None], V.ravel()[:, None]
    return a + (b - a) * U + (d - a) * V


# ---------------------------------------------------------------- układ

class Miasto:
    def __init__(self, ziarno, rozmiar='maly', promien=None, bramy=None, podmurna=None, half=None, budynki=False):
        self.ziarno = int(ziarno)
        self.rng = np.random.default_rng(self.ziarno * 7919 + 13)
        self.half = float(half or ROZMIARY[rozmiar])
        self.R = float(promien or self.half * 0.62)
        self.A_MAX = float(np.clip(self.R * 42, 2400, 5500))      # m²: większe kwartały dostają ulicę boczną
        self.r = Raster(self.half)
        self.ulice = []                                           # {'id','rodzaj','szer','pkt'(N,2)}
        self.dzialki = []
        rng = self.rng
        self.n_bram = int(bramy or rng.choice([2, 3, 3, 4]))
        self.podmurna = bool(rng.random() < 0.7) if podmurna is None else podmurna
        self._mur()
        self._rynek()
        self._glowne()
        if self.podmurna:
            self._ulica_podmurna()
        self._maski()
        self._podzial()
        self._kwartaly()
        self.obiekty = []
        if budynki:
            import miasto_budynki as mb
            self.kand = [k for k in mb.kandydaci() if k[4] <= 20.0]
            self.analizy = mb.wszystkie()
        else:
            self.kand = None
        self._dzialki()

    # -- mur i bramy
    def _promien(self, th):
        return self.R * (1 + sum(a * np.cos(k * th + f) for k, a, f in self.harm))

    def _mur(self):
        rng = self.rng
        self.harm = [(k, rng.uniform(0.02, 0.10) / (k - 1) ** 0.6, rng.uniform(0, 2 * np.pi)) for k in (2, 3, 4, 5)]
        th = np.linspace(0, 2 * np.pi, 120, endpoint=False)
        r = self._promien(th)
        self.mur = np.column_stack([r * np.cos(th), r * np.sin(th)])
        th0 = rng.uniform(0, 2 * np.pi)
        kat = th0 + np.arange(self.n_bram) * 2 * np.pi / self.n_bram
        kat += rng.uniform(-0.35, 0.35, self.n_bram) * (2 * np.pi / self.n_bram) * 0.5
        self.bramy = []
        for k in kat:
            rk = float(self._promien(k))
            self.bramy.append({'kat': float(np.degrees(k) % 360), 'pkt': np.array([rk * np.cos(k), rk * np.sin(k)])})

    # -- rynek
    def _rynek(self):
        rng = self.rng
        k = max(1.0, self.R / 95.0) ** 0.7                     # większe miasto = większy rynek
        W, D = rng.uniform(34, 48) * k, rng.uniform(26, 36) * k
        a = rng.uniform(0, np.pi)
        c = rng.uniform(-1, 1, 2) * self.R * 0.12
        t, n = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
        P = []
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            P.append(c + t * sx * W / 2 + n * sy * D / 2 + rng.uniform(-3, 3, 2))
        self.rynek = np.array(P)
        self.rynek_c = self.rynek.mean(axis=0)

    def _bok_rynku(self, kierunek):
        """środek boku rynku najbardziej zwróconego w danym kierunku (od środka rynku)"""
        best, bv = None, -9
        for i in range(4):
            m = (self.rynek[i] + self.rynek[(i + 1) % 4]) / 2
            v = (m - self.rynek_c) / (np.hypot(*(m - self.rynek_c)) or 1)
            s = float(v @ kierunek)
            if s > bv:
                best, bv = (m, v), s
        return best

    def _dodaj(self, rodzaj, pkt, **kw):
        u = {'id': len(self.ulice) + 1, 'rodzaj': rodzaj, 'szer': SZER[rodzaj], 'pkt': np.asarray(pkt, float)}
        u.update(kw)
        self.ulice.append(u)
        return u

    def _glowne(self):
        rng = self.rng
        for b in self.bramy:
            g = b['pkt']
            k = math.radians(b['kat'])
            kier = np.array([np.cos(k), np.sin(k)])              # promieniowo na zewnątrz
            do_srodka = (self.rynek_c - g) / np.hypot(*(self.rynek_c - g))
            m, v = self._bok_rynku(-do_srodka)
            cel = m + v * 1.0                                   # ulica wchodzi na rynek
            p1 = g - kier * 10.0                                # pierwsze metry prosto przez przejazd bramy
            mid = (p1 + cel) / 2
            prost = np.array([-do_srodka[1], do_srodka[0]])
            mid = mid + prost * rng.uniform(-0.12, 0.12) * np.hypot(*(cel - p1))
            pkt = wygladz([g + kier * 4.0, g - kier * 4.0, p1, mid, cel], 2.0)
            u = self._dodaj('glowna', pkt, brama=round(b['kat'], 1))
            b['ulica'] = u['id']
            # trakt za bramą do brzegu mapy
            koniec = kier * self.half * 1.5
            # przytnij do kwadratu mapy
            s = min(self.half / max(abs(kier[0]), 1e-6), self.half / max(abs(kier[1]), 1e-6))
            koniec = kier * s
            sr = (g + koniec) / 2 + np.array([-kier[1], kier[0]]) * rng.uniform(-8, 8)
            self._dodaj('trakt', wygladz([g, g + kier * 10, sr, koniec], 3.0), brama=round(b['kat'], 1))

    def _ulica_podmurna(self):
        th = np.linspace(0, 2 * np.pi, 121)
        r = self._promien(th) - 5.5
        P = np.column_stack([r * np.cos(th), r * np.sin(th)])
        self._dodaj('podmurna', P, zamknieta=True)

    # -- raster: wnętrze, ulice, rynek
    def _maski(self):
        r = self.r
        th = np.linspace(0, 2 * np.pi, 240, endpoint=False)
        rr = self._promien(th) - 2.5                              # 2,5 m wolne pod murem
        self.wnetrze = r.wielokat(np.column_stack([rr * np.cos(th), rr * np.sin(th)]))
        self.m_rynek = r.wielokat(self.rynek)
        self.m_ulice = np.zeros_like(self.wnetrze)
        for u in self.ulice:
            if u['rodzaj'] != 'trakt':
                self.m_ulice |= r.linia(u['pkt'], u['szer'])

    def _wolne(self):
        return self.wnetrze & ~self.m_ulice & ~self.m_rynek

    # -- podział za dużych kwartałów
    def _podzial(self):
        rng = self.rng
        a_kom = RES * RES
        for _ in range(80):
            lab, n = ndimage.label(self._wolne())
            if n == 0:
                break
            pola = ndimage.sum_labels(np.ones_like(lab), lab, index=np.arange(1, n + 1)) * a_kom
            k = int(np.argmax(pola))
            if pola[k] < self.A_MAX:
                break
            maska = lab == (k + 1)
            P = self.r.srodki(maska)
            c = P.mean(axis=0)
            w, V = np.linalg.eigh(np.cov((P - c).T))
            os_dl = V[:, 1]                                      # dłuższa oś kwartału
            kat = rng.uniform(-0.25, 0.25)
            ca, sa = math.cos(kat), math.sin(kat)
            kier = np.array([-os_dl[1], os_dl[0]])               # cięcie w poprzek dłuższej osi
            kier = np.array([kier[0] * ca - kier[1] * sa, kier[0] * sa + kier[1] * ca])
            proj = (P - c) @ os_dl
            c = c + os_dl * rng.uniform(-0.15, 0.15) * (proj.max() - proj.min())
            konce = []
            for zn in (1, -1):
                s = 0.0
                while s < 400:
                    q = c + kier * zn * s
                    i, j = self.r.ij(q)
                    if not maska[i[0], j[0]]:
                        break
                    s += RES
                konce.append(c + kier * zn * (s + 1.5))
            rodzaj = 'boczna' if pola[k] > self.A_MAX * 1.6 or rng.random() < 0.6 else 'zaulek'
            A, B = konce
            mid = (A + B) / 2 + os_dl * rng.uniform(-1.5, 1.5)
            u = self._dodaj(rodzaj, wygladz([A, mid, B], 2.0))
            self.m_ulice |= self.r.linia(u['pkt'], u['szer'])

    def _kwartaly(self):
        lab, n = ndimage.label(self._wolne())
        self.lab = lab
        self.kwartaly = []
        for k in range(1, n + 1):
            pole = float((lab == k).sum() * RES * RES)
            if pole < 60:
                continue
            self.kwartaly.append({'id': k, 'pole': round(pole, 1)})

    # -- działki
    def _brzegi_frontow(self):
        """(rodzaj, łamana, strony): boki rynku i ulice, w kolejności ważności"""
        out = []
        R = np.vstack([self.rynek, self.rynek[:1]])
        # obwód rynku w kierunku przeciwnym do wskazówek -> prawa strona = na zewnątrz
        pole = 0.5 * np.sum(R[:-1, 0] * R[1:, 1] - R[1:, 0] * R[:-1, 1])
        if pole < 0:
            R = R[::-1]
        for i in range(4):
            out.append(('rynek', np.array([R[i], R[i + 1]]), (-1,), 0.0))
        for rodz in KOLEJNOSC[1:]:
            for u in self.ulice:
                if u['rodzaj'] == rodz:
                    out.append((rodz, u['pkt'], (1, -1), u['szer'] / 2))
        return out

    def _dzialki(self):
        rng = self.rng
        wolne = self._wolne()
        zajete = np.zeros_like(wolne)
        for rodz, P, strony, hw in self._brzegi_frontow():
            (w0, w1), (d0, d1) = DZIALKA[rodz]
            dl = dlugosci(P)
            for strona in strony:
                s = 0.0
                while s < dl[-1] - w0 * 0.6:
                    szer = rng.uniform(w0, w1)
                    sc = s + szer / 2
                    if sc > dl[-1]:
                        szer = (dl[-1] - s) * 2 * 0.9
                        if szer < w0 * 0.8:
                            break
                        sc = s + szer / 2
                    p, t = punkt_na(P, dl, sc)
                    nrm = np.array([-t[1], t[0]]) * strona
                    front = p + nrm * (hw + 0.3)
                    ok = None
                    if self.kand is not None:
                        ok = self._dobierz(rodz, P, dl, s, strona, hw, wolne, zajete)
                        if not ok:                       # luka w pierzei: dowolny budynek, który się mieści
                            ok = self._dobierz(rodz, P, dl, s, strona, hw, wolne, zajete, dowolny=True)
                        if not ok:
                            s += 0.5
                            continue
                        Rr, sz, gleb, front, nrm, obj = ok
                        i, j = self.r.ij(punkty_prostokata(Rr, 0.25))
                        zajete[i, j] = True
                        self.obiekty.append(obj)
                        self.dzialki.append({'id': len(self.dzialki) + 1, 'rodzaj': rodz, 'naroza': np.round(Rr, 2),
                                             'front': np.round(front, 2), 'kier': np.round(nrm, 4),
                                             'szer': round(sz, 2), 'gleb': round(gleb, 2),
                                             'kwartal': int(np.bincount(self.lab[i, j]).argmax()),
                                             'budynek': obj['szablon']})
                        s += sz + rng.uniform(0.0, 0.15)
                        continue
                    gleb0 = rng.uniform(d0, d1)
                    for f in (1.0, 0.8, 0.65, 0.5):
                        gleb = gleb0 * f
                        if gleb < 6.5:
                            break
                        for fs in (1.0, 0.75):
                            sz = szer * fs
                            if sz < 4.5:
                                continue
                            Rr = prostokat(front, t, nrm, sz, gleb)
                            i, j = self.r.ij(punkty_prostokata(Rr))
                            w = wolne[i, j] & ~zajete[i, j]
                            if w.mean() > 0.97:
                                ok = (Rr, sz, gleb)
                                break
                        if ok:
                            break
                    if not ok:
                        s += 1.0
                        continue
                    Rr, sz, gleb = ok
                    i, j = self.r.ij(punkty_prostokata(Rr, 0.25))
                    zajete[i, j] = True
                    kw = int(np.bincount(self.lab[i, j]).argmax()) if hasattr(self, 'lab') else 0
                    self.dzialki.append({'id': len(self.dzialki) + 1, 'rodzaj': rodz, 'naroza': np.round(Rr, 2),
                                         'front': np.round(front, 2), 'kier': np.round(nrm, 4),
                                         'szer': round(sz, 2), 'gleb': round(gleb, 2), 'kwartal': kw})
                    s += sz + (rng.uniform(0.0, 0.25) if rodz != 'zaulek' else rng.uniform(0.3, 1.5))   # pierzeja prawie ciągła
        if self.kand is not None:
            self._podworza(wolne, zajete)
        self.zajete = zajete

    def _postaw(self, bid, f, front, nrm):
        """obiekt budynku: środek boku f (zasięg ścian) w punkcie front, normalna boku = -nrm (do ulicy)"""
        import miasto_budynki as mb
        import obiekty as ob
        a = self.analizy[bid]
        kf = mb.kierunek_frontu(a, f)
        ulo, uhi, vlo, vhi = a['zakres']
        ku = math.radians(a['kat_u'])
        u = np.array([math.cos(ku), math.sin(ku)])
        v = np.array([-u[1], u[0]])
        sr = np.array(a['srodek'])
        F = {'+u': sr + u * uhi + v * (vlo + vhi) / 2, '-u': sr + u * ulo + v * (vlo + vhi) / 2,
             '+v': sr + v * vhi + u * (ulo + uhi) / 2, '-v': sr + v * vlo + u * (ulo + uhi) / 2}[f]
        yaw = math.degrees(math.atan2(-nrm[1], -nrm[0])) - kf
        c, sn = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        pos = front - np.array([c * F[0] - sn * F[1], sn * F[0] + c * F[1]])
        return {'szablon': f'zb_{bid}', 'nazwa': f'{bid} {a["nazwa"]}',
                'pos': [round(float(pos[0]), 3), round(float(pos[1]), 3), 0.0], 'quat': ob.quat(yaw),
                'skala': 1.0, 'kreator': 'bud'}

    def _podworza(self, wolne, zajete, prob=400):
        """wnętrza kwartałów (test 2026-11-24: „domy za rzadko”): oficyny i domy podwórzowe wzdłuż osi kwartału,
        od największej wolnej plamy, z odstępem 0,5 m od innych budynków"""
        rng = self.rng
        import miasto_budynki as mb
        K = mb.kandydaci_podworza()
        osie = {}
        for _ in range(prob):
            wolny = ndimage.binary_erosion(wolne & ~zajete, iterations=1)
            dist = ndimage.distance_transform_edt(wolny) * RES
            if dist.max() < 1.8:
                break
            i0, j0 = np.unravel_index(int(np.argmax(dist)), dist.shape)
            c = np.array([(j0 + 0.5) * RES - self.half, (i0 + 0.5) * RES - self.half])
            kw = int(self.lab[i0, j0])
            if kw not in osie:
                Pk = self.r.srodki(self.lab == kw)
                if len(Pk) < 10:
                    osie[kw] = np.array([1.0, 0.0])
                else:
                    w, V = np.linalg.eigh(np.cov((Pk - Pk.mean(0)).T))
                    osie[kw] = V[:, 1]
            t = osie[kw]
            postawiony = False
            for idx in rng.permutation(len(K)):
                bid, f, sz, gl, _, _ = K[idx]
                if min(sz, gl) / 2 > dist.max() * 1.6:
                    continue
                for tt in (t, np.array([-t[1], t[0]])):
                    nrm = np.array([-tt[1], tt[0]]) * (1 if rng.random() < 0.5 else -1)
                    front = c - nrm * gl / 2
                    Rr = prostokat(front, tt, nrm, sz, gl)
                    i, j = self.r.ij(punkty_prostokata(Rr))
                    if (wolny[i, j]).mean() >= 0.985:
                        obj = self._postaw(bid, f, front, nrm)
                        ii, jj = self.r.ij(punkty_prostokata(Rr, 0.25))
                        zajete[ii, jj] = True
                        self.obiekty.append(obj)
                        self.dzialki.append({'id': len(self.dzialki) + 1, 'rodzaj': 'podworze',
                                             'naroza': np.round(Rr, 2), 'front': np.round(front, 2),
                                             'kier': np.round(nrm, 4), 'szer': round(sz, 2), 'gleb': round(gl, 2),
                                             'kwartal': kw, 'budynek': obj['szablon']})
                        postawiony = True
                        break
                if postawiony:
                    break
            if not postawiony:                       # tu nic nie wejdzie: zamknij środek tego miejsca (1 m)
                yy, xx = np.ogrid[:dist.shape[0], :dist.shape[1]]
                zajete[(yy - i0) ** 2 + (xx - j0) ** 2 <= (1.0 / RES) ** 2] = True

    def _dobierz(self, rodz, P, dl, s, strona, hw, wolne, zajete, dowolny=False):
        """budynek z gry na front od s: losuje kandydatów (wyższe kamienice przy rynku i ulicach głównych,
        niskie domy przy zaułkach i pod murem, bez powtórzenia tego samego modelu tuż obok), pierwszy, który mieści
        się w kwartale, wygrywa"""
        import miasto_budynki as mb
        import obiekty as ob
        rng = self.rng
        K = self.kand
        h = np.array([k[4] for k in K])
        # miasto, nie wieś (test 2026-11-24): przy rynku i ulicach głównych tylko kamienice z Wyzimy, wyżej niż 9-10 m;
        # niskie domy ze Starej Wyzimy i Podgrodzia najwyżej w zaułkach i pod murem
        wys = {'rynek': (10.0, 20.0), 'glowna': (9.0, 20.0), 'boczna': (8.0, 16.0),
               'podmurna': (6.5, 14.0), 'zaulek': (5.0, 12.0)}[rodz]
        wyzima = np.array([k[5] in ('gl18', 'gl19') for k in K])
        waga = np.where((h >= wys[0]) & (h <= wys[1]), 1.0, 0.03)
        if rodz in ('rynek', 'glowna', 'boczna'):
            waga = waga * np.where(wyzima, 1.0, 0.04)
        ostatnie = {o['szablon'][3:] for o in self.obiekty[-3:]}
        if dowolny:                                  # luka: każdy budynek, który się zmieści (ten sam model obok - nie)
            waga = np.ones(len(K))
        waga = waga * np.array([0.05 if k[0] in ostatnie else 1.0 for k in K])
        waga = waga / waga.sum()
        for idx in rng.choice(len(K), size=len(K) if dowolny else min(14, len(K)), replace=False, p=waga):
            bid, f, sz, gl, _, _ = K[idx]
            if s + sz > dl[-1] + 0.5:
                continue
            p, t = punkt_na(P, dl, s + sz / 2)
            nrm = np.array([-t[1], t[0]]) * strona
            front = p + nrm * (hw + 0.3)
            Rr = prostokat(front, t, nrm, sz, gl)
            i, j = self.r.ij(punkty_prostokata(Rr))
            if (wolne[i, j] & ~zajete[i, j]).mean() < 0.96:
                continue
            return Rr, sz, gl, front, nrm, self._postaw(bid, f, front, nrm)
        return None

    def mur_kamienny(self, odcinek_max=12.0, cieciwa=30.0):
        """mur z kamienia (budynki_gry/mury_miejskie.py): baszty co ~cieciwa m, brama na każdym trakcie, między nimi
        proste odcinki zb_mmNNN (długość z wariantów, nadmiar schowany w basztach / bramie). -> [{'szablon',
        'nazwa', 'xy', 'yaw', 'r'}] (yaw w stopniach; odcinek: punkt = początek, lico zewnętrzne po prawej)"""
        dl = tuple(round(6.0 + 0.5 * i, 1) for i in range(13))
        obwod = float(np.sum(np.hypot(*np.diff(np.vstack([self.mur, self.mur[:1]]), axis=0).T)))
        k = max(8, int(round(obwod / cieciwa)))
        th0 = self.rng.uniform(0, 2 * np.pi)
        wezly = []
        for b in self.bramy:
            t = math.radians(b['kat'])
            wezly.append((t % (2 * np.pi), 'brama'))
        for i in range(k):
            t = (th0 + 2 * np.pi * i / k) % (2 * np.pi)
            if all(abs(math.remainder(t - tb, 2 * np.pi)) * self.R > 16.0 for tb, rodz in wezly if rodz == 'brama'):
                wezly.append((t, 'baszta'))
        wezly.sort()
        sag = cieciwa ** 2 / (8 * self.R)
        out, pkt = [], []
        for i, (t, rodz) in enumerate(wezly):
            r = float(self._promien(t)) + (2.0 if rodz == 'brama' else 0.5 + sag * 0.6)
            p = np.array([r * math.cos(t), r * math.sin(t)])
            pkt.append(p)
            if rodz == 'brama':
                out.append({'szablon': 'zb_mg01', 'nazwa': 'Brama miejska', 'xy': p, 'yaw': math.degrees(t) + 90,
                            'r': 7.5})
            else:
                kw = i % 3 == 2
                out.append({'szablon': 'zb_mb02' if kw else 'zb_mb01',
                            'nazwa': 'Baszta kwadratowa' if kw else 'Baszta okrągła', 'xy': p,
                            'yaw': math.degrees(t) + (45 if not kw else 0), 'r': 4.0})
        for i in range(len(wezly)):
            A, B = pkt[i], pkt[(i + 1) % len(wezly)]
            cA = 5.0 if wezly[i][1] == 'brama' else 2.0
            cB = 5.0 if wezly[(i + 1) % len(wezly)][1] == 'brama' else 2.0
            d = B - A
            L = float(np.hypot(*d))
            d = d / L
            S = L - cA - cB
            if S <= 0:
                continue
            n = max(1, math.ceil(S / odcinek_max))
            Lv = next((v for v in dl if v * n >= S - 1e-6), None)
            while Lv is None:
                n += 1
                Lv = next((v for v in dl if v * n >= S - 1e-6), None)
            start = A + d * (cA - (n * Lv - S) / 2)
            yaw = math.degrees(math.atan2(d[1], d[0]))
            for j in range(n):
                out.append({'szablon': f'zb_mm{int(round(Lv * 10)):03d}', 'nazwa': f'Mur miejski ({Lv:.1f} m)',
                            'xy': start + d * j * Lv, 'yaw': yaw, 'r': 0.0, 'dl': Lv})
        return out

    # ------------------------------------------------------------ wyjście
    def slownik(self):
        return {
            'ziarno': self.ziarno, 'promien': round(self.R, 1), 'half': self.half,
            'mur': np.round(self.mur, 2).tolist(),
            'bramy': [{'kat': b['kat'], 'pkt': np.round(b['pkt'], 2).tolist(), 'ulica': b.get('ulica')}
                      for b in self.bramy],
            'rynek': np.round(self.rynek, 2).tolist(),
            'ulice': [{'id': u['id'], 'rodzaj': u['rodzaj'], 'szer': u['szer'], 'styl': STYL[u['rodzaj']],
                       'pkt': np.round(u['pkt'], 2).tolist(), 'zamknieta': bool(u.get('zamknieta'))}
                      for u in self.ulice],
            'kwartaly': self.kwartaly,
            'dzialki': [{k: (v.tolist() if isinstance(v, np.ndarray) else v) for k, v in d.items()}
                        for d in self.dzialki],
        }

    def statystyka(self):
        from collections import Counter
        c = Counter(d['rodzaj'] for d in self.dzialki)
        cu = Counter(u['rodzaj'] for u in self.ulice)
        pole_w = float(self.wnetrze.sum() * RES * RES)
        pole_d = float(sum(d['szer'] * d['gleb'] for d in self.dzialki))
        return (f'ziarno {self.ziarno}: mur R≈{self.R:.0f} m, {self.n_bram} bramy, ulice '
                + ', '.join(f'{k} {v}' for k, v in cu.items())
                + f'; kwartałów {len(self.kwartaly)}, działek {len(self.dzialki)} ('
                + ', '.join(f'{k} {v}' for k, v in c.items())
                + f'); zabudowa działek {100 * pole_d / pole_w:.0f}% wnętrza murów'
                + (f'; budynków z gry {len(self.obiekty)} ({len({o["szablon"] for o in self.obiekty})} różnych)'
                   if self.obiekty else ''))

    def podglad(self, path, px_na_m=None, tytul=None):
        half = self.half
        S = px_na_m or (1400 / (2 * half))
        N = int(2 * half * S)

        def P(pts):
            pts = np.asarray(pts, float).reshape(-1, 2)
            return [((x + half) * S, (half - y) * S) for x, y in pts]

        im = Image.new('RGB', (N, N), (86, 104, 62))
        d = ImageDraw.Draw(im)
        th = np.linspace(0, 2 * np.pi, 240, endpoint=False)
        rr = self._promien(th)
        d.polygon(P(np.column_stack([rr * np.cos(th), rr * np.sin(th)])), fill=(112, 120, 84))
        # podwórza = kwartały
        kol = np.zeros((self.r.n, self.r.n, 4), np.uint8)
        m = self.lab > 0
        kol[m] = (150, 140, 100, 255)
        kol[self.zajete & m] = (196, 170, 128, 255)
        ov = Image.fromarray(kol[::-1], 'RGBA').resize((N, N), Image.NEAREST)
        im.paste(ov, (0, 0), ov)
        d = ImageDraw.Draw(im)
        for u in self.ulice:
            col = {'trakt': (168, 140, 96), 'zaulek': (150, 120, 88)}.get(u['rodzaj'], (158, 158, 152))
            d.line(P(u['pkt']), fill=col, width=max(1, int(u['szer'] * S)), joint='curve')
        d.polygon(P(self.rynek), fill=(176, 176, 168), outline=(90, 90, 86))
        for dz in self.dzialki:
            d.polygon(P(dz['naroza']), outline=(110, 70, 40))
            a, b = dz['naroza'][0], dz['naroza'][1]
            d.line(P([a, b]), fill=(170, 40, 30), width=max(1, int(S * 0.5)))
        if self.obiekty:
            import obiekty as ob
            for o in self.obiekty:
                for w in ob.wielokaty(o):
                    d.polygon(P(w), fill=(122, 74, 52))
        d.line(P(np.vstack([self.mur, self.mur[:1]])), fill=(60, 56, 52), width=max(2, int(S * 1.6)))
        for b in self.bramy:
            x, y = P(b['pkt'])[0]
            r = 3.5 * S
            d.rectangle([x - r, y - r, x + r, y + r], fill=(200, 60, 40))
        try:
            f = ImageFont.truetype('arial.ttf', 18)
        except OSError:
            f = ImageFont.load_default()
        d.rectangle([0, 0, N, 28], fill=(20, 20, 20))
        d.text((8, 4), tytul or self.statystyka(), fill=(240, 240, 240), font=f)
        # skala 20 m
        d.line([(10, N - 14), (10 + 20 * S, N - 14)], fill=(255, 255, 255), width=3)
        d.text((14 + 20 * S, N - 26), '20 m', fill=(255, 255, 255), font=f)
        im.save(path)
        return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ziarno', type=int, default=1)
    ap.add_argument('--rozmiar', choices=list(ROZMIARY), default='maly')
    ap.add_argument('--promien', type=float)
    ap.add_argument('--bramy', type=int)
    ap.add_argument('--budynki', action='store_true', help='wstaw budynki z gry (krok 2)')
    ap.add_argument('--png')
    ap.add_argument('--json')
    a = ap.parse_args()
    m = Miasto(a.ziarno, a.rozmiar, a.promien, a.bramy, budynki=a.budynki)
    print(m.statystyka())
    if a.png:
        m.podglad(a.png)
    if a.json:
        import json
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump(m.slownik(), f, ensure_ascii=False)


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    main()
