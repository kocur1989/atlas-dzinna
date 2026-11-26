# -*- coding: utf-8 -*-
r"""Pierwsza konfiguracja Kreatora obszarów: przewodnik krok po kroku (dla osób, które pierwszy raz
widzą program). Język -> powitanie -> gra -> plik restype.ini -> folder modułów -> Blender (opcjonalnie)
-> zasoby z gry -> gotowe. Każdy krok ma jedno pytanie, duży stan (✓ / ✗) i jeden główny przycisk.
Wszystko, co da się wykryć, jest wykryte; zmiany zapisują się od razu do ustawienia.json.

Otwiera się sama przy pierwszym uruchomieniu (okno.main) albo z Ustawienia… > „Pierwsza konfiguracja od nowa”.
usage: konfiguracja_okno.py"""
import os, sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
for _p in (EKS, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import sciezki, restype, jezyk

from wyglad import C, PX                 # wspólny wygląd okien (wyglad.py)
F_TYT = ('Segoe UI', 15, 'bold')
F_TXT = ('Segoe UI', 10)
F_DUZY = ('Segoe UI', 12, 'bold')
F_MALY = ('Segoe UI', 9)
SZER = 620                                               # zawijanie tekstu (px)
KROKI = ['jezyk', 'witaj', 'gra', 'restype', 'moduly', 'blender', 'zasoby', 'koniec']


def potrzebna():
    """pierwsze uruchomienie albo kreator nie może ruszyć (brak gry / folderu modułów)"""
    import ustawienia_okno as uo
    return not os.path.isfile(sciezki.PLIK) or uo.wymaga_ustawien()


def style(root):
    s = ttk.Style(root)
    try:
        s.theme_use('clam')
    except tk.TclError:
        pass
    s.configure('ZK.TButton', background=C['tile'], foreground=C['fg'], bordercolor=C['line'], padding=(12, 5),
                font=F_TXT)
    s.map('ZK.TButton', background=[('disabled', C['bg']), ('active', C['tile_sel'])],
          foreground=[('disabled', '#5f6368')])
    s.configure('ZKG.TButton', background=C['accent'], foreground='#1b1b1b', bordercolor=C['accent'],
                padding=(16, 6), font=('Segoe UI', 10, 'bold'))
    s.map('ZKG.TButton', background=[('disabled', '#5a4a38'), ('active', '#e09a4c')],
          foreground=[('disabled', '#8a8a8a')])


class Konfiguracja:
    """pierwsza=True: przy starcie programu (root ukryty, po zakończeniu po_zakonczeniu(True/False));
    pierwsza=False: z Ustawień, nad działającym kreatorem (zmiana języka -> restart())"""

    def __init__(self, master, pierwsza=True, po_zakonczeniu=None, restart=None):
        self.master, self.pierwsza, self.po, self.restart = master, pierwsza, po_zakonczeniu, restart
        self.jezyk_na_starcie = jezyk.biezacy()
        style(master)
        self.krok = 0
        self.zasoby_okno = None
        d = self.d = tk.Toplevel(master, bg=C['bg'])
        if not pierwsza and master.winfo_viewable():
            d.transient(master)
        d.resizable(False, False)
        d.protocol('WM_DELETE_WINDOW', self.zamknij)
        self._buduj()
        d.after(50, self._na_srodek)
        if not pierwsza:
            d.grab_set()

    # ------------------------------------------------------------------ szkielet
    def _buduj(self):
        """całe okno od nowa (także po zmianie języka: nowe teksty przechodzą przez tłumaczenie)"""
        for w in self.d.winfo_children():
            w.destroy()
        self.d.title('Atlas Dżinna — pierwsza konfiguracja')
        gora = tk.Frame(self.d, bg=C['panel'])
        gora.pack(fill='x')
        self.l_kroki = tk.Label(gora, text='', bg=C['panel'], fg=C['dim'], font=F_MALY, anchor='w')
        self.l_kroki.pack(side='left', padx=16, pady=6)
        self.pasek = tk.Canvas(gora, width=220, height=10, bg=C['panel'], highlightthickness=0)
        self.pasek.pack(side='right', padx=16)
        self.tresc = tk.Frame(self.d, bg=C['bg'], width=SZER + 48, height=380)
        self.tresc.pack(fill='both', expand=True)
        self.tresc.pack_propagate(False)
        tk.Frame(self.d, bg=C['line'], height=1).pack(fill='x')
        dol = tk.Frame(self.d, bg=C['bg'])
        dol.pack(fill='x', padx=16, pady=10)
        self.b_wstecz = ttk.Button(dol, text='← Wstecz', style='ZK.TButton', command=self.wstecz)
        self.b_wstecz.pack(side='left')
        self.b_dalej = ttk.Button(dol, text='Dalej →', style='ZKG.TButton', command=self.dalej)
        self.b_dalej.pack(side='right')
        self.l_uwaga = tk.Label(dol, text='', bg=C['bg'], fg=C['bad'], font=F_MALY)
        self.l_uwaga.pack(side='right', padx=12)
        self.pokaz()

    def _na_srodek(self):
        d = self.d
        d.update_idletasks()
        w, h = d.winfo_reqwidth(), d.winfo_reqheight()
        x = (d.winfo_screenwidth() - w) // 2
        y = max(0, (d.winfo_screenheight() - h) // 3)
        d.geometry(f'+{x}+{y}')
        d.lift()
        d.focus_force()

    def pokaz(self):
        for w in self.tresc.winfo_children():
            w.destroy()
        self.l_uwaga.config(text='')
        n = len(KROKI)
        self.l_kroki.config(text=f'Krok {self.krok + 1} z {n}')
        self.pasek.delete('all')
        for i in range(n):
            x = 8 + i * 28
            self.pasek.create_oval(x - 4, 1, x + 4, 9, outline='',
                                   fill=C['accent'] if i == self.krok else C['ok'] if i < self.krok else C['line'])
        self.b_wstecz.config(state='normal' if self.krok > 0 else 'disabled')
        self.b_dalej.config(text='Zakończ ✓' if KROKI[self.krok] == 'koniec' else 'Dalej →', state='normal')
        ramka = tk.Frame(self.tresc, bg=C['bg'])
        ramka.pack(fill='both', expand=True, padx=24, pady=(18, 8))
        getattr(self, 'krok_' + KROKI[self.krok])(ramka)

    # pomocnicze widżety
    def tytul(self, f, t):
        tk.Label(f, text=t, bg=C['bg'], fg=C['accent'], font=F_TYT, anchor='w').pack(fill='x', pady=(0, 8))

    def tekst(self, f, t, kolor=None, czcionka=F_TXT, pady=(0, 8)):
        lab = tk.Label(f, text=t, bg=C['bg'], fg=kolor or C['fg'], font=czcionka, anchor='w', justify='left',
                       wraplength=SZER)
        lab.pack(fill='x', pady=pady)
        return lab

    def stan(self, f, ok, t):
        """duża linia stanu: zielony ✓ / czerwony ✗ / szary –"""
        znak, kolor = ('✓', C['ok']) if ok else ('✗', C['bad']) if ok is False else ('–', C['dim'])
        r = tk.Frame(f, bg=C['panel'])
        r.pack(fill='x', pady=(4, 10))
        tk.Label(r, text=znak, bg=C['panel'], fg=kolor, font=('Segoe UI', 18, 'bold'), width=2).pack(side='left',
                                                                                                    padx=(8, 4))
        tk.Label(r, text=t, bg=C['panel'], fg=kolor, font=F_DUZY, anchor='w', justify='left',
                 wraplength=SZER - 60).pack(side='left', fill='x', expand=True, pady=8)
        return r

    def sciezka(self, f, p):
        if p:
            tk.Label(f, text=p, bg=C['bg'], fg=C['fg'], font=('Consolas', 10), anchor='w', wraplength=SZER,
                     justify='left').pack(fill='x', pady=(0, 8))

    def przyciski(self, f, *defs):
        r = tk.Frame(f, bg=C['bg'])
        r.pack(fill='x', pady=(4, 8))
        for t, cmd, glowny in defs:
            ttk.Button(r, text=t, command=cmd, style='ZKG.TButton' if glowny else 'ZK.TButton').pack(
                side='left', padx=(0, 8))
        return r

    # ------------------------------------------------------------------ kroki
    def krok_jezyk(self, f):
        tk.Label(f, text='Język  •  Language  •  Язык', bg=C['bg'], fg=C['accent'], font=F_TYT,
                 anchor='w').pack(fill='x', pady=(0, 14))
        biez = jezyk.biezacy()
        for kod, nazwa in jezyk.JEZYKI.items():
            wyb = kod == biez
            b = tk.Button(f, text=('●  ' if wyb else '○  ') + nazwa, font=('Segoe UI', 13, 'bold' if wyb else 'normal'),
                          bg=C['tile_sel'] if wyb else C['tile'], fg=C['fg'], activebackground=C['tile_sel'],
                          activeforeground=C['fg'], relief='flat', anchor='w', padx=18, pady=8, cursor='hand2',
                          command=lambda k=kod: self.wybierz_jezyk(k))
            b.pack(fill='x', pady=4)
        self.tekst(f, 'Język możesz później zmienić w oknie Ustawienia.', C['dim'], F_MALY, pady=(14, 0))

    def wybierz_jezyk(self, kod):
        sciezki.ustaw(jezyk=kod)
        if kod != jezyk.biezacy():
            jezyk.ustaw(kod)
            self._buduj()

    def krok_witaj(self, f):
        self.tytul(f, 'Witaj w Kreatorze obszarów')
        self.tekst(f, 'Ten program robi nowe mapy (obszary) do Wiedźmina: malujesz teren, drogi, wodę, stawiasz '
                      'budynki i drzewa, a kreator buduje z tego gotowy moduł, który otworzysz w grze i w D\'jinni.')
        self.tekst(f, 'Za chwilę ustawimy program w kilku krokach. Większość rzeczy wykryje się sama — zwykle '
                      'wystarczy czytać i klikać „Dalej”.')
        for t in ('1.  Gdzie jest gra', '2.  Jedna poprawka w pliku ustawień gry', '3.  Gdzie gra trzyma moduły',
                  '4.  Blender (nie jest wymagany)', '5.  Modele budynków z Twojej gry'):
            self.tekst(f, t, C['dim'], pady=(0, 2))

    def krok_gra(self, f):
        self.tytul(f, 'Gdzie jest gra?')
        g = self._gra()
        if g:
            self.stan(f, True, 'Gra znaleziona')
            self.sciezka(f, g)
            self.tekst(f, 'Jeśli to nie ten folder (np. masz dwie instalacje), kliknij „Wskaż inny folder”.',
                       C['dim'])
            self.przyciski(f, ('Wskaż inny folder…', self.wskaz_gre, False))
        else:
            self.stan(f, False, 'Nie znaleziono gry')
            self.tekst(f, 'Wskaż folder, w którym zainstalowany jest Wiedźmin. To folder z podfolderem System '
                          '(w środku jest plik witcher.exe). Przykłady:')
            self.tekst(f, 'GOG:    C:\\GOG Games\\The Witcher Enhanced Edition\n'
                          'Steam:  C:\\Program Files (x86)\\Steam\\steamapps\\common\\The Witcher Enhanced Edition',
                       C['dim'], ('Consolas', 9))
            self.przyciski(f, ('Wskaż folder gry…', self.wskaz_gre, True))

    def _gra(self):
        try:
            return sciezki.znajdz_gre()[0]
        except sciezki.BrakSciezki:
            return None

    def wskaz_gre(self):
        p = filedialog.askdirectory(parent=self.d, mustexist=True, title='Folder gry Wiedźmin')
        if not p:
            return
        p = os.path.normpath(p)
        if not sciezki.jest_gra(p):
            if sciezki.jest_gra(os.path.dirname(p)):           # ktoś wskazał podfolder System
                p = os.path.dirname(p)
            else:
                messagebox.showerror('Folder gry', 'W tym folderze nie ma System\\witcher.exe.\n\nWskaż folder, '
                                     'który zawiera podfolder System.', parent=self.d)
                return
        sciezki.ustaw(gra=p)
        self.pokaz()

    def krok_restype(self, f):
        self.tytul(f, 'Poprawka w ustawieniach gry')
        g = self._gra()
        if not g:
            self.stan(f, None, 'Najpierw wskaż folder gry (krok wcześniej)')
            return
        jest, brak = restype.stan(g)
        self.tekst(f, 'Żeby gra i D\'jinni widziały kolizje i ścieżki chodzenia na nowych mapach, w pliku '
                      'System\\restype.ini muszą być 2 dodatkowe linie. Kreator dopisze je sam i zrobi kopię '
                      'oryginalnego pliku (restype.ini.przed_oct_wob). Gra działa z nimi normalnie.')
        if not jest:
            self.stan(f, False, 'Brak pliku System\\restype.ini — instalacja gry jest niepełna')
        elif not brak:
            self.stan(f, True, 'Już ustawione — nic nie trzeba robić')
        else:
            self.stan(f, None, 'Jeszcze nie ustawione')
            self.przyciski(f, ('Dopisz linie (zalecane)', self.dopisz_restype, True))
            self.tekst(f, 'Bez tego mapy też się zbudują, ale postać może chodzić przez ściany.', C['dim'], F_MALY)

    def dopisz_restype(self):
        g = self._gra()
        try:
            restype.dopisz(g)
        except OSError as ex:
            messagebox.showerror('restype.ini', f'Nie udało się zapisać:\n{ex}\n\nGra jest w Program Files? '
                                 'Zamknij kreator i uruchom go jako administrator (prawy przycisk myszy na '
                                 'kreator.exe → Uruchom jako administrator).', parent=self.d)
        self.pokaz()

    def krok_moduly(self, f):
        self.tytul(f, 'Gdzie gra trzyma moduły?')
        self.tekst(f, 'Moduł to plik .adv z przygodą. Gra i D\'jinni szukają ich w jednym folderze — tam kreator '
                      'zapisze Twoje mapy.')
        m, skad = sciezki.znajdz_moduly()
        if os.path.isdir(m):
            self.stan(f, True, 'Folder modułów znaleziony')
            self.sciezka(f, m)
            self.przyciski(f, ('Wskaż inny folder…', self.wskaz_moduly, False))
        else:
            self.stan(f, False, 'Tego folderu jeszcze nie ma')
            self.sciezka(f, m)
            self.tekst(f, 'Zwykle tworzy go gra albo D\'jinni przy pierwszym uruchomieniu. Kreator może go utworzyć '
                          'teraz.', C['dim'])
            self.przyciski(f, ('Utwórz ten folder', lambda: self.utworz_moduly(m), True),
                           ('Wskaż inny folder…', self.wskaz_moduly, False))

    def utworz_moduly(self, m):
        try:
            os.makedirs(m, exist_ok=True)
            sciezki.ustaw(moduly=m)
        except OSError as ex:
            messagebox.showerror('Folder modułów', str(ex), parent=self.d)
        self.pokaz()

    def wskaz_moduly(self):
        p = filedialog.askdirectory(parent=self.d, mustexist=True, title='Folder modułów')
        if p:
            sciezki.ustaw(moduly=os.path.normpath(p))
            self.pokaz()

    def krok_blender(self, f):
        self.tytul(f, 'Blender (nie jest wymagany)')
        self.tekst(f, 'Blender to darmowy program 3D. Kreator działa bez niego. Przyda się tylko wtedy, gdy '
                      'chcesz dopracować mapę ręcznie w 3D (przycisk „Otwórz w Blenderze”).')
        b = sciezki.znajdz_blender()[0]
        if b:
            import dodatek_blendera as db
            self.stan(f, True, f'Blender znaleziony (wersja {db.wersja_blendera(b) or "?"})')
            self.sciezka(f, b)
            if db.zainstalowany(b):
                self.tekst(f, '✓ Dodatek kreatora w Blenderze jest zainstalowany.', C['ok'])
            else:
                self.przyciski(f, ('Zainstaluj dodatek do Blendera', lambda: self.dodatek(b), False),
                               ('Wskaż inny blender.exe…', self.wskaz_blender, False))
                self.tekst(f, 'Dodatek dodaje w Blenderze panel kreatora (N > W1 Kreator). Możesz to zrobić później.',
                           C['dim'], F_MALY)
        else:
            self.stan(f, None, 'Nie znaleziono Blendera — to nic, możesz pominąć ten krok')
            self.przyciski(f, ('Wskaż blender.exe…', self.wskaz_blender, False))

    def wskaz_blender(self):
        p = filedialog.askopenfilename(parent=self.d, filetypes=[('blender.exe', '*.exe')], title='blender.exe')
        if p:
            sciezki.ustaw(blender=os.path.normpath(p))
            self.pokaz()

    def dodatek(self, b):
        import dodatek_blendera as db
        self.d.config(cursor='watch')
        self.d.update()
        try:
            ok, msg = db.zainstaluj(b)
        finally:
            self.d.config(cursor='')
        (messagebox.showinfo if ok else messagebox.showerror)('Dodatek Blendera', msg, parent=self.d)
        self.pokaz()

    def krok_zasoby(self, f):
        import zasoby_gry
        self.tytul(f, 'Modele budynków z Twojej gry')
        self.tekst(f, 'Budynki, płoty i palisady kreator bierze z modeli Wiedźmina. Program ich nie zawiera '
                      '(to pliki CD PROJEKT RED), więc robi je raz z Twojej instalacji gry.')
        self.tekst(f, 'Trwa to kilka do kilkunastu minut i zajmuje ok. 300 MB. Teren, drogi, woda i drzewa '
                      'działają i bez tego.', C['dim'])
        if self.zasoby_okno is not None and self.zasoby_okno.d.winfo_exists():
            self.stan(f, None, 'Przygotowanie trwa w osobnym okienku…')
            self.b_dalej.config(state='disabled')
            self.d.after(1000, self._czekaj_zasoby)
        elif zasoby_gry.gotowe():
            self.stan(f, True, 'Modele są gotowe')
        else:
            self.stan(f, None, 'Jeszcze nie przygotowane')
            self.przyciski(f, ('Przygotuj teraz', self.przygotuj_zasoby, True))
            self.tekst(f, 'Możesz też kliknąć „Dalej” i zrobić to później przyciskiem „Zasoby z gry…” '
                          'w górnym pasku kreatora.', C['dim'], F_MALY)

    def przygotuj_zasoby(self):
        import zasoby_okno as zo
        self.zasoby_okno = zo.Zasoby(self.master, od_razu=True)
        self.pokaz()

    def _czekaj_zasoby(self):
        if not self.d.winfo_exists() or KROKI[self.krok] != 'zasoby':
            return
        z = self.zasoby_okno
        if z is None or not z.d.winfo_exists():
            self.zasoby_okno = None
            self.pokaz()
        elif not (z.watek and z.watek.is_alive()):
            self.b_dalej.config(state='normal')
            self.d.after(1000, self._czekaj_zasoby)
        else:
            self.d.after(1000, self._czekaj_zasoby)

    def krok_koniec(self, f):
        import zasoby_gry
        self.tytul(f, 'Gotowe!')
        g = self._gra()
        m = sciezki.znajdz_moduly()[0]
        r = restype.stan(g) if g else (False, 1)
        for ok, t in ((bool(g), 'Folder gry'), (bool(r[0] and not r[1]), 'Poprawka restype.ini'),
                      (os.path.isdir(m), 'Folder modułów'),
                      (True if sciezki.znajdz_blender()[0] else None, 'Blender (opcjonalnie)'),
                      (True if zasoby_gry.gotowe() else None, 'Modele budynków (można później)')):
            znak, kol = ('✓', C['ok']) if ok else ('✗', C['bad']) if ok is False else ('–', C['dim'])
            tk.Label(f, text=f'{znak}  {t}', bg=C['bg'], fg=kol, font=F_TXT, anchor='w').pack(fill='x')
        self.tekst(f, 'Co dalej:', C['accent'], F_DUZY, pady=(14, 4))
        self.tekst(f, '1.  „Nowa mapa…” — wybierz rozmiar i rodzaj terenu.\n'
                      '2.  Maluj teren i drogi narzędziami z lewego panelu (klawisze 1–0 i Q–R zmieniają narzędzie).\n'
                      '3.  „Zbuduj mapę i moduł” — gotowy moduł trafi do folderu modułów.\n'
                      '4.  Otwórz moduł w D\'jinni albo zagraj w niego w grze.', pady=(0, 8))
        self.tekst(f, 'Tę konfigurację możesz powtórzyć: Ustawienia… → „Pierwsza konfiguracja od nowa”.',
                   C['dim'], F_MALY)

    # ------------------------------------------------------------------ nawigacja
    def wymagane_ok(self):
        return bool(self._gra()) and os.path.isdir(sciezki.znajdz_moduly()[0])

    def dalej(self):
        k = KROKI[self.krok]
        if k == 'gra' and not self._gra():
            self.l_uwaga.config(text='Bez folderu gry nie da się iść dalej.')
            return
        if k == 'moduly' and not os.path.isdir(sciezki.znajdz_moduly()[0]):
            self.l_uwaga.config(text='Utwórz albo wskaż folder modułów.')
            return
        if k == 'koniec':
            self.zakoncz()
            return
        self.krok += 1
        self.pokaz()

    def wstecz(self):
        if self.krok > 0:
            self.krok -= 1
            self.pokaz()

    def zakoncz(self):
        g, (m, _s) = self._gra(), sciezki.znajdz_moduly()
        sciezki.ustaw(gra=g, moduly=m, konfiguracja='1', jezyk=jezyk.biezacy())        # wykryte ścieżki zapisane: następny start bez pytań
        self.d.destroy()
        if self.po:
            self.po(True)
        if not self.pierwsza and jezyk.biezacy() != self.jezyk_na_starcie and self.restart:
            self.restart()

    def zamknij(self):
        if self.zasoby_okno is not None and self.zasoby_okno.d.winfo_exists() and self.zasoby_okno.watek \
                and self.zasoby_okno.watek.is_alive():
            messagebox.showinfo('Atlas Dżinna', 'Trwa przygotowanie modeli — poczekaj albo przerwij je '
                                'w okienku „Zasoby z gry”.', parent=self.d)
            return
        if self.pierwsza:
            if self.wymagane_ok():
                if not os.path.isfile(sciezki.PLIK):
                    sciezki.ustaw(gra=self._gra(), moduly=sciezki.znajdz_moduly()[0], jezyk=jezyk.biezacy())
                self.d.destroy()
                if self.po:
                    self.po(True)
                return
            if not messagebox.askyesno('Atlas Dżinna', 'Bez folderu gry kreator nie zadziała.\n'
                                       'Zamknąć program?', parent=self.d):
                return
            self.d.destroy()
            if self.po:
                self.po(False)
            return
        self.d.destroy()
        if self.po:
            self.po(False)
        if jezyk.biezacy() != self.jezyk_na_starcie and self.restart:
            self.restart()


if __name__ == '__main__':
    root = tk.Tk()
    jezyk.przygotuj(root)
    root.withdraw()
    Konfiguracja(root, pierwsza=True, po_zakonczeniu=lambda ok: root.destroy())
    root.mainloop()
