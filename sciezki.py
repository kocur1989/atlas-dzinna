# -*- coding: utf-8 -*-
r"""Ścieżki samodzielnego Kreatora obszarów (kreator_standalone) — bez ścieżek wpisanych na sztywno.

Wszystko pochodzi z ustawienia.json obok tego pliku (zapisuje je okno pierwszego uruchomienia,
kreator_obszarow\ustawienia_okno.py), a czego tam nie ma, jest wykrywane:

  gra      folder gry (System\witcher.exe): ustawienie -> zmienna W1_GRA -> rejestr GOG / Steam -> foldery nad
           kreatorem
  moduly   gdzie gra trzyma moduły (.adv): ustawienie -> Dokumenty publiczne\The Witcher
  blender  blender.exe (opcjonalny): ustawienie -> skojarzenie plików .blend -> Program Files\Blender Foundation
           (najnowszy) -> Steam
  zasoby   folder z zasobami zrobionymi z plików gry (budynki_gry\gra, podłoże, ...). Najpierw szukane w kreatorze,
           potem tutaj (tylko odczyt). Do etapu C (przygotowanie zasobów u użytkownika) wskazuje warsztat.
  wzor_adv tylko dla starych narzędzi wiersza poleceń (drzewa.py, mapa_obszaru.py); budowa modułu bierze wzory
           z plików gry (wzory_gry.py, etap B)

W skryptach (jak w warsztacie):  from sciezki import GRA, DATA, MODULY, PRZYGODA, w_kopii, zasob
usage: sciezki.py   pokazuje ścieżki i skąd pochodzą"""
import json, os

KREATOR = os.path.dirname(os.path.abspath(__file__))
EKSPERYMENT = KREATOR                       # nazwa jak w warsztacie (stare moduły jej używają)
PLIK = os.path.join(KREATOR, 'ustawienia.json')
GOG_ID = '1207658924'
STEAM_FOLDER = 'The Witcher Enhanced Edition'
KLUCZE = ('gra', 'moduly', 'blender', 'zasoby', 'wzor_adv')
INNE = ('jezyk', 'skala', 'konfiguracja', 'ekran_startowy')      # nie ścieżki: język interfejsu, rozmiar tekstu, pierwsza konfiguracja, ekran startowy (tak/nie)


class BrakSciezki(Exception):
    pass


# ---------------------------------------------------------------- ustawienia.json

def wczytaj():
    try:
        with open(PLIK, encoding='utf-8-sig') as f:
            d = json.load(f)
        return {k: v for k, v in d.items() if isinstance(v, str) and v.strip()}
    except (OSError, ValueError):
        return {}


