# -*- coding: utf-8 -*-
r"""Wspólna baza okien generatorów (OKNA_PLAN.md, etap 3): Krypta…, Bagna…, Kanały…, Miasto…, Pola….

Każde takie okno ma ten sam układ i zachowanie:
  lewy panel (przewijany)   lista map tego rodzaju + „Nowa…”, rozmiar, ziarno + Losuj, parametry rodzaju
                            (suwaki, wybory, przełączniki), „Domyślne”, opis planu, przyciski, uwaga
  prawa strona              plan z góry, liczony w tle po każdej zmianie (najnowszy wygrywa)
  Podgląd                   obrazy z wnętrza / 3D w osobnym oknie (liczone w tle)
  Zbuduj mapę i moduł       w tle, z oknem logu; najpierw sprawdza, czy moduł nie jest otwarty w D'jinni

Dwa tryby (PLENER):
  False  podziemia (krypta, kanały): mapa = mapy\<ts>.json z TYP i kluczem KLUCZ {ziarno, rozmiar, parametry};
         każda zmiana zapisuje się od razu, budowa = POLECENIE_BUDOWY
  True   plener (bagna, miasto, pola): zwykła mapa kreatora (KREATOR.typ = TYP); „Zastosuj” robi ją od nowa
         generator.py --typ TYP --parametry JSON (ręczne zmiany przepadają), budowa = generator.py --modul
Podklasa podaje stałe i plan(); resztę robi baza."""
import json, os, queue, re, subprocess, sys, tempfile, threading
import tkinter as tk
from tkinter import ttk, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
for _p in (EKS, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import wyglad
from wyglad import C, PX, F_MALY, F_MONO, F_TXT

MAPY = os.path.join(EKS, 'mapy')


def wczytaj_mape(ts):
    with open(os.path.join(MAPY, ts + '.json'), encoding='utf-8-sig') as f:
        return json.load(f)


def zapisz_mape(ts, cfg):
    with open(os.path.join(MAPY, ts + '.json'), 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)


def wolny_tileset(przedrostek):
    """pierwszy wolny tileset 6 znaków: przedrostek 4 znaki + litera i cyfra (zt_k -> zt_ka0),
    przedrostek 5 znaków + cyfra albo litera (zt_kn -> zt_kn3)"""
    zajete = {fn[:-5].lower() for fn in os.listdir(MAPY) if fn.endswith('.json')}
    ob = os.path.join(EKS, '_obszary')
    zajete |= {d.lower() for d in os.listdir(ob)} if os.path.isdir(ob) else set()
    znaki = '0123456789abcdefghijklmnopqrstuvwxyz'
    konc = [a + b for a in 'abcdefghijklmnopqrstuvwxyz' for b in '0123456789'] if len(przedrostek) <= 4 else \
        list(znaki[1:] + '0')
    for k in konc:
        ts = przedrostek + k
        if ts not in zajete:
            return ts
    raise RuntimeError('brak wolnej nazwy tilesetu')


def slug(t, n, domyslny='mapa'):
    t = t.lower()
    for a, b in zip('ąćęłńóśźż', 'acelnoszz'):
        t = t.replace(a, b)
    return re.sub(r'[^a-z0-9]+', '_', t).strip('_')[:n] or domyslny


def modul_otwarty(modul):
    """True, gdy moduł jest otwarty w D'jinni (budowa nadpisałaby go albo D'jinni nadpisze budowę)"""
    try:
        import drzewa
        return any(t.lower().endswith(modul.lower()) for t in drzewa.djinni_titles())
    except Exception:
        return False


def okno_logu(master, tytul, polecenie, po=None, przycisk=None, gotowe=None):
    """polecenie (argumenty uruchom.polecenie) w tle z oknem logu; po(ok, okno) po zakończeniu;
    gotowe = zdanie na zielono po udanym końcu"""
    import uruchom
    d = tk.Toplevel(master)
    d.title(tytul)
    d.configure(bg=C['panel'])
    d.transient(master)
    txt = tk.Text(d, width=110, height=24, bg=C['tile'], fg=C['fg'], font=F_MONO, relief='flat',
                  highlightthickness=0, insertbackground=C['fg'])
    txt.pack(padx=8, pady=(8, 4), fill='both', expand=True)
    stan = tk.Label(d, text='pracuję…', bg=C['panel'], fg=C['dim'], font=('Segoe UI', 10, 'bold'), anchor='w')
    stan.pack(fill='x', padx=10, pady=(0, 8))
    if przycisk:
        przycisk.config(state='disabled')
    p = subprocess.Popen(uruchom.polecenie(*polecenie), cwd=EKS, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding='utf-8', errors='replace', env=uruchom.srodowisko(),
                         creationflags=uruchom.BEZ_OKNA)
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
                    stan.config(text=(gotowe or 'Gotowe.') if ok else 'Nie udało się — szczegóły w logu wyżej.',
                                fg=C['ok'] if ok else C['bad'])
                    if przycisk:
                        try:
                            przycisk.config(state='normal')
                        except tk.TclError:
                            pass
                    if po:
                        po(ok, d)
                    return
                txt.insert('end', linia)
                txt.see('end')
        except queue.Empty:
            pass
        except tk.TclError:                              # okno logu zamknięte: proces kończy się sam
            return
        d.after(150, pompa)
    pompa()
    return d


def okno_obrazow(master, tytul, praca, szer=640, wys=400, czekaj='liczę podgląd…'):
    """osobne okno z obrazami z praca() (wątek, zwraca listę ścieżek), siatka 2 x n"""
    okno = tk.Toplevel(master)
    okno.title(tytul)
    okno.configure(bg='black')
    l = tk.Label(okno, text=czekaj, bg='black', fg=C['dim'], font=('Segoe UI', 11))
    l.pack(padx=40, pady=40)
    q = queue.Queue()

    def watek():
        try:
            q.put(praca())
        except Exception as e:
            q.put(e)
    threading.Thread(target=watek, daemon=True).start()

    def odbierz():
        try:
            w = q.get_nowait()
        except queue.Empty:
            okno.after(150, odbierz)
            return
        except tk.TclError:
            return
        if isinstance(w, Exception) or not w:
            l.config(text=f'błąd podglądu: {w or "brak obrazów"}', fg=C['bad'])
            return
        from PIL import Image, ImageTk
        l.destroy()
        sw, sh = okno.winfo_screenwidth() - 60, okno.winfo_screenheight() - 120
        kol = 2 if len(w) > 1 else 1
        rz = (len(w) + kol - 1) // kol
        sk = min(1.0, sw / (szer * kol), sh / (wys * rz))
        a, b = int(szer * sk), int(wys * sk)
        siatka = Image.new('RGB', (a * kol, b * rz))
        for k, p in enumerate(w):
            siatka.paste(Image.open(p).convert('RGB').resize((a, b)), ((k % kol) * a, (k // kol) * b))
        tki = ImageTk.PhotoImage(siatka)
        lb = tk.Label(okno, image=tki, bg='black')
        lb.image = tki
        lb.pack()
    odbierz()
    return okno


class OknoGeneratora:
    # ---- stałe rodzaju (podklasa)
    NAZWA = 'Generator'                 # tytuł okna
    LISTA = 'Mapy'                      # nagłówek listy
    NOWA = 'Nowa mapa…'                 # przycisk
    NOWA_NAZWA = 'Mapa'                 # podpowiedź nazwy nowej mapy
    TYP = ''                            # TYP mapy (podziemia) / KREATOR.typ (plener)
    KLUCZ = ''                          # klucz parametrów w mapie
    PRZEDROSTEK = 'zt_x'                # tileset nowej mapy (podziemia)
    PLENER = False
    ROZMIARY = []                       # [(klucz, opis)]
    ROZMIAR = None                      # domyślny
    ROZMIAR_W_PANELU = True             # False: rozmiar wybierany tylko przy „Nowa…”
    SUWAKI = []                         # (klucz, podpis, od, do, krok, pokaz(v) -> str)
    WYBORY = []                         # (klucz, podpis, [(wartość, opis)])
    PRZELACZNIKI = []                   # (klucz, podpis)
    DOMYSLNE = {}                       # parametry domyślne (wszystkie klucze suwaków, wyborów, przełączników)
    PODGLAD = None                      # podpis przycisku podglądu (None = bez)
    UWAGA = ''                          # szary tekst pod przyciskami
    POLECENIE_BUDOWY = None             # podziemia: skrypt budowy (--config <ts> --modul)
    START = False                       # lista „Start gracza” (podziemia; plan() ustawia self._starty_nowe)
    SZEROKOSC, WYSOKOSC = 1280, 820

    def __init__(self, master=None, ts=None, glowne=None):
        self.glowne = glowne                       # główne okno kreatora (mapa pleneru otwarta w nim)
        self.top = tk.Toplevel(master) if master else tk.Tk()
        wyglad.styl(self.top)
        self.top.title(self.NAZWA)
        self.top.configure(bg=C['bg'])
        wyglad.rozmiar_okna(self.top, self.SZEROKOSC, self.WYSOKOSC, 900, 560)
        self.ts, self.cfg = None, None
        self.nowa_nazwa = None
        self.zdjecie = None
        self._licznik = 0
        self._po = None
        self._mapy = []
        self._start_wart = 0                       # wybrany start gracza (0 = domyślny generatora)
        self._starty = [(0, 'domyślny')]
        self._starty_nowe = None
        self._buduj_ui()
        lista = self.mapy()
        if ts is None and self.PLENER and glowne is not None and getattr(glowne, 'cfg', None) and \
                self.jest_moja(glowne.cfg):
            ts = glowne.ts
        if ts or lista:
            self.otworz(ts or lista[0][0])
        else:
            self.top.after(100, self.nowa)

    # ------------------------------------------------------------------ do nadpisania
    def jest_moja(self, cfg):
        if self.PLENER:
            return (cfg.get('KREATOR') or {}).get('typ') in self.typy_pleneru()
        return cfg.get('TYP') == self.TYP and not cfg.get('ZA_WEJSCIEM')

    def typy_pleneru(self):
        return (self.TYP,)

    def plan(self, ziarno, rozmiar, p, path):
        """(wątek) zapisuje plan z góry do path (png); zwraca opis do panelu"""
        raise NotImplementedError

    def podglad_obrazy(self, ziarno, rozmiar, p, katalog):
        """(wątek) obrazy podglądu -> lista ścieżek"""
        return []

    def panel_dodatki(self, pas):
        """dodatkowe pola na dole panelu (np. krypta: co stoi za wejściami na mapie pleneru)"""

    def nowa_cfg(self, ts, nazwa, rozmiar):
        """podziemia: nowa mapa"""
        s = slug(nazwa, 12, self.TYP or 'mapa')
        return {'_opis': f'{self.NAZWA} z generatora (okno „{self.NAZWA}…”)', 'TYP': self.TYP, 'TILESET': ts,
                'AREA': s[:16], 'NAME': nazwa, 'MODUL': f'm_{s}'[:16], 'HALF': 128.0, 'STEP': 1.0, 'GODZINA': 12}

    def po_zmianie(self):
        """po każdej zmianie ustawień (krypta: wybór za wejściami)"""

    # ------------------------------------------------------------------ interfejs
    def _buduj_ui(self):
        t = self.top
        panel = wyglad.PanelPrzewijany(t, 290)
        panel.pack(side='left', fill='y')
        pas = self.pas = panel.wnetrze

        def nag(tekst):
            wyglad.naglowek(pas, tekst).pack(fill='x', padx=10, pady=(10, 2))
        nag(self.LISTA)
        self.lista = wyglad.lista(pas, 6)
        self.lista.pack(fill='x', padx=10)
        self.lista.bind('<<ListboxSelect>>', self._z_listy)
        ttk.Button(pas, text=self.NOWA, command=self.nowa).pack(fill='x', padx=10, pady=(6, 0))
        self.l_rozmiar = wyglad.podpowiedz(pas)
        self.v_rozmiar = tk.StringVar(value=self.ROZMIAR or (self.ROZMIARY[0][0] if self.ROZMIARY else ''))
        if self.ROZMIARY and self.ROZMIAR_W_PANELU:
            nag('Rozmiar')
            for k, opis in self.ROZMIARY:
                ttk.Radiobutton(pas, text=opis, value=k, variable=self.v_rozmiar, command=self.zmiana).pack(
                    anchor='w', padx=14)
        else:
            self.l_rozmiar.pack(fill='x', padx=10, pady=(4, 0))
        nag('Ziarno (każde = inny układ)')
        rz = tk.Frame(pas, bg=C['panel'])
        rz.pack(fill='x', padx=10)
        self.v_ziarno = tk.IntVar(value=1)
        sp = ttk.Spinbox(rz, from_=1, to=99999, width=8, textvariable=self.v_ziarno, command=self.zmiana)
        sp.pack(side='left')
        sp.bind('<Return>', lambda e: self.zmiana())
        sp.bind('<FocusOut>', lambda e: self.zmiana())
        ttk.Button(rz, text='Losuj', command=self.losuj).pack(side='left', padx=(6, 0))
        self.v, self.l_wart = {}, {}
        if self.SUWAKI or self.WYBORY or self.PRZELACZNIKI:
            nag('Ustawienia')
        for k, podpis, opcje in self.WYBORY:
            tk.Label(pas, text=podpis, bg=C['panel'], fg=C['fg'], font=F_MALY, anchor='w').pack(
                fill='x', padx=10, pady=(8, 0))
            self.v[k] = tk.StringVar(value=str(self.DOMYSLNE[k]))
            for war, opis in opcje:
                ttk.Radiobutton(pas, text=opis, value=str(war), variable=self.v[k], command=self.zmiana).pack(
                    anchor='w', padx=14)
        for k, podpis, od, do, krok, pokaz in self.SUWAKI:
            tk.Label(pas, text=podpis, bg=C['panel'], fg=C['fg'], font=F_MALY, anchor='w').pack(
                fill='x', padx=10, pady=(6, 0))
            wiersz = tk.Frame(pas, bg=C['panel'])          # suwak + wartość pod podpisem (długie EN/RU się mieszczą)
            wiersz.pack(fill='x', padx=10)
            self.l_wart[k] = tk.Label(wiersz, text='', bg=C['panel'], fg=C['accent'], font=F_MALY)
            self.l_wart[k].pack(side='right', padx=(6, 0))
            self.v[k] = tk.DoubleVar(value=self.DOMYSLNE[k])
            ttk.Scale(wiersz, from_=od, to=do, variable=self.v[k], orient='horizontal',
                      command=lambda e, k=k, krok=krok: self._suwak(k, krok)).pack(side='left', fill='x', expand=True)
        for k, podpis in self.PRZELACZNIKI:
            self.v[k] = tk.BooleanVar(value=bool(self.DOMYSLNE[k]))
            ttk.Checkbutton(pas, text=podpis, variable=self.v[k], command=self.zmiana).pack(anchor='w', padx=10,
                                                                                            pady=(6, 0))
        if self.START:                             # miejsce startu gracza: lista z planu (sale, komory...)
            wyglad.naglowek(pas, 'Start gracza').pack(fill='x', padx=10, pady=(10, 2))
            self.v_start = tk.StringVar()
            self.cb_start = ttk.Combobox(pas, textvariable=self.v_start, state='readonly')
            self.cb_start.pack(fill='x', padx=10)
            self.cb_start.bind('<<ComboboxSelected>>', self._wybrano_start)
            wyglad.podpowiedz(pas, 'Czerwony trójkąt na planie = miejsce, w którym gracz zaczyna.').pack(
                fill='x', padx=10, pady=(2, 0))
        if self.v or self.START:
            ttk.Button(pas, text='Domyślne', command=self.domyslne).pack(fill='x', padx=10, pady=(10, 0))
        self.l_opis = wyglad.podpowiedz(pas, szer=260)
        self.l_opis.pack(fill='x', padx=10, pady=(12, 0))
        if self.PLENER:
            self.b_zastosuj = ttk.Button(pas, text='Zastosuj (mapa od nowa)', command=self.zastosuj)
            self.b_zastosuj.pack(fill='x', padx=10, pady=(12, 0))
        if self.PODGLAD:
            ttk.Button(pas, text=self.PODGLAD, command=self.podglad).pack(fill='x', padx=10, pady=(6, 0))
        self.b_buduj = ttk.Button(pas, text='Zbuduj mapę i moduł', style='Glowny.TButton', command=self.buduj)
        self.b_buduj.pack(fill='x', padx=10, pady=(6, 0))
        uwagi = [self.UWAGA] if self.UWAGA else []          # osobne etykiety: każda tłumaczy się w całości
        if self.PLENER:
            uwagi.append('„Zastosuj” robi mapę od nowa: ręczne zmiany w kreatorze i w Blenderze przepadają.')
        for u in uwagi:
            wyglad.podpowiedz(pas, u).pack(fill='x', padx=10, pady=(4, 0))
        tk.Frame(pas, bg=C['panel'], height=6).pack()
        self.panel_dodatki(pas)
        tk.Frame(pas, bg=C['panel'], height=10).pack()
        self.c = tk.Canvas(t, bg=C['plotno'], highlightthickness=0)
        self.c.pack(side='left', fill='both', expand=True)
        self.c.bind('<Configure>', lambda e: self._pokaz())

    def _suwak(self, k, krok):
        v = round(round(self.v[k].get() / krok) * krok, 3)
        if abs(v - self.v[k].get()) > 1e-9:
            self.v[k].set(v)
        self._opisz()
        if self._po:                                         # przeliczenie po zatrzymaniu suwaka
            self.top.after_cancel(self._po)
        self._po = self.top.after(600, self.zmiana)

    def _opisz(self):
        for k, podpis, od, do, krok, pokaz in self.SUWAKI:
            self.l_wart[k].config(text=pokaz(float(self.v[k].get())))
        r = self.rozmiar()
        self.l_rozmiar.config(text=f'rozmiar: {dict(self.ROZMIARY).get(r, r)}')

    def _odswiez_liste(self):
        self.lista.delete(0, 'end')
        self._mapy = self.mapy()
        for k, (ts, nazwa) in enumerate(self._mapy):
            self.lista.insert('end', f'{nazwa}  ({ts})')
            if ts == self.ts:
                self.lista.selection_set(k)
                self.lista.see(k)

    def _z_listy(self, e=None):
        sel = self.lista.curselection()
        if sel and self._mapy[sel[0]][0] != self.ts:
            self.otworz(self._mapy[sel[0]][0])

    def _tytul(self):
        if self.cfg:
            self.top.title(f'{self.NAZWA} — {self.cfg.get("NAME", self.ts)} ({self.ts}, moduł '
                           f'{self.cfg.get("MODUL", "")})')
        elif self.nowa_nazwa:
            self.top.title(f'{self.NAZWA} — {self.nowa_nazwa} (nowa, jeszcze nie zapisana: „Zastosuj”)')

    # ------------------------------------------------------------------ parametry
    def parametry(self):
        p = {}
        for k, *_ in self.SUWAKI:
            p[k] = float(self.v[k].get())
        for k, podpis, opcje in self.WYBORY:
            typ = type(self.DOMYSLNE[k])
            p[k] = typ(self.v[k].get())
        for k, _ in self.PRZELACZNIKI:
            p[k] = bool(self.v[k].get())
        if self.START:
            p['start'] = int(self._start_wart)
        return p

    def ustaw_parametry(self, d):
        self._start_wart = int(d.get('start', 0) or 0)
        for k in self.v:
            war = d.get(k, self.DOMYSLNE[k])
            self.v[k].set(str(war) if isinstance(self.v[k], tk.StringVar) else war)

    def rozmiar(self):
        if self.PLENER and self.cfg:
            return (self.cfg.get('KREATOR') or {}).get('rozmiar', self.ROZMIAR)
        return self.v_rozmiar.get()

    def ziarno(self):
        try:
            return max(1, int(self.v_ziarno.get()))
        except (tk.TclError, ValueError):
            return 1

    def domyslne(self):
        self.ustaw_parametry({})
        self.zmiana()

    def losuj(self):
        import random
        self.v_ziarno.set(random.randint(1, 99999))
        self.zmiana()

    def zmiana(self):
        self._opisz()
        if not self.PLENER:
            self.zapisz()
        self.po_zmianie()
        self.przelicz()

    # ------------------------------------------------------------------ mapy
    def mapy(self):
        out = []
        for fn in sorted(os.listdir(MAPY)):
            if fn.endswith('.json'):
                try:
                    c = wczytaj_mape(fn[:-5])
                except (OSError, ValueError):
                    continue
                if self.jest_moja(c):
                    out.append((fn[:-5], c.get('NAME', fn[:-5])))
        return out

    def nowa(self):
        """okno: nazwa + rozmiar; podziemia: mapa od razu; plener: dopiero „Zastosuj”"""
        d = tk.Toplevel(self.top, bg=C['bg'])
        d.title(self.NOWA.rstrip('…'))
        d.transient(self.top)
        d.resizable(False, False)
        tk.Label(d, text='Nazwa (w grze)', bg=C['bg'], fg=C['fg'], font=F_TXT).grid(row=0, column=0, sticky='w',
                                                                                   padx=12, pady=(12, 4))
        v_n = tk.StringVar(value=self.NOWA_NAZWA)
        e = ttk.Entry(d, textvariable=v_n, width=30)
        e.grid(row=0, column=1, sticky='w', padx=(0, 12), pady=(12, 4))
        v_r = tk.StringVar(value=self.v_rozmiar.get() or (self.ROZMIARY[0][0] if self.ROZMIARY else ''))
        if self.ROZMIARY:
            tk.Label(d, text='Rozmiar', bg=C['bg'], fg=C['fg'], font=F_TXT).grid(row=1, column=0, sticky='nw',
                                                                                padx=12, pady=4)
            f = tk.Frame(d, bg=C['bg'])
            f.grid(row=1, column=1, sticky='w', pady=4)
            for k, opis in self.ROZMIARY:
                tk.Radiobutton(f, text=opis, value=k, variable=v_r, bg=C['bg'], fg=C['fg'], selectcolor=C['tile'],
                               activebackground=C['bg'], activeforeground=C['fg'], font=F_MALY,
                               anchor='w').pack(anchor='w')
        wynik = {}

        def ok(*a):
            if v_n.get().strip():
                wynik.update(nazwa=v_n.get().strip(), rozmiar=v_r.get())
                d.destroy()
        przyc = tk.Frame(d, bg=C['bg'])
        przyc.grid(row=2, column=0, columnspan=2, sticky='e', padx=12, pady=12)
        ttk.Button(przyc, text='Anuluj', command=d.destroy).pack(side='right', padx=(6, 0))
        ttk.Button(przyc, text='Utwórz', style='Glowny.TButton', command=ok).pack(side='right')
        e.bind('<Return>', ok)
        e.select_range(0, 'end')
        e.focus_set()
        d.grab_set()
        self.top.wait_window(d)
        if not wynik:
            if not self.ts and not self.nowa_nazwa:
                self.top.destroy()
            return
        if self.PLENER:
            self.ts, self.cfg = None, None
            self.nowa_nazwa = wynik['nazwa']
            self.v_rozmiar.set(wynik['rozmiar'])
            self._tytul()
            self._odswiez_liste()
            self.zmiana()
            return
        ts = wolny_tileset(self.PRZEDROSTEK)
        cfg = self.nowa_cfg(ts, wynik['nazwa'], wynik['rozmiar'])
        cfg[self.KLUCZ] = {'ziarno': 1, 'rozmiar': wynik['rozmiar'], **self.DOMYSLNE}
        zapisz_mape(ts, cfg)
        self.otworz(ts)

    def otworz(self, ts):
        self.ts, self.nowa_nazwa = ts, None
        self.cfg = wczytaj_mape(ts)
        k = self.cfg.get(self.KLUCZ) or {}
        if self.PLENER and 'ziarno' not in k:
            k = {**k, 'ziarno': (self.cfg.get('KREATOR') or {}).get('ziarno', 1)}
        self.v_ziarno.set(int(k.get('ziarno', 1)))
        if k.get('rozmiar') and not self.PLENER:
            self.v_rozmiar.set(k['rozmiar'])
        self.ustaw_parametry(k)
        self._tytul()
        self._odswiez_liste()
        self._opisz()
        self.po_zmianie()
        self.przelicz()

    def zapisz(self):
        """podziemia: parametry do mapy od razu"""
        if not self.cfg or self.PLENER:
            return bool(self.cfg)
        self.cfg[self.KLUCZ] = {'ziarno': self.ziarno(), 'rozmiar': self.v_rozmiar.get(), **self.parametry()}
        zapisz_mape(self.ts, self.cfg)
        return True

    # ------------------------------------------------------------------ plan (w tle)
    def przelicz(self):
        self._licznik += 1
        nr = self._licznik
        z, r, P = self.ziarno(), self.rozmiar(), self.parametry()
        self.l_opis.config(text='liczę plan…', fg=C['dim'])
        q = queue.Queue()
        path = os.path.join(tempfile.gettempdir(), f'kreator_{self.TYP}_plan_{os.getpid()}_{nr % 2}.png')

        def praca():
            try:
                q.put((self.plan(z, r, P, path), path))
            except Exception as e:
                import traceback
                traceback.print_exc()
                q.put(e)
        threading.Thread(target=praca, daemon=True).start()

        def odbierz():
            if nr != self._licznik:
                return
            try:
                w = q.get_nowait()
            except queue.Empty:
                self.top.after(100, odbierz)
                return
            except tk.TclError:
                return
            if isinstance(w, Exception):
                self.l_opis.config(text=f'błąd planu: {w}', fg=C['bad'])
                return
            opis, p = w
            if self.START and self._starty_nowe:
                self._starty = self._starty_nowe
                self._pokaz_starty()
            from PIL import Image
            with Image.open(p) as im:
                self.zdjecie = im.copy()
            self.l_opis.config(fg=C['dim'], text=opis or '')
            self._pokaz()
        odbierz()

    def _pokaz_starty(self):
        """lista startów z ostatniego planu; zaznaczony bieżący (gdy go już nie ma w układzie: domyślny)"""
        import jezyk
        nazwy = [jezyk.t(n) for _, n in self._starty]
        self.cb_start['values'] = nazwy
        wart = [w for w, _ in self._starty]
        i = wart.index(self._start_wart) if self._start_wart in wart else 0
        self.v_start.set(nazwy[i])

    def _wybrano_start(self, e=None):
        import jezyk
        nazwy = [jezyk.t(n) for _, n in self._starty]
        if self.v_start.get() in nazwy:
            self._start_wart = self._starty[nazwy.index(self.v_start.get())][0]
            self.zmiana()

    def _pokaz(self):
        if self.zdjecie is None:
            return
        from PIL import Image, ImageTk
        w, h = max(50, self.c.winfo_width()), max(50, self.c.winfo_height())
        im = self.zdjecie.copy()
        im.thumbnail((w - 20, h - 20), Image.LANCZOS)
        self._tk = ImageTk.PhotoImage(im)
        self.c.delete('all')
        self.c.create_image(w // 2, h // 2, image=self._tk)

    # ------------------------------------------------------------------ podgląd, zastosuj, budowa
    def podglad(self):
        self.zapisz()
        z, r, P = self.ziarno(), self.rozmiar(), self.parametry()
        kat = os.path.join(tempfile.gettempdir(), f'kreator_{self.TYP}_podglad_{os.getpid()}')
        os.makedirs(kat, exist_ok=True)
        okno_obrazow(self.top, f'{self.NAZWA}: {self.PODGLAD.lower()}',
                     lambda: self.podglad_obrazy(z, r, P, kat))

    def zastosuj(self):
        """plener: mapa od nowa w generatorze z tymi ustawieniami"""
        nazwa = self.cfg.get('NAME') if self.cfg else self.nowa_nazwa
        if not nazwa:
            return
        if self.cfg and not messagebox.askyesno(
                'Zastosuj', f'Mapa „{nazwa}” powstanie od nowa z tymi ustawieniami.\nRęczne zmiany tej mapy '
                '(drogi, budynki, pędzle, Blender) przepadną. Dalej?', parent=self.top):
            return
        g = self.glowne
        if g is not None and self.ts and g.ts == self.ts and getattr(g, 'zmieniony', False):
            messagebox.showinfo('Zastosuj', 'Ta mapa ma niezapisane zmiany w kreatorze — przepadną przy „Zastosuj”.',
                                parent=self.top)
        typ = self.typ_zastosuj()
        cmd = ['kreator_obszarow/generator.py', '--nazwa', nazwa, '--rozmiar', self.rozmiar(), '--typ', typ,
               '--ziarno', str(self.ziarno()), '--parametry', json.dumps(self.parametry())]

        def po(ok, d):
            if not ok:
                return
            ts = next((t for t, n in self.mapy() if n == nazwa), None)
            if ts:
                self.otworz(ts)
                if g is not None:
                    try:
                        g.zmieniony = False
                        g.otworz(ts)
                    except Exception:
                        pass
        okno_logu(self.top, f'{self.NAZWA} „{nazwa}”: mapa od nowa', cmd, po, self.b_zastosuj,
                  gotowe='Mapa gotowa — otwarta w kreatorze.')

    def typ_zastosuj(self):
        """typ mapy dla generatora: typ otwartej mapy albo TYP (pola: z wyboru stylu)"""
        return (self.cfg.get('KREATOR') or {}).get('typ', self.TYP) if self.cfg else self.TYP

    def buduj(self):
        if not self.ts:
            messagebox.showinfo('Zbuduj', 'Najpierw „Zastosuj”.', parent=self.top)
            return
        if not self.zapisz():
            return
        modul = self.cfg.get('MODUL', '')
        if modul_otwarty(modul):
            messagebox.showwarning('Zbuduj', f"Moduł {modul} jest otwarty w D'jinni. Zamknij go (Close Module) "
                                   'i spróbuj jeszcze raz.', parent=self.top)
            return
        cmd = ['kreator_obszarow/generator.py', '--projekt', self.ts, '--modul'] if self.PLENER else \
            [self.POLECENIE_BUDOWY, '--config', self.ts, '--modul']
        okno_logu(self.top, f'Budowa: {self.cfg.get("NAME", self.ts)}', cmd, None, self.b_buduj,
                  gotowe=f"Moduł {modul}.adv gotowy — uruchom go w grze albo w D'jinni.")
