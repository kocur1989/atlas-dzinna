# -*- coding: utf-8 -*-
r"""Język interfejsu Kreatora obszarów (PL / EN / RU) i rozmiar tekstu.

Kod okien pisze teksty po polsku jak dotąd. Tłumaczy je jedna nakładka na tkinter (zainstaluj()):
każdy tekst, który trafia do etykiety, przycisku, menu, tytułu okna albo okienka komunikatu, przechodzi
przez t(). Tłumaczenia: jezyki\<kod>.json, {"tekst polski": "tłumaczenie"}. Klucze z {0}, {1}... to wzory
dla tekstów składanych w kodzie (f-stringi): "Teraz: {0} budynków" pasuje do "Teraz: 12 budynków".
Brak tłumaczenia = tekst polski (nic się nie psuje).

Ustawienia w ustawienia.json: "jezyk" (pl/en/ru), "skala" (rozmiar tekstu, 1.0 / 1.15 / 1.3).
usage: jezyk.py --klucze   lista tekstów do tłumaczenia (jezyki\_klucze.json, z plików okien)"""
import json, os, re, sys

KREATOR = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(KREATOR, 'jezyki')
JEZYKI = {'pl': 'Polski', 'en': 'English', 'ru': 'Русский'}
SKALE = {'1.0': '100%', '1.15': '115%', '1.3': '130%'}

_stan = {'jezyk': 'pl', 'slownik': {}, 'wzory': [], 'cache': {}}


# ---------------------------------------------------------------- wybór języka

def jezyk_systemu():
    """pl / ru / en z języka interfejsu Windows (podpowiedź przy pierwszym uruchomieniu)"""
    try:
        import ctypes
        lid = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        return {0x15: 'pl', 0x19: 'ru', 0x22: 'ru', 0x23: 'ru'}.get(lid, 'en')
    except Exception:
        return 'pl'


def zapisany():
    import sciezki
    j = sciezki.wczytaj().get('jezyk')
    return j if j in JEZYKI else None


def biezacy():
    return _stan['jezyk']