def zapisz(ust):
    """ścieżki z ust (puste = wykrywaj); ustawienia nie-ścieżkowe (INNE) zostają z pliku, chyba że ust je podaje"""
    stare = wczytaj()
    d = {k: os.path.normpath(v) for k, v in ust.items() if k in KLUCZE and v}
    d.update({k: str(ust.get(k, stare.get(k))) for k in INNE if ust.get(k, stare.get(k))})
    with open(PLIK, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    _cache.clear()


def ustaw(**kw):
    """zmienia pojedyncze ustawienia, reszta pliku zostaje (wartość None usuwa)"""
    d = wczytaj()
    for k, v in kw.items():
        if v is None:
            d.pop(k, None)
        else:
            d[k] = v
    zapisz(d)


# ---------------------------------------------------------------- wykrywanie

def _rejestr(klucz, wartosc, galezie):
    try:
        import winreg
    except ImportError:
        return None
    for root in galezie:
        for widok in (0, getattr(winreg, 'KEY_WOW64_32KEY', 0)):
            try:
                with winreg.OpenKey(getattr(winreg, root), klucz, 0, winreg.KEY_READ | widok) as k:
                    return winreg.QueryValueEx(k, wartosc)[0]
            except OSError:
                pass
    return None


def jest_gra(d):
    return bool(d) and os.path.isfile(os.path.join(d, 'System', 'witcher.exe'))


def kandydaci_gry():
    """(folder, źródło) w kolejności sprawdzania"""
    out = [(wczytaj().get('gra'), 'ustawienia'), (os.environ.get('W1_GRA'), 'zmienna W1_GRA')]
    out.append((_rejestr(rf'SOFTWARE\GOG.com\Games\{GOG_ID}', 'path', ('HKEY_LOCAL_MACHINE',)), 'rejestr GOG'))
    steam = _rejestr(r'Software\Valve\Steam', 'SteamPath', ('HKEY_CURRENT_USER',))
    if steam:
        out.append((os.path.join(steam, 'steamapps', 'common', STEAM_FOLDER), 'rejestr Steam'))
    d = KREATOR
    for _ in range(4):
        if os.path.dirname(d) == d:
            break
        d = os.path.dirname(d)
        out.append((d, 'folder nad kreatorem'))
    return out


def znajdz_gre():
    for d, skad in kandydaci_gry():
        if jest_gra(d):
            return os.path.normpath(d), skad
    raise BrakSciezki('Nie znaleziono gry Wiedźmin (folderu z System\\witcher.exe). '
                      'Uruchom Atlas Dżinna i wskaż folder gry w oknie ustawień.')


def dokumenty_publiczne():
    """Dokumenty publiczne (zwykle C:\\Users\\Public\\Documents), z Windows, nie z założenia"""
    try:
        import ctypes, uuid
        from ctypes import wintypes
        guid = uuid.UUID('{ED4824AF-DCE4-45A8-81E2-FC7965083634}')          # FOLDERID_PublicDocuments
        buf = (ctypes.c_byte * 16).from_buffer_copy(guid.bytes_le)
        p = wintypes.LPWSTR()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(buf), 0, None, ctypes.byref(p)) == 0:
            wynik = p.value
            ctypes.windll.ole32.CoTaskMemFree(p)
            return wynik
    except Exception:
        pass
    return os.path.join(os.environ.get('PUBLIC', r'C:\Users\Public'), 'Documents')


def kandydaci_modulow():
    return [(wczytaj().get('moduly'), 'ustawienia'),
            (os.path.join(dokumenty_publiczne(), 'The Witcher'), 'Dokumenty publiczne')]


def znajdz_moduly():
    k = kandydaci_modulow()
    for d, skad in k:
        if d and os.path.isdir(d):
            return os.path.normpath(d), skad
    return os.path.normpath(k[-1][0]), k[-1][1] + ' (brak folderu)'


def _blender_z_polecenia(cmd):
    if not cmd:
        return None
    cmd = cmd.strip()
    exe = cmd[1:cmd.index('"', 1)] if cmd.startswith('"') else cmd.split(' ')[0]
    if exe.lower().endswith('blender-launcher.exe'):
        exe = os.path.join(os.path.dirname(exe), 'blender.exe')
    return exe if os.path.isfile(exe) else None


def kandydaci_blendera():
    out = [(wczytaj().get('blender'), 'ustawienia')]
    for klucz, galaz in ((r'Software\Classes\blendfile\shell\open\command', 'HKEY_CURRENT_USER'),
                         (r'blendfile\shell\open\command', 'HKEY_CLASSES_ROOT')):
        out.append((_blender_z_polecenia(_rejestr(klucz, '', (galaz,))), 'skojarzenie .blend'))
    for pf in {os.environ.get('ProgramFiles'), os.environ.get('ProgramW6432'), r'C:\Program Files'}:
        bf = os.path.join(pf or '', 'Blender Foundation')
        if pf and os.path.isdir(bf):              # najnowszy: plik .blend z 5.0 źle otwiera się w 4.2
            for d in sorted(os.listdir(bf), key=_wersja, reverse=True):
                out.append((os.path.join(bf, d, 'blender.exe'), 'Program Files'))
    steam = _rejestr(r'Software\Valve\Steam', 'SteamPath', ('HKEY_CURRENT_USER',))
    if steam:
        out.append((os.path.join(steam, 'steamapps', 'common', 'Blender', 'blender.exe'), 'Steam'))
    return out


