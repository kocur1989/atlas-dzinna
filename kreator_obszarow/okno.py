# -*- coding: utf-8 -*-
r"""Kreator obszarów — okno „Build Area” (etap 1: teren, drogi, liczniki, budowa; etap 2: budynki, płoty, skały, drzewa).

Projekt = ten sam, który czyta panel Blendera i nowa_mapa.py:
  _eksperyment\mapy\<ts>.json  (DROGI, DRZEWA, ENTRY, STREFY, KREATOR …)
  _obszary\<ts>\<ts>_wysokosci.npy  (wiersz = y od -HALF, kolumna = x, krok STEP m)
Okno otwiera tylko projekty z kreatora (klucz KREATOR) — ręcznie robionych map nie rusza.

Narzędzia (lewy panel, skróty w nawiasach):
  Podnieś (1)  Obniż (2)  Wygładź (3)  Spłaszcz (4: do wysokości z miejsca kliknięcia)
  Płaskowyż (5: do wysokości z pola; Alt+klik pobiera wysokość)  Droga (6)  Gumka (7: droga / budynek / płot /
  skała pod kursorem)  Start gracza (8)  Budynek (9: kółko obraca)  Linia (0: płot, palisada; brama na drodze)
  Kępa drzew (Q)  Skała (W)  Usuń drzewa (E: pędzel)  Woda (R: rzeki, strumienie, jeziora, stawy, rozlewiska)
Droga i linia: klik = punkt, prawy klik / Enter / podwójny klik = koniec, Esc = anuluj. Drzewa na nowej drodze znikają.
Woda (etap 2 wody, woda_edycja.py): rysowanie jak droga (rzeka od źródła w dół); zaznaczona woda ma uchwyty:
żółte punkty (przesuwanie, prawy klik usuwa), białe kwadraty (szerokość w tym miejscu), pomarańczowa kropka
(kierunek rzeki w punkcie, prawy klik = sam), przeciągnięcie rzeki / brzegu wstawia punkt, Shift = cała woda,
Delete usuwa. Koniec rzeki w innej wodzie = wpada do niej ("do"), początek w wodzie = wypływa z niej ("z"):
odpływ / odnoga = zaznacz wodę i kliknij ją jeszcze raz (albo Ctrl+klik), potem dalsze punkty.
Ctrl+Z cofnij, Ctrl+Y ponów, Ctrl+S zapisz, kółko myszy = rozmiar pędzla, [ ] = siła.
Widok: Ctrl+kółko = przybliż / oddal pod kursorem (do 16x), środkowy przycisk (albo Spacja + lewy) = przesuwanie,
strzałki = przesuń, + / - = zoom, Home = cała mapa; okno można powiększać (płótno rośnie razem z nim).
Etap 3: „Otwórz w Blenderze” (blender_kreator.py: teren, drogi, drzewa, strefy, domy / płoty / skały z siatkami gry,
panel N > W1 Kreator > „Zapisz dla kreatora”); okno co 1,5 s patrzy na plik mapy i wysokości i samo wczytuje
zmiany z Blendera (gdy w oknie nic nie czeka na zapis), „Wczytaj z Blendera” robi to na żądanie.
usage: okno.py [tileset]"""
import copy, json, math, os, queue, subprocess, sys, threading, time
import tkinter as tk
from tkinter import ttk, messagebox
try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageTk
except ImportError as _ex:                    # uruchomione dwuklikiem (pythonw): bez tego okno znika bez słowa
    _r = tk.Tk()
    _r.withdraw()
    messagebox.showerror('Atlas Dżinna', f'Brak biblioteki: {_ex.name}\n\nW wierszu poleceń wpisz:\n'
                         'python -m pip install numpy pillow')
    raise SystemExit(1)

HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
sys.path.insert(0, HERE)
import strefy
import sciezki
import generator as gen
import obiekty as ob
import ustawienia_okno as uo
import zasoby_okno as zo
import zasoby_gry
import woda_edycja as we
import jezyk





import wyglad
from wyglad import C, PX                 # wspólny wygląd okien (wyglad.py)
WIDOK = 820                       # px: bok podglądu mapy
NARZEDZIA = [('podnies', 'Podnieś'), ('obniz', 'Obniż'), ('wygladz', 'Wygładź'), ('splaszcz', 'Spłaszcz'),
             ('plaskowyz', 'Płaskowyż'), ('droga', 'Droga'), ('gumka', 'Gumka'), ('wejscie', 'Start gracza'),
             ('budynek', 'Budynek'), ('linia', 'Linia'), ('kepa', 'Kępa drzew'), ('skala', 'Skała'),
             ('usun_drzewa', 'Usuń drzewa'), ('woda', 'Woda')]
KLAWISZE = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0', 'q', 'w', 'e', 'r']
TOL = 7                           # px: trafienie w uchwyt wody
PEDZLE = {'podnies', 'obniz', 'wygladz', 'splaszcz', 'plaskowyz'}
KOLKO = PEDZLE | {'kepa', 'usun_drzewa'}            # narzędzia z kółkiem pędzla pod kursorem
LINIA_KOLOR = {'og04': (105, 75, 45), 'og01': (196, 170, 120), 'og02': (170, 130, 85), 'og03': (215, 200, 160),
               'og05': (185, 150, 100)}
LIMIT_DRZEW = 8000                # SpeedTree: powyżej gra zwalnia (drzewa_speedtree)
LIMIT_TILESETOW = 24              # bez łatki tilesetów (z łatką 64)
COFNIJ_MAX = 40
import drogi as drogi_mod
ETYKIETY_DROG = {k: f'{v[0]} ({v[1]:.0f} m)' for k, v in drogi_mod.STYLE.items()}   # rodzaje dróg malowanych w podłoże
KOLOR_DROG = {'wiejska': (176, 146, 100), 'lesna': (150, 128, 88), 'ziemna': (150, 112, 74), 'bruk': (150, 150, 146),
              'blotnista': (110, 88, 62)}


def wczytaj_projekt(ts):
    p = os.path.join(gen.MAPY, f'{ts}.json')
    with open(p, encoding='utf-8-sig') as fh:
        cfg = json.load(fh)
    H = np.load(os.path.join(gen.OBSZARY, ts, f'{ts}_wysokosci.npy'))
    return cfg, H


def projekty():
    """(tileset, nazwa, rozmiar) projektów z kreatora, najnowsze pierwsze"""
    out = []
    for fn in os.listdir(gen.MAPY):
        if not fn.endswith('.json'):
            continue
        p = os.path.join(gen.MAPY, fn)
        try:
            with open(p, encoding='utf-8-sig') as fh:
                c = json.load(fh)
        except ValueError:
            continue
        ts = c.get('TILESET', fn[:-5])
        if 'KREATOR' in c and os.path.exists(os.path.join(gen.OBSZARY, ts, f'{ts}_wysokosci.npy')):
            out.append((os.path.getmtime(p), ts, c.get('NAME', ts), c['KREATOR'].get('rozmiar', '?')))
    return [x[1:] for x in sorted(out, reverse=True)]


def blender_exe():
    """najnowszy zainstalowany Blender (plik .blend zapisany w 5.0 źle otwiera się w 4.2)"""
    return sciezki.BLENDER                     # ustawienie albo wykryty (sciezki.znajdz_blender)


def djinni_tytul():
    try:
        import drzewa
        t = [x for x in drzewa.djinni_titles() if "d'jinni" in x.lower()]
        return t[0] if t else None
    except Exception:
        return None


