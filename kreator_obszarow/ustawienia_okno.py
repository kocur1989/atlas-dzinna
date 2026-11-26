# -*- coding: utf-8 -*-
r"""Okno „Ustawienia” samodzielnego Kreatora obszarów: folder gry, folder modułów, Blender, zasoby.

Otwiera się samo przy pierwszym uruchomieniu (albo gdy gry nie da się znaleźć); potem z przycisku „Ustawienia…”.
Pola puste = wykrywanie automatyczne (sciezki.py). Zapis: kreator_standalone\ustawienia.json.
usage: ustawienia_okno.py"""
import os, sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
if EKS not in sys.path:
    sys.path.insert(0, EKS)
import sciezki, restype, jezyk

if HERE not in sys.path:
    sys.path.insert(0, HERE)
from wyglad import C, PX                 # wspólny wygląd okien (wyglad.py)
F_PODP = ('Segoe UI', 9)                       # podpowiedzi pod polami (8 pkt było nieczytelne)
F_SEKCJA = ('Segoe UI', 11, 'bold')

POLA = [  # klucz, etykieta, rodzaj (dir/exe/adv), wymagane, podpowiedź
    ('gra', 'Folder gry', 'dir', True, 'folder z System\\witcher.exe (GOG / Steam wykrywane same)'),
    ('moduly', 'Folder modułów', 'dir', True, 'tu gra szuka modułów .adv (zwykle Dokumenty publiczne\\The Witcher)'),
    ('blender', 'Blender', 'exe', False, 'blender.exe — tylko do „Otwórz w Blenderze”'),
    ('zasoby', 'Zasoby z gry', 'dir', False, 'zwykle puste: zasoby robi „Zasoby z gry…” w folderze kreatora; tu inny folder z nimi'),
]


def sprawdz(klucz, p):
    """(ok, opis) dla ścieżki z pola"""
    if not p:
        return None, ''
    if klucz == 'gra':
        return (True, 'gra znaleziona') if sciezki.jest_gra(p) else (False, 'brak System\\witcher.exe')
    if klucz in ('moduly', 'zasoby'):
        return (True, 'folder jest') if os.path.isdir(p) else (False, 'nie ma takiego folderu')
    if klucz == 'blender':
        ok = os.path.isfile(p) and p.lower().endswith('.exe')
        return (True, 'plik jest') if ok else (False, 'to nie jest plik .exe')
    if klucz == 'wzor_adv':
        return (True, 'plik jest') if os.path.isfile(p) else (False, 'nie ma takiego pliku')
    return None, ''


def wymaga_ustawien():
    """True, gdy kreator nie może ruszyć bez okna (brak gry albo folderu modułów)"""
    r = {n: ok for n, p, s, ok in sciezki.raport()}
    return not (r['gra'] and r['moduly'])


