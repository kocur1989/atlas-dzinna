# -*- coding: utf-8 -*-
r"""Jedno okno „Nowa mapa” dla wszystkich rodzajów map (OKNA_PLAN.md, etap 6).

Po lewej rodzaje map w trzech grupach, po prawej opis rodzaju, pola (nazwa, rozmiar, proporcje, ukształtowanie,
ziarno) i podgląd planu z góry (rodzaje z generatorem planu: miasto, pola, bagna, krypta, kanały).
  plener, miasto, pola, bagna   generator.generuj (jak dawne okienko „Nowa mapa”) -> mapa w głównym oknie;
                                ustawienia rodzaju potem w Generatory ▾ (Miasto…, Pola…, Bagna…)
  krypta, kanały                nowa mapa podziemi (jak „Nowa…” w ich oknie) -> otwiera się ich okno
  jaskinia                      edytor jaskini z nową jaskinią wylosowaną z tego rozmiaru i ziarna
Okno główne podaje utworz_plener(nazwa, rozmiar, typ, ziarno, proporcje, uksztaltowanie) i otworz_okno(rodzaj, ts)."""
import os, queue, random, sys, tempfile, threading, time
import tkinter as tk
from tkinter import ttk, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
for _p in (EKS, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import wyglad
from wyglad import C, PX, F_MALY, F_TXT, F_DUZY
import generator as gen

# rodzaj -> (grupa, typ generatora albo None, okno z planem: (moduł, klasa) albo None, opis)
RODZAJE = [
    ('polana', 'Plener', 'polana', None,
     'Leśna polana z drogą przez las. Najprostsza mapa na początek: teren, drogi i las poprawisz pędzlami.'),
    ('wioska', 'Plener', 'wioska', None,
     'Wioska przy trakcie: chałupy, płoty i podwórza z modeli gry, trakt przez środek.'),
    ('wzgorza', 'Plener', 'wzgorza', None, 'Pagórkowaty teren z lasem i drogami między wzniesieniami.'),
    ('dolina', 'Plener', 'dolina', None, 'Dolina z rzeką i mostem, zbocza porośnięte lasem.'),
    ('bagno', 'Plener', 'bagno', None, 'Płaskie podmokłe tereny z rozlewiskami.'),
    ('bagna', 'Plener', 'bagna', ('bagna_okno', 'OknoBagien'),
     'Bagna jak Las na Bagnach w grze: płytka tafla z wyspami, kępami, kładkami i osadą przy wejściu. '
     'Ilość wody, wysp i drzew ustawisz potem w Generatory ▾ → Bagna….'),
    ('miasto', 'Miasto i pola', 'miasto', ('miasto_okno', 'OknoMiasta'),
     'Miasto za kamiennym murem z basztami i bramami: rynek, ulice, kamienice i oficyny z modeli gry. '
     'Liczbę bram i wielkość miasta ustawisz potem w Generatory ▾ → Miasto za murami….'),
    ('pola', 'Miasto i pola', 'pola', ('pola_okno', 'OknoPol'),
     'Pola uprawne w zagonach: żyto, żyto z makami i chabrami, orka, ugór, łąki i pastwiska ze stogami. '
     'Udziały upraw ustawisz potem w Generatory ▾ → Pola….'),
    ('pola_gra', 'Miasto i pola', 'pola_gra', ('pola_okno', 'OknoPol'),
     'Pola jak w grze: łąka z dużymi plamami żyta z makami i chabrami, wysoka trawa przy drogach i lesie.'),
    ('jaskinia', 'Podziemia', None, None,
     'Jaskinia z komorami i korytarzami: losowy układ z tego rozmiaru i ziarna, potem poprawki w edytorze '
     'jaskini (rysowanie komór i korytarzy, opis jaskini).'),
    ('krypta', 'Podziemia', None, ('krypta_okno', 'OknoKrypty'),
     'Krypta z salami, kaplicą, ossuarium i korytarzami; moduł z samą kryptą. Może też stać za wejściem '
     'do krypty na mapie pleneru.'),
    ('kanaly', 'Podziemia', None, ('kanaly_okno', 'OknoKanalow'),
     'Kanały jak pod Wyzimą: sieć tuneli z wodą, chodniki, komory, pomieszczenia, zejścia do wody i okna pod '
     'sklepieniem.'),
]
NAZWY = {'jaskinia': 'Jaskinia', 'krypta': 'Krypta', 'kanaly': 'Kanały'}
DOMYSLNA_NAZWA = {'polana': 'Nowa polana', 'wioska': 'Nowa wioska', 'wzgorza': 'Wzgórza', 'dolina': 'Dolina',
                  'bagno': 'Bagno', 'bagna': 'Bagna', 'miasto': 'Miasto', 'pola': 'Pola', 'pola_gra': 'Pola',
                  'jaskinia': 'Jaskinia', 'krypta': 'Krypta', 'kanaly': 'Kanały'}
DOMYSLNY_ROZMIAR = {'bagna': 'sredni', 'pola': 'sredni', 'pola_gra': 'sredni', 'krypta': 'M', 'kanaly': 'M',
                    'jaskinia': 'sredni'}


def nazwa_rodzaju(r):
    rd = next(x for x in RODZAJE if x[0] == r)
    return gen.TYPY[rd[2]] if rd[2] else NAZWY[r]


def klasa_okna(r):
    rd = next(x for x in RODZAJE if x[0] == r)
    if not rd[3]:
        return None
    return getattr(__import__(rd[3][0]), rd[3][1])


def rozmiary(r):
    """[(klucz, opis)] rozmiarów rodzaju"""
    if r == 'jaskinia':
        import jaskinia_gen as jg
        return [(k, v['nazwa']) for k, v in jg.ROZMIARY.items()]
    kl = klasa_okna(r)
    if kl is not None:
        return list(kl.ROZMIARY)
    return [(k, f'{v["nazwa"]} ({2 * v["HALF"]:.0f} m)') for k, v in gen.ROZMIARY.items()]


class NowaMapa:
    def __init__(self, master, utworz_plener, otworz_okno, rodzaj='polana'):
        self.utworz_plener, self.otworz_okno = utworz_plener, otworz_okno
        d = self.d = tk.Toplevel(master, bg=C['bg'])
        wyglad.styl(d)
        d.title('Nowa mapa')
        if master.winfo_viewable():                 # transient do ukrytego okna ukrywa też to okno
            d.transient(master)
        wyglad.rozmiar_okna(d, 1060, 640, 860, 520)
        self._licznik = 0
        self._po = None
        self.zdjecie = None
        self.rodzaj = None
        # ---- lewa kolumna: rodzaje
        lewa = tk.Frame(d, bg=C['panel'])
        lewa.pack(side='left', fill='y')
        self.wiersze = {}
        grupa = None
        for r, g, *_ in RODZAJE:
            if g != grupa:
                grupa = g
                wyglad.naglowek(lewa, g).pack(fill='x', padx=12, pady=(12, 2))
            w = tk.Label(lewa, text=nazwa_rodzaju(r), bg=C['panel'], fg=C['fg'], anchor='w', font=F_TXT,
                         padx=10, pady=3, cursor='hand2')
            w.pack(fill='x', padx=6)
            w.bind('<Button-1>', lambda e, r=r: self.wybierz(r))
            self.wiersze[r] = w
        # ---- prawa kolumna: opis, pola, podgląd
        prawa = tk.Frame(d, bg=C['bg'])
        prawa.pack(side='left', fill='both', expand=True, padx=16, pady=12)
        self.l_tytul = tk.Label(prawa, text='', bg=C['bg'], fg=C['accent'], font=F_DUZY, anchor='w')
        self.l_tytul.pack(fill='x')
        self.l_opis = tk.Label(prawa, text='', bg=C['bg'], fg=C['dim'], font=F_MALY, anchor='w', justify='left',
                               wraplength=PX(720))
        self.l_opis.pack(fill='x', pady=(2, 8))
        srodek = tk.Frame(prawa, bg=C['bg'])
        srodek.pack(fill='both', expand=True)
        self.formularz = tk.Frame(srodek, bg=C['bg'])
        self.formularz.pack(side='left', fill='y', anchor='n')
        self.c = tk.Canvas(srodek, bg=C['plotno'], highlightthickness=0)
        self.c.pack(side='left', fill='both', expand=True, padx=(16, 0))
        self.c.bind('<Configure>', lambda e: self._pokaz())
        dol = tk.Frame(prawa, bg=C['bg'])
        dol.pack(fill='x', pady=(10, 0))
        self.l_stan = tk.Label(dol, text='', bg=C['bg'], fg=C['dim'], font=F_MALY, anchor='w', justify='left')
        self.l_stan.pack(side='left', fill='x', expand=True)
        ttk.Button(dol, text='Anuluj', command=d.destroy).pack(side='right', padx=(6, 0))
        self.b_ok = ttk.Button(dol, text='Utwórz', style='Glowny.TButton', command=self.utworz)
        self.b_ok.pack(side='right')
        self.v_nazwa = tk.StringVar()
        self.v_rozm = tk.StringVar()
        self.v_prop = tk.StringVar(value=gen.PROPORCJE['kwadrat'][0])
        self.v_uksz = tk.StringVar()
        self.v_ziarno = tk.IntVar(value=int(time.time()) % 100000)
        self._nazwa_auto = True
        self._auto_nazwa = None
        self.v_nazwa.trace_add('write', lambda *a: setattr(self, '_nazwa_auto', self.v_nazwa.get() == self._auto_nazwa))
        d.bind('<Return>', lambda e: self.utworz())
        d.bind('<Escape>', lambda e: d.destroy())
        self.wybierz(rodzaj)
        d.grab_set()

    # ------------------------------------------------------------------ wybór rodzaju i pola
    def wybierz(self, r):
        if r == self.rodzaj:
            return
        stary = self.rodzaj
        self.rodzaj = r
        for k, w in self.wiersze.items():
            w.config(bg=C['tile_sel'] if k == r else C['panel'])
        self.l_tytul.config(text=nazwa_rodzaju(r))
        self.l_opis.config(text=next(x for x in RODZAJE if x[0] == r)[4])
        if self._nazwa_auto or not self.v_nazwa.get().strip() or \
                (stary and self.v_nazwa.get() in (DOMYSLNA_NAZWA.get(stary), self._auto_nazwa)):
            import jezyk
            self._auto_nazwa = jezyk.t(DOMYSLNA_NAZWA[r])
            self.v_nazwa.set(self._auto_nazwa)            # nazwa w grze w języku interfejsu
        for w in self.formularz.winfo_children():
            w.destroy()
        f, wiersz = self.formularz, [0]

        def pole(podpis, widget):
            tk.Label(f, text=podpis, bg=C['bg'], fg=C['dim'], font=F_MALY).grid(row=wiersz[0], column=0, sticky='w',
                                                                                 pady=4)
            widget.grid(row=wiersz[0], column=1, sticky='w', padx=(10, 0), pady=4)
            wiersz[0] += 1
        e = ttk.Entry(f, textvariable=self.v_nazwa, width=28)
        pole('Nazwa mapy', e)
        self.rozm = rozmiary(r)
        dom = DOMYSLNY_ROZMIAR.get(r, 'maly')
        self.v_rozm.set(dict(self.rozm).get(dom, self.rozm[0][1]))
        cb = ttk.Combobox(f, textvariable=self.v_rozm, state='readonly', width=26, values=[o for _, o in self.rozm])
        cb.bind('<<ComboboxSelected>>', lambda e: self.zmiana())
        pole('Rozmiar', cb)
        typ = next(x for x in RODZAJE if x[0] == r)[2]
        if typ and typ != 'miasto':
            cbp = ttk.Combobox(f, textvariable=self.v_prop, state='readonly', width=26,
                               values=[v[0] for v in gen.PROPORCJE.values()])
            cbp.bind('<<ComboboxSelected>>', lambda e: self.zmiana())
            pole('Proporcje', cbp)
            self.v_uksz.set(gen.UKSZTALTOWANIE[gen.UKSZT_TYPU.get(typ, 'pofaldowany')]['nazwa'])
            cbu = ttk.Combobox(f, textvariable=self.v_uksz, state='readonly', width=26,
                               values=[v['nazwa'] for v in gen.UKSZTALTOWANIE.values()])
            cbu.bind('<<ComboboxSelected>>', lambda e: self.zmiana())
            pole('Ukształtowanie', cbu)
        rz = tk.Frame(f, bg=C['bg'])
        sp = ttk.Spinbox(rz, from_=1, to=99999, width=8, textvariable=self.v_ziarno, command=self.zmiana)
        sp.pack(side='left')
        sp.bind('<Return>', lambda e: self.zmiana())
        sp.bind('<FocusOut>', lambda e: self.zmiana())
        ttk.Button(rz, text='Losuj', command=self.losuj).pack(side='left', padx=(6, 0))
        pole('Ziarno losowania', rz)
        if typ and typ not in ('bagna', 'miasto', 'pola', 'pola_gra'):
            info = ('Mały ~180 m do chodzenia (dzielnice Wyzimy), Średni ~350 m (Odmęty), Duży ~500 m '
                    '(Podgrodzie). Ukształtowanie (w obszarze gry): płaski ~2 m różnicy, pofałdowany ~5 m, '
                    'pagórkowaty ~12 m, górzysty ~20-30 m. Teren, drogi i las da się potem zmienić pędzlami.')
        elif typ:
            info = 'Mapa otworzy się w głównym oknie; resztę ustawień ma okno rodzaju w Generatory ▾.'
        else:
            info = 'Otworzy się okno tego rodzaju z nową mapą (plan, podgląd, budowa modułu).'
        tk.Label(f, text=info, bg=C['bg'], fg=C['dim'], font=F_MALY, justify='left', anchor='w',
                 wraplength=PX(300)).grid(row=wiersz[0], column=0, columnspan=2, sticky='w', pady=(10, 0))
        e.focus_set()
        self.zmiana()

    def losuj(self):
        self.v_ziarno.set(random.randint(1, 99999))
        self.zmiana()

    def klucz_rozmiaru(self):
        return next((k for k, o in self.rozm if o == self.v_rozm.get()), self.rozm[0][0])

    def ziarno(self):
        try:
            return max(1, int(self.v_ziarno.get()))
        except (tk.TclError, ValueError):
            return 1

    # ------------------------------------------------------------------ podgląd planu (w tle)
    def zmiana(self):
        if self._po:
            self.d.after_cancel(self._po)
        self._po = self.d.after(250, self.przelicz)

    def przelicz(self):
        self._licznik += 1
        nr = self._licznik
        kl = klasa_okna(self.rodzaj)
        typ = next(x for x in RODZAJE if x[0] == self.rodzaj)[2]
        self.zdjecie = None
        if kl is None and not typ:
            self.c.delete('all')
            self.l_stan.config(text='Układ jaskini zobaczysz w edytorze jaskini.')
            return
        z, r = self.ziarno(), self.klucz_rozmiaru()
        P = dict(kl.DOMYSLNE) if kl is not None else {}
        if self.rodzaj == 'pola_gra':
            P['styl'] = 'gra'
        kp = next((k for k, v in gen.PROPORCJE.items() if v[0] == self.v_prop.get()), 'kwadrat')
        ku = next((k for k, v in gen.UKSZTALTOWANIE.items() if v['nazwa'] == self.v_uksz.get()), None)
        self.l_stan.config(text='liczę plan…')
        q = queue.Queue()
        path = os.path.join(tempfile.gettempdir(), f'kreator_nowa_plan_{os.getpid()}_{nr % 2}.png')

        def praca():
            try:
                if kl is not None:                       # plan z okna rodzaju (miasto, pola, bagna, podziemia)
                    inst = kl.__new__(kl)
                    inst.ts = None
                    q.put(kl.plan(inst, z, r, P, path))
                else:                                    # plener: ta sama mapa, którą zrobi generuj (bez trawy)
                    g = gen.KLASY[typ](r, z, kp, ku)
                    g.teren()
                    g.drzewa()
                    if hasattr(g, 'zabudowa'):
                        g.zabudowa()
                    import jezyk
                    g.podglad(path, jezyk.t(gen.TYPY[typ]), [])
                    q.put('')
            except Exception as ex:
                q.put(ex)
        threading.Thread(target=praca, daemon=True).start()

        def odbierz():
            if nr != self._licznik:
                return
            try:
                w = q.get_nowait()
            except queue.Empty:
                self.d.after(100, odbierz)
                return
            except tk.TclError:
                return
            if isinstance(w, Exception):
                self.l_stan.config(text=f'błąd planu: {w}')
                return
            from PIL import Image
            with Image.open(path) as im:
                self.zdjecie = im.copy()
            self.l_stan.config(text='Plan z góry dla tego ziarna; inne ziarno = inny układ.')
            self._pokaz()
        odbierz()

    def _pokaz(self):
        if self.zdjecie is None:
            return
        from PIL import Image, ImageTk
        w, h = max(50, self.c.winfo_width()), max(50, self.c.winfo_height())
        im = self.zdjecie.copy()
        im.thumbnail((w - 12, h - 12), Image.LANCZOS)
        self._tk = ImageTk.PhotoImage(im)
        self.c.delete('all')
        self.c.create_image(w // 2, h // 2, image=self._tk)

    # ------------------------------------------------------------------ utworzenie
    def utworz(self):
        nazwa = self.v_nazwa.get().strip()
        if not nazwa:
            messagebox.showinfo('Nowa mapa', 'Wpisz nazwę mapy.', parent=self.d)
            return
        r, z, kr = self.rodzaj, self.ziarno(), self.klucz_rozmiaru()
        typ = next(x for x in RODZAJE if x[0] == r)[2]
        if typ:                                                   # plener, miasto, pola, bagna
            kp = next(k for k, v in gen.PROPORCJE.items() if v[0] == self.v_prop.get()) if typ != 'miasto' \
                else 'kwadrat'
            ku = next((k for k, v in gen.UKSZTALTOWANIE.items() if v['nazwa'] == self.v_uksz.get()), None)
            self.d.grab_release()
            self.d.destroy()
            self.utworz_plener(nazwa, kr, typ, z, kp, ku)
            return
        if r == 'jaskinia':
            import jaskinia_gen as jg
            self.d.destroy()
            ed = self.otworz_okno('jaskinia', None)
            ed.nowa(nazwa)
            ed.v_rozmiar.set(jg.ROZMIARY[kr]['nazwa'])
            ed.v_ziarno.set(z)
            ed.losuj()
            return
        import okno_generatora as og
        kl = klasa_okna(r)
        inst = kl.__new__(kl)
        ts = og.wolny_tileset(kl.PRZEDROSTEK)
        cfg = kl.nowa_cfg(inst, ts, nazwa, kr)
        cfg[kl.KLUCZ] = {'ziarno': z, 'rozmiar': kr, **kl.DOMYSLNE}
        og.zapisz_mape(ts, cfg)
        self.d.destroy()
        self.otworz_okno(r, ts)


if __name__ == '__main__':
    import jezyk
    root = tk.Tk()
    jezyk.przygotuj(root)
    wyglad.styl(root)
    root.withdraw()
    NowaMapa(root, lambda *a: print('plener', a), lambda r, ts: print('okno', r, ts))
    root.mainloop()
