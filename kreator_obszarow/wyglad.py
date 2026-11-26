# -*- coding: utf-8 -*-
r"""Wspólny wygląd okien Kreatora obszarów (OKNA_PLAN.md, etap 1): kolory, czcionki, szerokości, style ttk.

Każde okno bierze stąd C / PX / F_* zamiast własnych kopii, a style ttk ustawia raz wyglad.styl(root).
Kolory: czytelny odcień podpowiedzi (dim) z okien po uwagach testera („pierwsza konfiguracja nieczytelna”).
PX(n): stałe szerokości w pikselach rosną z rozmiarem tekstu z Ustawień (czcionki w punktach rosną same,
bo jezyk.przygotuj(root) zmienia tk scaling)."""
import tkinter as tk
from tkinter import ttk

import jezyk

C = dict(bg='#1e1f22', panel='#26282c', tile='#2c2f34', tile_sel='#3d4a5c', fg='#e6e6e6', dim='#b4bac1',
         accent='#d08a3c', accent_hi='#e09a4c', ok='#86c986', bad='#e58080', line='#3a3d42', wyl='#5f6368',
         plotno='#141518')
C['sel'] = C['tile_sel']                         # stara nazwa (biblioteka_okno)

F_TYT = ('Segoe UI', 15, 'bold')                 # tytuł okna / przewodnika
F_DUZY = ('Segoe UI', 12, 'bold')
F_SEKCJA = ('Segoe UI', 11, 'bold')              # nagłówek sekcji w oknie dialogowym
F_PANEL = ('Segoe UI', 10, 'bold')               # nagłówek w lewym panelu okna z mapą
F_TXT = ('Segoe UI', 10)
F_MALY = ('Segoe UI', 9)                          # zwykły tekst w panelach, podpowiedzi (8 pkt było nieczytelne)
F_MONO = ('Consolas', 9)                          # logi budowy


def PX(n):
    """stałe szerokości w pikselach rosną z rozmiarem tekstu z Ustawień (jezyk.skala)"""
    try:
        return int(n * float(jezyk.skala()))
    except Exception:
        return int(n)


def styl(root):
    """style ttk wspólne dla wszystkich okien (wywołanie wielokrotne nic nie psuje)"""
    s = ttk.Style(root)
    try:
        s.theme_use('clam')
    except tk.TclError:
        pass
    s.configure('.', background=C['bg'], foreground=C['fg'], fieldbackground=C['panel'], bordercolor=C['line'],
                font=('Segoe UI', 9))
    s.configure('TButton', background=C['tile'], foreground=C['fg'], padding=(8, 3))
    s.map('TButton', background=[('disabled', C['bg']), ('active', C['tile_sel'])],
          foreground=[('disabled', C['wyl'])])
    s.configure('Glowny.TButton', background=C['accent'], foreground='#1b1b1b', bordercolor=C['accent'],
                padding=(10, 4), font=('Segoe UI', 9, 'bold'))
    s.map('Glowny.TButton', background=[('disabled', '#5a4a38'), ('active', C['accent_hi'])],
          foreground=[('disabled', '#8a8a8a')])
    s.configure('TCombobox', fieldbackground=C['panel'], background=C['tile'], foreground=C['fg'], arrowcolor=C['fg'])
    s.map('TCombobox', fieldbackground=[('readonly', C['tile']), ('disabled', C['panel'])],
          foreground=[('readonly', C['fg']), ('disabled', C['dim'])], background=[('readonly', C['tile'])],
          selectbackground=[('readonly', C['tile'])], selectforeground=[('readonly', C['fg'])])
    s.configure('TSpinbox', fieldbackground=C['tile'], background=C['tile'], foreground=C['fg'], arrowcolor=C['fg'])
    s.configure('TEntry', fieldbackground=C['tile'], foreground=C['fg'], insertcolor=C['fg'])
    s.configure('TCheckbutton', background=C['panel'], foreground=C['fg'])
    s.configure('TRadiobutton', background=C['panel'], foreground=C['fg'])
    s.map('TCheckbutton', background=[('active', C['panel'])])
    s.map('TRadiobutton', background=[('active', C['panel'])])
    s.configure('Horizontal.TScale', background=C['panel'], troughcolor=C['bg'])
    s.configure('Vertical.TScrollbar', background=C['tile'], troughcolor=C['panel'], bordercolor=C['panel'],
                lightcolor=C['tile'], darkcolor=C['tile'], arrowcolor=C['dim'], gripcount=0)
    s.map('Vertical.TScrollbar', background=[('active', C['tile_sel'])])
    for w in ('TCheckbutton', 'TRadiobutton'):                  # ciemny znacznik z jasnym zaznaczeniem
        s.configure(w, indicatorbackground=C['tile'], indicatorforeground=C['accent'], upperbordercolor=C['line'],
                    lowerbordercolor=C['line'])
        s.map(w, indicatorbackground=[('pressed', C['tile_sel']), ('selected', C['tile'])])
    root.option_add('*TCombobox*Listbox.background', C['panel'])
    root.option_add('*TCombobox*Listbox.foreground', C['fg'])
    root.option_add('*TCombobox*Listbox.selectBackground', C['tile_sel'])
    return s