class Ustawienia:
    def __init__(self, master, wymagane=False, po_zapisie=None, restart=None):
        self.po_zapisie, self.wymagane, self.restart = po_zapisie, wymagane, restart
        d = self.d = tk.Toplevel(master, bg=C['bg'])
        d.title('Atlas Dżinna — ustawienia')
        if master.winfo_viewable():
            d.transient(master)
        d.resizable(False, False)
        zapisane = sciezki.wczytaj()
        wykryte = {n: (p, s) for n, p, s, ok in sciezki.raport()}
        tk.Label(d, text='Gdzie jest gra i narzędzia', bg=C['bg'], fg=C['accent'],
                 font=F_SEKCJA).grid(row=0, column=0, columnspan=4, sticky='w', padx=12, pady=(12, 2))
        tk.Label(d, text='Puste pole = wykryj samo. Wykryte ścieżki są wpisane poniżej; popraw tylko to, co złe. '
                 'Pola z * są wymagane.', bg=C['bg'], fg=C['dim']).grid(row=1, column=0, columnspan=4, sticky='w',
                                                                        padx=12, pady=(0, 8))
        self.zm, self.stan = {}, {}
        for i, (k, etyk, rodzaj, wym, podp) in enumerate(POLA):
            r = 2 + 2 * i
            tk.Label(d, text=etyk + (' *' if wym else ''), bg=C['bg'], fg=C['fg']).grid(row=r, column=0, sticky='w',
                                                                                         padx=12, pady=(4, 0))
            v = self.zm[k] = tk.StringVar(value=zapisane.get(k) or wykryte[k][0] or '')
            ttk.Entry(d, textvariable=v, width=64).grid(row=r, column=1, sticky='w', padx=4, pady=(4, 0))
            ttk.Button(d, text='Wybierz…', command=lambda k=k, rodzaj=rodzaj: self.wybierz(k, rodzaj)).grid(
                row=r, column=2, padx=4, pady=(4, 0))
            st = self.stan[k] = tk.Label(d, text='', bg=C['bg'], width=22, anchor='w')
            st.grid(row=r, column=3, sticky='w', padx=(4, 12), pady=(4, 0))
            zrodlo = 'zapisane' if zapisane.get(k) else f'wykryte: {wykryte[k][1]}'
            tk.Label(d, text=f'{podp}   [{zrodlo}]', bg=C['bg'], fg=C['dim'], font=F_PODP).grid(
                row=r + 1, column=1, columnspan=3, sticky='w', padx=4)
            v.trace_add('write', lambda *a, k=k: self.odswiez(k))
            self.odswiez(k)
        r = 2 + 2 * len(POLA)
        tk.Label(d, text='restype.ini', bg=C['bg'], fg=C['fg']).grid(row=r, column=0, sticky='w', padx=12, pady=(10, 0))
        self.l_restype = tk.Label(d, text='', bg=C['bg'], anchor='w', justify='left')
        self.l_restype.grid(row=r, column=1, sticky='w', padx=4, pady=(10, 0))
        self.b_restype = ttk.Button(d, text='Dopisz', command=self.dopisz_restype)
        self.b_restype.grid(row=r, column=2, padx=4, pady=(10, 0))
        tk.Label(d, text='2 linie w pliku gry: bez nich postać chodzi przez ściany na nowych mapach. '
                 'Kopia oryginału: restype.ini.przed_oct_wob', bg=C['bg'], fg=C['dim'], font=F_PODP).grid(
            row=r + 1, column=1, columnspan=3, sticky='w', padx=4)
        self.zm['gra'].trace_add('write', lambda *a: self.odswiez_restype())
        self.odswiez_restype()
        tk.Label(d, text='Dodatek Blendera', bg=C['bg'], fg=C['fg']).grid(row=r + 2, column=0, sticky='w', padx=12,
                                                                         pady=(10, 0))
        self.l_dodatek = tk.Label(d, text='', bg=C['bg'], anchor='w')
        self.l_dodatek.grid(row=r + 2, column=1, sticky='w', padx=4, pady=(10, 0))
        self.b_dodatek = ttk.Button(d, text='Zainstaluj', command=self.instaluj_dodatek)
        self.b_dodatek.grid(row=r + 2, column=2, padx=4, pady=(10, 0))
        tk.Label(d, text='nie jest wymagany: dodaje w Blenderze panel kreatora (N > W1 Kreator); '
                 '„Otwórz w Blenderze” działa i bez niego', bg=C['bg'], fg=C['dim'], font=F_PODP).grid(
            row=r + 3, column=1, columnspan=3, sticky='w', padx=4)
        self.zm['blender'].trace_add('write', lambda *a: self.odswiez_dodatek())
        self.odswiez_dodatek()
        # ---- program: język, rozmiar tekstu, przewodnik, o programie
        r += 4
        tk.Frame(d, bg='#3a3d42', height=1).grid(row=r, column=0, columnspan=4, sticky='we', padx=12, pady=(14, 0))
        tk.Label(d, text='Program', bg=C['bg'], fg=C['accent'], font=F_SEKCJA).grid(
            row=r + 1, column=0, columnspan=4, sticky='w', padx=12, pady=(8, 2))
        self.jezyk_start, self.skala_start = jezyk.zapisany() or jezyk.biezacy(), jezyk.skala()
        self.v_jezyk = tk.StringVar(value=jezyk.JEZYKI[self.jezyk_start])
        self.v_skala = tk.StringVar(value=jezyk.SKALE[self.skala_start])
        tk.Label(d, text='Język', bg=C['bg'], fg=C['fg']).grid(row=r + 2, column=0, sticky='w', padx=12, pady=(4, 0))
        wiersz = tk.Frame(d, bg=C['bg'])
        wiersz.grid(row=r + 2, column=1, columnspan=3, sticky='w', padx=4, pady=(4, 0))
        ttk.Combobox(wiersz, textvariable=self.v_jezyk, values=list(jezyk.JEZYKI.values()), state='readonly',
                     width=12).pack(side='left')
        tk.Label(wiersz, text='Rozmiar tekstu', bg=C['bg'], fg=C['fg']).pack(side='left', padx=(24, 6))
        ttk.Combobox(wiersz, textvariable=self.v_skala, values=list(jezyk.SKALE.values()), state='readonly',
                     width=6).pack(side='left')
        self.v_ekran = tk.BooleanVar(value=sciezki.wczytaj().get('ekran_startowy', 'tak') != 'nie')
        tk.Checkbutton(wiersz, text='Pokazuj ekran startowy', variable=self.v_ekran, bg=C['bg'], fg=C['fg'],
                       selectcolor=C['bg'], activebackground=C['bg'], activeforeground=C['fg']).pack(side='left',
                                                                                                    padx=(24, 0))
        tk.Label(d, text='zmiana języka i rozmiaru tekstu działa po ponownym uruchomieniu kreatora (zapyta o to)',
                 bg=C['bg'], fg=C['dim'], font=F_PODP).grid(row=r + 3, column=1, columnspan=3, sticky='w', padx=4)
        wiersz = tk.Frame(d, bg=C['bg'])
        wiersz.grid(row=r + 4, column=1, columnspan=3, sticky='w', padx=4, pady=(10, 0))
        ttk.Button(wiersz, text='Pierwsza konfiguracja od nowa…', command=self.przewodnik).pack(side='left')
        ttk.Button(wiersz, text='O programie…', command=self.o_programie).pack(side='left', padx=6)
        ttk.Button(wiersz, text='Folder kreatora', command=lambda: os.startfile(EKS)).pack(side='left')
        dol = tk.Frame(d, bg=C['bg'])
        dol.grid(row=r + 5, column=0, columnspan=4, sticky='e', padx=12, pady=12)
        ttk.Button(dol, text='Wykryj od nowa', command=self.wykryj).pack(side='left', padx=4)
        ttk.Button(dol, text='Zapisz', command=self.zapisz).pack(side='left', padx=4)
        ttk.Button(dol, text='Zamknij' if not wymagane else 'Wyjdź', command=self.anuluj).pack(side='left', padx=4)
        d.protocol('WM_DELETE_WINDOW', self.anuluj)
        d.grab_set()

    def przewodnik(self):
        """przewodnik pierwszej konfiguracji nad działającym kreatorem (to okno się zamyka)"""
        import konfiguracja_okno
        master, po = self.d.master, self.po_zapisie
        self.d.destroy()
        konfiguracja_okno.Konfiguracja(master, pierwsza=False, restart=self.restart,
                                       po_zakonczeniu=lambda ok: po() if ok and po else None)

    def o_programie(self):
        import o_programie
        o_programie.OProgramie(self.d)

    def _wybrane(self):
        j = next((k for k, v in jezyk.JEZYKI.items() if v == self.v_jezyk.get()), 'pl')
        s = next((k for k, v in jezyk.SKALE.items() if v == self.v_skala.get()), '1.0')
        return j, s

    def odswiez_dodatek(self):
        import dodatek_blendera as db
        bl = self.zm['blender'].get().strip()
        if not (bl and os.path.isfile(bl)):
            self.l_dodatek.config(text='– najpierw Blender', fg=C['dim'])
            self.b_dodatek.config(state='disabled')
            return
        if db.zainstalowany(bl):
            self.l_dodatek.config(text=f'✓ zainstalowany (Blender {db.wersja_blendera(bl)})', fg=C['ok'])
            self.b_dodatek.config(text='Zainstaluj ponownie', state='normal')
        else:
            self.l_dodatek.config(text='– nie zainstalowany', fg=C['dim'])
            self.b_dodatek.config(text='Zainstaluj', state='normal')

    def instaluj_dodatek(self):
        import dodatek_blendera as db
        bl = self.zm['blender'].get().strip()
        self.d.config(cursor='watch')
        self.d.update()
        try:
            ok, msg = db.zainstaluj(bl)
        finally:
            self.d.config(cursor='')
        self.odswiez_dodatek()
        (messagebox.showinfo if ok else messagebox.showerror)('Dodatek Blendera', msg, parent=self.d)

    def odswiez_restype(self):
        gra = self.zm['gra'].get().strip()
        if not sciezki.jest_gra(gra):
            self.l_restype.config(text='– najpierw folder gry', fg=C['dim'])
            self.b_restype.config(state='disabled')
            return
        jest, brak = restype.stan(gra)
        if not jest:
            t, k = '✗ brak System\\restype.ini', C['bad']
        elif brak:
            t, k = '✗ nie ustawione — kliknij „Dopisz”', C['bad']
        else:
            t, k = '✓ ustawione', C['ok']
        self.l_restype.config(text=t, fg=k)
        self.b_restype.config(state='normal' if jest and brak else 'disabled')

    def dopisz_restype(self):
        gra = self.zm['gra'].get().strip()
        if not messagebox.askyesno('restype.ini', 'Dopisać Path0="OVERRIDE:\\Meshes" dla OCT i WOB w\n'
                                   f'{restype.plik(gra)}?\n\nKopia obecnego pliku: restype.ini.przed_oct_wob.',
                                   parent=self.d):
            return
        try:
            n = restype.dopisz(gra)
        except OSError as ex:
            messagebox.showerror('restype.ini', f'Nie udało się zapisać:\n{ex}\n\n(Gra w Program Files? '
                                 'Uruchom kreator jako administrator albo dopisz linie ręcznie.)', parent=self.d)
            return
        self.odswiez_restype()
        messagebox.showinfo('restype.ini', f'Dopisano {n} linie.', parent=self.d)

    def odswiez(self, k):
        ok, opis = sprawdz(k, self.zm[k].get().strip())
        wym = next(p[3] for p in POLA if p[0] == k)
        if ok is None:
            ok, opis = (False, 'wymagane') if wym else (None, 'nie ustawiono')
        self.stan[k].config(text=('✓ ' if ok else '✗ ' if ok is False else '– ') + opis,
                            fg=C['ok'] if ok else C['bad'] if ok is False else C['dim'])

    def wybierz(self, k, rodzaj):
        start = self.zm[k].get().strip()
        start = start if os.path.isdir(start) else os.path.dirname(start) if start else None
        if rodzaj == 'dir':
            p = filedialog.askdirectory(parent=self.d, initialdir=start, mustexist=True)
        elif rodzaj == 'exe':
            p = filedialog.askopenfilename(parent=self.d, initialdir=start, filetypes=[('blender.exe', '*.exe')])
        else:
            p = filedialog.askopenfilename(parent=self.d, initialdir=start, filetypes=[('Moduł Wiedźmina', '*.adv')])
        if p:
            self.zm[k].set(os.path.normpath(p))

    def wykryj(self):
        stare = sciezki.wczytaj()
        try:
            sciezki.zapisz({})                       # chwilowo bez ustawień: czyste wykrywanie
            wykryte = {n: p for n, p, s, ok in sciezki.raport()}
        finally:
            sciezki.zapisz(stare)
        for k, v in self.zm.items():
            v.set(wykryte.get(k) or '')

    def zapisz(self):
        wart = {k: v.get().strip() for k, v in self.zm.items()}
        zle = [etyk for k, etyk, r, wym, p in POLA if sprawdz(k, wart[k])[0] is False or (wym and not wart[k])]
        if zle:
            if any(k for k, etyk, r, wym, p in POLA if wym and etyk in zle):
                messagebox.showerror('Ustawienia', 'Popraw: ' + ', '.join(zle) + '.', parent=self.d)
                return
            if not messagebox.askyesno('Ustawienia', 'Nie działa: ' + ', '.join(zle) + '.\nZapisać mimo to?',
                                       parent=self.d):
                return
        j, sk = self._wybrane()
        sciezki.zapisz(dict(wart, jezyk=j, skala=sk, ekran_startowy='tak' if self.v_ekran.get() else 'nie'))
        zmiana = (j, sk) != (self.jezyk_start, self.skala_start)
        self.d.destroy()
        if self.po_zapisie:
            self.po_zapisie()
        if zmiana:
            if self.restart:
                self.restart()
            else:
                messagebox.showinfo('Ustawienia', 'Zmiana języka i rozmiaru tekstu zadziała po ponownym '
                                    'uruchomieniu kreatora.')

    def anuluj(self):
        self.d.destroy()
        if self.wymagane and wymaga_ustawien():
            self.d.master.destroy()


if __name__ == '__main__':
    root = tk.Tk()
    root.withdraw()
    Ustawienia(root, wymagane=True, po_zapisie=root.destroy)
    root.mainloop()
