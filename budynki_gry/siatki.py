# -*- coding: utf-8 -*-
r"""Krok „siatki” zasobów z gry: blender_biblioteka.przygotuj dla wszystkich budynków z katalog.json
(cache\blender\*.npz + tekstury\*.png), bez budowania biblioteki .blend. Osobny plik zamiast python -c,
bo exe (kreator_konsola.exe --uruchom) wykonuje tylko skrypty.
usage: siatki.py"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import blender_biblioteka as b

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    b.przygotuj(list(json.load(open(b.KATALOG, encoding='utf-8'))))
