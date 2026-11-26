# -*- coding: utf-8 -*-
r"""Okno krypty (KRYPTY_PLAN.md krok 3; od 2026-11-24 na wspólnej bazie okno_generatora.py, OKNA_PLAN.md etap 3).

Osobne okno kreatora (przycisk „Krypta…”). Mapa krypty = mapy\<ts>.json z TYP 'krypta' i kluczem
KRYPTA {"ziarno", "rozmiar"}. W oknie:
  lista krypt + Nowa…      nowa mapa (wolny tileset zt_k??, moduł m_<nazwa>)
  Rozmiar S / M / L        mała (4 sale), średnia (6), duża (9)
  Ziarno + Losuj           każde ziarno = inny układ; plan z góry odświeża się od razu
  Podgląd z wnętrza        widok od wejścia i z sal (tekstury gry, bez obiektów)
  Zbuduj mapę i moduł      krypty_siec.py --config <ts> --modul w tle: model, kolizja, nawigacja, mapa, moduł
  Za wejściami do krypt    (gdy okno otwarto z kreatora z mapą pleneru) co stoi za budynkami krypt na tej mapie:
                           krypta z gry (8 wariantów g35) albo z generatora (ten rozmiar i ziarno; klucz mapy
                           KRYPTA_ZA_WEJSCIEM, kolejne wejścia dostają ziarno +1); działa po budowie modułu mapy
usage: krypta_okno.py [ts]"""
import os, sys
import tkinter as tk
from tkinter import ttk
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
for _p in (EKS, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import wyglad
import okno_generatora as og

MAPY = og.MAPY


class OknoKrypty(og.OknoGeneratora):
    NAZWA, LISTA, NOWA, NOWA_NAZWA = 'Krypta', 'Krypty', 'Nowa krypta…', 'Krypta'
    TYP, KLUCZ, PRZEDROSTEK = 'krypta', 'KRYPTA', 'zt_k'
    ROZMIARY = [('S', 'mała (4 sale)'), ('M', 'średnia (6 sal)'), ('L', 'duża (9 sal)')]
    ROZMIAR = 'M'
    PODGLAD = 'Podgląd z wnętrza'
    POLECENIE_BUDOWY = 'krypty_siec.py'
    START = True                                  # lista „Start gracza”: u stóp schodów albo sala z planu
    UWAGA = 'Moduł z samą kryptą; powrót do pleneru na podeście u góry schodów.'

    def __init__(self, master=None, ts=None, glowne=None):
        self.v_za = None
        super().__init__(master, ts, glowne)

    def nowa_cfg(self, ts, nazwa, rozmiar):
        cfg = super().nowa_cfg(ts, nazwa, rozmiar)
        cfg['_opis'] = 'Krypta z generatora (krypty_siec.py, okno „Krypta…”)'
        return cfg

    def plan(self, z, r, p, path):
        import krypty_siec as KS
        U = KS.uklad(z, r)
        P, opis = KS.rasteryzuj(U)
        KS.ustaw_start(P, U, opis, p.get('start'))
        self._starty_nowe = KS.miejsca_startu(U)
        KS.plan_png(P, U, opis, path)
        sale = '\n'.join(f'{k + 1}. {s["nazwa"]}' for k, s in enumerate(U['sale']))
        uw = f'\nUWAGA: bez połączenia: {", ".join(opis["odciete"])}' if opis.get('odciete') else ''
        return (f'{sale}\n\nkorytarzy {len(opis["korytarze"])}, nisz grobowych {len(opis["nisze"])}, '
                f'pochodni {len(opis["pochodnie"])}{uw}')

    def podglad_obrazy(self, z, r, p, kat):
        import krypty_siec as KS
        U = KS.uklad(z, r)
        P, opis = KS.rasteryzuj(U)
        V, F, tex, uv, zc = KS.siatka(P)
        path = os.path.join(kat, 'krypta.png')
        KS.podglady(V, F, tex, uv, U, opis, path)
        pliki = [path] + [path.replace('.png', f'_{k}.png') for k in ('hala', 'kaplica', 'skrzyzowanie')]
        return [x for x in pliki if os.path.exists(x)]

    # ---- za wejściami do krypt na mapie pleneru otwartej w kreatorze
    def panel_dodatki(self, pas):
        g = self.glowne
        if g is None or not getattr(g, 'cfg', None) or g.cfg.get('TYP') in ('krypta', 'jaskinia', 'kanaly'):
            return
        wyglad.naglowek(pas, f'Za wejściami do krypt na mapie „{g.cfg.get("NAME", g.ts)}”').pack(
            fill='x', padx=10, pady=(14, 2))
        self.v_za = tk.StringVar(value='gen' if g.cfg.get('KRYPTA_ZA_WEJSCIEM') else 'gra')
        ttk.Radiobutton(pas, text='krypta z gry (8 wariantów)', value='gra', variable=self.v_za,
                        command=self._za_wejsciem).pack(anchor='w', padx=14)
        ttk.Radiobutton(pas, text='krypta z generatora (ten układ)', value='gen', variable=self.v_za,
                        command=self._za_wejsciem).pack(anchor='w', padx=14)
        self.l_za = wyglad.podpowiedz(pas)
        self.l_za.pack(fill='x', padx=10, pady=(2, 10))
        self._za_opis()

    def po_zmianie(self):
        if self.v_za is not None and self.v_za.get() == 'gen':
            self._za_wejsciem()

    def _za_wejsciem(self):
        """wybór dla mapy pleneru: zapis do cfg głównego okna (zapisze je ono samo, jak każdą zmianę mapy)"""
        g = self.glowne
        nowe = {'ziarno': self.ziarno(), 'rozmiar': self.v_rozmiar.get()} if self.v_za.get() == 'gen' else None
        if g.cfg.get('KRYPTA_ZA_WEJSCIEM') != nowe:
            if nowe:
                g.cfg['KRYPTA_ZA_WEJSCIEM'] = nowe
            else:
                g.cfg.pop('KRYPTA_ZA_WEJSCIEM', None)
            g.zmieniony = True
            g._tytul()
        self._za_opis()

    def _za_opis(self):
        k = self.glowne.cfg.get('KRYPTA_ZA_WEJSCIEM')
        self.l_za.config(text=(f'z generatora: ziarno {k["ziarno"]}, rozmiar {k["rozmiar"]} (kolejne wejścia: ziarno +1)'
                               if k else 'z gry: wariant stały dla każdego budynku krypty') +
                         '\nZapisz mapę i zbuduj jej moduł w kreatorze.')


def mapy_krypt():
    """(ts, nazwa) krypt z generatora (bez krypt dokładanych za wejściem)"""
    return [(ts, n) for ts, n in og.OknoGeneratora.mapy(OknoKrypty.__new__(OknoKrypty))]


if __name__ == '__main__':
    import jezyk
    jezyk.przygotuj()
    o = OknoKrypty(None, sys.argv[1] if len(sys.argv) > 1 else None)
    o.top.mainloop()
