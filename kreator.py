# -*- coding: utf-8 -*-
r"""Start samodzielnego Kreatora obszarów (etap D): jedno wejście dla Pythona i dla exe.

  kreator.py / kreator.exe                     okno kreatora
  kreator.py --uruchom <skrypt.py> [args]      skrypt kreatora z dysku jako __main__ (tak budowa, paczka i zasoby
                                               uruchamiają swoje kroki w exe: kreator_konsola.exe --uruchom ...)
Kod zostaje na dysku obok exe (kreator_obszarow\, modul\, _assety\, budynki_gry\, *.py), więc ścieżki
liczone od __file__ działają tak samo jak w Pythonie; exe niesie tylko interpreter i biblioteki (numpy, scipy,
pillow, tkinter). Wszystkie katalogi kodu trafiają do sys.path tutaj, raz."""
import os, runpy, sys

ZAMROZONY = bool(getattr(sys, 'frozen', False))
BAZA = os.path.dirname(sys.executable) if ZAMROZONY else os.path.dirname(os.path.abspath(__file__))
KATALOGI_KODU = ('', 'kreator_obszarow', '_assety', 'modul', 'budynki_gry')


def sciezki_kodu():
    for k in reversed(KATALOGI_KODU):
        p = os.path.normpath(os.path.join(BAZA, k))
        if p not in sys.path:
            sys.path.insert(0, p)


def _bez_konsoli():
    """exe okienkowy nie ma stdout/stderr: print() i reconfigure() trafiają do pliku logu"""
    if sys.stdout is None or sys.stderr is None:
        f = open(os.path.join(BAZA, 'kreator_log.txt'), 'w', encoding='utf-8', buffering=1)
        sys.stdout = sys.stdout or f
        sys.stderr = sys.stderr or f


def main(argv):
    sciezki_kodu()
    if len(argv) > 2 and argv[1] == '--uruchom':
        skrypt = os.path.abspath(argv[2])
        sys.argv = [skrypt] + argv[3:]
        sys.path.insert(0, os.path.dirname(skrypt))           # jak python <skrypt>: jego katalog na początku
        runpy.run_path(skrypt, run_name='__main__')
        return
    _bez_konsoli()
    os.chdir(BAZA)
    import tkinter as tk                                       # ekran startowy przed ciężkimi importami okna
    root = tk.Tk()
    root.withdraw()
    import ekran_startowy
    ekran = ekran_startowy.pokaz(root)
    if ekran:
        ekran.status('Wczytywanie programu…')
    import okno
    okno.main(root, ekran)


if __name__ == '__main__':
    main(sys.argv)