def _wersja(nazwa):
    import re
    return tuple(int(x) for x in re.findall(r'\d+', nazwa)) or (0,)


def znajdz_blender():
    for p, skad in kandydaci_blendera():
        if p and os.path.isfile(p):
            return os.path.normpath(p), skad
    return None, 'nie znaleziono'


def znajdz_zasoby():
    z = wczytaj().get('zasoby')
    return (os.path.normpath(z), 'ustawienia') if z and os.path.isdir(z) else (None, 'brak (tylko kreator)')


def znajdz_wzor():
    w = wczytaj().get('wzor_adv')
    if w:
        return os.path.normpath(w), 'ustawienia'
    return os.path.join(znajdz_moduly()[0], 'przygoda.adv'), 'moduły\\przygoda.adv'


# ---------------------------------------------------------------- stałe liczone przy pierwszym użyciu

_cache = {}
_LICZONE = {
    'GRA': lambda: znajdz_gre()[0],
    'SYSTEM': lambda: os.path.join(__getattr__('GRA'), 'System'),
    'DATA': lambda: os.path.join(__getattr__('GRA'), 'Data'),
    'MODULY': lambda: znajdz_moduly()[0],
    'BLENDER': lambda: znajdz_blender()[0],
    'ZASOBY': lambda: znajdz_zasoby()[0],
    'PRZYGODA': lambda: znajdz_wzor()[0],
    'KOPIA': lambda: None,
    'ORYGINALY': lambda: None,
}


def __getattr__(nazwa):                        # PEP 562
    if nazwa not in _LICZONE:
        raise AttributeError(nazwa)
    if nazwa not in _cache:
        _cache[nazwa] = _LICZONE[nazwa]()
    return _cache[nazwa]


def zasob(*czesci):
    """plik/folder zasobów: najpierw w kreatorze, potem w folderze 'zasoby' (tylko odczyt); gdy nigdzie go nie ma,
    zwraca ścieżkę w kreatorze (tam powstanie po przygotowaniu zasobów)"""
    w_kreatorze = os.path.join(KREATOR, *czesci)
    if os.path.exists(w_kreatorze):
        return w_kreatorze
    z = __getattr__('ZASOBY')
    if z and os.path.exists(os.path.join(z, *czesci)):
        return os.path.join(z, *czesci)
    return w_kreatorze


def w_kopii(*czesci):
    """kopie robocze (np. moduł sprzed zmian): zawsze w kreatorze\\kopie"""
    return os.path.join(KREATOR, 'kopie', *czesci)


def wymagaj_kopii(nazwa='KOPIA'):
    raise BrakSciezki('Samodzielny kreator nie używa folderu kopii zapasowej warsztatu.')


def raport():
    """[(nazwa, ścieżka, źródło, ok)] dla okna ustawień i wiersza poleceń"""
    out = []
    try:
        g, s = znajdz_gre()
        out.append(('gra', g, s, True))
    except BrakSciezki:
        out.append(('gra', '', 'nie znaleziono', False))
    m, s = znajdz_moduly()
    out.append(('moduly', m, s, os.path.isdir(m)))
    b, s = znajdz_blender()
    out.append(('blender', b or '', s, bool(b)))
    z, s = znajdz_zasoby()
    out.append(('zasoby', z or '', s, bool(z)))
    return out


if __name__ == '__main__':
    print(f'ustawienia: {PLIK} ({"jest" if os.path.isfile(PLIK) else "brak"})')
    for n, p, s, ok in raport():
        print(f'{n:9} {"OK " if ok else "-- "} {p or "-"}   ({s})')