def rozmiar_okna(top, szer, wys, min_szer=None, min_wys=None):
    """okno szer x wys (px przy 100% tekstu, rośnie z PX) przycięte do ekranu, na środku ekranu"""
    sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
    w, h = min(PX(szer), sw - 40), min(PX(wys), sh - 80)
    top.geometry(f'{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2 - 20)}')
    if min_szer or min_wys:
        top.minsize(min(PX(min_szer or 300), w), min(PX(min_wys or 200), h))


def naglowek(rodzic, tekst, bg=None, panel=True):
    """nagłówek sekcji: w lewym panelu (panel=True) albo w oknie dialogowym (akcent, większy)"""
    bg = bg or (C['panel'] if panel else C['bg'])
    return tk.Label(rodzic, text=tekst, bg=bg, fg=C['fg'] if panel else C['accent'], anchor='w', justify='left',
                    font=F_PANEL if panel else F_SEKCJA)


def podpowiedz(rodzic, tekst='', bg=None, szer=230):
    """szary opis pod polem; szer = zawijanie w px przy 100% tekstu"""
    return tk.Label(rodzic, text=tekst, bg=bg or C['panel'], fg=C['dim'], anchor='nw', justify='left',
                    wraplength=PX(szer), font=F_MALY)


def lista(rodzic, wys=8, bg=None):
    """lista wyboru (Listbox) w kolorach kreatora"""
    return tk.Listbox(rodzic, height=wys, bg=bg or C['tile'], fg=C['fg'], relief='flat', highlightthickness=0,
                      selectbackground=C['tile_sel'], selectforeground=C['fg'], activestyle='none',
                      exportselection=False, font=F_MALY)


class PanelPrzewijany(tk.Frame):
    """lewy panel okna: przewija się, gdy nie mieści się w oknie (niski ekran, tekst 130%) — wcześniej przyciski
    na dole panelu (Zbuduj…) były ucinane. Widżety wkłada się do .wnetrze; kółko myszy nad panelem przewija."""

    def __init__(self, rodzic, szer=290, bg=None):
        bg = bg or C['panel']
        super().__init__(rodzic, bg=bg)
        self.plotno = tk.Canvas(self, bg=bg, highlightthickness=0, width=PX(szer))
        self.pasek = ttk.Scrollbar(self, orient='vertical', command=self.plotno.yview)
        self.wnetrze = tk.Frame(self.plotno, bg=bg)
        self._id = self.plotno.create_window(0, 0, window=self.wnetrze, anchor='nw')
        self.plotno.configure(yscrollcommand=self._pasek)
        self.plotno.pack(side='left', fill='both', expand=True)
        self.wnetrze.bind('<Configure>', lambda e: self.plotno.configure(scrollregion=self.plotno.bbox('all')))
        self.plotno.bind('<Configure>', lambda e: self.plotno.itemconfigure(self._id, width=e.width))
        self.bind_all('<MouseWheel>', self._kolko, add='+')

    def _pasek(self, a, b):
        self.pasek.set(a, b)
        if float(a) <= 0.0 and float(b) >= 1.0:
            self.pasek.pack_forget()
        elif not self.pasek.winfo_ismapped():
            self.pasek.pack(side='right', fill='y', before=self.plotno)

    def _kolko(self, e):
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):
            return
        while w is not None and w is not self:
            if isinstance(w, (tk.Listbox, tk.Text)) or w.winfo_class() in ('TCombobox', 'TScale', 'TSpinbox'):
                return                                   # te widżety mają własne kółko
            w = w.master
        if w is self and self.pasek.winfo_ismapped():
            self.plotno.yview_scroll(-1 if e.delta > 0 else 1, 'units')


def menu(rodzic):
    """menu rozwijane (Menubutton, menu kontekstowe) w kolorach kreatora"""
    return tk.Menu(rodzic, tearoff=0, bg=C['panel'], fg=C['fg'], activebackground=C['tile_sel'],
                   activeforeground=C['fg'], relief='flat', bd=1, font=F_TXT)
