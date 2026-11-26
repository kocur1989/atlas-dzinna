# -*- coding: utf-8 -*-
r"""Okno bagien (BAGNA_PLAN.md krok 5; od 2026-11-24 na wspólnej bazie okno_generatora.py, OKNA_PLAN.md etap 3).

Osobne okno kreatora (przycisk „Bagna…”). Mapa bagien = zwykła mapa kreatora (mapy\<ts>.json) typu „Bagna jak w
grze” z kluczem BAGNA {ziarno, woda, wyspy, kepy, rynny, drzewa, drzewa_w_wodzie, sciezki, osada, detale}. W oknie:
  lista bagien + Nowe…   nowa mapa bagien (nazwa, rozmiar mała / średnia / duża)
  Ziarno + Losuj         każde ziarno = inny układ
  suwaki                 ile wody, wielkość wysp, kępy, najgłębsze miejsca, drzewa na lądzie i w wodzie, ścieżki
  Osada / Detale         chaty z pomostem przy wejściu; konary, kłody, krzaki, mgła i ogniki
  plan z góry            odświeża się sam po każdej zmianie (bagna_siec.py, kilka sekund)
  Zastosuj               mapa od nowa z tymi ustawieniami (generator.py --typ bagna; ręczne zmiany mapy przepadają)
  Podgląd 3D             ujęcia z wysokości oczu w Blenderze (bagna_podglad_3d.py; drzewa zastępcze)
  Zbuduj mapę i moduł    generator.py --projekt <ts> --modul w tle
usage: bagna_okno.py [ts]"""
import os, subprocess, sys, tempfile
from tkinter import messagebox
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
for _p in (EKS, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import okno_generatora as og
import bagna_siec as bs

MAPY = og.MAPY


class OknoBagien(og.OknoGeneratora):
    NAZWA, LISTA, NOWA, NOWA_NAZWA = 'Bagna', 'Bagna', 'Nowe bagna…', 'Bagna'
    TYP, KLUCZ, PLENER = 'bagna', 'BAGNA', True
    ROZMIARY = [('maly', 'mała (256 m)'), ('sredni', 'średnia (512 m)'), ('duzy', 'duża (1 km)')]
    ROZMIAR, ROZMIAR_W_PANELU = 'sredni', False
    SUWAKI = [('woda', 'Ile wody', 0.3, 0.7, 0.05, lambda v: f'{v * 100:.0f}% obszaru'),
              ('wyspy', 'Wielkość wysp i kanałów', 0.6, 1.6, 0.1,
               lambda v: 'drobne' if v < 0.85 else 'duże' if v > 1.2 else 'jak w grze'),
              ('kepy', 'Kępy w wodzie', 0.0, 2.0, 0.1, lambda v: f'x{v:.1f}'),
              ('rynny', 'Najgłębsze miejsca', 0.5, 1.3, 0.05, lambda v: f'{v:.2f} m'),
              ('drzewa', 'Drzewa na lądzie', 0.3, 1.5, 0.1, lambda v: f'x{v:.1f}'),
              ('drzewa_w_wodzie', 'Drzewa w wodzie', 0.0, 2.0, 0.1, lambda v: f'x{v:.1f}'),
              ('sciezki', 'Ścieżki do wysp', 0.3, 1.6, 0.1, lambda v: f'x{v:.1f}')]
    PRZELACZNIKI = [('osada', 'Osada z pomostem przy wejściu'), ('detale', 'Konary, kłody, krzaki, mgła i ogniki')]
    DOMYSLNE = {**bs.PARAMETRY, 'osada': True, 'detale': True}
    PODGLAD = 'Podgląd 3D'
    SZEROKOSC, WYSOKOSC = 1300, 860

    def plan(self, z, r, P, path):
        b = bs.Bagna(z, r, P['woda'], parametry={k: v for k, v in P.items() if k in bs.PARAMETRY})
        b.podglad(path, tytul=f'Bagna, ziarno {z}')
        st = b.statystyka()
        sc = st['sciezki m']
        return (f'obszar gry {st["gra_ha"]} ha, woda {st["tafla_ha"]} ha\n'
                f'wysp {st["wysp"]} (kęp {st["kep (<10 m2)"]})\n'
                f'ścieżki {sc.get("sciezka", 0)} m, kładek {st["kladek"]}\n'
                f'drzewa: ląd {st["drzewa"]["lad"]}, woda {st["drzewa"]["woda"]}\n'
                f'chaty {st["chaty"]}')

    def podglad(self):
        """ujęcia z wysokości oczu w Blenderze (zapisana mapa, nie plan)"""
        if not self.ts:
            messagebox.showinfo('Podgląd 3D', 'Najpierw „Zastosuj” (podgląd pokazuje zapisaną mapę).', parent=self.top)
            return
        import sciezki
        try:
            blender = sciezki.znajdz_blender()[0]
        except Exception:
            blender = None
        if not blender or not os.path.exists(blender):
            messagebox.showinfo('Podgląd 3D', 'Podgląd 3D potrzebuje Blendera (Ustawienia…).', parent=self.top)
            return
        ts = self.ts
        out = os.path.join(tempfile.gettempdir(), f'kreator_bagna_3d_{os.getpid()}')

        def praca():
            import uruchom
            subprocess.run([blender, '-b', '--factory-startup', '--python', os.path.join(EKS, 'bagna_podglad_3d.py'),
                            '--', ts, out], cwd=EKS, capture_output=True, creationflags=uruchom.BEZ_OKNA, timeout=600)
            pliki = [os.path.join(out, f'{ts}_3d_{k}.jpg') for k in ('wejscie', 'kladka', 'woda', 'gora')]
            return [p for p in pliki if os.path.exists(p)]
        og.okno_obrazow(self.top, 'Podgląd 3D (Blender: teren, ścieżki, kładki, obiekty; drzewa zastępcze)', praca,
                        640, 360, 'liczę podgląd w Blenderze (kilkanaście sekund)…')


def mapy_bagien():
    return og.OknoGeneratora.mapy(OknoBagien.__new__(OknoBagien))


if __name__ == '__main__':
    import jezyk
    jezyk.przygotuj()
    o = OknoBagien(None, sys.argv[1] if len(sys.argv) > 1 else None)
    o.top.mainloop()
