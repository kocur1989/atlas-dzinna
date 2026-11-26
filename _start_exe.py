# -*- coding: utf-8 -*-
r"""Wejście exe (PyInstaller zamraża TEN plik, nie kreator.py): uruchamia kreator.py leżący obok exe, z dysku.
Dzięki temu zmiana kreator.py (np. katalogi kodu) działa bez przebudowy exe."""
import os, runpy, sys

if __name__ == '__main__':
    baza = os.path.dirname(sys.executable)
    sys.path.insert(0, baza)
    runpy.run_path(os.path.join(baza, 'kreator.py'), run_name='__main__')
