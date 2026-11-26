# -*- coding: utf-8 -*-
r"""Edytor jaskini: ręczne rysowanie układu (2026-11-23, JASKINIE_PLAN.md droga B).

Osobne okno kreatora (przycisk „Jaskinia…”), mapa jaskini = mapy\<ts>.json z TYP 'jaskinia' i kluczem JASKINIA
(układ dla jaskinia_gen.py):
  Zaznacz (Z)   klik = wybór, przeciągnięcie = przesunięcie (komora ciągnie za sobą końce swoich korytarzy)
  Komora (K)    wciśnij w środku, przeciągnij = promień
  Korytarz (R)  klikane punkty (przyciągają się do środków komór i punktów innych korytarzy), prawy klik / Enter
                kończy, Esc przerywa
  Wyjście (W)   miejsce drzwi do pleneru (na końcu korytarza)
  Ognisko (O)   ognisko z lampą
  prawy klik    usuwa to, co pod kursorem; Delete = zaznaczone; Ctrl+Z cofa
  kółko myszy   przybliżenie, środkowy przycisk = przesuwanie widoku, Home = cała jaskinia
Panel: wysokość podłogi / stropu, szerokość korytarza (dla nowych i dla zaznaczonego), Losuj układ z ziarna.
„Opis jaskini…” (2026-11-24, dodatek): cechy całej jaskini wg szablonu użytkownika (plan, kierunek, długość,
zakresy, przekrój, przebieg, przewężenia, nisze, rozszerzenia, ściany, strop) i własne cechy zaznaczonego elementu;
wszystko „jak dotąd” = dawny generator bez zmian.
W tle po każdej zmianie: bryła i siatka (jaskinia_gen.zbuduj) -> podkład z podłogą (kolor = wysokość, czerwone =
za stromo) i ostrzeżenia (jaskinia_gen.sprawdz). „Podgląd z wnętrza” = widok z pierwszej komory.
usage: jaskinia_okno.py [ts]"""
import copy, json, math, os, queue, re, sys, threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
sys.path.insert(0, HERE)
import jaskinia_gen as jg

MAPY = os.path.join(EKS, 'mapy')
from wyglad import C, PX                 # wspólny wygląd okien (wyglad.py)
NARZEDZIA = [('zaznacz', 'Zaznacz', 'z'), ('komora', 'Komora', 'k'), ('korytarz', 'Korytarz', 'r'),
             ('wyjscie', 'Wyjście', 'w'), ('ognisko', 'Ognisko', 'o')]
PODPOWIEDZ = {
    'zaznacz': 'Klik = wybór, przeciągnij = przesuń. Komora ciągnie za sobą końce swoich korytarzy.',
    'komora': 'Wciśnij w środku komory i przeciągnij = promień. Wysokość podłogi i stropu z panelu.',
    'korytarz': 'Klikaj punkty (przyciągają się do komór), prawy klik / Enter kończy, Esc przerywa.',
    'wyjscie': 'Klik = drzwi do pleneru (najlepiej na końcu korytarza).',
    'ognisko': 'Klik = ognisko z lampą.',
}
PIX = 0.5                          # m na piksel podkładu z podłogą


def pusta_jaskinia():
    return dict(komory=[], korytarze=[], wyjscia=[], ogniska=[], ziarno=1)


def mapy_jaskin():
    out = []
    for fn in sorted(os.listdir(MAPY)):
        if fn.endswith('.json'):
            try:
                c = json.load(open(os.path.join(MAPY, fn), encoding='utf-8-sig'))
            except (OSError, ValueError):
                continue
            if c.get('TYP') == 'jaskinia':
                out.append((fn[:-5], c.get('NAME', fn[:-5])))
    return out


def wolny_tileset():
    zajete = {fn[:-5].lower() for fn in os.listdir(MAPY) if fn.endswith('.json')}
    ob = os.path.join(EKS, '_obszary')
    zajete |= {d.lower() for d in os.listdir(ob)} if os.path.isdir(ob) else set()
    for a in 'abcdefghijklmnopqrstuvwxyz':
        for b in '0123456789':
            ts = f'zt_c{a}{b}'
            if ts not in zajete:
                return ts
    raise RuntimeError('brak wolnej nazwy tilesetu')


def _slug(t, n):
    t = t.lower()
    for a, b in zip('ąćęłńóśźż', 'acelnoszz'):
        t = t.replace(a, b)
    return re.sub(r'[^a-z0-9]+', '_', t).strip('_')[:n] or 'jaskinia'