def ustaw(kod):
    """przełącza tłumaczenie w działającym programie (już otwarte okna zostają w starym języku)"""
    kod = kod if kod in JEZYKI else 'pl'
    _stan.update(jezyk=kod, slownik={}, wzory=[], cache={})
    if kod == 'pl':
        return
    try:
        with open(os.path.join(FOLDER, kod + '.json'), encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d = {k: v for k, v in d.items() if isinstance(v, str) and v and not k.startswith('_')}
    _stan['slownik'] = d
    wzory = []
    for k, v in d.items():
        if re.search(r'\{\d+\}', k):
            czesci = re.split(r'(\{\d+\})', k)
            rx = ''.join(f'(?P<p{c[1:-1]}>.+?)' if re.fullmatch(r'\{\d+\}', c) else re.escape(c) for c in czesci)
            try:
                wzory.append((re.compile('^' + rx + '$', re.S), v))
            except re.error:
                pass
    wzory.sort(key=lambda w: -len(w[0].pattern))           # dłuższy (dokładniejszy) wzór najpierw
    _stan['wzory'] = wzory


def t(s):
    """tłumaczenie tekstu z interfejsu; nieznany tekst wraca bez zmian"""
    if _stan['jezyk'] == 'pl' or not isinstance(s, str) or not s.strip():
        return s
    c = _stan['cache']
    if s in c:
        return c[s]
    w = _tlumacz(s)
    if len(c) > 5000:
        c.clear()
    c[s] = w
    return w


def _tlumacz(s):
    d = _stan['slownik']
    if s in d:
        return d[s]
    rdzen = s.strip()
    if rdzen != s and rdzen in d:                          # spacje / nowe linie na brzegach zostają
        i = s.index(rdzen)
        return s[:i] + d[rdzen] + s[i + len(rdzen):]
    for rx, v in _stan['wzory']:
        m = rx.match(s)
        if m:
            wynik = v
            for k, x in m.groupdict().items():
                wynik = wynik.replace('{' + k[1:] + '}', t(x) if not re.fullmatch(r'[\d\s.,:%+\-–x×]*', x) else x)
            return wynik
    if '\n' in s:                                          # tekst sklejony z kilku: linia po linii
        linie = s.split('\n')
        nowe = [t(l) for l in linie]
        if nowe != linie:
            return '\n'.join(nowe)
    czesci = re.split(r'(\s{2,}|\s*\[|\]\s*|\s+·\s+)', s)   # 'podpowiedź   [wykryte: ...]', '1  Podnieś'
    if len(czesci) > 1:
        nowe = [t(c) if i % 2 == 0 else c for i, c in enumerate(czesci)]
        if nowe != czesci:
            return ''.join(nowe)
    m = re.match(r'^([a-z]{1,4}\d{2,4}[a-z]?\s+)(\S.*)$', s, re.S)  # 'br003 Dom' (identyfikator modelu + nazwa)
    if m and t(m.group(2)) != m.group(2):
        return m.group(1) + t(m.group(2))
    m = re.match(r'^([^a-ząćęłńóśźż\s]{1,2}\s+)(\S.*)$', s, re.S)   # '✓ gra znaleziona' (znak, nie słowo)
    if m and t(m.group(2)) != m.group(2):
        return m.group(1) + t(m.group(2))
    m = re.match(r'^(.*?\S)(\s*[*:…]+)$', s, re.S)          # 'Folder gry *'
    if m and t(m.group(1)) != m.group(1):
        return t(m.group(1)) + m.group(2)
    m = re.match(r'^(.*?\S)(\s*\(([^()]*)\))$', s, re.S)    # 'Wiejska (4 m)', 'Dom (z drzwiami)'
    if m:
        a, b = t(m.group(1)), t(m.group(3))
        if (a, b) != (m.group(1), m.group(3)):
            return a + m.group(2).replace('(' + m.group(3) + ')', '(' + b + ')')
    return s


# ---------------------------------------------------------------- nakładka na tkinter

def zainstaluj():
    """raz na proces: teksty widżetów, tytuły okien i komunikaty przechodzą przez t()"""
    import tkinter as tk
    from tkinter import messagebox
    if getattr(tk.Misc, '_zw_jezyk', False):
        return
    stare_opcje = tk.Misc._options

    def _options(self, cnf, kw=None):
        if _stan['jezyk'] != 'pl':
            for d in (cnf, kw):
                if isinstance(d, dict):
                    for k in ('text', 'label'):
                        if isinstance(d.get(k), str):
                            d[k] = t(d[k])
        return stare_opcje(self, cnf, kw)
    tk.Misc._options = _options

    stare_set = tk.Misc.__setitem__

    def __setitem__(self, klucz, wartosc):
        if klucz in ('text', 'label') and isinstance(wartosc, str):
            wartosc = t(wartosc)
        return stare_set(self, klucz, wartosc)
    tk.Misc.__setitem__ = __setitem__

    stary_tytul = tk.Wm.wm_title

    def wm_title(self, string=None):
        return stary_tytul(self, t(string) if isinstance(string, str) else string)
    tk.Wm.wm_title = tk.Wm.title = wm_title

    stary_show = messagebox._show

    def _show(title=None, message=None, *a, **kw):
        if 'detail' in kw:
            kw['detail'] = t(kw['detail'])
        return stary_show(t(title), t(message), *a, **kw)
    messagebox._show = _show
    _listy_wyboru()
    tk.Misc._zw_jezyk = True


def _listy_wyboru():
    """ttk.Combobox z textvariable: lista pokazuje tłumaczenia, a zmienna (i to, co kod porównuje i zapisuje
    do mapy) zostaje z polską wartością. Pomocnicza zmienna wyświetlania jest powiązana z oryginalną w obie strony."""
    import tkinter as tk
    from tkinter import ttk
    Stary = ttk.Combobox

    class Combobox(Stary):
        def __init__(self, master=None, **kw):
            self._zw_v = None
            v = kw.get('textvariable')
            if _stan['jezyk'] != 'pl' and isinstance(v, tk.StringVar):
                self._zw_v, self._zw_d, self._zw_mapa, self._zw_cicho = v, tk.StringVar(master), {}, False
                kw['textvariable'] = self._zw_d
                if 'values' in kw:
                    kw['values'] = self._zw_wartosci(kw['values'])
                self._zw_z_v()
                v.trace_add('write', lambda *a: self._zw_z_v())
                self._zw_d.trace_add('write', lambda *a: self._zw_z_d())
            Stary.__init__(self, master, **kw)

        def _zw_wartosci(self, wartosci):
            if isinstance(wartosci, str):
                return wartosci
            out, self._zw_mapa = [], {}
            for w in wartosci:
                w = str(w)
                d = t(w)
                if d in self._zw_mapa and self._zw_mapa[d] != w:       # dwa różne teksty -> to samo tłumaczenie
                    d = w
                self._zw_mapa[d] = w
                out.append(d)
            return out

        def _zw_z_v(self):
            if self._zw_cicho:
                return
            w = self._zw_v.get()
            d = next((k for k, x in self._zw_mapa.items() if x == w), None) or t(w)
            self._zw_cicho = True
            try:
                self._zw_d.set(d)
            finally:
                self._zw_cicho = False

        def _zw_z_d(self):
            if self._zw_cicho:
                return
            d = self._zw_d.get()
            self._zw_cicho = True
            try:
                self._zw_v.set(self._zw_mapa.get(d, d))
            finally:
                self._zw_cicho = False

        def configure(self, cnf=None, **kw):
            if self._zw_v is not None:
                if isinstance(cnf, dict) and 'values' in cnf:
                    cnf = dict(cnf, values=self._zw_wartosci(cnf['values']))
                if 'values' in kw:
                    kw['values'] = self._zw_wartosci(kw['values'])
                    r = Stary.configure(self, cnf, **kw)
                    self._zw_z_v()
                    return r
            return Stary.configure(self, cnf, **kw)
        config = configure

        def __setitem__(self, klucz, wartosc):
            if klucz == 'values' and self._zw_v is not None:
                self.configure(values=wartosc)
            else:
                Stary.__setitem__(self, klucz, wartosc)

        def get(self):
            return self._zw_v.get() if self._zw_v is not None else Stary.get(self)

        def set(self, wartosc):
            if self._zw_v is not None:
                self._zw_v.set(wartosc)
            else:
                Stary.set(self, wartosc)

    ttk.Combobox = Combobox


def skala():
    import sciezki
    s = sciezki.wczytaj().get('skala', '1.0')
    return s if s in SKALE else '1.0'


def przygotuj(root=None):
    """start procesu z oknem: język z ustawień + nakładka; z root także rozmiar tekstu"""
    ustaw(zapisany() or 'pl')
    zainstaluj()
    if root is not None:
        try:
            s = float(skala())
            if s != 1.0:
                root.tk.call('tk', 'scaling', root.tk.call('tk', 'scaling') * s)
        except Exception:
            pass


# ---------------------------------------------------------------- lista tekstów do tłumaczenia

PLIKI_OKIEN = ['kreator_obszarow/okno.py', 'kreator_obszarow/woda_edycja.py', 'kreator_obszarow/o_programie.py',
               'kreator_obszarow/obiekty.py', 'kreator_obszarow/okno_generatora.py', 'woda_suwaki.py', 'drogi.py',
               'sciezki.py']
# z plików logiki tylko nazwy pokazywane w oknach (cały plik dałby setki komunikatów z logu)
ZMIENNE = {'kreator_obszarow/generator.py': ('TYPY', 'UKSZTALTOWANIE', 'PROPORCJE', 'ROZMIARY'),
           'jaskinia_gen.py': ('OPIS', 'ROZMIARY'),             # listy wyboru „Opisu jaskini”
           'pola_siec.py': ('NAZWY',)}                          # użytki w opisie planu „Pola…”


def pliki_okien():
    """stała lista + każde okno kreator_obszarow/*_okno.py (nowe okno samo trafia do tłumaczeń)"""
    import glob
    okna = sorted(os.path.relpath(p, KREATOR).replace(os.sep, '/')
                  for p in glob.glob(os.path.join(KREATOR, 'kreator_obszarow', '*_okno.py')))
    return PLIKI_OKIEN + [p for p in okna if p not in PLIKI_OKIEN]


def klucze():
    """teksty z plików okien: stałe i wzory f-stringów ({0}, {1}...)"""
    import ast
    out = {}
    for p in pliki_okien() + list(ZMIENNE):
        pelna = os.path.join(KREATOR, p)
        if not os.path.isfile(pelna):
            continue
        drzewo = ast.parse(open(pelna, encoding='utf-8').read())
        if p in ZMIENNE:                          # tylko wartości wskazanych zmiennych modułu
            drzewo = ast.Module(body=[n for n in drzewo.body if isinstance(n, ast.Assign) and any(
                isinstance(c, ast.Name) and c.id in ZMIENNE[p] for c in n.targets)], type_ignores=[])
        doc = set()
        for n in ast.walk(drzewo):
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and \
                    isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant):
                doc.add(id(n.body[0].value))
        w_fstr = set()
        for n in ast.walk(drzewo):
            if isinstance(n, ast.JoinedStr):
                czesci, i = [], 0
                for v in n.values:
                    w_fstr.add(id(v))
                    if isinstance(v, ast.Constant):
                        czesci.append(str(v.value))
                    else:
                        czesci.append('{%d}' % i)
                        i += 1
                s = ''.join(czesci)
                if _do_tlumaczenia(s.replace('{', '').replace('}', '')):
                    out.setdefault(s, f'{p}:{n.lineno}')
        for n in ast.walk(drzewo):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc and id(n) not in w_fstr:
                if _do_tlumaczenia(n.value):
                    out.setdefault(n.value, f'{p}:{n.lineno}')
    return out


