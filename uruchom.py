# -*- coding: utf-8 -*-
r"""Jak kreator uruchamia swoje skrypty w osobnym procesie (budowa, paczka, zasoby z gry) — w Pythonie i w exe.

  python:  [python.exe, -u, <skrypt>, args...]
  exe:     [kreator_konsola.exe, --uruchom, <skrypt>, args...]   (ten sam pakiet, kreator.py wykonuje skrypt z dysku)
Okno (kreator.exe) jest bez konsoli; procesy w tle idą przez kreator_konsola.exe, żeby miały stdout do logu.
ZAMROZONY = True w exe (PyInstaller)."""
import os, sys

KREATOR = os.path.dirname(os.path.abspath(__file__))
ZAMROZONY = bool(getattr(sys, 'frozen', False))
BEZ_OKNA = getattr(__import__('subprocess'), 'CREATE_NO_WINDOW', 0x08000000)


def _python():
    if ZAMROZONY:
        return [os.path.join(os.path.dirname(sys.executable), 'kreator_konsola.exe'), '--uruchom']
    exe = sys.executable
    if os.path.basename(exe).lower() == 'pythonw.exe':          # okno z dwukliku: dzieci przez python.exe
        exe = os.path.join(os.path.dirname(exe), 'python.exe')
    return [exe, '-u']


def polecenie(skrypt, *args):
    """lista argumentów Popen dla skryptu kreatora (ścieżka względem kreatora albo pełna)"""
    p = skrypt if os.path.isabs(skrypt) else os.path.join(KREATOR, os.path.normpath(skrypt))
    return _python() + [p] + [str(a) for a in args]


def srodowisko():
    return dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1')