class Okno:
    def __init__(self, root, ts=None, po_konfiguracji=False):
        self.root = root
        root.title('Atlas Dżinna')
        root.configure(bg=C['bg'])
        wyglad.styl(root)
        self.cfg = self.H = self.ts = None
        self.widok = int(min(WIDOK, root.winfo_screenheight() - 300))     # niski ekran: mniejszy podgląd
        self.vw = self.vh = self.widok              # rozmiar płótna (px), rośnie z oknem
        self.zoom, self.vc = 1.0, (0.0, 0.0)          # przybliżenie i środek widoku (współrzędne mapy)
        self._pan = None
        self.narzedzie = tk.StringVar(value='podnies')
        self.promien = tk.DoubleVar(value=12.0)
        self.sila = tk.DoubleVar(value=0.35)
        self.wys_cel = tk.DoubleVar(value=2.0)
        self.typ_drogi = tk.StringVar(value=ETYKIETY_DROG['wiejska'])
        self.warstwice = tk.BooleanVar(value=True)
        self.obrot = 0.0
        self.bud_lista = ob.budynki()
        self.bud = next((b for b in self.bud_lista if b['obszar'] in ob.WIEJSKIE and b['rodzaj'] == 'Dom'
                         and b['drzwi']), self.bud_lista[0] if self.bud_lista else None)
        self.linie_kat = ob.linie()
        self.typ_linii = tk.StringVar(value=self.linie_kat[0][1] if self.linie_kat else '')
        self.typ_skaly = tk.StringVar(value=ob.SKALY['ob_caverock07'][0])
        self.miniatury = {}
        self.pokaz_drzewa = tk.BooleanVar(value=True)
        self.woda_tryb = tk.StringVar(value='Rzeka')
        self.woda_szer = tk.DoubleVar(value=6.0)
        self.woda_sel = self.woda_pkt = self.woda_drag = None
        self.woda_wynik = ([], None)
        self._K_cache = {}
        self._woda_ustawiam = False
        self._ostatnie_pole = (None, 0.0)
        self.cofnij, self.ponow = [], []
        self.zmieniony = False
        self.punkty = []                      # rysowana droga (model)
        self.cel_splaszcz = None
        self.ostatni_render = 0.0
        self.render_czeka = False
        self.est_cache, self.est_wynik, self.est_wersja, self.wersja = {}, None, -1, 0
        self.kolejka = queue.Queue()
        self.budowa = None
        self._ui()
        root.protocol('WM_DELETE_WINDOW', self.zamknij)
        root.after(100, self._pompa)
        root.after(1500, self._czuwaj)
        otworz = (lambda: self.otworz(ts)) if ts else self.okno_otworz

        def dalej():                                                      # brak zasobów z gry: najpierw one
            if zasoby_gry.gotowe():
                if zasoby_gry.kroki_do_odswiezenia():
                    self._odswiez_ploty()
                otworz()
            elif po_konfiguracji:                                         # przewodnik już o nie pytał
                otworz()
            else:
                zo.Zasoby(root, po_zakonczeniu=self._po_zasobach)
                otworz()
        if not os.path.isfile(sciezki.PLIK) or uo.wymaga_ustawien():      # pierwsze uruchomienie / brak gry
            root.after(200, lambda: uo.Ustawienia(root, wymagane=uo.wymaga_ustawien(), po_zapisie=dalej))
        else:
            root.after(200, dalej)

    # ------------------------------------------------------------------ interfejs
    def _ui(self):
        r = self.root
        top = tk.Frame(r, bg=C['bg'])
        top.pack(fill='x', padx=8, pady=(8, 4))
        for txt, cmd in (('Nowa mapa…', self.okno_nowa), ('Otwórz…', self.okno_otworz), ('Zapisz (Ctrl+S)', self.zapisz)):
            ttk.Button(top, text=txt, command=cmd).pack(side='left', padx=(0, 6))
        self.b_buduj = ttk.Button(top, text='Zbuduj mapę i moduł', command=self.buduj)
        self.b_buduj.pack(side='left', padx=(12, 6))
        ttk.Button(top, text='Paczka dla innych', command=self.paczka).pack(side='left')
        ttk.Button(top, text='Otwórz w Blenderze', command=self.do_blendera).pack(side='left', padx=(12, 6))
        ttk.Button(top, text='Wczytaj z Blendera', command=lambda: self.z_dysku(reczne=True)).pack(side='left')
        ttk.Button(top, text='Ustawienia…', command=lambda: uo.Ustawienia(self.root, restart=self.uruchom_ponownie)
                   ).pack(side='left', padx=(12, 0))
        ttk.Button(top, text='Zasoby z gry…', command=lambda: zo.Zasoby(self.root, po_zakonczeniu=self._po_zasobach)
                   ).pack(side='left', padx=(6, 0))
        ttk.Button(top, text='Biblioteka…', command=self.okno_biblioteki).pack(side='left', padx=(6, 0))
        gm = ttk.Menubutton(top, text='Generatory ▾')     # okna generatorów (okno_generatora.py, OKNA_PLAN.md)
        menu = wyglad.menu(gm)
        for poz in (('Miasto za murami…', self.okno_miasta), ('Pola…', self.okno_pol),
                    ('Bagna…', self.okno_bagien), None, ('Jaskinia…', self.okno_jaskini),
                    ('Krypta…', self.okno_krypty), ('Kanały…', self.okno_kanalow)):
            if poz is None:
                menu.add_separator()
            else:
                menu.add_command(label=poz[0], command=poz[1])
        gm['menu'] = menu
        gm.pack(side='left', padx=(6, 0))
        ttk.Button(top, text='O programie', command=self.o_programie).pack(side='left', padx=(12, 0))
        info = tk.Frame(r, bg=C['bg'])                    # nazwa mapy we własnym wierszu: długie napisy przycisków
        info.pack(fill='x', padx=8, pady=(0, 4))          # (EN/RU, większy tekst) jej nie ucinają
        self.l_tytul = tk.Label(info, text='', bg=C['bg'], fg=C['accent'], font=('Segoe UI', 11, 'bold'), anchor='w')
        self.l_tytul.pack(side='left')

        body = tk.Frame(r, bg=C['bg'])
        body.pack(fill='both', expand=True, padx=8)
        left = tk.Frame(body, bg=C['panel'], width=PX(250))
        left.pack(side='left', fill='y')
        left.pack_propagate(False)
        lab = lambda t: tk.Label(left, text=t, bg=C['panel'], fg=C['dim'], anchor='w', justify='left',
                                 wraplength=PX(230)).pack(fill='x', padx=10, pady=(8, 2))
        lab('Narzędzie')
        siatka = tk.Frame(left, bg=C['panel'])
        siatka.pack(fill='x', padx=10)
        for i, (k, t) in enumerate(NARZEDZIA):
            b = tk.Radiobutton(siatka, text=f'{KLAWISZE[i].upper()}  {t}', value=k, variable=self.narzedzie,
                               indicatoron=False, bg=C['tile'], fg=C['fg'], selectcolor=C['tile_sel'],
                               activebackground=C['tile_sel'], activeforeground=C['fg'], relief='flat', anchor='w',
                               padx=6, pady=2, command=self._zmiana_narzedzia)
            b.grid(row=i // 2, column=i % 2, sticky='we', padx=1, pady=1)
        siatka.columnconfigure(0, weight=1)
        siatka.columnconfigure(1, weight=1)
        self.opcje = tk.Frame(left, bg=C['panel'])
        self.opcje.pack(fill='x')

        def ramka():
            return tk.Frame(self.opcje, bg=C['panel'])

        def lab2(f, t):
            tk.Label(f, text=t, bg=C['panel'], fg=C['dim'], anchor='w', justify='left', wraplength=PX(230)).pack(
                fill='x', padx=10, pady=(6, 1))
        self.f_rozmiar = f = ramka()
        lab2(f, 'Pędzel: rozmiar (m) — kółko myszy')
        ttk.Scale(f, from_=2, to=80, variable=self.promien, orient='horizontal').pack(fill='x', padx=10)
        self.l_promien = tk.Label(f, bg=C['panel'], fg=C['fg'], anchor='w')
        self.l_promien.pack(fill='x', padx=10)
        self.f_sila = f = ramka()
        lab2(f, 'Pędzel: siła — klawisze [ ]')
        ttk.Scale(f, from_=0.05, to=1.0, variable=self.sila, orient='horizontal').pack(fill='x', padx=10)
        self.l_sila = tk.Label(f, bg=C['panel'], fg=C['fg'], anchor='w')
        self.l_sila.pack(fill='x', padx=10)
        self.f_plaskowyz = f = ramka()
        lab2(f, 'Płaskowyż: wysokość (m)')
        tk.Spinbox(f, from_=-20, to=200, increment=0.5, textvariable=self.wys_cel, width=8, bg=C['tile'],
                   fg=C['fg'], buttonbackground=C['tile'], insertbackground=C['fg'], relief='flat').pack(anchor='w', padx=10)
        self.f_droga = f = ramka()
        lab2(f, 'Droga: rodzaj')
        ttk.Combobox(f, textvariable=self.typ_drogi, state='readonly', width=30,
                     values=list(ETYKIETY_DROG.values())).pack(anchor='w', padx=10)
        self.f_budynek = f = ramka()
        lab2(f, 'Budynek (kółko myszy obraca, Shift = co 5°)')
        self.l_mini = tk.Label(f, bg=C['panel'])
        self.l_mini.pack(anchor='w', padx=10)
        self.l_bud = tk.Label(f, bg=C['panel'], fg=C['fg'], anchor='w', justify='left', wraplength=PX(230))
        self.l_bud.pack(fill='x', padx=10)
        ttk.Button(f, text='Wybierz budynek…', command=self.okno_budynki).pack(anchor='w', padx=10, pady=(4, 0))
        self.f_linia = f = ramka()
        lab2(f, 'Linia: rodzaj (z modeli gry)')
        self.cb_linii = ttk.Combobox(f, textvariable=self.typ_linii, state='readonly', width=24,
                                     values=[n for _, n, _, _ in self.linie_kat])
        self.cb_linii.pack(anchor='w', padx=10)
        self.f_skala = f = ramka()
        lab2(f, 'Skała: rodzaj')
        ttk.Combobox(f, textvariable=self.typ_skaly, state='readonly', width=24,
                     values=[v[0] for v in ob.SKALY.values()]).pack(anchor='w', padx=10)
        self.f_woda = f = ramka()
        spin = lambda f_, v, a, b, inc: tk.Spinbox(f_, from_=a, to=b, increment=inc, textvariable=v, width=6,
                                                   bg=C['tile'], fg=C['fg'], buttonbackground=C['tile'],
                                                   insertbackground=C['fg'], relief='flat')
        r1 = tk.Frame(f, bg=C['panel'])
        r1.pack(fill='x', padx=10, pady=(6, 0))
        tk.Label(r1, text='Rysuj', bg=C['panel'], fg=C['dim']).pack(side='left')
        ttk.Combobox(r1, textvariable=self.woda_tryb, state='readonly', width=11,
                     values=list(we.DOMYSLNE)).pack(side='left', padx=(6, 6))
        self.s_woda_szer = spin(r1, self.woda_szer, 0.8, 60, 0.5)
        self.s_woda_szer.pack(side='left')
        self.l_woda_szer = tk.Label(r1, text='m', bg=C['panel'], fg=C['dim'])
        self.l_woda_szer.pack(side='left', padx=(2, 0))
        self.woda_tryb.trace_add('write', lambda *a: self._woda_tryb())
        self.l_woda_sel = tk.Label(f, text='', bg=C['panel'], fg=C['accent'], anchor='w', justify='left',
                                   wraplength=PX(230), font=('Segoe UI', 9, 'bold'))
        self.l_woda_sel.pack(fill='x', padx=10, pady=(8, 0))
        self.f_woda_rz = g = tk.Frame(f, bg=C['panel'])
        self.wv_nurt, self.wv_gleb, self.wv_szer = tk.StringVar(), tk.DoubleVar(), tk.DoubleVar()
        for i, (t, w) in enumerate((('Nurt', ttk.Combobox(g, textvariable=self.wv_nurt, state='readonly', width=8,
                                                          values=['szybki', 'wolny'])),
                                    ('Głębokość (m)', spin(g, self.wv_gleb, 0.1, 6, 0.05)),
                                    ('Szerokość w punkcie (m)', spin(g, self.wv_szer, 0.8, 60, 0.5)))):
            tk.Label(g, text=t, bg=C['panel'], fg=C['dim']).grid(row=i, column=0, sticky='w', pady=1)
            w.grid(row=i, column=1, sticky='w', padx=(6, 0), pady=1)
        g.columnconfigure(1, weight=1)
        b = tk.Frame(g, bg=C['panel'])
        b.grid(row=3, column=0, columnspan=2, sticky='w', pady=(3, 0))
        ttk.Button(b, text='Ta szerokość wszędzie', command=self._woda_szer_wszedzie).pack(side='left')
        ttk.Button(b, text='Odwróć', command=self._woda_odwroc).pack(side='left', padx=(4, 0))
        self.f_woda_zb = g = tk.Frame(f, bg=C['panel'])
        self.wv_rodzaj, self.wv_zgleb = tk.StringVar(), tk.DoubleVar()
        for i, (t, w) in enumerate((('Rodzaj', ttk.Combobox(g, textvariable=self.wv_rodzaj, state='readonly', width=11,
                                                            values=list(we.NAZWY_ZB.values()))),
                                    ('Głębokość (m)', spin(g, self.wv_zgleb, 0.1, 8, 0.05)))):
            tk.Label(g, text=t, bg=C['panel'], fg=C['dim']).grid(row=i, column=0, sticky='w', pady=1)
            w.grid(row=i, column=1, sticky='w', padx=(6, 0), pady=1)
        for v, k in ((self.wv_nurt, 'nurt'), (self.wv_gleb, 'glebokosc'), (self.wv_szer, 'szer'),
                     (self.wv_rodzaj, 'rodzaj'), (self.wv_zgleb, 'zglebokosc')):
            v.trace_add('write', lambda *a, k=k: self._woda_pole(k))
        self.b_woda_usun = ttk.Button(f, text='Usuń zaznaczoną (Delete)', command=self.woda_usun)
        self.b_woda_usun.pack(anchor='w', padx=10, pady=(6, 0))
        ttk.Button(f, text='Wygląd wody… (kolor, fale, odbicia)', command=self.woda_wyglad).pack(anchor='w', padx=10,
                                                                                               pady=(4, 0))
        self.l_woda_stan = tk.Label(f, text='', bg=C['panel'], fg=C['fg'], anchor='nw', justify='left',
                                    wraplength=PX(230), font=('Consolas', 8))
        self.l_woda_stan.pack(fill='x', padx=10, pady=(6, 0))
        self._pokaz_budynek()
        lab('Widok')
        ttk.Checkbutton(left, text='Warstwice co 2 m', variable=self.warstwice, command=self.render).pack(anchor='w', padx=10)
        ttk.Checkbutton(left, text='Drzewa', variable=self.pokaz_drzewa, command=self.render).pack(anchor='w', padx=10)
        lab('Limity gry')
        self.l_limity = tk.Label(left, bg=C['panel'], fg=C['fg'], anchor='nw', justify='left', font=('Consolas', 9))
        self.l_limity.pack(fill='x', padx=10)
        self.l_pomoc = tk.Label(left, bg=C['panel'], fg=C['dim'], anchor='nw', justify='left', wraplength=PX(230))
        self.l_pomoc.pack(fill='x', padx=10, pady=(8, 0))
        # błąd D'jinni: zapis modułu wycina .oct (kolizja) i .wob (nawigacja) — stan modułu tej mapy i naprawa
        lab("Moduł po D'jinni")
        self.l_djinni = tk.Label(left, bg=C['panel'], fg=C['dim'], anchor='nw', justify='left', wraplength=PX(230))
        self.l_djinni.pack(fill='x', padx=10)
        ttk.Button(left, text="Napraw moduł po D'jinni…", command=self.napraw_po_djinni).pack(fill='x', padx=10,
                                                                                         pady=(4, 0))
        self._djinni_czas = 0.0

        self.cv = tk.Canvas(body, width=self.widok, height=self.widok, bg='#111', highlightthickness=0, cursor='crosshair')
        self.cv.pack(side='left', padx=(8, 0), fill='both', expand=True)
        self.img_id = self.cv.create_image(0, 0, anchor='nw')
        self.kursor_id = self.cv.create_oval(0, 0, 0, 0, outline='#ffffff', width=1)
        self.szkic_id = self.cv.create_line(0, 0, 0, 0, fill='#ffd27f', width=2, dash=(6, 3), state='hidden')

        bot = tk.Frame(r, bg=C['bg'])
        bot.pack(fill='x', padx=8, pady=(4, 8))
        self.l_stan = tk.Label(bot, text='', bg=C['bg'], fg=C['dim'], anchor='w', font=('Consolas', 9))
        self.l_stan.pack(fill='x')
        self.log = tk.Text(bot, height=6, bg=C['panel'], fg=C['fg'], relief='flat', font=('Consolas', 9),
                           insertbackground=C['fg'], state='disabled')
        self.log.pack(fill='x', pady=(4, 0))

        cv = self.cv
        cv.bind('<Motion>', self.ruch)
        cv.bind('<ButtonPress-1>', self.klik)
        cv.bind('<B1-Motion>', self.ciagnij)
        cv.bind('<ButtonRelease-1>', self.puszczony)
        cv.bind('<Double-Button-1>', lambda e: self.koniec_drogi())
        cv.bind('<Button-3>', self.prawy)
        cv.bind('<Shift-MouseWheel>', lambda e: self.kolko(e, drobno=True))
        cv.bind('<MouseWheel>', self.kolko)
        cv.bind('<Control-MouseWheel>', lambda e: self.przybliz(1.25 if e.delta > 0 else 1 / 1.25, e.x, e.y))
        cv.bind('<ButtonPress-2>', self._pan_start)
        cv.bind('<B2-Motion>', self._pan_ruch)
        cv.bind('<ButtonRelease-2>', lambda e: self._pan_koniec())
        cv.bind('<Configure>', self._rozmiar_plotna)
        r.bind('<FocusIn>', lambda e: self._stan_djinni(), add='+')   # powrót z D'jinni: stan modułu od nowa
        r.bind('<KeyPress-space>', lambda e: pole(e) or self._spacja(True))
        r.bind('<KeyRelease-space>', lambda e: self._spacja(False))
        r.bind('<plus>', lambda e: pole(e) or self.przybliz(1.25))
        r.bind('<equal>', lambda e: pole(e) or self.przybliz(1.25))
        r.bind('<minus>', lambda e: pole(e) or self.przybliz(1 / 1.25))
        r.bind('<KP_Add>', lambda e: pole(e) or self.przybliz(1.25))
        r.bind('<KP_Subtract>', lambda e: pole(e) or self.przybliz(1 / 1.25))
        r.bind('<Home>', lambda e: pole(e) or self.caly_widok())
        for kl, (dx, dy) in (('<Left>', (-1, 0)), ('<Right>', (1, 0)), ('<Up>', (0, 1)), ('<Down>', (0, -1))):
            r.bind(kl, lambda e, dx=dx, dy=dy: pole(e) or self.przesun(dx * 0.2, dy * 0.2))
        cv.bind('<Leave>', lambda e: cv.coords(self.kursor_id, 0, 0, 0, 0))
        r.bind('<Control-z>', lambda e: self.undo())
        r.bind('<Control-y>', lambda e: self.redo())
        r.bind('<Control-s>', lambda e: self.zapisz())
        pole = lambda e: isinstance(e.widget, (tk.Entry, tk.Spinbox, ttk.Entry, ttk.Combobox))   # pisanie w polu
        r.bind('<Return>', lambda e: pole(e) or self.koniec_drogi())
        r.bind('<Escape>', lambda e: self.esc())
        r.bind('<Delete>', lambda e: pole(e) or self.narzedzie.get() != 'woda' or self.woda_usun())
        r.bind('<bracketleft>', lambda e: pole(e) or self.sila.set(max(0.05, self.sila.get() - 0.05)))
        r.bind('<bracketright>', lambda e: pole(e) or self.sila.set(min(1.0, self.sila.get() + 0.05)))
        for i, (k, _) in enumerate(NARZEDZIA):
            r.bind(KLAWISZE[i], lambda e, k=k: pole(e) or (self.narzedzie.set(k), self._zmiana_narzedzia()))
        self.promien.trace_add('write', lambda *a: self._etykiety())
        self.sila.trace_add('write', lambda *a: self._etykiety())
        self._zmiana_narzedzia()

    def _etykiety(self):
        self.l_promien.config(text=f'{self.promien.get():.0f} m')
        self.l_sila.config(text=f'{self.sila.get():.2f}')

    def _zmiana_narzedzia(self):
        n = self.narzedzie.get()
        pomoc = {
            'podnies': 'Trzymaj lewy przycisk i maluj: teren rośnie.',
            'obniz': 'Trzymaj lewy przycisk i maluj: teren opada.',
            'wygladz': 'Wygładza nierówności pod pędzlem.',
            'splaszcz': 'Spłaszcza do wysokości miejsca, w którym zaczniesz malować.',
            'plaskowyz': 'Ustawia teren na wysokość z pola po lewej. Alt+klik pobiera wysokość z mapy.',
            'droga': 'Klik = punkt. Prawy klik / Enter kończy, Esc anuluje. Droga do brzegu = wyjście.',
            'gumka': 'Kliknij drogę, budynek, płot albo skałę, żeby usunąć (Ctrl+Z przywraca).',
            'wejscie': 'Kliknij miejsce, w którym Geralt zaczyna na tej mapie.',
            'budynek': 'Klik stawia budynek (teren pod nim się wyrówna, drzewa znikną). Kółko obraca.',
            'linia': 'Klik = punkt płotu. Prawy klik / Enter kończy. Na drogach zostaje przerwa (brama).',
            'kepa': 'Klik sadzi kępę drzew w promieniu pędzla (omija drogi i budynki).',
            'skala': 'Klik stawia skałę (losowy obrót i wielkość).',
            'usun_drzewa': 'Maluj, żeby usunąć drzewa pod pędzlem.',
            'woda': 'Klikaj punkty (rzekę od źródła w dół), prawy klik / Enter kończy. Koniec w innej wodzie = '
                    'wpada do niej. Odpływ: zaznacz wodę i kliknij ją jeszcze raz. Zaznaczona woda: żółte punkty '
                    'przesuwasz (prawy klik usuwa), białe = szerokość, pomarańczowa = kierunek (prawy klik: sam). '
                    'Przeciągnij rzekę / brzeg = nowy punkt, Shift = cała woda.',
        }[n]
        self.l_pomoc.config(text=pomoc)
        if n not in ('droga', 'linia') or getattr(self, '_poprzednie', None) == 'woda':
            self.anuluj_droge()
        self._poprzednie = n
        for f in self.opcje.winfo_children():
            f.pack_forget()
        pedzel = [self.f_rozmiar, self.f_sila]
        pokaz = {'podnies': pedzel, 'obniz': pedzel, 'wygladz': pedzel, 'splaszcz': pedzel,
                 'plaskowyz': pedzel + [self.f_plaskowyz], 'droga': [self.f_droga],
                 'budynek': [self.f_budynek], 'linia': [self.f_linia], 'kepa': [self.f_rozmiar],
                 'skala': [self.f_skala], 'usun_drzewa': [self.f_rozmiar], 'woda': [self.f_woda]}.get(n, [])
        for f in pokaz:
            f.pack(fill='x')
        self.cv.delete('podglad')
        self._etykiety()
        self.woda_drag = None
        self._woda_panel()
        self._rysuj_uchwyty()

    def woda_wyglad(self):
        """suwaki tafli (woda_suwaki.py, osobne okno): kolor, fale, błyski, odbicie; zapis do gotowego modułu w kilka
        sekund albo przebudowa. Mapa musi być zapisana i mieć moduł (lista w oknie suwaków = mapy z wodą i MODUL)."""
        if not self.cfg or not self.cfg.get('WODA'):
            messagebox.showinfo('Wygląd wody', 'Ta mapa nie ma wody. Narysuj rzekę albo jezioro narzędziem Woda.')
            return
        if self.zmieniony and not self.zapisz():
            return
        import uruchom
        subprocess.Popen(uruchom.polecenie('woda_suwaki.py', self.ts), cwd=EKS, env=uruchom.srodowisko(),
                         creationflags=uruchom.BEZ_OKNA)

    def o_programie(self):
        import o_programie
        o_programie.OProgramie(self.root)

    def uruchom_ponownie(self):
        """po zmianie języka / rozmiaru tekstu w Ustawieniach: nowy proces kreatora z tą samą mapą"""
        if not messagebox.askyesno('Atlas Dżinna', 'Zmiana języka i rozmiaru tekstu zadziała po ponownym '
                                   'uruchomieniu.\nUruchomić kreator ponownie teraz?'):
            return
        if self.budowa and self.budowa.poll() is None:
            messagebox.showinfo('Atlas Dżinna', 'Trwa budowa. Uruchom kreator ponownie, gdy się skończy.')
            return
        if not self._czy_zapisac():
            return
        import uruchom
        cmd = [sys.executable] if uruchom.ZAMROZONY else [sys.executable, os.path.join(EKS, 'kreator.py')]
        if self.ts:
            cmd.append(self.ts)
        subprocess.Popen(cmd, cwd=EKS)
        self.root.destroy()

    def okno_jaskini(self):
        """edytor jaskini (jaskinia_okno.py): rysowanie komór i korytarzy, osobne okno"""
        import jaskinia_okno
        jaskinia_okno.EdytorJaskini(self.root)

    def okno_bagien(self):
        """bagna jak Las na Bagnach (bagna_okno.py): ziarno, suwaki, plan, podgląd 3D, budowa modułu; osobne okno"""
        import bagna_okno
        bagna_okno.OknoBagien(self.root, glowne=self)

    def okno_krypty(self):
        """krypta z generatora (krypta_okno.py): rozmiar, ziarno, plan, podgląd, budowa modułu; osobne okno"""
        import krypta_okno
        krypta_okno.OknoKrypty(self.root, glowne=self)

    def okno_kanalow(self):
        """sieć kanałów (kanaly_okno.py): rozmiar, ziarno, łuki, plan, podgląd z wnętrza, budowa modułu"""
        import kanaly_okno
        kanaly_okno.OknoKanalow(self.root, glowne=self)

    def okno_miasta(self):
        """miasto za murami (miasto_okno.py): wielkość, bramy, ulica podmurna, kamienice; mapa od nowa"""
        import miasto_okno
        miasto_okno.OknoMiasta(self.root, glowne=self)

    # ------------------------------------------------------------------ błąd D'jinni: zapis wycina .oct i .wob
    def _stan_djinni(self, wymus=False):
        """stan modułu otwartej mapy (sam spis zasobów, ułamek sekundy); przy powrocie do okna najwyżej co 2 s"""
        if not wymus and time.time() - self._djinni_czas < 2.0:
            return
        self._djinni_czas = time.time()
        import napraw_modul as nm
        m = (self.cfg or {}).get('MODUL')
        p = os.path.join(sciezki.MODULY, f'{m}.adv') if m else None
        if not self.cfg:
            self.l_djinni.config(text='')
            return
        if not p or not os.path.isfile(p):
            self.l_djinni.config(text='Moduł tej mapy nie jest jeszcze zbudowany.', fg=C['dim'])
            return
        try:
            s = nm.stan(p)
        except Exception as ex:
            self.l_djinni.config(text=f'Nie da się sprawdzić modułu: {ex}', fg=C['dim'])
            return
        if s['zepsuty']:
            self.l_djinni.config(text=f"Moduł {m} ZEPSUTY przez zapis w D'jinni: nie ma w nim kolizji i nawigacji. "
                                      'Napraw go przyciskiem niżej.', fg=C['bad'])
        else:
            self.l_djinni.config(text=f'Moduł {m} w porządku: kolizja i nawigacja są w środku.', fg=C['ok'])

    def po_starcie(self):
        """po pokazaniu okna (po ekranie startowym): moduły zepsute przez D'jinni -> wyraźne ostrzeżenie"""
        self.root.after(700, self._sprawdz_djinni_start)

    def _sprawdz_djinni_start(self):
        import napraw_modul as nm
        try:
            zepsute = nm.zepsute_kreatora()
        except Exception:
            zepsute = []
        if zepsute:
            self.napraw_po_djinni(zepsute)

    def napraw_po_djinni(self, zepsute=None):
        """D'jinni ma błąd: przy zapisie modułu zamienia .oct (kolizja) i .wob (nawigacja) w puste wpisy. Na czystej
        grze taki obszar wyrzuca do pulpitu. Naprawa: napraw_modul (pliki z Data\\Meshes z powrotem do modułu,
        kopia <moduł>.adv.przed_naprawa)."""
        import napraw_modul as nm
        import okno_generatora as og
        if zepsute is None:
            zepsute = nm.zepsute_kreatora()
        if not zepsute:
            messagebox.showinfo("Moduł po D'jinni", 'Wszystkie moduły z map kreatora są w porządku: kolizja (.oct) '
                                'i nawigacja (.wob) są w środku.\n\nPamiętaj: po każdym zapisie modułu w D\'jinni '
                                'sprawdź to jeszcze raz.')
            self._stan_djinni(True)
            return
        lista = '\n'.join(f'  • {m}  ({nazwa})' for ts, nazwa, m, p, s in zepsute)
        if not messagebox.askyesno(
                "Błąd D'jinni: moduł bez kolizji i nawigacji",
                f"D'jinni ma błąd: przy zapisie modułu wycina z niego dwa pliki obszaru — kolizję (.oct) i nawigację "
                f"(.wob). To błąd D'jinni, nie kreatora, i nie da się go wyłączyć.\n\nTe moduły zapisano w D'jinni "
                f"i są uszkodzone:\n{lista}\n\nU Ciebie mogą działać (gdy restype.ini ma dopisaną linię), ale "
                f"u innych graczy gra wyjdzie do pulpitu przy wczytywaniu obszaru.\n\nPilnuj tego: po KAŻDYM "
                f"zapisie w D'jinni zamknij moduł (Close Module) i kliknij w kreatorze „Napraw moduł po D'jinni”. "
                f"Zawsze przed wysłaniem modułu komuś.\n\nNaprawić teraz? (kopia każdego modułu zostanie obok: "
                f".adv.przed_naprawa)", icon='warning'):
            self._stan_djinni(True)
            return
        ok, pominiete = [], []
        for ts, nazwa, m, p, s in zepsute:
            if og.modul_otwarty(m):
                pominiete.append(m)
                continue
            try:
                nm.napraw(p, kopia=True)
                ok.append(m)
                self.loguj(f"naprawiony moduł {m}: kolizja i nawigacja z powrotem w środku")
            except Exception as ex:
                pominiete.append(m)
                self.loguj(f'nie udało się naprawić {m}: {ex}')
        wynik = jezyk.t(f'Naprawione: {", ".join(ok)}.' if ok else 'Nic nie naprawiono.')   # części osobno:
        if pominiete:                                                                    # sklejone nie trafią w klucz
            wynik += '\n\n' + jezyk.t(f"Pominięte (moduł otwarty w D'jinni albo błąd): {', '.join(pominiete)}. "
                                      "Zamknij moduł w D'jinni (Close Module) i kliknij „Napraw moduł po D'jinni” "
                                      "jeszcze raz.")
        messagebox.showinfo("Moduł po D'jinni", wynik)
        self._stan_djinni(True)

    def okno_pol(self):
        """pola (pola_okno.py): styl, udziały zasiewu, łąki, szerokość zagonów; mapa od nowa"""
        import pola_okno
        pola_okno.OknoPol(self.root, glowne=self)

    def okno_biblioteki(self):
        """mapa jako lokacja w D'jinni (Add New Area > Locations > ZL_…): biblioteka_okno.py"""
        import biblioteka_okno
        ts = self.ts if self.cfg else None
        biblioteka_okno.Biblioteka(self.root, ts, self.cfg.get('NAME') if self.cfg else None,
                                   przed_zapisem=lambda: (not self.zmieniony) or self.zapisz())

    def _odswiez_ploty(self):
        """nowa wersja modułów płotów / bramy: tylko krok 'ploty' zasobów z gry, w tle"""
        kroki = zasoby_gry.kroki_do_odswiezenia()
        self.loguj('zasoby z gry: nowa wersja (' + ', '.join(kroki) + '), przygotowuję w tle…')

        def praca():
            try:
                ok, msg = zasoby_gry.przygotuj(kroki, log=lambda l: None)
            except Exception as ex:
                ok, msg = False, str(ex)
            self.kolejka.put(('log', 'zasoby z gry (' + ', '.join(kroki) + '): ' + ('gotowe' if ok else 'BŁĄD: ' + msg)))
            if ok:
                self.root.after(0, lambda: self._po_zasobach(True))
        threading.Thread(target=praca, daemon=True).start()

    def _po_zasobach(self, ok):
        """po „Zasoby z gry”: katalog budynków i płotów od nowa (bez restartu okna)"""
        if not ok:
            return
        ob._obrysy.clear()
        self.bud_lista = ob.budynki()
        self.bud = next((b for b in self.bud_lista if b['obszar'] in ob.WIEJSKIE and b['rodzaj'] == 'Dom'
                         and b['drzwi']), self.bud_lista[0] if self.bud_lista else None)
        self.linie_kat = ob.linie()
        self.cb_linii.config(values=[n for _, n, _, _ in self.linie_kat])
        if self.linie_kat and not self.typ_linii.get():
            self.typ_linii.set(self.linie_kat[0][1])
        self.miniatury = {}
        self._pokaz_budynek()
        if self.cfg:
            self.render()
        self.loguj(f'zasoby z gry: {len(self.bud_lista)} budynków, {len(self.linie_kat)} rodzajów płotów')

    def loguj(self, t):
        self.log.config(state='normal')
        self.log.insert('end', '\n'.join(jezyk.t(l) for l in t.rstrip().split('\n')) + '\n')   # Text omija nakładkę
        self.log.see('end')
        self.log.config(state='disabled')

    # ------------------------------------------------------------------ projekt
    def otworz(self, ts):
        try:
            cfg, H = wczytaj_projekt(ts)
        except (OSError, ValueError) as ex:
            messagebox.showerror('Atlas Dżinna', f'Nie da się otworzyć {ts}:\n{ex}')
            return
        if ts != self.ts:
            self.woda_sel = self.woda_pkt = None
        self.woda_drag = None
        self._K_cache = {}
        self.anuluj_droge()
        self.ts, self.cfg, self.H = ts, cfg, H.astype(np.float64)
        cfg.setdefault('OBIEKTY', [])
        cfg.setdefault('KREATOR', {}).setdefault('linie', [])
        self.half, self.step = float(cfg['HALF']), float(cfg['STEP'])
        self.n = H.shape[0]
        self.zoom, self.vc = 1.0, (0.0, 0.0)
        self._ustaw_skale()
        if cfg['KREATOR'].get('linie'):           # płoty / palisady według aktualnych modułów i bram (jak budowa)
            ob.przelicz_linie(cfg, self.hs)
        obrys = (cfg.get('KREATOR') or {}).get('obszar_gry')
        c = np.linspace(-self.half, self.half, self.n)
        X, Y = np.meshgrid(c, c)
        self.X, self.Y = X, Y
        if obrys:
            wewn = strefy.in_poly(X, Y, obrys)
            self.las = gen.smooth(0, 6, strefy.distance(wewn, self.step, 40))
        else:
            self.las = np.zeros_like(H)
        self.cofnij, self.ponow = [], []
        self.zmieniony = False
        self.est_cache, self.est_wynik = {}, None
        self.wersja += 1
        self._tytul()
        self._mtimes = self._czasy()
        self._ostrzezono = False
        self.loguj(f'otwarto {cfg.get("NAME", ts)} ({ts}), mapa {2 * self.half:.0f} m, krok {self.step:g} m')
        self.render()
        self._stan_djinni(True)
        self._licz_pozniej()
        self.woda_wynik = ([], None)
        self._woda_panel()
        self._woda_sprawdz_pozniej()

    def _tytul(self):
        if not self.cfg:
            return
        k = self.cfg.get('KREATOR', {})
        t = f'{self.cfg.get("NAME", self.ts)} · {gen.ROZMIARY.get(k.get("rozmiar"), {}).get("nazwa", "")} ' \
            f'{2 * self.half:.0f} m · {self.ts} · moduł {self.cfg.get("MODUL", "")}'
        self.l_tytul.config(text=t + (' *' if self.zmieniony else ''))
        self.root.title(f'Atlas Dżinna — {self.cfg.get("NAME", self.ts)}' + (' *' if self.zmieniony else ''))

    def zapisz(self):
        if not self.cfg:
            return False
        out = os.path.join(gen.OBSZARY, self.ts)
        np.save(os.path.join(out, f'{self.ts}_wysokosci.npy'), self.H)
        p = os.path.join(gen.MAPY, f'{self.ts}.json')
        with open(p, encoding='utf-8-sig') as fh:
            na_dysku = json.load(fh)
        ob.ustaw_klucze(self.cfg)
        for k in ('DROGI', 'DRZEWA', 'ENTRY', 'OBIEKTY', 'KREATOR', 'BLOKADY_OKRAGLE', 'TILE'):   # reszta pliku zostaje
            na_dysku[k] = self.cfg[k]
        if self.cfg.get('WODA') and (we.lista(self.cfg['WODA']) or self.cfg['WODA'].get('bagno')):
            w_dysk = na_dysku.get('WODA')
            w_dysk = json.loads(w_dysk) if isinstance(w_dysk, str) else (w_dysk or {})
            for k in ('wyglad', 'przejrzystosc'):            # z okna „Wygląd wody” (woda_suwaki): okno ich nie zmienia
                if k in w_dysk and isinstance(self.cfg['WODA'], dict):
                    self.cfg['WODA'][k] = w_dysk[k]
            na_dysku['WODA'] = self.cfg['WODA']
        else:                                                    # cała woda usunięta w oknie
            na_dysku.pop('WODA', None)
        for k in ('OBRYSY_Z_OBIEKTOW', 'PO_MODULE'):
            if k in self.cfg:
                na_dysku[k] = self.cfg[k]
        tmp = p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(na_dysku, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
        self.cfg = na_dysku
        self.zmieniony = False
        self._mtimes = self._czasy()
        self._tytul()
        self.loguj(f'zapisano mapy\\{self.ts}.json + _obszary\\{self.ts}\\{self.ts}_wysokosci.npy')
        return True

    # ------------------------------------------------------------------ Blender (etap 3)
    def _pliki(self):
        return (os.path.join(gen.MAPY, f'{self.ts}.json'),
                os.path.join(gen.OBSZARY, self.ts, f'{self.ts}_wysokosci.npy'))

    def _czasy(self):
        return tuple(os.path.getmtime(p) if os.path.exists(p) else 0 for p in self._pliki())

    def _czuwaj(self):
        """zmiana pliku mapy / wysokości z zewnątrz (Blender „Zapisz dla kreatora”) -> wczytaj"""
        try:
            if self.cfg and self._czasy() != self._mtimes:
                time.sleep(0.3)                                 # zapis z Blendera mógł jeszcze trwać
                if not self.zmieniony:
                    self.z_dysku()
                elif not self._ostrzezono:
                    self._ostrzezono = True
                    self.loguj('UWAGA: plik mapy zmienił się z zewnątrz (Blender?), a w oknie są niezapisane zmiany. '
                               '„Wczytaj z Blendera” wczyta wersję z dysku (zmiany z okna przepadną), Ctrl+S nadpisze ją.')
        except Exception as ex:
            self.loguj(f'czuwanie: {ex}')
        self.root.after(1500, self._czuwaj)

    def z_dysku(self, reczne=False):
        if not self.cfg:
            return
        if reczne and self.zmieniony and not messagebox.askyesno(
                'Atlas Dżinna', 'W oknie są niezapisane zmiany. Wczytać mapę z dysku (zmiany z okna przepadną)?'):
            return
        geom = lambda c: json.dumps([(d['pkt'], d['szer']) for d in c.get('DROGI') or []])   # styl z Blendera się nie liczy
        drogi_przed = geom(self.cfg)
        self.zmieniony = False
        self.otworz(self.ts)
        self.loguj('wczytano zmiany z dysku (Blender)')
        if geom(self.cfg) != drogi_przed and self.cfg['KREATOR'].get('linie'):
            self._zrzut()
            bramy = ob.przelicz_linie(self.cfg, self.hs)
            self._zmiana()
            self.loguj(f'drogi zmienione w Blenderze: płoty przeliczone ({bramy} bram) — zapisz (Ctrl+S)')

    def do_blendera(self):
        if not self.cfg:
            return
        bl = blender_exe()
        if not bl:
            messagebox.showerror('Atlas Dżinna', 'Nie znaleziono Blendera. Wskaż blender.exe w oknie Ustawienia.')
            return
        if self.zmieniony and not self.zapisz():
            return
        blend = os.path.join(gen.OBSZARY, self.ts, f'{self.ts}_kreator.blend')
        import dodatek_blendera as db
        czysty = ['--factory-startup'] if db.jest_dodatek_warsztatu(bl) else []   # moduły warsztatu W1 nie mieszają się
        args = [bl] + czysty + ([blend] if os.path.exists(blend) else []) + \
               ['--python', os.path.join(HERE, 'blender_kreator.py'), '--', self.ts, blend]
        subprocess.Popen(args, cwd=EKS)
        self.loguj(f'Blender: {os.path.basename(blend)} (teren, drogi, drzewa, domy, płoty, skały z pliku mapy). '
                   'Po zmianach: panel N > „W1 Kreator” > „Zapisz dla kreatora” — okno samo wczyta zmiany.')

    def _czy_zapisac(self):
        if not self.zmieniony:
            return True
        a = messagebox.askyesnocancel('Atlas Dżinna', 'Zapisać zmiany w bieżącej mapie?')
        if a is None:
            return False
        return self.zapisz() if a else True

    def zamknij(self):
        if self.budowa and self.budowa.poll() is None:
            if not messagebox.askyesno('Atlas Dżinna', 'Budowa jeszcze trwa. Zamknąć mimo to?'):
                return
        if self._czy_zapisac():
            self.root.destroy()

    def okno_otworz(self):
        if not self._czy_zapisac():
            return
        lista = projekty()
        if not lista:
            if messagebox.askyesno('Atlas Dżinna', 'Nie ma jeszcze map z kreatora. Zrobić nową?'):
                self.okno_nowa()
            return
        d = tk.Toplevel(self.root, bg=C['bg'])
        d.title('Otwórz mapę z kreatora')
        d.transient(self.root)
        lb = tk.Listbox(d, width=60, height=min(14, len(lista)), bg=C['panel'], fg=C['fg'],
                        selectbackground=C['tile_sel'], relief='flat', font=('Segoe UI', 10))
        for ts, nazwa, rozm in lista:
            lb.insert('end', f'{nazwa}   ({ts}, {gen.ROZMIARY.get(rozm, {}).get("nazwa", rozm)})')
        lb.pack(padx=10, pady=10)
        lb.selection_set(0)

        def ok(*a):
            sel = lb.curselection()
            if sel:
                d.destroy()
                self.otworz(lista[sel[0]][0])
        lb.bind('<Double-Button-1>', ok)
        ttk.Button(d, text='Otwórz', command=ok).pack(pady=(0, 10))
        d.grab_set()

    def okno_nowa(self, rodzaj='polana'):
        """jedno okno „Nowa mapa” dla wszystkich rodzajów (nowa_mapa_okno.py, OKNA_PLAN.md etap 6)"""
        if not self._czy_zapisac():
            return
        import nowa_mapa_okno
        nowa_mapa_okno.NowaMapa(self.root, self._utworz_plener, self._okno_rodzaju, rodzaj)

    def _utworz_plener(self, nazwa, rozmiar, typ, ziarno, proporcje, uksztaltowanie):
        """mapa pleneru (także miasto, pola, bagna) z generatora -> otwarta w tym oknie"""
        istnieje = [p for p in projekty() if p[1].strip().lower() == nazwa.strip().lower()]
        if istnieje and not messagebox.askyesno('Nowa mapa', f'Mapa „{nazwa}” już jest ({istnieje[0][0]}). '
                                                'Wygenerować ją od nowa (stara treść przepadnie)?'):
            return
        self.root.config(cursor='watch')
        self.root.update()
        try:
            ts, cfg = gen.generuj(nazwa, rozmiar, typ, int(ziarno), proporcje, uksztaltowanie)
        finally:
            self.root.config(cursor='')
        self.loguj(f'wygenerowano {nazwa} ({ts}), ziarno {ziarno}')
        self.otworz(ts)

    def _okno_rodzaju(self, rodzaj, ts):
        """okno podziemi z nową mapą (krypta, kanały) albo edytor jaskini; zwraca je"""
        if rodzaj == 'jaskinia':
            import jaskinia_okno
            return jaskinia_okno.EdytorJaskini(self.root)
        mod, kl = {'krypta': ('krypta_okno', 'OknoKrypty'), 'kanaly': ('kanaly_okno', 'OknoKanalow')}[rodzaj]
        return getattr(__import__(mod), kl)(self.root, ts, glowne=self)

    # ------------------------------------------------------------------ cofanie
    STAN = ('DROGI', 'DRZEWA', 'ENTRY', 'OBIEKTY', 'KREATOR', 'WODA')

    def _stan(self):
        return (self.H.copy(), copy.deepcopy({k: self.cfg.get(k) for k in self.STAN}))

    def _zrzut(self):
        self.cofnij.append(self._stan())
        del self.cofnij[:-COFNIJ_MAX]
        self.ponow.clear()

    def _przywroc(self, z):
        self.H = z[0]
        for k, v in copy.deepcopy(z[1]).items():
            if v is None:
                self.cfg.pop(k, None)
            else:
                self.cfg[k] = v
        self._zmiana()

    def undo(self):
        if self.cofnij:
            self.ponow.append(self._stan())
            self._przywroc(self.cofnij.pop())

    def redo(self):
        if self.ponow:
            self.cofnij.append(self._stan())
            self._przywroc(self.ponow.pop())

    def _zmiana(self, render=True):
        self.zmieniony = True
        self.wersja += 1
        self._tytul()
        if render:
            self.render()
        self._licz_pozniej()
        self._woda_sprawdz_pozniej()
        try:
            pisze = isinstance(self.root.focus_get(), (tk.Spinbox, ttk.Combobox))    # nie psuj wpisywanej liczby
        except (KeyError, tk.TclError):
            pisze = True
        if self.narzedzie.get() == 'woda' and not pisze:
            self._woda_panel()

    # ------------------------------------------------------------------ współrzędne
    def _ustaw_skale(self):
        """skala (px na metr) = cała mapa w krótszym boku płótna x przybliżenie"""
        if getattr(self, 'half', None):
            self.skala = min(self.vw, self.vh) / (2 * self.half) * self.zoom

    def do_modelu(self, px, py):
        return self.vc[0] + (px - self.vw / 2) / self.skala, self.vc[1] - (py - self.vh / 2) / self.skala

    def do_ekranu(self, x, y):
        return (x - self.vc[0]) * self.skala + self.vw / 2, (self.vc[1] - y) * self.skala + self.vh / 2

    # ------------------------------------------------------------------ widok: zoom i przesuwanie
    def _ogranicz_srodek(self, cx, cy):
        h = self.half
        return float(np.clip(cx, -h, h)), float(np.clip(cy, -h, h))

    def przybliz(self, k, px=None, py=None):
        """zoom x k; punkt mapy pod (px, py) zostaje pod kursorem (bez px: środek płótna)"""
        if not self.cfg:
            return
        px = self.vw / 2 if px is None else px
        py = self.vh / 2 if py is None else py
        x, y = self.do_modelu(px, py)
        nz = float(np.clip(self.zoom * k, 1.0, 16.0))
        if abs(nz - self.zoom) < 1e-9:
            return
        self.zoom = nz
        self._ustaw_skale()
        cx = x - (px - self.vw / 2) / self.skala
        cy = y + (py - self.vh / 2) / self.skala
        self.vc = (0.0, 0.0) if nz == 1.0 else self._ogranicz_srodek(cx, cy)
        self._po_zmianie_widoku()

    def przesun(self, dx, dy):
        """przesuń o ułamek widoku (dx w prawo, dy w górę)"""
        if not self.cfg:
            return
        w = min(self.vw, self.vh) / self.skala
        self.vc = self._ogranicz_srodek(self.vc[0] + dx * w, self.vc[1] + dy * w)
        self._po_zmianie_widoku()

    def caly_widok(self):
        self.zoom, self.vc = 1.0, (0.0, 0.0)
        self._ustaw_skale()
        self._po_zmianie_widoku()

    def _pan_start(self, e):
        self._pan = (e.x, e.y, self.vc)
        self.cv.config(cursor='fleur')

    def _pan_ruch(self, e):
        if not self._pan or not self.cfg:
            return
        x0, y0, (cx, cy) = self._pan
        self.vc = self._ogranicz_srodek(cx - (e.x - x0) / self.skala, cy + (e.y - y0) / self.skala)
        if time.time() - self.ostatni_render > 0.05:
            self.render()
            self._odswiez_nakladki()

    def _pan_koniec(self):
        self._pan = None
        self.cv.config(cursor='crosshair')
        self._po_zmianie_widoku()

    def _spacja(self, wcisnieta):
        self._spacja_wcisnieta = wcisnieta
        self.cv.config(cursor='fleur' if wcisnieta else 'crosshair')

    def _rozmiar_plotna(self, e):
        if e.width < 50 or e.height < 50 or (e.width, e.height) == (self.vw, self.vh):
            return
        self.vw, self.vh = e.width, e.height
        self._ustaw_skale()
        if getattr(self, '_rozmiar_id', None):
            self.root.after_cancel(self._rozmiar_id)
        self._rozmiar_id = self.root.after(120, self._po_zmianie_widoku)

    def _odswiez_nakladki(self):
        """szkic drogi / linii w nowym widoku"""
        if self.punkty:
            pts = [c for p in self.punkty for c in self.do_ekranu(*p)]
            if len(pts) >= 4:
                self.cv.coords(self.szkic_id, *pts)

    def _po_zmianie_widoku(self):
        self._rozmiar_id = None
        if self.cfg:
            self.render()
            self._odswiez_nakladki()
            self.cv.delete('podglad')

    def hs(self, x, y):
        """wysokość dwuliniowo z siatki (jak nowa_mapa.hsample)"""
        gx = float(np.clip((x + self.half) / self.step, 0, self.n - 1.0001))
        gy = float(np.clip((y + self.half) / self.step, 0, self.n - 1.0001))
        ix, iy = int(gx), int(gy)
        fx, fy = gx - ix, gy - iy
        H = self.H
        return float((H[iy, ix] * (1 - fx) + H[iy, ix + 1] * fx) * (1 - fy) +
                     (H[iy + 1, ix] * (1 - fx) + H[iy + 1, ix + 1] * fx) * fy)

    def wysokosc(self, x, y):
        gx = int(np.clip(round((x + self.half) / self.step), 0, self.n - 1))
        gy = int(np.clip(round((y + self.half) / self.step), 0, self.n - 1))
        return float(self.H[gy, gx])

    # ------------------------------------------------------------------ mysz
    def ruch(self, e):
        if not self.cfg:
            return
        if self._pan and getattr(self, '_spacja_wcisnieta', False):
            return
        x, y = self.do_modelu(e.x, e.y)
        r = self.promien.get() * self.skala if self.narzedzie.get() in KOLKO else 4
        self.cv.coords(self.kursor_id, e.x - r, e.y - r, e.x + r, e.y + r)
        self.cv.delete('podglad')
        if self.narzedzie.get() == 'budynek' and self.bud:
            for p in ob.wielokaty(self._nowy_budynek(x, y)):
                self.cv.create_polygon(*[c for q in p for c in self.do_ekranu(*q)], outline='#ffd27f', fill='',
                                       width=2, tags='podglad')
        self.l_stan.config(text=f'x {x:7.1f}  y {y:7.1f}  wysokość {self.wysokosc(x, y):6.2f} m   '
                                f'(świat {x + 1500:.0f}, {y + 1500:.0f})')
        if self.narzedzie.get() == 'woda' and not self.woda_drag and not self.punkty:
            u = next((u for u in getattr(self, '_uchwyty', []) if abs(e.x - u[3]) <= TOL and abs(e.y - u[4]) <= TOL),
                     None)
            kursor = {'punkt': 'fleur', 'srodek': 'fleur', 'bok': 'sb_h_double_arrow', 'kier': 'exchange'}.get(
                u[0] if u else None, 'crosshair')
            if self.cv.cget('cursor') != kursor:
                self.cv.config(cursor=kursor)
        elif self.cv.cget('cursor') != 'crosshair' and not self.woda_drag:
            self.cv.config(cursor='crosshair')
        if self.punkty:
            pts = [c for p in self.punkty for c in self.do_ekranu(*p)] + [e.x, e.y]
            self.cv.coords(self.szkic_id, *pts)

    def klik(self, e):
        if getattr(self, '_spacja_wcisnieta', False):          # Spacja + lewy = przesuwanie widoku
            return self._pan_start(e)
        if not self.cfg:
            return
        self.cv.focus_set()
        x, y = self.do_modelu(e.x, e.y)
        n = self.narzedzie.get()
        if n in PEDZLE:
            if n == 'plaskowyz' and (e.state & 0x20000):            # Alt
                self.wys_cel.set(round(self.wysokosc(x, y), 2))
                return
            self._zrzut()
            self.cel_splaszcz = self.wysokosc(x, y)
            self.pedzel(x, y)
        elif n in ('droga', 'linia'):
            x, y, co = self._przyciagnij(x, y)
            if co == 'zamknij':                                   # klik w pierwszy punkt: linia zamknięta
                self._zamknij_linie = True
                return self.koniec_drogi()
            self.punkty.append((round(x, 2), round(y, 2)))
            if co:
                self.loguj(f'przyciągnięte do {co}')
            self.cv.itemconfig(self.szkic_id, state='normal')
            self.ruch(e)
        elif n == 'woda':
            self.woda_klik(e)
        elif n == 'gumka':
            self.gumka(x, y)
        elif n == 'budynek':
            self.postaw_budynek(x, y)
        elif n == 'kepa':
            self.kepa(x, y)
        elif n == 'skala':
            self.postaw_skale(x, y)
        elif n == 'usun_drzewa':
            self._zrzut()
            self.usun_drzewa(x, y)
        elif n == 'wejscie':
            self._zrzut()
            self.cfg['ENTRY'] = [round(x, 2), round(y, 2)]
            self._zmiana()
            self.loguj(f'start gracza: {x:.1f}, {y:.1f}')

    def ciagnij(self, e):
        if self._pan:                                           # Spacja + lewy: przesuwanie widoku
            return self._pan_ruch(e)
        self.ruch(e)
        if self.cfg and self.narzedzie.get() in PEDZLE and not (e.state & 0x20000):
            self.pedzel(*self.do_modelu(e.x, e.y))
        elif self.cfg and self.narzedzie.get() == 'usun_drzewa':
            self.usun_drzewa(*self.do_modelu(e.x, e.y))
        elif self.cfg and self.narzedzie.get() == 'woda':
            self.woda_ciagnij(e)

    def puszczony(self, e):
        if self._pan:
            return self._pan_koniec()
        if self.cfg and self.narzedzie.get() in PEDZLE | {'usun_drzewa'}:
            self._zmiana()
        elif self.cfg and self.narzedzie.get() == 'woda':
            self.woda_puszczony(e)

    def prawy(self, e):
        if self.cfg and self.narzedzie.get() == 'woda' and not self.punkty:
            self.woda_prawy(e)
        else:
            self.koniec_drogi()

    def esc(self):
        if self.narzedzie.get() == 'woda' and not self.punkty and self.woda_sel:
            self.woda_sel = self.woda_pkt = self.woda_drag = None
            self._woda_panel()
            self._rysuj_uchwyty()
        else:
            self.anuluj_droge()

    def kolko(self, e, drobno=False):
        if self.narzedzie.get() == 'budynek':
            self.obrot = (self.obrot + (5 if drobno else 15) * (1 if e.delta > 0 else -1)) % 360
            self._pokaz_budynek()
        else:
            self.promien.set(float(np.clip(self.promien.get() * (1.12 if e.delta > 0 else 1 / 1.12), 2, 80)))
        self.ruch(e)

    # ------------------------------------------------------------------ pędzle
    def pedzel(self, x, y):
        R = self.promien.get()
        k = int(math.ceil(R / self.step)) + 1
        gx, gy = (x + self.half) / self.step, (y + self.half) / self.step
        x0, x1 = max(0, int(gx) - k), min(self.n, int(gx) + k + 2)
        y0, y1 = max(0, int(gy) - k), min(self.n, int(gy) + k + 2)
        if x0 >= x1 or y0 >= y1:
            return
        X, Y = self.X[y0:y1, x0:x1], self.Y[y0:y1, x0:x1]
        w = gen.smooth(R, 0, np.hypot(X - x, Y - y))          # 1 w środku, 0 na brzegu
        s = self.sila.get()
        blok = self.H[y0:y1, x0:x1]
        n = self.narzedzie.get()
        if n == 'podnies':
            blok += w * s * 0.25
        elif n == 'obniz':
            blok -= w * s * 0.25
        elif n == 'wygladz':
            g = gen.rozmyj(self.H[max(0, y0 - 3):y1 + 3, max(0, x0 - 3):x1 + 3], 2, 1)
            g = g[y0 - max(0, y0 - 3):y0 - max(0, y0 - 3) + (y1 - y0), x0 - max(0, x0 - 3):x0 - max(0, x0 - 3) + (x1 - x0)]
            blok += (g - blok) * w * s
        elif n == 'splaszcz':
            blok += (self.cel_splaszcz - blok) * w * s * 0.5
        elif n == 'plaskowyz':
            blok += (float(self.wys_cel.get()) - blok) * w * s * 0.5
        self.wersja += 1
        self.zmieniony = True
        teraz = time.time()
        if teraz - self.ostatni_render > 0.05:
            self.render()
        elif not self.render_czeka:
            self.render_czeka = True
            self.root.after(60, self._render_odlozony)

    def _render_odlozony(self):
        self.render_czeka = False
        self.render()

    # ------------------------------------------------------------------ drogi
    def koniec_drogi(self):
        if self.narzedzie.get() == 'linia':
            return self.koniec_linii()
        if self.narzedzie.get() == 'woda':
            return self.woda_koniec()
        if self.narzedzie.get() != 'droga' or len(self.punkty) < 2:
            return
        styl = next((k for k, v in ETYKIETY_DROG.items() if v == self.typ_drogi.get()), 'wiejska')
        nazwa_st, szer, brzeg, _ = drogi_mod.STYLE[styl]
        typ = 'sciezka' if brzeg == 'sciezka' else 'droga'
        pkt = gen.catmull(self.punkty, 4.0)
        lim = self.half - 1.0                                     # droga do brzegu kończy się 1 m przed krawędzią
        pkt = np.clip(pkt, -lim, lim)
        self._zrzut()
        nr = sum(1 for d in self.cfg['DROGI'] if d.get('styl') == styl) + 1
        self.cfg['DROGI'].append({'nazwa': f'{nazwa_st} {nr}', 'typ': typ, 'styl': styl,
                                  'szer': szer, 'pkt': np.round(pkt, 2).tolist()})
        usuniete = self._wytnij_drzewa(pkt, szer / 2)
        self.anuluj_droge()
        ob.przelicz_linie(self.cfg, self.hs)                     # bramy w płotach na nowej drodze
        self._mosty()
        self._zmiana()
        self.loguj(f'dodano drogę ({nazwa_st}, {len(pkt)} punktów, {self._dlugosc(pkt):.0f} m); usunięte drzewa z drogi: {usuniete}')

    def anuluj_droge(self):
        self.punkty = []
        self.cv.itemconfig(self.szkic_id, state='hidden')

    @staticmethod
    def _dlugosc(p):
        p = np.asarray(p)
        return float(np.hypot(*np.diff(p, axis=0).T).sum()) if len(p) > 1 else 0.0

    def _wytnij_drzewa(self, pkt, hw):
        if not self.cfg['DRZEWA']:
            return 0
        p = np.asarray(pkt, float)
        T = np.array([[t[1], t[2]] for t in self.cfg['DRZEWA']])
        d = np.full(len(T), np.inf)
        for a, b in zip(p[:-1], p[1:]):                          # odległość od odcinków drogi
            ab = b - a
            t = np.clip(((T - a) @ ab) / max(ab @ ab, 1e-9), 0, 1)
            d = np.minimum(d, np.hypot(*(T - (a + t[:, None] * ab)).T))
        krzew = np.array([t[0].startswith(gen.KRZEWY) for t in self.cfg['DRZEWA']])
        zostaw = d > np.where(krzew, hw + 1.5, hw + 3.5)
        self.cfg['DRZEWA'] = [t for t, z in zip(self.cfg['DRZEWA'], zostaw) if z]
        return int((~zostaw).sum())

    def usun_droge(self, x, y):
        best, bd = None, 1e9
        for i, d in enumerate(self.cfg['DROGI']):
            p = np.asarray(d['pkt'])
            dist = float(np.min(np.hypot(p[:, 0] - x, p[:, 1] - y)))
            if dist < bd:
                best, bd = i, dist
        if best is None or bd > max(8.0, 10 / self.skala):
            self.loguj('tu nie ma drogi')
            return
        self._zrzut()
        d = self.cfg['DROGI'].pop(best)
        ob.przelicz_linie(self.cfg, self.hs)
        self._mosty()
        self._zmiana()
        self.loguj(f'usunięto drogę „{d.get("nazwa", "")}” (Ctrl+Z przywraca)')

    # ------------------------------------------------------------------ budynki, linie, skały, drzewa
    def _mosty(self):
        """most na każdym przecięciu drogi z rzeką (WODA strumien i rzeki) - po każdej zmianie dróg i wody"""
        w = self.cfg.get('WODA')
        if w and (w.get('strumien') or w.get('rzeki')):
            ile = lambda m_: len(m_) if isinstance(m_, list) else int(bool(m_))
            przed = sum(ile(r.get('most')) for r in [w] + list(w.get('rzeki') or []))
            n = gen.przelicz_mosty(w, self.cfg['DROGI'])
            if n != przed:
                self.loguj(f'mosty na rzekach: {przed} -> {n}')
        ostrz = set(we.drogi_w_zbiornikach(w, self.cfg['DROGI']))
        for d, z in sorted(ostrz - getattr(self, '_ostrz_drogi', set())):
            self.loguj(f'UWAGA: {d} wchodzi w wodę ({z}) — tam mostu nie będzie; przesuń drogę albo brzeg')
        self._ostrz_drogi = ostrz

    def _pokaz_budynek(self):
        b = self.bud
        if not b:
            self.l_bud.config(text='(brak budynków w katalogu)')
            return
        if b['miniatura']:
            if b['id'] not in self.miniatury:
                im = Image.open(b['miniatura']).convert('RGB').resize((120, 120), Image.LANCZOS)
                self.miniatury[b['id']] = ImageTk.PhotoImage(im)
            self.l_mini.config(image=self.miniatury[b['id']])
        r = b['rozmiar']
        self.l_bud.config(text=f'{b["id"]} {b["nazwa"]}\n{b["rodzaj"]}, {b["obszar"]}\n{r[0]:.0f} x {r[1]:.0f} m, '
                               f'wys. {r[2]:.0f} m' + (', z drzwiami' if b['drzwi'] else '') +
                               f'\nobrót {self.obrot:.0f}°')

    def _nowy_budynek(self, x, y, z=0.0):
        return {'szablon': f'zb_{self.bud["id"]}', 'nazwa': f'{self.bud["id"]} {self.bud["nazwa"]}',
                'pos': [round(x, 3), round(y, 3), round(z, 3)], 'quat': ob.quat(self.obrot), 'skala': 1.0,
                'kreator': 'bud'}

    def _rysuj_obiekty(self, d, sk):
        for o in self.cfg.get('OBIEKTY', []):
            kr = str(o.get('kreator', ''))
            og = o['szablon'][3:]
            if o['szablon'] in ob.SKALY:
                rr = max(2.0, (ob.SKALY[o['szablon']][1] or 0.6) * float(o.get('skala', 1)) * sk)
                px, py = self.do_ekranu(*o['pos'][:2])
                d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=(140, 138, 132), outline=(70, 70, 70))
            elif kr.startswith('linia:') or ob.baza(og) in LINIA_KOLOR:
                L = float((ob.obrys(og) or {}).get('dlugosc', 6)) * float(o.get('skala', 1))
                a = math.radians(ob.kat(o['quat']))
                x0, y0 = o['pos'][:2]
                p0, p1 = self.do_ekranu(x0, y0), self.do_ekranu(x0 + L * math.cos(a), y0 + L * math.sin(a))
                if og == ob.BRAMA:                     # brama: jasny prześwit między dwoma słupami
                    rr = max(2.5, 0.5 * sk)
                    d.line([p0, p1], fill=(225, 200, 150), width=max(2, int(0.35 * sk)))
                    for px, py in (p0, p1):
                        d.rectangle([px - rr, py - rr, px + rr, py + rr], fill=(80, 52, 28))
                else:
                    d.line([p0, p1], fill=LINIA_KOLOR.get(ob.baza(og), (180, 150, 100)),
                           width=max(2, int(0.5 * sk) + (2 if ob.baza(og) == 'og04' else 1)))
            else:
                for poly in ob.wielokaty(o):
                    d.polygon([self.do_ekranu(*q) for q in poly], fill=(158, 112, 78), outline=(60, 40, 25))

    def postaw_budynek(self, x, y):
        if not self.bud:
            return
        self._zrzut()
        o = self._nowy_budynek(x, y)
        polys = ob.wielokaty(o)
        z = ob.splaszcz_pod(self.H, self.X, self.Y, self.step, polys)
        o['pos'][2] = round(z if z is not None else self.hs(x, y), 3)
        self.cfg['DRZEWA'], usun = ob.wytnij_drzewa(self.cfg['DRZEWA'], polys=polys, promien=2.0)
        self.cfg['OBIEKTY'].append(o)
        self._zmiana()
        self.loguj(f'budynek {o["nazwa"]} na {x:.0f}, {y:.0f} (wys. {o["pos"][2]:.1f} m, obrót {self.obrot:.0f}°); '
                   f'usunięte drzewa: {usun}')

    def _przyciagnij(self, x, y):
        """punkt rysowanej linii / drogi: blisko pierwszego punktu (linia, >= 3 punkty) -> 'zamknij'; blisko
        punktu innej linii (narożnik, koniec) albo słupa bramy -> dokładnie tam. Promień 12 px na ekranie."""
        tol = 12 / self.skala
        if self.narzedzie.get() == 'linia' and len(self.punkty) >= 3 and \
                math.hypot(x - self.punkty[0][0], y - self.punkty[0][1]) < tol:
            return x, y, 'zamknij'
        best, bd = None, tol
        for ln in (self.cfg.get('KREATOR') or {}).get('linie', []):
            for p in ln['punkty']:
                dd = math.hypot(x - p[0], y - p[1])
                if dd < bd:
                    best, bd = (float(p[0]), float(p[1]), 'narożnika linii'), dd
        return best if best else (x, y, None)

    def koniec_linii(self):
        if len(self.punkty) < 2:
            return
        og = next((i for i, n, _, _ in self.linie_kat if n == self.typ_linii.get()), 'og04')
        self._zrzut()
        k = self.cfg['KREATOR']
        nid = max([ln['id'] for ln in k['linie']] + [0]) + 1
        ln = {'id': nid, 'rodzaj': og, 'punkty': [list(p) for p in self.punkty]}
        if getattr(self, '_zamknij_linie', False) and len(self.punkty) >= 3:
            ln['zamknieta'] = True
        self._zamknij_linie = False
        k['linie'].append(ln)
        nowe, bramy = ob.odcinki_linii(ln, self.cfg['DROGI'], self.hs)
        self.cfg['OBIEKTY'] += nowe
        self.cfg['DRZEWA'], usun = ob.wytnij_drzewa(self.cfg['DRZEWA'], punkty=self.punkty, promien=1.5)
        self.anuluj_droge()
        self._zmiana()
        self.loguj(f'linia {self.typ_linii.get()}{" (zamknięta)" if ln.get("zamknieta") else ""}: {len(nowe)} '
                   f'odcinków, bram na drogach {bramy}, usunięte drzewa {usun}')

    def kepa(self, x, y):
        R = self.promien.get()
        rng = np.random.default_rng()
        self._zrzut()
        polys = [p for o in self.cfg['OBIEKTY'] for p in ob.wielokaty(o)]
        ist = [(t[1], t[2]) for t in self.cfg['DRZEWA'] if math.hypot(t[1] - x, t[2] - y) < R + 6]
        lista = gen.KLASY.get(self.cfg['KREATOR'].get('typ'), gen.Polana).LISTY['skraj']   # gatunki typu mapy
        nowe = []
        for _ in range(int(max(6, R * R / 8))):
            a, r = rng.uniform(0, 2 * np.pi), R * math.sqrt(rng.uniform(0, 1))
            px, py = x + r * math.cos(a), y + r * math.sin(a)
            if abs(px) > self.half - 1 or abs(py) > self.half - 1:
                continue
            if self.cfg['DROGI'] and ob.odl_od_drog([(px, py)], self.cfg['DROGI'])[0] < 3.0:
                continue
            if any(strefy.in_poly(np.array([px]), np.array([py]), p.tolist())[0] for p in polys):
                continue
            if any(math.hypot(qx - px, qy - py) < 4.5 for qx, qy in ist):
                continue
            nowe.append([gen.gatunek(lista, rng), round(px, 2), round(py, 2),
                         round(float(rng.uniform(-180, 180)), 1)])
            ist.append((px, py))
        self.cfg['DRZEWA'] += nowe
        self._zmiana()
        self.loguj(f'kępa: {len(nowe)} drzew')

    def postaw_skale(self, x, y):
        sz = next((k for k, v in ob.SKALY.items() if v[0] == self.typ_skaly.get()), 'ob_caverock07')
        rng = np.random.default_rng()
        s = float(np.round(rng.uniform(*ob.SKALY[sz][2]), 2))
        self._zrzut()
        z = self.hs(x, y) - 0.25 * s
        self.cfg['OBIEKTY'].append({'szablon': sz, 'nazwa': ob.SKALY[sz][0],
                                    'pos': [round(x, 3), round(y, 3), round(z, 3)],
                                    'quat': ob.quat(float(rng.uniform(0, 360))), 'skala': s, 'kreator': 'skala'})
        r = ob.SKALY[sz][1] * s
        if r:
            self.cfg['DRZEWA'], _ = ob.wytnij_drzewa(self.cfg['DRZEWA'], punkty=[(x, y)], promien=r + 1)
        self._zmiana()

    def usun_drzewa(self, x, y):
        R = self.promien.get()
        przed = len(self.cfg['DRZEWA'])
        self.cfg['DRZEWA'] = [t for t in self.cfg['DRZEWA'] if math.hypot(t[1] - x, t[2] - y) > R]
        if len(self.cfg['DRZEWA']) != przed:
            self.zmieniony = True
            self.wersja += 1
            if time.time() - self.ostatni_render > 0.05:
                self.render()

    def gumka(self, x, y):
        """pod kursorem: skała, budynek (w obrysie), linia (cała), na końcu droga"""
        obs = self.cfg['OBIEKTY']
        P = np.array([[x, y]])
        for i, o in enumerate(obs):
            if o['szablon'] in ob.SKALY and math.hypot(o['pos'][0] - x, o['pos'][1] - y) < \
                    max(1.5, ob.SKALY[o['szablon']][1] * float(o.get('skala', 1))):
                self._zrzut()
                obs.pop(i)
                self._zmiana()
                self.loguj('usunięto skałę')
                return
        for i, o in enumerate(obs):
            if str(o.get('kreator', '')).startswith('linia:'):
                continue
            if any(strefy.in_poly(P[:, 0], P[:, 1], p.tolist())[0] for p in ob.wielokaty(o)):
                self._zrzut()
                obs.pop(i)
                self._zmiana()
                self.loguj(f'usunięto budynek {o.get("nazwa", "")}')
                return
        tol = max(2.0, 8 / self.skala)
        for ln in self.cfg['KREATOR'].get('linie', []):
            p = np.array(ln['punkty'], float)
            for a, b in zip(p[:-1], p[1:]):
                ab = b - a
                t = np.clip(((P - a) @ ab) / max(ab @ ab, 1e-9), 0, 1)
                if np.hypot(*(P - (a + t[:, None] * ab)).T)[0] < tol:
                    self._zrzut()
                    self.cfg['KREATOR']['linie'].remove(ln)
                    self.cfg['OBIEKTY'] = [o for o in obs if o.get('kreator') != f'linia:{ln["id"]}']
                    self._zmiana()
                    self.loguj('usunięto linię (płot)')
                    return
        self.usun_droge(x, y)

    def okno_budynki(self):
        d = tk.Toplevel(self.root, bg=C['bg'])
        d.title('Wybierz budynek z gry')
        d.transient(self.root)
        obszary = ['Wiejskie'] + sorted({b['obszar'] for b in self.bud_lista}) + ['Wszystkie']
        rodzaje = ['Wszystkie'] + sorted({b['rodzaj'] for b in self.bud_lista})
        v_ob, v_ro = tk.StringVar(value='Wiejskie'), tk.StringVar(value='Wszystkie')
        v_drzwi = tk.BooleanVar(value=False)
        g = tk.Frame(d, bg=C['bg'])
        g.pack(fill='x', padx=8, pady=6)
        tk.Label(g, text='Obszar', bg=C['bg'], fg=C['dim']).pack(side='left')
        ttk.Combobox(g, textvariable=v_ob, values=obszary, state='readonly', width=20).pack(side='left', padx=4)
        tk.Label(g, text='Rodzaj', bg=C['bg'], fg=C['dim']).pack(side='left', padx=(8, 0))
        ttk.Combobox(g, textvariable=v_ro, values=rodzaje, state='readonly', width=18).pack(side='left', padx=4)
        ttk.Checkbutton(g, text='tylko z drzwiami', variable=v_drzwi).pack(side='left', padx=8)
        wrap = tk.Frame(d, bg=C['bg'])
        wrap.pack(fill='both', expand=True)
        cv = tk.Canvas(wrap, bg=C['bg'], highlightthickness=0, width=880, height=560)
        sb = ttk.Scrollbar(wrap, orient='vertical', command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        cv.pack(side='left', fill='both', expand=True)
        inner = tk.Frame(cv, bg=C['bg'])
        cv.create_window(0, 0, window=inner, anchor='nw')
        inner.bind('<Configure>', lambda e: cv.configure(scrollregion=cv.bbox('all')))
        d.bind('<MouseWheel>', lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, 'units'))
        miniatury = {}

        def wybierz(b):
            self.bud = b
            self.obrot = 0.0
            self._pokaz_budynek()
            d.destroy()

        def kolko_w_dol(w):
            w.bind('<MouseWheel>', lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, 'units'))

        def odswiez(*a):
            for w in inner.winfo_children():
                w.destroy()
            lst = [b for b in self.bud_lista
                   if (v_ob.get() == 'Wszystkie' or (v_ob.get() == 'Wiejskie' and b['obszar'] in ob.WIEJSKIE)
                       or b['obszar'] == v_ob.get())
                   and (v_ro.get() == 'Wszystkie' or b['rodzaj'] == v_ro.get()) and (b['drzwi'] or not v_drzwi.get())]
            for i, b in enumerate(lst[:240]):
                if b['miniatura'] and b['id'] not in miniatury:
                    miniatury[b['id']] = ImageTk.PhotoImage(Image.open(b['miniatura']).convert('RGB').resize((96, 96)))
                f = tk.Frame(inner, bg=C['tile'], cursor='hand2')
                f.grid(row=i // 8, column=i % 8, padx=3, pady=3)
                l1 = tk.Label(f, image=miniatury.get(b['id']), bg=C['tile'])
                l1.pack()
                l2 = tk.Label(f, text=f'{b["id"]} {b["nazwa"][:14]}\n{b["rozmiar"][0]:.0f} x {b["rozmiar"][1]:.0f} m',
                              bg=C['tile'], fg=C['fg'], font=('Segoe UI', 8))
                l2.pack()
                for w in (f, l1, l2):
                    w.bind('<Button-1>', lambda e, b=b: wybierz(b))
                    kolko_w_dol(w)
            cv.yview_moveto(0)
            d.title(f'Wybierz budynek z gry — {len(lst)}' + (' (pokazane 240)' if len(lst) > 240 else ''))
        for v in (v_ob, v_ro, v_drzwi):
            v.trace_add('write', odswiez)
        odswiez()
        d.grab_set()

    # ------------------------------------------------------------------ woda (etap 2 wody)
    def _woda(self):
        return (self.cfg or {}).get('WODA') or {}

    def _woda_tryb(self):
        typ, dom = we.DOMYSLNE[self.woda_tryb.get()]
        if typ == 'rzeka':
            self.woda_szer.set(dom['szerokosc'])
            self.s_woda_szer.config(state='normal')
            self.l_woda_szer.config(text='m szer.')
        else:
            self.s_woda_szer.config(state='disabled')
            self.l_woda_szer.config(text='')

    def _woda_panel(self):
        if not hasattr(self, 'f_woda'):
            return
        W = self._woda()
        e = we.znajdz(W, self.woda_sel) if self.woda_sel else None
        if e is None:
            self.woda_sel = self.woda_pkt = None
        self._woda_ustawiam = True
        try:
            self.f_woda_rz.pack_forget()
            self.f_woda_zb.pack_forget()
            if e is None:
                self.l_woda_sel.config(text='Nic nie zaznaczono (kliknij wodę)')
                self.b_woda_usun.state(['disabled'])
            else:
                self.b_woda_usun.state(['!disabled'])
                d = e['d']
                if e['typ'] == 'rzeka':
                    naz = {x['id']: x['nazwa'] for x in we.lista(W)}
                    info = (f'\n  z: {naz.get(d["z"], d["z"])}' if d.get('z') else '') + \
                           (f'\n  do: {naz.get(d["do"], d["do"])}' if d.get('do') else '')
                    self.l_woda_sel.config(text=e['nazwa'] + info)
                    self.wv_nurt.set(d.get('nurt', W.get('nurt', 'szybki')))
                    self.wv_gleb.set(round(float(d.get('glebokosc', W.get('glebokosc', 0.45))), 2))
                    K = we.uchwyty(e, self._K_cache)
                    i = self.woda_pkt if self.woda_pkt is not None and self.woda_pkt < len(K) else None
                    self.wv_szer.set(round(K[i][2] if i is not None else float(np.mean([k[2] for k in K])), 2))
                    self.f_woda_rz.pack(fill='x', padx=10, pady=(4, 0), before=self.b_woda_usun)
                elif e['typ'] == 'zbiornik':
                    from woda import ZB_GLEBOKOSC
                    self.l_woda_sel.config(text=e['nazwa'])
                    self.wv_rodzaj.set(we.NAZWY_ZB.get(d.get('rodzaj', 'jezioro'), 'Jezioro'))
                    self.wv_zgleb.set(round(float(d.get('glebokosc', ZB_GLEBOKOSC.get(d.get('rodzaj'), 1.6))), 2))
                    self.f_woda_zb.pack(fill='x', padx=10, pady=(4, 0), before=self.b_woda_usun)
                else:
                    self.l_woda_sel.config(text='Jezioro rzeki (przeciągnij, żeby edytować)')
            self._woda_wart = {'nurt': self.wv_nurt.get(), 'glebokosc': self._liczba(self.wv_gleb),
                               'szer': self._liczba(self.wv_szer), 'rodzaj': self.wv_rodzaj.get(),
                               'zglebokosc': self._liczba(self.wv_zgleb)}
        finally:
            self._woda_ustawiam = False
        self._woda_stan_label()

    @staticmethod
    def _liczba(v):
        try:
            return float(v.get())
        except (tk.TclError, ValueError):
            return None

    def _woda_stan_label(self):
        if not hasattr(self, 'l_woda_stan'):
            return
        linie, blad = self.woda_wynik
        if blad:
            self.l_woda_stan.config(text='BŁĄD: ' + blad, fg=C['bad'])
        else:
            self.l_woda_stan.config(text='\n'.join(linie), fg=C['fg'])

    def _woda_edytowalny(self, eid):
        """element do zmiany; rzeka / jezioro z generatora (stary format) najpierw idzie do "rzeki" / "zbiorniki\""""
        W = self._woda()
        e = we.znajdz(W, eid)
        if e is not None and e['stara']:
            przed = {x['id'] for x in we.lista(W)}
            we.na_nowy_format(W)
            if e['typ'] == 'stare_jezioro':
                e = next((x for x in we.lista(W) if x['id'] not in przed and x['typ'] == 'zbiornik'), None)
            else:
                e = we.znajdz(W, eid)
            self.loguj('woda z generatora przeniesiona do "rzeki" / "zbiorniki" (teraz da się ją łączyć z inną wodą)')
            self.woda_sel = e['id'] if e else None
        return e

    def _zrzut_pola(self, k):
        teraz = time.time()
        if self._ostatnie_pole[0] != (k, self.woda_sel) or teraz - self._ostatnie_pole[1] > 2.0:
            self._zrzut()
        self._ostatnie_pole = ((k, self.woda_sel), teraz)

    def _woda_pole(self, k):
        if self._woda_ustawiam or not self.cfg or not self.woda_sel:
            return
        v = {'nurt': self.wv_nurt, 'glebokosc': self.wv_gleb, 'szer': self.wv_szer, 'rodzaj': self.wv_rodzaj,
             'zglebokosc': self.wv_zgleb}[k]
        val = v.get() if k in ('nurt', 'rodzaj') else self._liczba(v)
        if val is None or val == '' or val == getattr(self, '_woda_wart', {}).get(k):
            return
        self._woda_wart[k] = val
        self._zrzut_pola(k)
        e = self._woda_edytowalny(self.woda_sel)
        if e is None:
            return
        d, W = e['d'], self._woda()
        if k == 'nurt':
            d['nurt'] = val
        elif k == 'glebokosc':
            d['glebokosc'] = round(float(np.clip(val, 0.1, 6.0)), 2)
        elif k == 'szer':
            K = we.uchwyty(e, self._K_cache)
            ii = [self.woda_pkt] if self.woda_pkt is not None and self.woda_pkt < len(K) else range(len(K))
            for i in ii:
                K[i][2] = float(np.clip(val, 0.8, 60.0))
            we.zapisz_rzeke(W, d, K, self.half)
        elif k == 'rodzaj':
            d['rodzaj'] = next(kk for kk, nz in we.NAZWY_ZB.items() if nz == val)
        elif k == 'zglebokosc':
            d['glebokosc'] = round(float(np.clip(val, 0.1, 8.0)), 2)
        self._woda_po_edycji({e['id']}, drzewa=k == 'szer', panel=k in ('rodzaj',))

    def _woda_szer_wszedzie(self):
        e = we.znajdz(self._woda(), self.woda_sel) if self.woda_sel else None
        val = self._liczba(self.wv_szer)
        if e is None or e['typ'] != 'rzeka' or val is None:
            return
        self._zrzut()
        e = self._woda_edytowalny(e['id'])
        K = we.uchwyty(e, self._K_cache)
        for k in K:
            k[2] = float(np.clip(val, 0.8, 60.0))
        we.zapisz_rzeke(self._woda(), e['d'], K, self.half)
        self._woda_po_edycji({e['id']})
        self.loguj(f'{e["nazwa"]}: szerokość {val:g} m na całej długości')

    def _woda_odwroc(self):
        e = we.znajdz(self._woda(), self.woda_sel) if self.woda_sel else None
        if e is None or e['typ'] != 'rzeka':
            return
        self._zrzut()
        e = self._woda_edytowalny(e['id'])
        we.zapisz_rzeke(self._woda(), e['d'], we.uchwyty(e, self._K_cache), self.half)
        we.odwroc(e['d'], self.half)
        self.woda_pkt = None
        self._woda_po_edycji({e['id']}, drzewa=False, polacz=False)
        self.loguj(f'{e["nazwa"]}: kierunek odwrócony (woda płynie od drugiego końca)')

    def woda_usun(self):
        W = self._woda()
        e = we.znajdz(W, self.woda_sel) if self.woda_sel else None
        if e is None:
            return
        self._zrzut()
        odl = we.usun(W, e)
        self.woda_sel = self.woda_pkt = None
        self._mosty()
        self._zmiana()
        self._woda_panel()
        self.loguj(f'usunięto: {e["nazwa"]} (Ctrl+Z przywraca)' + (f'; rozłączone: {", ".join(odl)}' if odl else ''))

    def _woda_kafle(self):
        """mapa dostaje wodę: 2 x 2 kafle jak mapy z rzeką z generatora (więcej kafli = za dużo węzłów modelu)"""
        if abs(float(self.cfg['TILE']) - self.half) > 1e-6:
            self.cfg['TILE'] = self.half
            self.est_cache = {}
            self.loguj('mapa z wodą: kafle 2 x 2 (jak mapy z rzeką z generatora; przy większej liczbie kafli model '
                       'ma za dużo węzłów)')

    def _woda_po_edycji(self, ids, msgs=None, drzewa=True, polacz=True, panel=True):
        W = self._woda()
        msgs = list(msgs or [])
        if polacz:
            for eid in ids:
                e = we.znajdz(W, eid)
                if e and e['typ'] == 'rzeka' and not e['stara'] and e['d'].get('kontrolne'):
                    msgs += we.polacz_konce(W, e['d'], self.half)
        msgs += we.dopasuj_polaczenia(W, self.half, self._K_cache)
        msgs += we.polacz_wolne_konce(W, self.half, self._K_cache)
        nu = 0
        if drzewa:
            self.cfg['DRZEWA'], nu = we.wytnij_drzewa(self.cfg['DRZEWA'], W, ids=ids, krzew=gen.KRZEWY)
        self._mosty()
        self._zmiana()
        if panel:
            self._woda_panel()
        for m in msgs:
            self.loguj(m)
        if nu:
            self.loguj(f'usunięte drzewa z wody: {nu}')

    # --- uchwyty
    def _rysuj_uchwyty(self):
        cv = self.cv
        cv.delete('uchwyt')
        self._uchwyty = []
        if not self.cfg or self.narzedzie.get() != 'woda':
            return
        W = self._woda()
        sk = self.skala
        sel = None
        for e in we.lista(W):
            if e['id'] == self.woda_sel:
                sel = e
                continue
            for i, k in enumerate(we.uchwyty(e, self._K_cache)):
                px, py = self.do_ekranu(k[0], k[1])
                cv.create_oval(px - 3, py - 3, px + 3, py + 3, fill='#cfe3f5', outline='#1c2c3c', tags='uchwyt')
                self._uchwyty.append(('punkt', e['id'], i, px, py))
        if sel is None:
            return
        wlasne = []
        K = we.uchwyty(sel, self._K_cache)
        if sel['typ'] == 'rzeka':
            P, w = gen.krzywa_rzeki(sel['d'])
            krok = max(12, int(70 / sk))                           # strzałki z nurtem, co ~70 px
            for j in range(krok // 2, len(P) - 1, krok):
                a, b = np.array(self.do_ekranu(*P[j])), np.array(self.do_ekranu(*P[min(j + 2, len(P) - 1)]))
                t = (b - a) / max(np.hypot(*(b - a)), 1e-6)
                n_ = np.array([-t[1], t[0]])
                cv.create_line(*(a - 6 * t + 5 * n_), *(a + 4 * t), *(a - 6 * t - 5 * n_), fill='#e8f4ff', width=2,
                               tags='uchwyt')
            M = we.styczne(K)
            for i, k in enumerate(K):
                p = np.array(k[:2], float)
                t = M[i] / max(float(np.hypot(*M[i])), 1e-6)
                n_ = np.array([-t[1], t[0]])
                off = max(k[2] / 2, 10 / sk)
                q1, q2 = self.do_ekranu(*(p + n_ * off)), self.do_ekranu(*(p - n_ * off))
                cv.create_line(*q1, *q2, fill='#ffffff', width=1, dash=(2, 2), tags='uchwyt')
                for q in (q1, q2):
                    cv.create_rectangle(q[0] - 4, q[1] - 4, q[0] + 4, q[1] + 4, fill='#ffffff', outline='#202020',
                                        tags='uchwyt')
                    wlasne.append(('bok', sel['id'], i, *q))
                kq = self.do_ekranu(*(p + t * (k[2] / 2 + 22 / sk)))
                pc = self.do_ekranu(*p)
                cv.create_line(*pc, *kq, fill='#ff9f40', width=1, tags='uchwyt')
                cv.create_oval(kq[0] - 4, kq[1] - 4, kq[0] + 4, kq[1] + 4, outline='#ff9f40', width=2,
                               fill='#ff9f40' if k[3] is not None else '#202020', tags='uchwyt')
                wlasne.append(('kier', sel['id'], i, *kq))
        elif sel['typ'] == 'zbiornik':
            ob_ = gen.obrys_zbiornika(sel['d'])
            c = self.do_ekranu(*ob_.mean(0))
            cv.create_line(c[0] - 7, c[1], c[0] + 7, c[1], fill='#ffffff', width=2, tags='uchwyt')
            cv.create_line(c[0], c[1] - 7, c[0], c[1] + 7, fill='#ffffff', width=2, tags='uchwyt')
            wlasne.append(('srodek', sel['id'], None, *c))
        for i, k in enumerate(K):
            px, py = self.do_ekranu(k[0], k[1])
            r = 6 if i == self.woda_pkt else 5
            cv.create_oval(px - r, py - r, px + r, py + r, fill='#ff9f40' if i == self.woda_pkt else '#ffd27f',
                           outline='#202020', tags='uchwyt')
            wlasne.append(('srodek' if sel['typ'] == 'stare_jezioro' else 'punkt', sel['id'], i, px, py))
        if sel['typ'] == 'rzeka':                                   # opis końców
            d = sel['d']
            naz = {x['id']: x['nazwa'] for x in we.lista(W)}
            for i, klucz, slowo in ((0, 'z', 'z'), (-1, 'do', 'do')):
                if d.get(klucz):
                    px, py = self.do_ekranu(K[i][0], K[i][1])
                    cv.create_text(px + 9, py - 9, text=f'{slowo}: {naz.get(d[klucz], d[klucz])}', anchor='sw',
                                   fill='#ffffff', font=('Segoe UI', 8, 'bold'), tags='uchwyt')
        # najpierw wierzchołki (punkt nad kwadratem szerokości), potem reszta zaznaczonej, potem inne wody
        self._uchwyty = [u for u in wlasne if u[0] in ('punkt', 'srodek') and u[2] is not None] + \
                        [u for u in wlasne if not (u[0] in ('punkt', 'srodek') and u[2] is not None)] + self._uchwyty

    def _woda_cialo(self, e, x, y, tol):
        """'brzeg' | 'wnetrze' | None: punkt na wodzie elementu"""
        q = np.array([[x, y]], float)
        if e['typ'] == 'rzeka':
            P, w = gen.krzywa_rzeki(e['d'])
            d, seg, _ = we.odl_od_linii(q, P)
            return 'brzeg' if d[0] <= w[seg[0]] / 2 + tol else None
        if e['typ'] == 'zbiornik':
            ob_ = gen.obrys_zbiornika(e['d'])
            d = we.odl_od_linii(q, np.vstack([ob_, ob_[:1]]))[0][0]
            if d <= tol:
                return 'brzeg'
            return 'wnetrze' if we.w_wielokacie(q, ob_)[0] else None
        j = e['d']
        return 'wnetrze' if math.hypot(x - j['srodek'][0], y - j['srodek'][1]) <= j['promien'] + tol else None

    def _woda_trafienie(self, px, py):
        """(rodzaj, id, i) pod kursorem: uchwyt, 'wstaw' / 'srodek' na zaznaczonej wodzie, 'zaznacz' na innej"""
        for rodzaj, eid, i, hx, hy in getattr(self, '_uchwyty', []):
            if abs(px - hx) <= TOL and abs(py - hy) <= TOL:
                return rodzaj, eid, i, True
        x, y = self.do_modelu(px, py)
        tol = TOL / self.skala
        W = self._woda()
        el = we.lista(W)
        sel = next((e for e in el if e['id'] == self.woda_sel), None)
        if sel is not None:
            c = self._woda_cialo(sel, x, y, tol)
            if c == 'brzeg' and sel['typ'] != 'stare_jezioro':
                return 'wstaw', sel['id'], None, False
            if c:
                return 'srodek', sel['id'], None, False
        for e in el[::-1]:                                          # rzeki nad jeziorami
            if e is not sel and self._woda_cialo(e, x, y, tol):
                return 'zaznacz', e['id'], None, False
        return None

    # --- mysz
    def woda_klik(self, e):
        x, y = self.do_modelu(e.x, e.y)
        if self.punkty:
            self.punkty.append((round(x, 2), round(y, 2)))
            self.cv.itemconfig(self.szkic_id, state='normal')
            self.ruch(e)
            return
        hit = None if e.state & 0x4 else self._woda_trafienie(e.x, e.y)       # Ctrl+klik: zawsze nowa woda
        self.woda_drag = None
        if hit is None:
            if self.woda_sel and not e.state & 0x4:               # klik obok: tylko odznacz
                self.woda_sel = self.woda_pkt = None
            else:                                                  # nowa woda: pierwszy punkt
                self.punkty = [(round(x, 2), round(y, 2))]
                self.cv.itemconfig(self.szkic_id, state='normal')
                self.ruch(e)
            self._woda_panel()
            self._rysuj_uchwyty()
            return
        rodzaj, eid, i, uchwyt = hit
        self.woda_sel = eid
        if rodzaj == 'zaznacz':
            self.woda_pkt = None
        else:
            if rodzaj in ('punkt', 'bok', 'kier'):
                self.woda_pkt = i
            self.woda_drag = {'rodzaj': rodzaj, 'id': eid, 'i': i, 'start': (x, y), 'ruszony': False,
                              'shift': bool(e.state & 0x1), 'stan': self._stan(), 'cialo': not uchwyt}
        self._woda_panel()
        self._rysuj_uchwyty()

    def _woda_start(self, dr):
        """pierwszy ruch przeciągania: cofanie, stary format -> nowy, wstawienie punktu"""
        self.cofnij.append(dr['stan'])
        del self.cofnij[:-COFNIJ_MAX]
        self.ponow.clear()
        e = self._woda_edytowalny(dr['id'])
        if e is None:
            return False
        dr.update(id=e['id'], d=e['d'], typ=e['typ'])
        K = we.uchwyty(e, self._K_cache)
        sx, sy = dr['start']
        if dr['rodzaj'] == 'wstaw':
            i = we.indeks_wstawienia(e, K, sx, sy)
            nk = [sx, sy] + ([(K[i - 1][2] + K[i % len(K)][2]) / 2, None] if e['typ'] == 'rzeka' else [])
            K.insert(i, nk)
            dr['rodzaj'], dr['i'] = 'punkt', i
            self.woda_pkt = i
        if e['typ'] == 'rzeka' and dr['rodzaj'] == 'bok':
            i = dr['i']
            M = we.styczne(K)
            t = M[i] / max(float(np.hypot(*M[i])), 1e-6)
            dr['n'] = np.array([-t[1], t[0]])
            dr['off'] = abs((np.array([sx, sy]) - np.array(K[i][:2])) @ dr['n']) - K[i][2] / 2
        dr['K0'] = K
        dr['ruszony'] = True
        return True

    def woda_ciagnij(self, e):
        dr = self.woda_drag
        if not dr:
            return
        x, y = self.do_modelu(e.x, e.y)
        if not dr['ruszony']:
            if math.hypot(x - dr['start'][0], y - dr['start'][1]) * self.skala < 3:
                return
            if not self._woda_start(dr):
                self.woda_drag = None
                return
        K = copy.deepcopy(dr['K0'])
        r, i = dr['rodzaj'], dr['i']
        dx, dy = x - dr['start'][0], y - dr['start'][1]
        if dr['shift'] or r == 'srodek':
            for k in K:
                k[0], k[1] = k[0] + dx, k[1] + dy
        elif r == 'punkt':
            K[i][0], K[i][1] = x, y
        elif r == 'bok':
            q = np.array([x, y]) - np.array(dr['K0'][i][:2])
            K[i][2] = float(np.clip(2 * (abs(q @ dr['n']) - dr['off']), 0.8, 60.0))
            self._woda_ustawiam = True
            self.wv_szer.set(round(K[i][2], 2))
            self._woda_wart['szer'] = round(K[i][2], 2)
            self._woda_ustawiam = False
        elif r == 'kier':
            K[i][3] = math.degrees(math.atan2(y - dr['K0'][i][1], x - dr['K0'][i][0]))
        if dr['typ'] == 'rzeka':
            we.zapisz_rzeke(self._woda(), dr['d'], K, self.half)
        else:
            dr['d']['obrys'] = [[round(float(k[0]), 2), round(float(k[1]), 2)] for k in K]
        self.wersja += 1
        if not self.zmieniony:
            self.zmieniony = True
            self._tytul()
        self._render_szybko()

    def woda_puszczony(self, e):
        dr, self.woda_drag = self.woda_drag, None
        if dr and dr['ruszony']:
            self._woda_po_edycji({dr['id']})
        elif dr and dr.get('cialo') and we.DOMYSLNE[self.woda_tryb.get()][0] == 'rzeka':
            # drugi klik (bez przeciągania) w zaznaczoną wodę: stąd zaczyna się nowa rzeka (odpływ, odnoga)
            self.punkty = [(round(dr['start'][0], 2), round(dr['start'][1], 2))]
            self.cv.itemconfig(self.szkic_id, state='normal')
            self.loguj(f'nowa rzeka z: {we.znajdz(self._woda(), dr["id"])["nazwa"]} — klikaj dalej, prawy klik kończy')

    def woda_prawy(self, e):
        hit = self._woda_trafienie(e.x, e.y)
        if not hit or hit[0] not in ('punkt', 'kier'):
            return
        rodzaj, eid, i, _ = hit
        el = we.znajdz(self._woda(), eid)
        K = we.uchwyty(el, self._K_cache)
        if rodzaj == 'punkt' and len(K) <= (2 if el['typ'] == 'rzeka' else 3):
            self.loguj(f'{el["nazwa"]}: to najmniejsza liczba punktów (całą wodę usuwa Delete)')
            return
        if rodzaj == 'kier' and K[i][3] is None:
            return
        self._zrzut()
        el = self._woda_edytowalny(eid)
        K = we.uchwyty(el, self._K_cache)
        if rodzaj == 'kier':
            K[i][3] = None
        else:
            K.pop(i)
        if el['typ'] == 'rzeka':
            we.zapisz_rzeke(self._woda(), el['d'], K, self.half)
        else:
            el['d']['obrys'] = [[k[0], k[1]] for k in K]
        self.woda_sel, self.woda_pkt = el['id'], None
        self._woda_po_edycji({el['id']}, drzewa=False)

    def woda_koniec(self):
        pts = []
        for p in self.punkty:
            if not pts or math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]) > 1.0:
                pts.append(p)
        tryb = self.woda_tryb.get()
        typ = we.DOMYSLNE[tryb][0]
        if len(pts) < (2 if typ == 'rzeka' else 3):
            if self.punkty:
                self.loguj(f'{tryb}: potrzeba co najmniej {2 if typ == "rzeka" else 3} punktów')
            self.anuluj_droge()
            return
        self._zrzut()
        W = self.cfg.setdefault('WODA', {})
        self._woda_kafle()
        msgs = []
        if typ == 'rzeka':
            w = self._liczba(self.woda_szer) or we.DOMYSLNE[tryb][1]['szerokosc']
            if self.hs(*pts[0]) < self.hs(*pts[-1]) - 0.5:          # woda płynie w dół
                pts.reverse()
                msgs.append('kierunek odwrócony: woda płynie od wyższego końca (przycisk „Odwróć” zmienia)')
            r = we.nowa_rzeka(W, [[x, y, w, None] for x, y in pts], tryb, self.half, {'szerokosc': w})
            msgs += we.polacz_konce(W, r, self.half)
            eid = r['id']
            P, _ = gen.krzywa_rzeki(r)
            opis = f'{we.nazwa_rz(r)}: {self._dlugosc(P):.0f} m, szerokość {w:g} m'
        else:
            z = we.nowy_zbiornik(W, pts, tryb)
            eid = z['id']
            opis = we.nazwa_zb(z)
        self.anuluj_droge()
        self.woda_sel, self.woda_pkt = eid, None
        self.loguj(f'dodano: {opis}')
        self._woda_po_edycji({eid}, msgs, polacz=False)

    def _render_szybko(self):
        if time.time() - self.ostatni_render > 0.05:
            self.render()
        elif not self.render_czeka:
            self.render_czeka = True
            self.root.after(60, self._render_odlozony)

    # --- sprawdzenie wody na bieżącym terenie (woda.Woda bez budowy)
    def _woda_sprawdz_pozniej(self):
        if getattr(self, '_wsp_id', None):
            self.root.after_cancel(self._wsp_id)
        self._wsp_id = self.root.after(800, self._woda_sprawdz)

    def _woda_sprawdz(self):
        self._wsp_id = None
        W = self._woda()
        if not we.lista(W):
            self.woda_wynik = ([], None)
            self._woda_stan_label()
            return
        if getattr(self, '_wsprawdza', False):
            self._woda_sprawdz_pozniej()
            return
        self._wsprawdza = True
        wersja, Wc, H = self.wersja, copy.deepcopy(W), self.H.copy()
        half, step, ts = self.half, self.step, self.ts

        def praca():
            try:
                wynik = we.sprawdz(Wc, H, half, step, ts)
            except Exception as ex:
                wynik = ([], f'{type(ex).__name__}: {ex}')
            self.kolejka.put(('woda', wersja, wynik))
        threading.Thread(target=praca, daemon=True).start()

    # ------------------------------------------------------------------ rysowanie
    def render(self):
        if self.H is None:
            return
        self.ostatni_render = time.time()
        H = self.H
        gy, gx = np.gradient(H, self.step)
        sw = np.clip(0.78 + (-gx * 0.55 + gy * 0.55), 0.35, 1.3)
        nz = 1 / np.sqrt(1 + gx * gx + gy * gy)
        kol = np.stack([150 - 95 * self.las, 175 - 80 * self.las, 95 - 55 * self.las], -1)
        skala = (nz < 0.80)[..., None]
        kol = np.where(skala, np.array([128, 124, 118]), kol)
        img = kol * sw[..., None]
        if self.warstwice.get():
            q = np.floor(H / 2.0)
            w = (q != np.roll(q, 1, 0)) | (q != np.roll(q, 1, 1))
            img = np.where(w[..., None], img * 0.72, img)
        full = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)[::-1], 'RGB')
        n = full.size[0]                          # piksel i = punkt siatki -half + i*step (wiersz 0 = północ)
        x0, y1 = self.do_modelu(0, 0)
        x1, y0 = self.do_modelu(self.vw, self.vh)
        box = ((x0 + self.half) / self.step, (self.half - y1) / self.step,
               (x1 + self.half) / self.step, (self.half - y0) / self.step)
        im = full.transform((self.vw, self.vh), Image.EXTENT, box, Image.BILINEAR, fillcolor=(17, 17, 17))
        d = ImageDraw.Draw(im)
        sk = self.skala
        obrys = (self.cfg.get('KREATOR') or {}).get('obszar_gry')
        for dr in self.cfg['DROGI']:
            pts = [self.do_ekranu(*p) for p in dr['pkt']]
            if len(pts) > 1:
                d.line(pts, fill=KOLOR_DROG.get(dr.get('styl'), (176, 146, 100)), width=max(2, int(dr['szer'] * sk)),
                       joint='curve')
        gen.maluj_wode(d, self.cfg.get('WODA'), self.do_ekranu, sk)      # rzeki, jeziora, bagno, mosty
        self._rysuj_obiekty(d, sk)
        if self.pokaz_drzewa.get():
            mx0, mx1, my0, my1 = x0 - 5, x1 + 5, y0 - 5, y1 + 5           # tylko drzewa w widoku
            for spt, x, y, *_ in self.cfg['DRZEWA']:
                if not (mx0 <= x <= mx1 and my0 <= y <= my1):
                    continue
                krzew = spt.startswith(gen.KRZEWY)
                rr = max(1.2, (1.2 if krzew else 2.4) * sk)
                px, py = self.do_ekranu(x, y)
                d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=(70, 95, 45) if krzew else (28, 58, 28))
        if obrys:
            d.line([self.do_ekranu(*p) for p in obrys + [obrys[0]]], fill=(250, 220, 90), width=1)
        for w in (self.cfg.get('KREATOR') or {}).get('wyjscia', []):
            px, py = self.do_ekranu(*w['punkt'])
            d.ellipse([px - 6, py - 6, px + 6, py + 6], fill=(210, 40, 40), outline=(255, 255, 255))
        px, py = self.do_ekranu(*self.cfg['ENTRY'])
        d.polygon([(px, py - 9), (px + 8, py + 6), (px - 8, py + 6)], fill=(255, 255, 255), outline=(0, 0, 0))
        dl = next((m for m in (200, 100, 50, 20, 10, 5, 2, 1) if m * sk <= 160), 1)     # pasek skali mieszczący się
        yb = self.vh - 14
        d.line([(12, yb), (12 + dl * sk, yb)], fill=(255, 255, 255), width=3)
        d.text((16 + dl * sk, yb - 7), f'{dl} m' + (f'   zoom {self.zoom:.1f}x' if self.zoom > 1.001 else ''),
               fill=(255, 255, 255))
        self.tkimg = ImageTk.PhotoImage(im)
        self.cv.itemconfig(self.img_id, image=self.tkimg)
        self._limity()
        self._rysuj_uchwyty()

    # ------------------------------------------------------------------ liczniki
    def _licz_pozniej(self):
        if getattr(self, '_licz_id', None):
            self.root.after_cancel(self._licz_id)
        self._licz_id = self.root.after(700, self._licz)

    def _licz(self):
        self._licz_id = None
        if self.H is None or getattr(self, '_liczy', False):
            return
        self._liczy = True
        wersja, H, cfg = self.wersja, self.H.copy(), copy.deepcopy({k: self.cfg[k] for k in ('STREFY', 'DROGI', 'ENTRY')})
        tile = int(float(self.cfg['TILE']) / self.step)
        mesh_err = float(self.cfg.get('MESH_ERR', 0.2))
        half, step = self.half, self.step

        def praca():
            try:
                est = strefy.estimate(H, half, step, mesh_err, cfg['STREFY'], cfg['DROGI'], cfg['ENTRY'],
                                      cache=self.est_cache, tile_cells=tile)
            except Exception as ex:
                est = {'blad': str(ex)}
            self.kolejka.put(('est', wersja, est))
        threading.Thread(target=praca, daemon=True).start()

    def _rozpietosc(self):
        """różnica wysokości w obszarze gry (percentyle 2-98): podgląd z cieniowaniem wyolbrzymia drobne fałdy"""
        obrys = (self.cfg.get('KREATOR') or {}).get('obszar_gry')
        if not obrys or self.H is None:
            return None
        if getattr(self, '_maska_gry', (None, None))[0] != (self.ts, self.H.shape):
            n = self.H.shape[0]
            c = np.linspace(-self.half, self.half, n)
            X, Y = np.meshgrid(c, c)
            self._maska_gry = ((self.ts, self.H.shape), strefy.in_poly(X, Y, obrys))
        m = self._maska_gry[1]
        if not m.any():
            return None
        h = self.H[m]
        return float(np.percentile(h, 98) - np.percentile(h, 2))

    def _limity(self):
        if not self.cfg:
            return
        e = self.est_wynik or {}
        wm = e.get('walkmesh')
        drz = len(self.cfg['DRZEWA'])
        tiles = int(round(2 * self.half / float(self.cfg['TILE']))) ** 2
        lin = []
        if wm is None:
            lin.append(('walkmesh   liczę…', C['dim']))
        else:
            stary = ' (stary)' if self.est_wersja != self.wersja else ''
            lin.append((f'walkmesh {wm:>7,} / {strefy.LIMIT_GRY:,}{stary}'.replace(',', ' '),
                        C['bad'] if wm > strefy.WALK_MAX else C['ok']))
        lin.append((f'drzewa   {drz:>7} / {LIMIT_DRZEW}', C['bad'] if drz > LIMIT_DRZEW else C['ok']))
        rz = self._rozpietosc()
        if rz is not None:
            lin.append((f'wysokość {rz:>6.1f} m', C['fg']))       # różnica wysokości w obszarze gry (2-98 %)
        lin.append((f'drogi    {len(self.cfg["DROGI"]):>7}', C['fg']))
        obs = self.cfg.get('OBIEKTY', [])
        nl = sum(1 for o in obs if str(o.get('kreator', '')).startswith('linia:'))
        ns = sum(1 for o in obs if o['szablon'] in ob.SKALY)
        lin.append((f'budynki  {len(obs) - nl - ns:>7}', C['fg']))
        lin.append((f'płoty    {nl:>7} odc.', C['fg']))
        lin.append((f'kafle lm {tiles:>7} / 16', C['bad'] if tiles > 16 else C['ok']))
        lin.append((f'tilesety {1:>7} / {LIMIT_TILESETOW}', C['ok']))
        kolor = C['bad'] if any(k == C['bad'] for _, k in lin) else C['ok'] if wm is not None else C['fg']
        self.l_limity.config(text='\n'.join(t for t, _ in lin), fg=kolor)

    def _pompa(self):
        try:
            while True:
                rodzaj, *dane = self.kolejka.get_nowait()
                if rodzaj == 'est':
                    wersja, est = dane
                    if 'blad' in est:
                        self.loguj('licznik walkmesha: ' + est['blad'])
                    else:
                        self.est_wynik, self.est_wersja = est, wersja
                    self._liczy = False
                    self._limity()
                    if wersja != self.wersja:
                        self._licz_pozniej()
                elif rodzaj == 'woda':
                    wersja, wynik = dane
                    self._wsprawdza = False
                    stary = self.woda_wynik[1]
                    self.woda_wynik = wynik
                    self._woda_stan_label()
                    if wynik[1] and wynik[1] != stary:
                        self.loguj('WODA: ' + wynik[1])
                    if wersja != self.wersja:
                        self._woda_sprawdz_pozniej()
                elif rodzaj == 'log':
                    self.loguj(dane[0])
                elif rodzaj == 'koniec':
                    kod, co = dane
                    self.b_buduj.config(state='normal')
                    self.loguj(f'{co}: ' + ('GOTOWE' if kod == 0 else f'BŁĄD (kod {kod})'))
                    if kod == 0 and co == 'budowa':
                        self._stan_djinni(True)
                        m = self.cfg.get('MODUL')
                        messagebox.showinfo('Atlas Dżinna', f'Mapa zbudowana: moduł {m}.adv.\n'
                                            'Gra: Przygody -> ' + m + '. D\'jinni: File -> Open.')
        except queue.Empty:
            pass
        self.root.after(100, self._pompa)

    # ------------------------------------------------------------------ budowa
    def _uruchom(self, args, co):
        self.b_buduj.config(state='disabled')
        import uruchom
        p = subprocess.Popen(uruchom.polecenie(*args), cwd=EKS, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding='utf-8', errors='replace', creationflags=uruchom.BEZ_OKNA,
                             env=uruchom.srodowisko())
        self.budowa = p

        def czytaj():
            for l in p.stdout:
                if l.strip() and 'w przygodzie:' not in l:
                    self.kolejka.put(('log', l))
            self.kolejka.put(('koniec', p.wait(), co))
        threading.Thread(target=czytaj, daemon=True).start()

    def buduj(self):
        if not self.cfg or (self.budowa and self.budowa.poll() is None):
            return
        e = self.est_wynik or {}
        if e.get('walkmesh', 0) > strefy.LIMIT_GRY:
            if not messagebox.askyesno('Atlas Dżinna', 'Walkmesh ponad limit gry — mapa może się nie wczytać. '
                                       'Budować mimo to?'):
                return
        if self.woda_wynik[1] and not messagebox.askyesno(
                'Atlas Dżinna', f'Woda ma błąd, budowa się nie uda:\n{self.woda_wynik[1]}\n\nBudować mimo to?'):
            return
        m = self.cfg.get('MODUL', '')
        t = djinni_tytul()
        if t and m and m.lower() in t.lower():
            messagebox.showwarning('Atlas Dżinna', f'D\'jinni ma otwarty moduł {m}.\n'
                                   'Najpierw Close Module (bez zapisu), potem zbuduj, potem otwórz go od nowa.')
            return
        if any(str(o.get('szablon', '')).startswith('zb_') for o in self.cfg.get('OBIEKTY', [])) \
                and not zasoby_gry.gotowe():
            messagebox.showwarning('Atlas Dżinna', 'Na mapie są budynki albo płoty z gry, a zasoby z gry nie są '
                                   'przygotowane.\nNajpierw „Zasoby z gry…” → Przygotuj.')
            return
        if self.zmieniony and not self.zapisz():
            return
        self.loguj(f'budowa {self.ts} -> moduł {m}.adv (ok. 15-60 s)…')
        self._uruchom([os.path.join(HERE, 'generator.py'), '--projekt', self.ts, '--modul'], 'budowa')

    def paczka(self):
        if not self.cfg:
            return
        m = self.cfg.get('MODUL', '')
        adv = os.path.join(sciezki.MODULY, m + '.adv')
        if not os.path.exists(adv):
            messagebox.showinfo('Atlas Dżinna', 'Najpierw „Zbuduj mapę i moduł”.')
            return
        self.loguj(f'paczka {m}…')
        self._uruchom([os.path.join(HERE, 'paczka.py'), m], 'paczka')


