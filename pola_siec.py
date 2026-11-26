"""Układ pól z ziarna (POLA_PLAN.md, krok 1): niwy, drogi polne, zagony, miedze, łąki, pastwiska, stogi.

Wynik to plan 2D na rastrze (bez terenu). Krok 2 zrobi z niego mapę kreatora: trawę (żyto, maki, łąka), podłoże
(skiby w kierunku zagonu) i przedmioty z gry.

    python pola_siec.py --ziarno 3 [--rozmiar sredni|duzy] [--png pola\\uklad.png]

Jak powstaje układ (metry, x na wschód, y na północ, środek mapy = (0, 0)):
1. obszar gry i trakt bierze z generatora (Polana: nieregularny obrys, trakt od brzegu do brzegu), obrys
   powiększony, żeby pola sięgały lasu;
2. niwy: wolne pole jest cięte w poprzek dłuższej osi (lekko wygięte cięcie), aż każda niwa ma mniej niż A_MAX;
   cięcie dochodzące do drogi bywa drogą polną (3 m), reszta to szerokie miedze (2 m trawy);
3. użytek niwy: uprawna / łąka / pastwisko (76 / 14 / 10 %, niwy przy lesie częściej łąką);
4. uprawna niwa: zagony (pasy) wzdłuż dłuższej osi, każdy z innym zasiewem (żyto, żyto z makami i chabrami,
   orka, ugór), między nimi miedze, na skraju niwy pas wysokiej trawy;
5. stogi siana w grupach na łąkach i pastwiskach, wóz przy drodze polnej, samotne drzewa na miedzach i pastwiskach.

Styl 'gra' (--styl gra) = pola jak gl23 „Pola” w grze: bez zagonów, cały obszar gry to łąka z dużymi miękkimi
plamami żyta z makami i chabrami (ok. 55 %), pasy wysokiej trawy wzdłuż dróg i przy lesie, drogi polne rzadziej.
Miękkie maski (0..1) obu stylów są w self.miekkie (krok 2 robi z nich maski trawy).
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
from miasto_siec import wygladz, dlugosci, punkt_na

# kody użytku na rastrze
LAS, DROGA, LAKA, PASTWISKO, ZYTO, ZYTO_KW, ORKA, UGOR, MIEDZA, SKRAJ, MIEDZA_SZER = range(11)
NAZWY = {LAS: 'las / poza grą', DROGA: 'drogi', LAKA: 'łąka', PASTWISKO: 'pastwisko', ZYTO: 'żyto',
         ZYTO_KW: 'żyto z makami i chabrami', ORKA: 'orka (skiby)', UGOR: 'ugór', MIEDZA: 'miedze',
         SKRAJ: 'skraje niw (wysoka trawa)', MIEDZA_SZER: 'szerokie miedze'}
KOLORY = {LAS: (38, 62, 36), DROGA: (176, 146, 100), LAKA: (112, 150, 62), PASTWISKO: (148, 170, 84),
          ZYTO: (214, 184, 92), ZYTO_KW: (206, 160, 88), ORKA: (118, 92, 66), UGOR: (140, 138, 82),
          MIEDZA: (124, 158, 70), SKRAJ: (96, 134, 56), MIEDZA_SZER: (118, 152, 66)}
ZASIEW = [(ZYTO, 0.40), (ZYTO_KW, 0.22), (ORKA, 0.24), (UGOR, 0.14)]       # zagony uprawnej niwy
UZYTEK = [('uprawna', 0.76), ('laka', 0.14), ('pastwisko', 0.10)]
# ustawienia z okna „Pola…” (OKNA_PLAN.md): udziały zasiewu, mnożnik łąk i pastwisk, mnożnik szerokości zagonów;
# domyślne = stałe wyżej, więc bez okna wynik bajt w bajt jak dotąd
PARAMETRY = {'zyto': 0.40, 'zyto_kw': 0.22, 'orka': 0.24, 'ugor': 0.14, 'laki': 1.0, 'zagon': 1.0}
SZER_DROGI_POLNEJ = 3.0
SZER_MIEDZY_SZER = 2.0
MIEDZA_SZER = 1.5                                   # miedza między zagonami
SKRAJ_SZER = 2.0
# rozmiar mapy -> połowa boku, raster, największa niwa (m²), zagony (szer. min, maks), powiększenie obszaru gry
ROZMIARY = {'maly': dict(half=128.0, res=0.5, a_max=9000.0, zagon=(8.0, 20.0), obrys=1.2),
            'sredni': dict(half=256.0, res=0.5, a_max=15000.0, zagon=(9.0, 24.0), obrys=1.22),
            'duzy': dict(half=512.0, res=1.0, a_max=30000.0, zagon=(12.0, 30.0), obrys=1.25)}


def gladko(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def los(rng, pary):
    k, w = zip(*pary)
    return k[rng.choice(len(k), p=np.array(w) / sum(w))]


class Pola:
    def __init__(self, ziarno, rozmiar='sredni', obrys=None, drogi=None, half=None, styl='zagony', parametry=None):
        self.ziarno, self.rozmiar, self.styl = ziarno, rozmiar, styl
        self.parametry = p = {**PARAMETRY, **{k: v for k, v in (parametry or {}).items() if k in PARAMETRY}}
        self.zasiew = [(ZYTO, p['zyto']), (ZYTO_KW, p['zyto_kw']), (ORKA, p['orka']), (UGOR, p['ugor'])]
        self.wagi_uzytku = [('uprawna', 0.76), ('laka', 0.14 * p['laki']), ('pastwisko', 0.10 * p['laki'])]
        self.C = C = ROZMIARY[rozmiar]
        self.half = half or C['half']
        self.res = C['res']
        self.n = int(round(2 * self.half / self.res))
        self.rng = np.random.default_rng(ziarno + 101)
        if obrys is None or drogi is None:
            obrys, drogi = self._z_generatora()
        self.obrys = np.asarray(obrys, float)
        self.drogi = [dict(d) for d in drogi]
        self.obiekty, self.drzewa = [], []
        self.niwy = []
        self.miekkie = {}
        self._raster_bazowy()
        if styl == 'gra':
            self._niwy(a_max=self.C['a_max'] * 2.5)
            self._jak_w_grze()
        else:
            self._niwy()
            self._uzytki()
        self._stogi_i_wozy()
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

    def srodki(self, maska):
        i, j = np.nonzero(maska)
        return np.column_stack([(j + 0.5) * self.res - self.half, (i + 0.5) * self.res - self.half])

    # ------------------------------------------------------------ obszar gry i trakt
    def _z_generatora(self):
        import generator as g
        p = g.Polana(self.rozmiar, self.ziarno)
        P = p.obrys * self.C['obrys']
        lim = p.half - 22 * p.R['s']
        P *= np.minimum(1.0, lim / np.maximum(np.abs(P).max(1), 1e-6))[:, None]
        return P, [{**d, 'nazwa': 'Trakt' if d['typ'] == 'droga' else 'Droga polna',
                    'styl': 'wiejska' if d['typ'] == 'droga' else 'ziemna'} for d in p.drogi]

    def _raster_bazowy(self):
        self.gra = self.wielokat(self.obrys)
        self.droga = np.zeros_like(self.gra)
        for d in self.drogi:
            self.droga |= self.linia(d['pkt'], d['szer'])
        self.uzytek = np.full((self.n, self.n), LAS, np.uint8)
        self.uzytek[self.gra] = LAKA
        self.kat = np.full((self.n, self.n), np.nan, np.float32)     # kierunek zagonu (rad), do skib w kroku 2
        self.zagon = np.full((self.n, self.n), -1, np.int32)
        self.do_lasu = ndimage.distance_transform_edt(self.gra) * self.res

    # ------------------------------------------------------------ niwy
    def _os(self, P):
        c = P.mean(0)
        Q = P[:: max(1, len(P) // 4000)] - c
        w, v = np.linalg.eigh(Q.T @ Q)
        e1 = v[:, 1]
        u = Q @ e1
        u2 = Q @ np.array([-e1[1], e1[0]])
        return c, e1, (u.min(), u.max()), (u2.min(), u2.max())

    def _niwy(self, a_max=None):
        rng, res = self.rng, self.res
        a_max = a_max or self.C['a_max']
        cel = 1.0 / (res * res)
        zajete = self.droga | ndimage.binary_dilation(self.droga, iterations=max(1, int(1.0 / res)))
        wolne = self.gra & ~zajete
        self.ciecia = np.zeros_like(wolne)
        kolejka = True
        proby = 0
        while kolejka and proby < 400:
            proby += 1
            lab, nl = ndimage.label(wolne)
            pola = ndimage.sum(np.ones_like(lab), lab, index=np.arange(1, nl + 1)) / cel
            duze = [k + 1 for k in np.argsort(-pola) if pola[k] > a_max]
            if not duze:
                break
            k = duze[0]
            reg = lab == k
            P = self.srodki(reg)
            c, e1, (u0, u1), (v0, v1) = self._os(P)
            e2 = np.array([-e1[1], e1[0]])
            L = u1 - u0
            if L < 60 or (v1 - v0) < 30:
                wolne &= ~reg                                    # wąska, zostaje jak jest
                self.niwy.append(reg)
                continue
            s = rng.uniform(-0.15, 0.15) * L
            t = np.linspace(v0 - 6, v1 + 6, max(8, int((v1 - v0) / 4)))
            luk = rng.uniform(-1, 1) * min(8.0, 0.06 * (v1 - v0)) * np.sin(np.pi * (t - t[0]) / (t[-1] - t[0]))
            pts = c + e1 * (s + luk)[:, None] + e2 * t[:, None]
            # najdłuższy odcinek cięcia w niwie (+ 4 m na końcach, do drogi albo do lasu)
            i, j = self.ij(pts)
            w = ndimage.binary_dilation(reg, iterations=int(4 / res))[i, j]
            lab1, n1 = ndimage.label(w)
            if n1 == 0:
                wolne &= ~reg
                self.niwy.append(reg)
                continue
            dl = ndimage.sum(np.ones_like(lab1), lab1, index=np.arange(1, n1 + 1))
            sel = lab1 == (int(np.argmax(dl)) + 1)
            seg = wygladz(pts[sel], 2.0)
            # koniec cięcia przy drodze? (2 m od końca w kierunku cięcia)
            konce = []
            for a, b in ((seg[0], seg[1]), (seg[-1], seg[-2])):
                kier = (a - b) / (np.hypot(*(a - b)) or 1)
                ii, jj = self.ij([a + kier * q for q in (0.0, 2.0, 4.0, 6.0)])
                konce.append(bool(self.droga[ii, jj].any()))
            droga = any(konce) and rng.random() < 0.6 and len(seg) > 3
            szer = SZER_DROGI_POLNEJ if droga else SZER_MIEDZY_SZER
            m = self.linia(seg, szer)
            if droga:
                self.drogi.append({'nazwa': 'Droga polna', 'typ': 'sciezka', 'szer': SZER_DROGI_POLNEJ,
                                   'styl': 'ziemna', 'pkt': np.round(seg, 2).tolist(), 'polna': True})
                self.droga |= m & self.gra
            else:
                self.ciecia |= m & self.gra
            wolne &= ~(ndimage.binary_dilation(m, iterations=max(1, int(0.5 / res))) if droga else m)
        lab, nl = ndimage.label(wolne)
        for k in range(1, nl + 1):
            self.niwy.append(lab == k)
        self.uzytek[self.ciecia] = MIEDZA_SZER
        self.uzytek[self.droga & self.gra] = DROGA

    # ------------------------------------------------------------ użytki i zagony
    def _uzytki(self):
        rng, res = self.rng, self.res
        cel = 1.0 / (res * res)
        z_min, z_max = (z * self.parametry['zagon'] for z in self.C['zagon'])
        self.opis_niw = []
        for nr, reg in enumerate(self.niwy):
            a = reg.sum() / cel
            if a < 1500:                                           # okruch: łąka
                self.uzytek[reg] = LAKA
                self.opis_niw.append({'uzytek': 'laka', 'pole': a})
                continue
            przy_lesie = float((self.do_lasu[reg] < 18).mean())
            wagi = [(u, w * (2.2 if u == 'laka' and przy_lesie > 0.3 else 1.0)) for u, w in self.wagi_uzytku]
            uz = los(rng, wagi)
            if a < 4000 and uz == 'uprawna':
                uz = 'laka'
            self.opis_niw.append({'uzytek': uz, 'pole': a})
            if uz == 'laka':
                self.uzytek[reg] = LAKA
                continue
            if uz == 'pastwisko':
                self.uzytek[reg] = PASTWISKO
                continue
            P = self.srodki(reg)
            c, e1, _, (v0, v1) = self._os(P)
            # kierunek zagonu: dłuższa oś niwy, czasem w poprzek (pas krótszy)
            if rng.random() < 0.2:
                e1 = np.array([-e1[1], e1[0]])
            e1 = e1 if e1[0] >= 0 else -e1
            e2 = np.array([-e1[1], e1[0]])
            v = (P - c) @ e2
            v0, v1 = v.min(), v.max()
            granice = [v0]
            while granice[-1] < v1:
                granice.append(granice[-1] + rng.uniform(z_min, z_max))
            if len(granice) > 2 and v1 - granice[-2] < z_min * 0.6:      # ostatni za wąski: do poprzedniego
                granice.pop(-2)
            granice = np.array(granice)
            nz = np.clip(np.searchsorted(granice, v, side='right') - 1, 0, len(granice) - 2)
            zas, poprz = [], None
            for _ in range(len(granice) - 1):
                z = los(rng, self.zasiew)
                if z == poprz and rng.random() < 0.7:
                    z = los(rng, self.zasiew)
                zas.append(z)
                poprz = z
            kod = np.array(zas, np.uint8)[nz]
            wew = granice[1:-1]
            if len(wew):
                d_gr = np.abs(v[:, None] - wew[None, :]).min(1)
                kod = np.where(d_gr < MIEDZA_SZER / 2, MIEDZA, kod)
            i, j = np.nonzero(reg)
            self.uzytek[i, j] = kod
            self.kat[i, j] = math.atan2(e1[1], e1[0])
            self.zagon[i, j] = nr * 1000 + nz
            skraj = ndimage.distance_transform_edt(reg) * res
            self.uzytek[reg & (skraj < SKRAJ_SZER)] = SKRAJ
            self.opis_niw[-1].update({'kat': round(math.degrees(math.atan2(e1[1], e1[0])), 1),
                                      'zagony': len(zas)})

    # ------------------------------------------------------------ styl jak w grze (gl23) i maski trawy
    def _szum(self, dl):
        """gładki szum 0..1 o długości fali ~dl m na całym rastrze"""
        k = max(4, int(2 * self.half / dl) + 3)
        z = ndimage.zoom(self.rng.random((k, k)), self.n / (k - 3), order=3)
        z = z[:self.n, :self.n]
        return (z - z.min()) / max(float(np.ptp(z)), 1e-9)

    def _jak_w_grze(self):
        res = self.res
        gra = self.gra & ~self.droga
        self.uzytek[self.ciecia] = LAKA                         # bez szerokich miedz: łąka
        f = 0.65 * self._szum(36.0) + 0.35 * self._szum(14.0)
        v = f[gra]
        r = np.empty_like(v)
        r[np.argsort(v)] = np.linspace(0, 1, len(v))
        F = np.zeros_like(f)
        F[gra] = r                                              # równy rozkład: próg = udział
        dd = ndimage.distance_transform_edt(~self.droga) * res
        zyto = gladko(0.40, 0.50, F) * gladko(4.0, 8.0, dd) * gladko(6.0, 14.0, self.do_lasu)
        wysoka = np.maximum(gladko(10.0, 3.5, dd) * gladko(1.5, 3.5, dd), gladko(16.0, 5.0, self.do_lasu))
        wysoka = np.maximum(wysoka, gladko(0.16, 0.06, F)) * (1 - zyto)
        self.miekkie = {'zyto_kw': zyto * gra, 'wysoka': wysoka * gra}
        self.uzytek[gra & (wysoka > 0.5)] = SKRAJ
        self.uzytek[gra & (zyto > 0.5)] = ZYTO_KW
        self.opis_niw = [{'uzytek': 'laka', 'pole': float(reg.sum()) * res * res} for reg in self.niwy]

    def maski_trawy(self):
        """rola -> gęstość 0..1 na rastrze (wiersz 0 = południe, jak uzytek): zyto (set08), zyto_kw (set13),
        maki (set09), wysoka (set07), niska (set03), chwasty (set02)"""
        u = self.uzytek
        jest = lambda *k: np.isin(u, k).astype(np.float32)
        plamy = gladko(0.55, 0.75, self._szum(18.0))
        plamy2 = gladko(0.6, 0.8, self._szum(11.0))
        if self.styl == 'gra':
            z = self.miekkie['zyto_kw'].astype(np.float32)
            w = self.miekkie['wysoka'].astype(np.float32)
            laka = jest(LAKA, SKRAJ, ZYTO_KW) * (1 - z)
            return {'zyto': np.zeros_like(z), 'zyto_kw': z, 'wysoka': w,
                    'maki': laka * plamy2 * 0.5, 'niska': laka * (1 - w) * 0.85, 'chwasty': laka * plamy * 0.25}
        m = {'zyto': jest(ZYTO), 'zyto_kw': jest(ZYTO_KW),
             'maki': jest(MIEDZA) * 0.85 + jest(MIEDZA_SZER) * 0.7 + jest(SKRAJ) * 0.3 + jest(LAKA) * plamy2 * 0.45,
             'wysoka': jest(SKRAJ) * 0.9 + jest(MIEDZA, MIEDZA_SZER) * 0.4 + jest(LAKA) * plamy * 0.75
                       + jest(UGOR) * 0.3,
             'niska': jest(LAKA) * 0.8 + jest(PASTWISKO) * 0.95 + jest(UGOR) * 0.5 + jest(MIEDZA, MIEDZA_SZER) * 0.6,
             'chwasty': jest(UGOR) * 0.6 + jest(ORKA) * 0.12 + jest(PASTWISKO) * plamy * 0.3}
        return {k: np.clip(v, 0, 1).astype(np.float32) for k, v in m.items()}

    # ------------------------------------------------------------ przedmioty
    def _wolny_punkt(self, maska, od_brzegu, proby=60):
        d = ndimage.distance_transform_edt(maska) * self.res
        i, j = np.nonzero(d > od_brzegu)
        if not len(i):
            return None
        k = self.rng.integers(len(i))
        return np.array([(j[k] + 0.5) * self.res - self.half, (i[k] + 0.5) * self.res - self.half])

    def _stogi_i_wozy(self):
        rng = self.rng
        trawiaste = np.isin(self.uzytek, (LAKA, PASTWISKO))
        for reg, op in zip(self.niwy, self.opis_niw):
            if op['uzytek'] not in ('laka', 'pastwisko') or op['pole'] < 2500 or rng.random() > 0.75:
                continue
            p0 = self._wolny_punkt(reg & trawiaste, 9.0)
            if p0 is None:
                continue
            kier = rng.uniform(0, 2 * np.pi)
            for k in range(int(rng.integers(2, 7))):
                p = p0 + np.array([math.cos(kier), math.sin(kier)]) * k * rng.uniform(4.5, 7.0) \
                    + rng.normal(0, 1.2, 2)
                i, j = self.ij(p)
                if not (reg & trawiaste)[i[0], j[0]]:
                    break
                self.obiekty.append({'szablon': 'ob_hay01' if rng.random() < 0.8 else 'ob_hay02',
                                     'pos': [round(float(p[0]), 2), round(float(p[1]), 2)],
                                     'yaw': round(float(rng.uniform(0, 360)), 1), 'rola': 'stog'})
        polne = [d for d in self.drogi if d.get('polna')]
        for d in rng.permutation(len(polne))[:max(1, len(polne) // 4)] if polne else []:
            P = np.array(polne[d]['pkt'])
            dl = dlugosci(P)
            if dl[-1] < 30:
                continue
            p, t = punkt_na(P, dl, rng.uniform(0.3, 0.7) * dl[-1])
            nrm = np.array([-t[1], t[0]]) * rng.choice([-1, 1])
            q = p + nrm * (SZER_DROGI_POLNEJ / 2 + 2.2)
            i, j = self.ij(q)
            if self.uzytek[i[0], j[0]] in (DROGA, LAS):
                continue
            self.obiekty.append({'szablon': 'ob_wagon01', 'pos': [round(float(q[0]), 2), round(float(q[1]), 2)],
                                 'yaw': round(math.degrees(math.atan2(t[1], t[0])), 1), 'rola': 'woz'})

    def _drzewa(self):
        """samotne drzewa: na miedzach (rzadko), na pastwiskach i łąkach (kępy), rząd przy części dróg polnych"""
        rng = self.rng
        P = self.srodki(np.isin(self.uzytek, (MIEDZA, MIEDZA_SZER)))
        for p in P[rng.random(len(P)) < 0.0009 * self.res * self.res * 4]:
            self.drzewa.append({'pos': p.round(2).tolist(), 'rola': 'miedza'})
        for reg, op in zip(self.niwy, self.opis_niw):
            if op['uzytek'] in ('laka', 'pastwisko') and rng.random() < 0.6:
                for _ in range(int(rng.integers(1, 4))):
                    p = self._wolny_punkt(reg, 6.0)
                    if p is not None:
                        self.drzewa.append({'pos': p.round(2).tolist(), 'rola': 'laka'})
        for d in [d for d in self.drogi if d.get('polna')]:
            if rng.random() > 0.35:
                continue
            P = np.array(d['pkt'])
            dl = dlugosci(P)
            strona = rng.choice([-1, 1])
            for s in np.arange(rng.uniform(4, 10), dl[-1] - 4, rng.uniform(9, 14)):
                p, t = punkt_na(P, dl, s)
                q = p + np.array([-t[1], t[0]]) * strona * (SZER_DROGI_POLNEJ / 2 + 1.6)
                i, j = self.ij(q)
                if self.uzytek[i[0], j[0]] not in (DROGA, LAS):
                    self.drzewa.append({'pos': q.round(2).tolist(), 'rola': 'aleja'})
        # bez drzew na stogach i wozach
        if self.obiekty and self.drzewa:
            O = np.array([o['pos'] for o in self.obiekty])
            self.drzewa = [t for t in self.drzewa if np.hypot(*(O - t['pos']).T).min() > 6.0]

    # ------------------------------------------------------------ wynik
    def statystyka(self):
        cel = 1.0 / (self.res * self.res)
        h = {NAZWY[k]: round(float((self.uzytek == k).sum()) / cel / 1e4, 2) for k in NAZWY if k != LAS}
        uz = [o['uzytek'] for o in self.opis_niw]
        return {'ha': h, 'niwy': {u: uz.count(u) for u in ('uprawna', 'laka', 'pastwisko')},
                'drogi_polne': sum(1 for d in self.drogi if d.get('polna')),
                'stogi': sum(1 for o in self.obiekty if o['rola'] == 'stog'),
                'wozy': sum(1 for o in self.obiekty if o['rola'] == 'woz'), 'drzewa': len(self.drzewa)}

    def podglad(self, path, px_na_m=None, tytul=None):
        res, half, n = self.res, self.half, self.n
        kol = np.zeros((n, n, 3), np.float32)
        for k, c in KOLORY.items():
            kol[self.uzytek == k] = c
        # skiby i rzędy zboża: prążki w kierunku zagonu
        jj, ii = np.meshgrid(np.arange(n), np.arange(n))
        X, Y = (jj + 0.5) * res - half, (ii + 0.5) * res - half
        a = np.nan_to_num(self.kat)
        u = -X * np.sin(a) + Y * np.cos(a)
        okres = {ORKA: 1.6, ZYTO: 2.4, ZYTO_KW: 2.4, UGOR: 3.0}
        for k, ok in okres.items():
            m = self.uzytek == k
            pr = 0.5 + 0.5 * np.cos(2 * np.pi * u[m] / ok)
            kol[m] *= (0.86 + 0.14 * pr)[:, None]
        # kwiaty w życie z makami i chabrami
        m = self.uzytek == ZYTO_KW
        r = self.rng.random(m.sum())
        kk = kol[m]
        kk[r < 0.05] = (190, 40, 40)
        kk[(r >= 0.05) & (r < 0.08)] = (70, 90, 190)
        kol[m] = kk
        img = Image.fromarray(np.clip(kol, 0, 255).astype(np.uint8)[::-1], 'RGB')
        W = 1000
        img = img.resize((W, W), Image.NEAREST if n <= W else Image.BILINEAR)
        d = ImageDraw.Draw(img)
        sk = W / (2 * half)
        m_ = lambda x, y: ((x + half) * sk, (half - y) * sk)
        for t in self.drzewa:
            px, py = m_(*t['pos'])
            r = max(2.0, 3.0 * sk)
            d.ellipse([px - r, py - r, px + r, py + r], fill=(34, 70, 30), outline=(20, 40, 18))
        for o in self.obiekty:
            px, py = m_(*o['pos'])
            if o['rola'] == 'stog':
                r = max(2.0, 2.4 * sk)
                d.ellipse([px - r, py - r, px + r, py + r], fill=(226, 196, 110), outline=(120, 90, 40))
            else:
                a = math.radians(o['yaw'])
                dx, dy = math.cos(a) * 2.5 * sk, -math.sin(a) * 2.5 * sk
                d.line([(px - dx, py - dy), (px + dx, py + dy)], fill=(90, 50, 25), width=max(3, int(1.6 * sk)))
        d.line([m_(*p) for p in self.obrys.tolist() + [self.obrys[0].tolist()]], fill=(250, 220, 90), width=2)
        try:
            f1 = ImageFont.truetype(r'C:\Windows\Fonts\segoeuib.ttf', 22)
            f2 = ImageFont.truetype(r'C:\Windows\Fonts\segoeui.ttf', 15)
        except OSError:
            f1 = f2 = ImageFont.load_default()
        st = self.statystyka()
        leg = [k for k in (ZYTO, ZYTO_KW, ORKA, UGOR, LAKA, PASTWISKO, MIEDZA, SKRAJ, DROGA)]
        pas = Image.new('RGB', (W, 70 + 22 * ((len(leg) + 2) // 3)), (24, 24, 24))
        dp = ImageDraw.Draw(pas)
        dp.text((12, 4), tytul or f"Pola ({'jak w grze' if self.styl == 'gra' else 'zagony'}), ziarno {self.ziarno}, mapa {2 * half:.0f} m", font=f1, fill=(240, 240, 240))
        dp.text((12, 34), f"niwy: {st['niwy']['uprawna']} uprawnych, {st['niwy']['laka']} łąk, "
                          f"{st['niwy']['pastwisko']} pastwisk · drogi polne {st['drogi_polne']} · stogi "
                          f"{st['stogi']} · wozy {st['wozy']} · drzewa {st['drzewa']}", font=f2, fill=(200, 200, 200))
        for q, k in enumerate(leg):
            x, y = 12 + (q % 3) * 330, 60 + (q // 3) * 22
            dp.rectangle([x, y + 3, x + 14, y + 17], fill=KOLORY[k])
            dp.text((x + 20, y), f'{NAZWY[k]}: {st["ha"][NAZWY[k]]} ha', font=f2, fill=(220, 220, 220))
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
    ap.add_argument('--styl', choices=('zagony', 'gra'), default='zagony')
    ap.add_argument('--png')
    a = ap.parse_args()
    import time
    t0 = time.time()
    p = Pola(a.ziarno, a.rozmiar, styl=a.styl)
    st = p.statystyka()
    print(f'ziarno {a.ziarno}, {a.rozmiar}: {time.time() - t0:.1f} s')
    for k, v in st['ha'].items():
        print(f'  {k:28s} {v:6.2f} ha')
    print('  ', {k: v for k, v in st.items() if k != 'ha'})
    if a.png:
        os.makedirs(os.path.dirname(os.path.abspath(a.png)), exist_ok=True)
        p.podglad(a.png)
        print('->', a.png)


if __name__ == '__main__':
    main()