class EdytorJaskini:
    def __init__(self, master=None, ts=None):
        self.top = tk.Toplevel(master) if master is not None else tk.Tk()
        self.top.title('Edytor jaskini')
        self.top.configure(bg=C['bg'])
        import wyglad
        wyglad.styl(self.top)                   # wspólne style (ciemne listy wyboru także readonly/disabled)
        self.ts = self.cfg = None
        self.uk = pusta_jaskinia()
        self.cofnij_stos = []
        self.zmieniony = False
        self.vw = self.vh = int(min(820, self.top.winfo_screenheight() - 200))
        self.skala, self.srodek = 6.0, (0.0, 0.0)
        self.narz = tk.StringVar(value='komora')
        self.v_z, self.v_h, self.v_szer = tk.DoubleVar(value=0.0), tk.DoubleVar(value=6.5), tk.DoubleVar(value=4.5)
        self.v_rozmiar, self.v_ziarno = tk.StringVar(value='średnia'), tk.IntVar(value=1)
        self.sel = None                       # ('komora', i) / ('korytarz', i, punkt|None) / ('wyjscie', i) / ...
        self.punkty = []                      # rysowany korytarz
        self.drag = None
        self.mysz = None
        self.wynik = None                     # (wersja, V, F, sprawdz, podkład)
        self.wersja = 0
        self.kolejka = queue.Queue()
        self._pan = None
        self._liczy = False
        self.okno_opisu = None
        self._buduj_ui()
        if ts:
            self.otworz(ts)
        self.przelicz()
        self.top.after(100, self._pompa)

    # ------------------------------------------------------------------ interfejs
    def _buduj_ui(self):
        top = self.top
        self.cv = tk.Canvas(top, width=self.vw, height=self.vh, bg='#0b0b0c', highlightthickness=0, cursor='crosshair')
        self.cv.pack(side='left', fill='both', expand=True)
        p = tk.Frame(top, bg=C['panel'], width=270)
        p.pack(side='right', fill='y')
        p.pack_propagate(False)

        def lab(t, bold=False):
            tk.Label(p, text=t, bg=C['panel'], fg=C['fg'] if bold else C['dim'], anchor='w', justify='left',
                     wraplength=250, font=('Segoe UI', 9, 'bold') if bold else ('Segoe UI', 9)).pack(fill='x', padx=10, pady=(8, 1))
        self.l_mapa = tk.Label(p, text='(nowa jaskinia, niezapisana)', bg=C['panel'], fg=C['accent'], anchor='w',
                               font=('Segoe UI', 10, 'bold'), wraplength=250, justify='left')
        self.l_mapa.pack(fill='x', padx=10, pady=(10, 2))
        b = tk.Frame(p, bg=C['panel'])
        b.pack(fill='x', padx=10)
        ttk.Button(b, text='Nowa…', command=self.nowa).pack(side='left')
        ttk.Button(b, text='Otwórz…', command=self.wybierz).pack(side='left', padx=4)
        ttk.Button(b, text='Zapisz', command=self.zapisz).pack(side='left')
        lab('Narzędzie', True)
        g = tk.Frame(p, bg=C['panel'])
        g.pack(fill='x', padx=10)
        for i, (k, t, kl) in enumerate(NARZEDZIA):
            tk.Radiobutton(g, text=f'{t} ({kl.upper()})', variable=self.narz, value=k, indicatoron=False, width=11,
                           bg=C['tile'], fg=C['fg'], selectcolor=C['tile_sel'], activebackground=C['tile_sel'],
                           activeforeground=C['fg'], relief='flat', command=self._narzedzie).grid(
                row=i // 2, column=i % 2, padx=2, pady=2, sticky='we')
        self.l_podp = tk.Label(p, text='', bg=C['panel'], fg=C['dim'], anchor='w', justify='left', wraplength=250)
        self.l_podp.pack(fill='x', padx=10, pady=(4, 0))
        lab('Wymiary (nowe i zaznaczone)', True)
        f = tk.Frame(p, bg=C['panel'])
        f.pack(fill='x', padx=10)
        for i, (t, v, a, z, krok) in enumerate((('Podłoga (m)', self.v_z, -30, 30, 0.5), ('Strop nad podłogą (m)', self.v_h, 4, 15, 0.5),
                                                 ('Szerokość korytarza (m)', self.v_szer, 3, 12, 0.2))):
            tk.Label(f, text=t, bg=C['panel'], fg=C['dim']).grid(row=i, column=0, sticky='w', pady=1)
            tk.Spinbox(f, from_=a, to=z, increment=krok, textvariable=v, width=6, bg=C['tile'], fg=C['fg'],
                       buttonbackground=C['tile'], insertbackground=C['fg'], relief='flat').grid(row=i, column=1, padx=6)
            v.trace_add('write', lambda *_, k=i: self._wymiar(k))
        lab('Losowy układ', True)
        f = tk.Frame(p, bg=C['panel'])
        f.pack(fill='x', padx=10)
        ttk.Combobox(f, textvariable=self.v_rozmiar, state='readonly', width=8,
                     values=[r['nazwa'] for r in jg.ROZMIARY.values()]).pack(side='left')
        tk.Label(f, text='ziarno', bg=C['panel'], fg=C['dim']).pack(side='left', padx=(6, 2))
        tk.Spinbox(f, from_=1, to=99999, textvariable=self.v_ziarno, width=6, bg=C['tile'], fg=C['fg'],
                   buttonbackground=C['tile'], relief='flat').pack(side='left')
        b = tk.Frame(p, bg=C['panel'])
        b.pack(fill='x', padx=10, pady=(4, 0))
        ttk.Button(b, text='Losuj układ', command=self.losuj).pack(side='left')
        ttk.Button(b, text='Opis jaskini…', command=self.opis).pack(side='left', padx=4)
        lab('Stan', True)
        self.l_stan = tk.Label(p, text='', bg=C['panel'], fg=C['fg'], anchor='nw', justify='left', wraplength=250,
                               font=('Consolas', 8))
        self.l_stan.pack(fill='x', padx=10)
        ttk.Button(p, text='Podgląd z wnętrza', command=self.podglad_3d).pack(anchor='w', padx=10, pady=(8, 0))
        self.b_buduj = ttk.Button(p, text='Zbuduj jaskinię w grze', command=self.buduj)
        self.b_buduj.pack(anchor='w', padx=10, pady=(4, 0))
        cv = self.cv
        cv.bind('<ButtonPress-1>', self._lewy)
        cv.bind('<B1-Motion>', self._ciagnij)
        cv.bind('<ButtonRelease-1>', self._pusc)
        cv.bind('<Button-3>', self._prawy)
        cv.bind('<Motion>', self._ruch)
        cv.bind('<MouseWheel>', self._kolko)
        cv.bind('<ButtonPress-2>', lambda e: setattr(self, '_pan', (e.x, e.y, self.srodek)))
        cv.bind('<B2-Motion>', self._przesun_widok)
        cv.bind('<Configure>', self._rozmiar)
        top.bind('<Key>', self._klawisz)
        top.protocol('WM_DELETE_WINDOW', self.zamknij)
        self._narzedzie()

    def _narzedzie(self):
        self.punkty = []
        self.l_podp.config(text=PODPOWIEDZ[self.narz.get()])
        self.rysuj()

    # ------------------------------------------------------------------ współrzędne
    def do_ekranu(self, x, y):
        return self.vw / 2 + (x - self.srodek[0]) * self.skala, self.vh / 2 - (y - self.srodek[1]) * self.skala

    def do_modelu(self, sx, sy):
        return self.srodek[0] + (sx - self.vw / 2) / self.skala, self.srodek[1] - (sy - self.vh / 2) / self.skala

    def _rozmiar(self, e):
        self.vw, self.vh = e.width, e.height
        self.rysuj()

    def _kolko(self, e):
        x, y = self.do_modelu(e.x, e.y)
        f = 1.15 if e.delta > 0 else 1 / 1.15
        self.skala = float(np.clip(self.skala * f, 1.0, 40.0))
        sx, sy = self.do_ekranu(x, y)
        self.srodek = (self.srodek[0] + (sx - e.x) / self.skala, self.srodek[1] - (sy - e.y) / self.skala)
        self.rysuj()

    def _przesun_widok(self, e):
        if self._pan:
            x0, y0, (cx, cy) = self._pan
            self.srodek = (cx - (e.x - x0) / self.skala, cy + (e.y - y0) / self.skala)
            self.rysuj()

    def cala(self):
        pts = [c['pkt'] for c in self.uk['komory']] + [p for k in self.uk['korytarze'] for p in k['pkt']]
        if not pts:
            self.skala, self.srodek = 6.0, (0.0, 0.0)
        else:
            P = np.array(pts, float)
            lo, hi = P.min(0) - 15, P.max(0) + 15
            self.srodek = tuple(((lo + hi) / 2).tolist())
            self.skala = float(min(self.vw / (hi[0] - lo[0]), self.vh / (hi[1] - lo[1])))
        self.rysuj()

    # ------------------------------------------------------------------ zmiany
    def zmiana(self):
        self.zmieniony = True
        self.przelicz()
        self.rysuj()

    def zapamietaj(self):
        self.cofnij_stos.append(copy.deepcopy(self.uk))
        del self.cofnij_stos[:-50]

    def cofnij(self):
        if self.cofnij_stos:
            self.uk = self.cofnij_stos.pop()
            self.sel = None
            self.zmiana()

    def _wymiar(self, k):
        """zmiana spinboxa: dotyczy też zaznaczonej komory / korytarza"""
        try:
            v = (self.v_z, self.v_h, self.v_szer)[k].get()
        except (tk.TclError, ValueError):
            return
        if not self.sel or getattr(self, '_bez_zapisu', False):
            return
        typ, i = self.sel[0], self.sel[1]
        if typ == 'komora':
            pole = ('z', 'h', None)[k]
            if pole and self.uk['komory'][i].get(pole) != v:
                self.zapamietaj()
                self.uk['komory'][i][pole] = float(v)
                self.zmiana()
        elif typ == 'korytarz':
            pole = (None, 'h', 'szer')[k]
            if pole and self.uk['korytarze'][i].get(pole) != v:
                self.zapamietaj()
                self.uk['korytarze'][i][pole] = float(v)
                self.zmiana()

    def _pokaz_zaznaczone(self):
        if not self.sel:
            return
        self._bez_zapisu = True
        try:
            if self.sel[0] == 'komora':
                c = self.uk['komory'][self.sel[1]]
                self.v_z.set(c['z'])
                self.v_h.set(c['h'])
            elif self.sel[0] == 'korytarz':
                k = self.uk['korytarze'][self.sel[1]]
                self.v_szer.set(k['szer'])
                self.v_h.set(k.get('h', 4.5))
        finally:
            self._bez_zapisu = False

    # ------------------------------------------------------------------ trafianie
    def trafiony(self, x, y):
        tol = max(1.5, 8 / self.skala)
        for i, w in enumerate(self.uk['wyjscia']):
            if math.hypot(w['pkt'][0] - x, w['pkt'][1] - y) < tol * 1.5:
                return ('wyjscie', i)
        for i, w in enumerate(self.uk['ogniska']):
            if math.hypot(w['pkt'][0] - x, w['pkt'][1] - y) < tol * 1.5:
                return ('ognisko', i)
        for i, k in enumerate(self.uk['korytarze']):
            for j, p in enumerate(k['pkt']):
                if math.hypot(p[0] - x, p[1] - y) < tol and not self._w_komorze(p):
                    return ('korytarz', i, j)
        for i, c in enumerate(self.uk['komory']):
            if math.hypot(c['pkt'][0] - x, c['pkt'][1] - y) < c['r']:
                return ('komora', i)
        for i, k in enumerate(self.uk['korytarze']):
            P = np.asarray(k['pkt'], float)
            for a, b in zip(P[:-1], P[1:]):
                ab = b - a
                t = np.clip(((x - a[0]) * ab[0] + (y - a[1]) * ab[1]) / max(ab @ ab, 1e-9), 0, 1)
                if math.hypot(x - a[0] - t * ab[0], y - a[1] - t * ab[1]) < k['szer'] / 2 + tol * 0.5:
                    return ('korytarz', i, None)
        return None

    def _w_komorze(self, p):
        return any(math.hypot(p[0] - c['pkt'][0], p[1] - c['pkt'][1]) < 0.6 for c in self.uk['komory'])

    def przyciagnij(self, x, y):
        tol = max(1.5, 10 / self.skala)
        for c in self.uk['komory']:
            if math.hypot(c['pkt'][0] - x, c['pkt'][1] - y) < c['r'] * 0.7:
                return list(c['pkt'])
        for k in self.uk['korytarze']:
            for p in k['pkt']:
                if math.hypot(p[0] - x, p[1] - y) < tol:
                    return list(p)
        return [round(x, 1), round(y, 1)]

    # ------------------------------------------------------------------ mysz i klawisze
    def _lewy(self, e):
        x, y = self.do_modelu(e.x, e.y)
        n = self.narz.get()
        self.top.focus_set()
        if n == 'komora':
            self.drag = ('nowa_komora', (round(x, 1), round(y, 1)))
        elif n == 'korytarz':
            self.punkty.append(self.przyciagnij(x, y))
            self.rysuj()
        elif n in ('wyjscie', 'ognisko'):
            self.zapamietaj()
            self.uk['wyjscia' if n == 'wyjscie' else 'ogniska'].append(dict(pkt=[round(x, 1), round(y, 1)]))
            self.zmiana()
        else:
            self.sel = self.trafiony(x, y)
            self._pokaz_zaznaczone()
            if self.sel:
                self.zapamietaj()
                self.drag = ('przesun', (x, y), copy.deepcopy(self.uk))
            self.rysuj()

    def _ciagnij(self, e):
        if not self.drag:
            return
        x, y = self.do_modelu(e.x, e.y)
        if self.drag[0] == 'nowa_komora':
            self.mysz = (x, y)
            self.rysuj()
            return
        _, (x0, y0), stary = self.drag
        dx, dy = x - x0, y - y0
        s = self.sel
        uk = copy.deepcopy(stary)
        if s[0] == 'komora':
            c0 = stary['komory'][s[1]]['pkt']
            nowy = [round(c0[0] + dx, 1), round(c0[1] + dy, 1)]
            uk['komory'][s[1]]['pkt'] = nowy
            for k in uk['korytarze']:                       # końce korytarzy w środku tej komory idą za nią
                for p in k['pkt']:
                    if math.hypot(p[0] - c0[0], p[1] - c0[1]) < 0.6:
                        p[0], p[1] = nowy
        elif s[0] == 'korytarz':
            if s[2] is None:
                for p in uk['korytarze'][s[1]]['pkt']:
                    if not self._w_komorze_uk(p, stary):
                        p[0], p[1] = round(p[0] + dx, 1), round(p[1] + dy, 1)
            else:
                p = uk['korytarze'][s[1]]['pkt'][s[2]]
                p[0], p[1] = round(p[0] + dx, 1), round(p[1] + dy, 1)
        else:
            lst = 'wyjscia' if s[0] == 'wyjscie' else 'ogniska'
            p = uk[lst][s[1]]['pkt']
            p[0], p[1] = round(p[0] + dx, 1), round(p[1] + dy, 1)
        self.uk = uk
        self.rysuj()

    @staticmethod
    def _w_komorze_uk(p, uk):
        return any(math.hypot(p[0] - c['pkt'][0], p[1] - c['pkt'][1]) < 0.6 for c in uk['komory'])

    def _pusc(self, e):
        d, self.drag = self.drag, None
        if not d:
            return
        if d[0] == 'nowa_komora':
            x, y = self.do_modelu(e.x, e.y)
            r = max(math.hypot(x - d[1][0], y - d[1][1]), 4.0)
            self.zapamietaj()
            self.uk['komory'].append(dict(pkt=list(d[1]), r=round(r, 1), z=float(self.v_z.get()),
                                          h=float(max(self.v_h.get(), jg.MIN_STROP)),
                                          los=int(np.random.randint(1, 2 ** 31 - 1))))   # stały kształt płatów
            self.sel = ('komora', len(self.uk['komory']) - 1)
            self.mysz = None
            self.zmiana()
        elif d[0] == 'przesun':
            if json.dumps(self.uk) != json.dumps(d[2]):
                self.zmiana()
            else:
                self.cofnij_stos.pop()

    def _prawy(self, e):
        if self.narz.get() == 'korytarz' and self.punkty:
            self.zakoncz_korytarz()
            return
        x, y = self.do_modelu(e.x, e.y)
        t = self.trafiony(x, y)
        if t:
            self.sel = t
            self.usun()

    def _ruch(self, e):
        self.mysz = self.do_modelu(e.x, e.y)
        if self.narz.get() == 'korytarz' and self.punkty:
            self.rysuj()

    def _klawisz(self, e):
        if isinstance(e.widget, (tk.Spinbox, tk.Entry, ttk.Combobox)):
            return
        k = e.keysym.lower()
        if e.state & 0x4 and k == 'z':
            self.cofnij()
        elif e.state & 0x4 and k == 's':
            self.zapisz()
        elif k == 'return' and self.punkty:
            self.zakoncz_korytarz()
        elif k == 'escape':
            self.punkty = []
            self.rysuj()
        elif k == 'delete':
            self.usun()
        elif k == 'home':
            self.cala()
        else:
            for n, _, kl in NARZEDZIA:
                if k == kl:
                    self.narz.set(n)
                    self._narzedzie()

    def zakoncz_korytarz(self):
        pk = [p for i, p in enumerate(self.punkty) if i == 0 or p != self.punkty[i - 1]]
        self.punkty = []
        if len(pk) >= 2:
            self.zapamietaj()
            self.uk['korytarze'].append(dict(pkt=pk, szer=float(max(self.v_szer.get(), jg.MIN_SZER)),
                                             h=float(min(max(self.v_h.get(), jg.MIN_STROP), 5.5)),   # niższy niż komora
                                             los=int(np.random.randint(1, 2 ** 31 - 1))))
            self.sel = ('korytarz', len(self.uk['korytarze']) - 1, None)
            self.zmiana()
        else:
            self.rysuj()

    def usun(self):
        s = self.sel
        if not s:
            return
        self.zapamietaj()
        lst = {'komora': 'komory', 'korytarz': 'korytarze', 'wyjscie': 'wyjscia', 'ognisko': 'ogniska'}[s[0]]
        if s[0] == 'korytarz' and s[2] is not None and len(self.uk['korytarze'][s[1]]['pkt']) > 2:
            del self.uk['korytarze'][s[1]]['pkt'][s[2]]             # sam punkt łamany
        else:
            del self.uk[lst][s[1]]
        self.sel = None
        self.zmiana()

    def losuj(self):
        if (self.uk['komory'] or self.uk['korytarze']) and not messagebox.askyesno(
                'Losuj układ', 'Zastąpić obecny układ losowym?', parent=self.top):
            return
        roz = next(k for k, r in jg.ROZMIARY.items() if r['nazwa'] == self.v_rozmiar.get())
        self.zapamietaj()
        self.uk = jg.losuj_uklad(int(self.v_ziarno.get()), roz, self.uk.get('opis'))
        self.sel = None
        self.zmiana()
        self.cala()

    # ------------------------------------------------------------------ liczenie w tle
    def przelicz(self):
        self.wersja += 1
        self.top.after(450, lambda w=self.wersja: self._start(w))

    def _start(self, w):
        if w != self.wersja:
            return
        if self._liczy:                              # skończy poprzednie, potem jeszcze raz
            self.top.after(300, lambda: self._start(self.wersja))
            return
        uk = copy.deepcopy(self.uk)
        if not uk['komory'] and not uk['korytarze']:
            self.wynik = None
            self.l_stan.config(text='Narysuj komorę (K) i korytarze (R)\nalbo wylosuj układ.')
            self.rysuj()
            return
        self._liczy = True
        self.l_stan.config(text='liczę bryłę…')

        def praca():
            try:
                V, F, pod, info = jg.zbuduj(uk, uk.get('krok', jg.KROK))
                spr = jg.sprawdz(V, F, uk)
                self.kolejka.put(('ok', w, V, F, spr, self._podklad(V, F)))
            except Exception as ex:
                self.kolejka.put(('blad', w, repr(ex)))
        threading.Thread(target=praca, daemon=True).start()

    @staticmethod
    def _podklad(V, F):
        """rzut podłogi z góry (PIX m/px): kolor = wysokość, czerwone = za stromo; -> (obraz RGB, x0, y0)"""
        n = jg.normalne_trojkatow(V, F)
        sel = n[:, 2] > 0.3
        T = V[F[sel]]
        nz = n[sel, 2]
        lo, hi = V.min(0), V.max(0)
        W, H = int((hi[0] - lo[0]) / PIX) + 3, int((hi[1] - lo[1]) / PIX) + 3
        img = np.zeros((H, W, 3), np.uint8)
        zb = np.full((H, W), -1e9)
        zc = T[..., 2].mean(1)
        zz = (zc - zc.min()) / max(np.ptp(zc), 1e-6)
        kol = np.stack([60 + 150 * zz, 80 + 110 * zz, 150 - 70 * zz], 1)
        kol[nz < 0.72] = (190, 50, 45)
        X = (T[..., 0] - lo[0]) / PIX + 1
        Y = (hi[1] - T[..., 1]) / PIX + 1
        for k in np.argsort(zc):
            xs, ys = X[k], Y[k]
            x0, x1, y0, y1 = int(xs.min()), int(math.ceil(xs.max())), int(ys.min()), int(math.ceil(ys.max()))
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            d = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if abs(d) < 1e-12:
                continue
            a = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / d
            b = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / d
            m = (a >= -0.05) & (b >= -0.05) & (1 - a - b >= -0.05)
            ys_, xs_ = np.nonzero(m)
            ys_ += y0
            xs_ += x0
            ok = (ys_ >= 0) & (ys_ < H) & (xs_ >= 0) & (xs_ < W)
            ys_, xs_ = ys_[ok], xs_[ok]
            gora = zc[k] >= zb[ys_, xs_]
            zb[ys_[gora], xs_[gora]] = zc[k]
            img[ys_[gora], xs_[gora]] = kol[k]
        return img, float(lo[0]) - PIX, float(hi[1]) + PIX

    def _pompa(self):
        try:
            while True:
                m = self.kolejka.get_nowait()
                self._liczy = False
                if m[0] == 'ok' and m[1] == self.wersja:
                    _, w, V, F, ((ntr, nkaw, pole), msg), pod = m
                    self.wynik = (V, F, pod)
                    wym = V.max(0) - V.min(0)
                    t = (f'{len(F)} trójkątów, podłoga {pole:.0f} m²\n{wym[0]:.0f} × {wym[1]:.0f} m, '
                         f'wysokość {wym[2]:.0f} m\n')
                    t += ('\n'.join('⚠ ' + x for x in msg) if msg else 'w porządku: całą podłogę da się obejść')
                    if not self.uk['wyjscia']:
                        t += '\n⚠ brak wyjścia (W) — skąd wejdzie Geralt?'
                    self.l_stan.config(text=t, fg=C['bad'] if msg else C['fg'])
                    self.rysuj()
                elif m[0] == 'blad':
                    self.l_stan.config(text='błąd liczenia: ' + m[2], fg=C['bad'])
        except queue.Empty:
            pass
        self.top.after(100, self._pompa)

    # ------------------------------------------------------------------ rysowanie
    def rysuj(self):
        cv = self.cv
        cv.delete('all')
        if self.wynik:
            from PIL import Image, ImageTk
            img, x0, y1 = self.wynik[2]
            H, W = img.shape[:2]
            a = self.do_modelu(0, 0)
            b = self.do_modelu(self.vw, self.vh)
            box = ((a[0] - x0) / PIX, (y1 - a[1]) / PIX, (b[0] - x0) / PIX, (y1 - b[1]) / PIX)
            im = Image.fromarray(img).transform((max(self.vw, 1), max(self.vh, 1)), Image.EXTENT, box, Image.NEAREST,
                                                fillcolor=(11, 11, 12))
            self._tk_img = ImageTk.PhotoImage(im)
            cv.create_image(0, 0, image=self._tk_img, anchor='nw')
        # siatka co 10 m
        a, b = self.do_modelu(0, self.vh), self.do_modelu(self.vw, 0)
        for x in range(int(a[0] // 10) * 10, int(b[0]) + 10, 10):
            sx, _ = self.do_ekranu(x, 0)
            cv.create_line(sx, 0, sx, self.vh, fill='#1a1b1e')
        for y in range(int(a[1] // 10) * 10, int(b[1]) + 10, 10):
            _, sy = self.do_ekranu(0, y)
            cv.create_line(0, sy, self.vw, sy, fill='#1a1b1e')
        s = self.sel
        for i, k in enumerate(self.uk['korytarze']):
            pts = [c for p in k['pkt'] for c in self.do_ekranu(*p)]
            on = s and s[0] == 'korytarz' and s[1] == i
            cv.create_line(*pts, fill='#e8b35a' if on else '#8a7a5a', width=max(2, k['szer'] * self.skala * 0.25),
                           capstyle='round', joinstyle='round')
            for j, p in enumerate(k['pkt']):
                if not self._w_komorze(p):
                    x, y = self.do_ekranu(*p)
                    r = 4 if (on and s[2] == j) else 3
                    cv.create_oval(x - r, y - r, x + r, y + r, fill='#e8b35a' if on else '#a89a7a', outline='')
        for i, c in enumerate(self.uk['komory']):
            x, y = self.do_ekranu(*c['pkt'])
            r = c['r'] * self.skala
            on = s and s[0] == 'komora' and s[1] == i
            cv.create_oval(x - r, y - r, x + r, y + r, outline='#e8b35a' if on else '#c8c0a8', width=2 if on else 1)
            cv.create_text(x, y, text=f'{c["z"]:+.1f} m', fill='#f0e8d0', font=('Segoe UI', 8))
        for lst, typ, kol, znak in (('wyjscia', 'wyjscie', '#7fd07f', 'W'), ('ogniska', 'ognisko', '#ff9a40', 'O')):
            for i, w in enumerate(self.uk[lst]):
                x, y = self.do_ekranu(*w['pkt'])
                on = s and s[0] == typ and s[1] == i
                cv.create_oval(x - 7, y - 7, x + 7, y + 7, fill=kol, outline='#ffffff' if on else '')
                cv.create_text(x, y, text=znak, fill='#000000', font=('Segoe UI', 8, 'bold'))
        if self.drag and self.drag[0] == 'nowa_komora' and self.mysz:
            (cx, cy), (mx, my) = self.drag[1], self.mysz
            r = max(math.hypot(mx - cx, my - cy), 4.0) * self.skala
            x, y = self.do_ekranu(cx, cy)
            cv.create_oval(x - r, y - r, x + r, y + r, outline=C['accent'], dash=(4, 3))
        if self.punkty:
            pts = [c for p in self.punkty + ([list(self.mysz)] if self.mysz else []) for c in self.do_ekranu(*p)]
            if len(pts) >= 4:
                cv.create_line(*pts, fill=C['accent'], width=2, dash=(5, 3))
        # korytarze z własnymi cechami (Opis jaskini): romb w połowie
        for i, k in enumerate(self.uk['korytarze']):
            if any(k.get(c) not in (None, 'opis') for c in jg.CECHY_KORYTARZA):
                P = k['pkt']
                x, y = self.do_ekranu(*np.mean([P[len(P) // 2 - 1 if len(P) > 1 else 0], P[len(P) // 2]], axis=0))
                cv.create_polygon(x, y - 6, x + 6, y, x, y + 6, x - 6, y, fill='#9fd0ff', outline='#000000')
        if self.okno_opisu:
            self.okno_opisu.odswiez_jesli()
        # skala
        m = 10 if self.skala > 4 else 50
        cv.create_line(12, self.vh - 14, 12 + m * self.skala, self.vh - 14, fill='#cccccc', width=2)
        cv.create_text(16 + m * self.skala, self.vh - 14, text=f'{m} m', fill='#cccccc', anchor='w')

    # ------------------------------------------------------------------ pliki
    def _tytul(self):
        self.l_mapa.config(text=(f'{self.cfg.get("NAME", self.ts)} ({self.ts})' if self.ts else '(nowa jaskinia, niezapisana)')
                           + (' *' if self.zmieniony else ''))

    def nowa(self, nazwa=None):
        """nazwa podana (okno „Nowa mapa”): bez pytania"""
        if not self._czy_porzucic():
            return
        nazwa = nazwa or simpledialog.askstring('Nowa jaskinia', 'Nazwa jaskini (w grze):', parent=self.top,
                                                initialvalue='Jaskinia')
        if not nazwa:
            return
        ts = wolny_tileset()
        slug = _slug(nazwa, 12)
        self.ts = ts
        self.cfg = dict(_opis='Jaskinia z edytora jaskiń kreatora (jaskinia_okno.py)', TYP='jaskinia', STYL_MAPY='jaskinia', TILESET=ts,
                        AREA=f'{slug}_{ts[-2:]}'[:16], NAME=nazwa, MODUL=f'm_{slug}'[:16])
        self.uk = pusta_jaskinia()
        self.cofnij_stos = []
        self.zmieniony = True
        self.zapisz()
        self.zmiana()

    def wybierz(self):
        if not self._czy_porzucic():
            return
        lst = mapy_jaskin()
        if not lst:
            messagebox.showinfo('Otwórz jaskinię', 'Nie ma jeszcze żadnej jaskini. Zacznij od „Nowa…”.', parent=self.top)
            return
        d = tk.Toplevel(self.top)
        d.title('Otwórz jaskinię')
        d.configure(bg=C['panel'])
        lb = tk.Listbox(d, bg=C['tile'], fg=C['fg'], width=40, height=min(12, len(lst)), relief='flat')
        for ts, n in lst:
            lb.insert('end', f'{n}  ({ts})')
        lb.pack(padx=10, pady=10)

        def ok(*_):
            if lb.curselection():
                ts = lst[lb.curselection()[0]][0]
                d.destroy()
                self.otworz(ts)
        lb.bind('<Double-Button-1>', ok)
        ttk.Button(d, text='Otwórz', command=ok).pack(pady=(0, 10))

    def otworz(self, ts):
        p = os.path.join(MAPY, ts + '.json')
        self.cfg = json.load(open(p, encoding='utf-8-sig'))
        self.ts = ts
        self.uk = self.cfg.get('JASKINIA') or pusta_jaskinia()
        for k in ('komory', 'korytarze', 'wyjscia', 'ogniska'):
            self.uk.setdefault(k, [])
        self.cofnij_stos, self.sel, self.zmieniony = [], None, False
        self._tytul()
        self.top.after(50, self.cala)
        self.przelicz()

    def zapisz(self):
        if not self.ts:
            self.nowa()
            return bool(self.ts)
        p = os.path.join(MAPY, self.ts + '.json')
        self.cfg['JASKINIA'] = self.uk
        json.dump(self.cfg, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        self.zmieniony = False
        self._tytul()
        return True

    def _czy_porzucic(self):
        if not self.zmieniony or not (self.uk['komory'] or self.uk['korytarze']):
            return True
        r = messagebox.askyesnocancel('Edytor jaskini', 'Zapisać zmiany w jaskini?', parent=self.top)
        if r is None:
            return False
        return self.zapisz() if r else True

    def zamknij(self):
        if self._czy_porzucic():
            self.top.destroy()

    def opis(self):
        if self.okno_opisu and self.okno_opisu.top.winfo_exists():
            self.okno_opisu.top.lift()
            return
        self.okno_opisu = OknoOpisu(self)

    # ------------------------------------------------------------------ podgląd i budowa
    def podglad_3d(self):
        if not self.wynik or not self.uk['komory']:
            messagebox.showinfo('Podgląd', 'Najpierw narysuj komorę (podgląd liczy się po każdej zmianie).', parent=self.top)
            return
        V, F, _ = self.wynik
        c0 = self.uk['komory'][self.sel[1]] if self.sel and self.sel[0] == 'komora' else self.uk['komory'][0]
        cel = None
        for k in self.uk['korytarze']:
            for end, nxt in ((0, 1), (-1, -2)):
                if math.hypot(k['pkt'][end][0] - c0['pkt'][0], k['pkt'][end][1] - c0['pkt'][1]) < 0.6:
                    cel = k['pkt'][nxt]
        cel = cel or [c0['pkt'][0] + 10, c0['pkt'][1]]
        oko = [c0['pkt'][0], c0['pkt'][1], c0['z'] + 1.8]
        import tempfile
        from PIL import Image, ImageTk
        path = os.path.join(tempfile.gettempdir(), 'kreator_jaskinia_podglad.png')
        jg.podglad(V, F, path, (oko, [cel[0], cel[1], c0['z'] + 1.6]))
        d = tk.Toplevel(self.top)
        d.title('Podgląd z wnętrza (z zaznaczonej / pierwszej komory w stronę korytarza)')
        im = ImageTk.PhotoImage(Image.open(path))
        lab = tk.Label(d, image=im, bg='black')
        lab.image = im
        lab.pack()

    def buduj(self):
        """zapis -> jaskinia_buduj.py <ts> --modul w tle (model, kolizja, nawigacja, mapa, moduł z samą jaskinią)"""
        if not self.uk['komory'] and not self.uk['korytarze']:
            messagebox.showinfo('Zbuduj jaskinię', 'Najpierw narysuj komory i korytarze.', parent=self.top)
            return
        if not self.zapisz():
            return
        modul = self.cfg.get('MODUL', '')
        try:
            import drzewa
            otwarte = [t for t in drzewa.djinni_titles() if t.lower().endswith(modul.lower())]
        except Exception:
            otwarte = []
        if otwarte:
            messagebox.showwarning('Zbuduj jaskinię', f"Moduł {modul} jest otwarty w D'jinni. Zamknij go (Close Module) "
                                   'i spróbuj jeszcze raz.', parent=self.top)
            return
        if self.wynik and len(self.wynik[1]) > jg.MAX_TROJKATOW:
            messagebox.showwarning('Zbuduj jaskinię', 'Jaskinia ma za dużo trójkątów dla gry. Zmniejsz ją.', parent=self.top)
            return
        d = tk.Toplevel(self.top)
        d.title(f'Budowa jaskini {self.cfg.get("NAME", self.ts)}')
        d.configure(bg=C['panel'])
        txt = tk.Text(d, width=100, height=24, bg=C['tile'], fg=C['fg'], font=('Consolas', 8), relief='flat')
        txt.pack(padx=8, pady=8)
        self.b_buduj.config(state='disabled')
        import subprocess, uruchom
        p = subprocess.Popen(uruchom.polecenie('jaskinia_buduj.py', self.ts, '--modul'), cwd=EKS,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                             errors='replace', env=uruchom.srodowisko(), creationflags=uruchom.BEZ_OKNA)
        q = queue.Queue()

        def czytaj():
            for linia in p.stdout:
                q.put(linia)
            q.put(None)
        threading.Thread(target=czytaj, daemon=True).start()

        def pompa():
            try:
                while True:
                    linia = q.get_nowait()
                    if linia is None:
                        ok = p.wait() == 0
                        txt.insert('end', (f"\nGOTOWE: moduł {modul}.adv — uruchom go w grze albo w D'jinni.\n") if ok
                                   else '\nBUDOWA NIE UDAŁA SIĘ (szczegóły wyżej).\n')
                        txt.see('end')
                        self.b_buduj.config(state='normal')
                        return
                    txt.insert('end', linia)
                    txt.see('end')
            except queue.Empty:
                pass
            d.after(150, pompa)
        pompa()

OPIS_PODPISY = {'plan': 'Plan jaskini', 'kierunek': 'Rozciągnięta', 'przekroj': 'Przekrój korytarza',
                'przebieg': 'Korytarz biegnie', 'przewezenia': 'Przewężenia', 'nisze': 'Nisze w ścianach',
                'rozszerzenia': 'Rozszerzenia', 'sciany': 'Ściany', 'strop': 'Strop'}
OPIS_LICZBY = [('dlugosc', 'Długość głównego ciągu (m)'), ('szer_od', 'Szerokość korytarzy od (m)'), ('szer_do', '… do (m)'),
               ('wys_od', 'Wysokość korytarzy od (m)'), ('wys_do', '… do (m)')]


class OknoOpisu:
    """„Opis jaskini” wg szablonu użytkownika: cechy całej jaskini (uk['opis']) i własne cechy zaznaczonej komory /
    korytarza (te same klucze w elemencie; 'jak w opisie' = brak klucza). Plan, kierunek, długość i zakresy działają
    przy losowaniu; reszta od razu zmienia bryłę."""

    def __init__(self, ed):
        self.ed = ed
        t = self.top = tk.Toplevel(ed.top)
        t.title('Opis jaskini')
        t.configure(bg=C['panel'])
        t.transient(ed.top)
        t.resizable(False, False)
        t.geometry(f'+{ed.top.winfo_rootx() + 20}+{ed.top.winfo_rooty() + max(ed.top.winfo_height() - 560, 40)}')
        self._cicho = False
        self._stan = None
        L = tk.Frame(t, bg=C['panel'])
        L.grid(row=0, column=0, sticky='n', padx=(12, 8), pady=8)
        Rf = tk.Frame(t, bg=C['panel'])
        Rf.grid(row=0, column=1, sticky='n', padx=(8, 12), pady=8)
        self.v, self.v_el, self.cb_el, self.v_l = {}, {}, {}, {}

        def napis(f, txt, r, bold=False, dim=False):
            tk.Label(f, text=txt, bg=C['panel'], fg=C['dim'] if dim else (C['accent'] if bold else C['fg']), anchor='w',
                     justify='left', wraplength=PX(330), font=('Segoe UI', 10 if bold else 9, 'bold' if bold else 'normal')
                     ).grid(row=r, column=0, columnspan=2, sticky='w', pady=(8 if bold else 4, 2))

        def lista(f, r, c, opcje, cb):
            tk.Label(f, text=OPIS_PODPISY[c], bg=C['panel'], fg=C['dim']).grid(row=r, column=0, sticky='w', pady=1)
            v = tk.StringVar(value=opcje[0][1])
            w = ttk.Combobox(f, textvariable=v, state='readonly', width=24, values=[n for _, n in opcje])
            w.grid(row=r, column=1, padx=6, pady=1, sticky='w')
            w.bind('<<ComboboxSelected>>', lambda e, c=c, v=v, o=opcje: cb(c, dict((n, k) for k, n in o)[v.get()]))
            return v, w
        r = 0
        napis(L, 'Cała jaskinia', r, True)
        r += 1
        napis(L, '1. Ogólny kształt i plan — plan, kierunek, długość i zakresy działają przy losowaniu', r, dim=True)
        r += 1
        for c in ('plan', 'kierunek'):
            self.v[c], _ = lista(L, r, c, jg.OPIS[c], self._globalna)
            r += 1
        for c, t_ in OPIS_LICZBY:
            tk.Label(L, text=t_, bg=C['panel'], fg=C['dim']).grid(row=r, column=0, sticky='w', pady=1)
            v = tk.StringVar(value='')
            tk.Spinbox(L, from_=0, to=300, increment=0.5 if c != 'dlugosc' else 5, textvariable=v, width=7, bg=C['tile'],
                       fg=C['fg'], buttonbackground=C['tile'], insertbackground=C['fg'], relief='flat').grid(
                row=r, column=1, padx=6, pady=1, sticky='w')
            v.trace_add('write', lambda *_, c=c, v=v: self._liczba(c, v))
            self.v_l[c] = v
            r += 1
        napis(L, '0 albo puste = samo (z rozmiaru i planu)', r, dim=True)
        r += 1
        self.v['przekroj'], _ = lista(L, r, 'przekroj', jg.OPIS['przekroj'], self._globalna)
        r += 1
        napis(L, '2. Korytarz — od razu zmienia bryłę', r, dim=True)
        r += 1
        for c in ('przebieg', 'przewezenia', 'nisze', 'rozszerzenia', 'sciany', 'strop'):
            self.v[c], _ = lista(L, r, c, jg.OPIS[c], self._globalna)
            r += 1
        ttk.Button(L, text='Losuj układ wg opisu', command=ed.losuj).grid(row=r, column=0, columnspan=2, sticky='w',
                                                                          pady=(10, 0))
        r = 0
        napis(Rf, 'Zaznaczony element', r, True)
        r += 1
        self.l_el = tk.Label(Rf, text='', bg=C['panel'], fg=C['fg'], anchor='w', justify='left', wraplength=PX(330))
        self.l_el.grid(row=r, column=0, columnspan=2, sticky='w')
        r += 1
        napis(Rf, 'Własne cechy tego jednego korytarza albo komory (komora: ściany i strop). '
                  '„jak w opisie” = jak cała jaskinia.', r, dim=True)
        r += 1
        for c in jg.CECHY_KORYTARZA:
            self.v_el[c], self.cb_el[c] = lista(Rf, r, c, [('opis', 'jak w opisie')] + jg.OPIS[c], self._elementu)
            r += 1
        self.odswiez()

    def _el(self):
        s = self.ed.sel
        if s and s[0] == 'komora' and s[1] < len(self.ed.uk['komory']):
            return 'komora', s[1], self.ed.uk['komory'][s[1]]
        if s and s[0] == 'korytarz' and s[1] < len(self.ed.uk['korytarze']):
            return 'korytarz', s[1], self.ed.uk['korytarze'][s[1]]
        return None

    def _globalna(self, c, klucz):
        if self._cicho:
            return
        op = self.ed.uk.get('opis') or {}
        dom = jg.OPIS[c][0][0]
        if op.get(c, dom) == klucz:
            return
        self.ed.zapamietaj()
        if klucz == dom:
            op.pop(c, None)
        else:
            op[c] = klucz
        if op:
            self.ed.uk['opis'] = op
        else:
            self.ed.uk.pop('opis', None)
        if c in ('plan', 'kierunek'):                 # tylko przy losowaniu
            self.ed.zmieniony = True
            self.ed._tytul()
        else:
            self.ed.zmiana()

    def _liczba(self, c, v):
        if self._cicho:
            return
        try:
            x = float(v.get().replace(',', '.')) if v.get().strip() else 0.0
        except ValueError:
            return
        op = self.ed.uk.get('opis') or {}
        if (op.get(c) or 0) == x:
            return
        if x > 0:
            op[c] = x
        else:
            op.pop(c, None)
        if op:
            self.ed.uk['opis'] = op
        else:
            self.ed.uk.pop('opis', None)
        self.ed.zmieniony = True
        self.ed._tytul()

    def _elementu(self, c, klucz):
        if self._cicho:
            return
        e = self._el()
        if not e or (e[0] == 'komora' and c not in jg.CECHY_KOMORY):
            return
        el = e[2]
        if el.get(c, 'opis') == klucz:
            return
        self.ed.zapamietaj()
        if klucz == 'opis':
            el.pop(c, None)
        else:
            el[c] = klucz
        self.ed.zmiana()

    def odswiez_jesli(self):
        if not self.top.winfo_exists():
            self.ed.okno_opisu = None
            return
        stan = (id(self.ed.uk), repr(self.ed.sel[:2] if self.ed.sel else None))
        if stan != self._stan:
            self.odswiez()

    def odswiez(self):
        self._stan = (id(self.ed.uk), repr(self.ed.sel[:2] if self.ed.sel else None))
        op = self.ed.uk.get('opis') or {}
        self._cicho = True
        try:
            for c, v in self.v.items():
                v.set(dict(jg.OPIS[c]).get(op.get(c), jg.OPIS[c][0][1]))
            for c, v in self.v_l.items():
                x = op.get(c)
                v.set(f'{x:g}' if x else '')
            e = self._el()
            if not e:
                self.l_el.config(text='nic nie zaznaczono — narzędzie Zaznacz (Z), klik w korytarz albo komorę')
            else:
                self.l_el.config(text=f'{e[0]} {e[1] + 1}')
            for c in jg.CECHY_KORYTARZA:
                ok = e is not None and (e[0] == 'korytarz' or c in jg.CECHY_KOMORY)
                self.cb_el[c].config(state='readonly' if ok else 'disabled')
                k = e[2].get(c, 'opis') if ok else 'opis'
                self.v_el[c].set(dict([('opis', 'jak w opisie')] + jg.OPIS[c]).get(k, 'jak w opisie'))
        finally:
            self._cicho = False


def main():
    EdytorJaskini(None, sys.argv[1] if len(sys.argv) > 1 else None)
    tk.mainloop()


if __name__ == '__main__':
    main()