def main(root=None, ekran=None):
    """root i ekran startowy z kreator.py (pokazany przed importem tego modułu); bez nich (start z okno.py)
    ekran pokazuje się tutaj"""
    import jezyk
    import konfiguracja_okno as ko
    import ekran_startowy
    if root is None:
        root = tk.Tk()
        root.withdraw()
        ekran = ekran_startowy.pokaz(root)
    jezyk.przygotuj(root)                     # język interfejsu i rozmiar tekstu z ustawienia.json
    ts = sys.argv[1] if len(sys.argv) > 1 else None
    if ekran:
        ekran.status('Otwieranie okna…')
    if ko.potrzebna():                         # pierwsze uruchomienie: przewodnik, potem okno kreatora
        if not jezyk.zapisany():
            jezyk.ustaw(jezyk.jezyk_systemu())

        def po(ok):
            if not ok:
                root.destroy()
                return
            root.deiconify()
            Okno(root, ts, po_konfiguracji=True)
        k = ko.Konfiguracja(root, pierwsza=True, po_zakonczeniu=po)
        if ekran:                              # przewodnik dopiero po ekranie startowym (MIN_S, 5 s)
            k.d.withdraw()
            ekran.zamknij(potem=k.d.deiconify)
    else:
        o = Okno(root, ts)                     # okno budowane pod ekranem startowym, pokazane po nim

        def pokaz():
            root.deiconify()
            o.po_starcie()                     # moduły zepsute przez zapis w D'jinni -> ostrzeżenie
        if ekran:
            ekran.zamknij(potem=pokaz)
        else:
            pokaz()
    root.mainloop()


if __name__ == '__main__':
    main()