def _do_tlumaczenia(s):
    s2 = s.strip()
    if len(s2) < 2 or not re.search(r'[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż]{2,}', s2):
        return False
    if re.fullmatch(r'[a-z0-9_./\\:*%-]+', s2):              # klucze, nazwy plików, opcje
        return False
    if re.search(r'\.(py|json|adv|bat|exe|npy|png|dds|mdb|set|are|git|txt)$', s2) and ' ' not in s2:
        return False
    if re.fullmatch(r'[A-Z0-9_]+|#[0-9a-fA-F]{6}|\{[0-9A-F-]+\}|[A-Za-z]+-\{0\}|[A-Za-z]+\d+[A-Za-z0-9]*', s2):
        return False                                          # stałe, kolory, GUID, nazwy z numerem
    if s2.startswith(('HKEY_', 'KEY_', 'mailto:', 'SOFTWARE\\', 'Software\\', 'C:\\')):
        return False                                          # rejestr, adresy, ścieżki
    return True


if __name__ == '__main__':
    if '--klucze' in sys.argv:
        k = klucze()
        os.makedirs(FOLDER, exist_ok=True)
        with open(os.path.join(FOLDER, '_klucze.json'), 'w', encoding='utf-8') as f:
            json.dump(k, f, ensure_ascii=False, indent=1)
        print(len(k), 'tekstów ->', os.path.join(FOLDER, '_klucze.json'))
