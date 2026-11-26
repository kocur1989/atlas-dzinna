# -*- coding: utf-8 -*-
r"""System\restype.ini gry: Path0="OVERRIDE:\Meshes" dla OCT i WOB (to samo co dopisz_restype.ps1 z paczka.py
i moduł 'meshes' Fix Packa). Dzięki temu gra i D'jinni czytają kolizję (.oct) i nawigację (.wob) nowych map
z Data\Meshes, także gdy D'jinni przy zapisie modułu wytnie je z .adv. Bez tej linii czysta gra wywraca się na
module bez oct/wob w środku (kreator wkłada je do modułu przy każdej budowie — napraw_modul).
Kopia przed zmianą: restype.ini.przed_oct_wob.
usage: restype.py [--dopisz] [folder gry]"""
import os, re, shutil, sys

LINIA = 'Path0="OVERRIDE:\\Meshes"'
_EXT = re.compile(r'^\s*Extension=\.(oct|wob)\s*$', re.IGNORECASE)
_PATH0 = re.compile(r'^\s*Path0=', re.IGNORECASE)


def plik(gra):
    return os.path.join(gra, 'System', 'restype.ini')


def _przelicz(linie):
    out, n = [], 0
    for i, l in enumerate(linie):
        out.append(l)
        if _EXT.match(l):
            nast = linie[i + 1] if i + 1 < len(linie) else ''
            if not _PATH0.match(nast):
                out.append(LINIA)
                n += 1
    return out, n


def stan(gra):
    """(jest plik, ile linii brakuje): (True, 0) = w porządku"""
    p = plik(gra)
    if not os.path.isfile(p):
        return False, 0
    with open(p, encoding='latin1') as f:
        return True, _przelicz(f.read().splitlines())[1]


def dopisz(gra):
    """dopisuje brakujące linie (kopia obok); -> liczba dopisanych"""
    p = plik(gra)
    with open(p, encoding='latin1') as f:
        tekst = f.read()
    out, n = _przelicz(tekst.splitlines())
    if n:
        shutil.copyfile(p, p + '.przed_oct_wob')
        with open(p, 'w', encoding='latin1', newline='\r\n') as f:
            f.write('\n'.join(out) + ('\n' if tekst.endswith(('\n', '\r')) else ''))
    return n


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.stdout.reconfigure(encoding='utf-8')
    a = [x for x in sys.argv[1:] if x != '--dopisz']
    if a:
        gra = a[0]
    else:
        import sciezki
        gra = sciezki.GRA
    jest, brak = stan(gra)
    print(f'{plik(gra)}: ' + ('brak pliku' if not jest else 'w porządku' if not brak else f'brakuje {brak} linii'))
    if jest and brak and '--dopisz' in sys.argv:
        print(f'dopisano {dopisz(gra)} (kopia: restype.ini.przed_oct_wob)')
