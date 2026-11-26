# -*- coding: utf-8 -*-
r"""Okno pól (OKNA_PLAN.md etap 4, POLA_PLAN.md krok 4), na bazie okno_generatora.py.

Mapa pól = zwykła mapa kreatora typu „Pola uprawne (zagony)” albo „Pola jak w grze (łąka i żyto)” (generator
PolaUprawne / PolaJakWGrze, pola_siec.py). Parametry w mapie pod kluczem POLA (pola_siec.PARAMETRY):
  lista pól + Nowe…        nowa mapa (nazwa, rozmiar)
  Styl                     zagony (żyto, żyto z makami, orka, ugór, łąki i pastwiska) albo jak w grze (gl23)
  Ziarno + Losuj           każde ziarno = inny układ niw i dróg polnych
  Udziały zasiewu          żyto, żyto z makami i chabrami, orka, ugór (proporcje między zagonami)
  Łąki i pastwiska         mnożnik udziału niw nieuprawnych
  Szerokość zagonów        mnożnik szerokości pasów
  Zastosuj                 mapa od nowa (generator.py --typ pola / pola_gra --parametry; ręczne zmiany przepadają)
  Zbuduj mapę i moduł      generator.py --projekt <ts> --modul w tle
usage: pola_okno.py [ts]"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
for _p in (EKS, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import okno_generatora as og
import pola_siec as ps

MAPY = og.MAPY


def _proc(v):
    return f'{v * 100:.0f}%'


class OknoPol(og.OknoGeneratora):
    NAZWA, LISTA, NOWA, NOWA_NAZWA = 'Pola', 'Pola', 'Nowe pola…', 'Pola'
    TYP, KLUCZ, PLENER = 'pola', 'POLA', True
    ROZMIARY = [('maly', 'małe (mapa 256 m)'), ('sredni', 'średnie (mapa 512 m)'), ('duzy', 'duże (mapa 1 km)')]
    ROZMIAR, ROZMIAR_W_PANELU = 'sredni', False
    WYBORY = [('styl', 'Styl', [('zagony', 'zagony: żyto, orka, ugór, łąki'),
                                ('gra', 'jak w grze: łąka z plamami żyta')])]
    SUWAKI = [('zyto', 'Żyto', 0.0, 1.0, 0.02, _proc),
              ('zyto_kw', 'Żyto z makami i chabrami', 0.0, 1.0, 0.02, _proc),
              ('orka', 'Orka (skiby)', 0.0, 1.0, 0.02, _proc),
              ('ugor', 'Ugór', 0.0, 1.0, 0.02, _proc),
              ('laki', 'Łąki i pastwiska', 0.0, 3.0, 0.1, lambda v: f'x{v:.1f}'),
              ('zagon', 'Szerokość zagonów', 0.6, 1.6, 0.1, lambda v: f'x{v:.1f}')]
    DOMYSLNE = {**ps.PARAMETRY, 'styl': 'zagony'}
    UWAGA = 'Udziały zasiewu, łąki i zagony działają w stylu „zagony”; styl gry to łąka z plamami żyta.'

    def typy_pleneru(self):
        return ('pola', 'pola_gra')

    def ustaw_parametry(self, d):
        styl = 'gra' if self.cfg and (self.cfg.get('KREATOR') or {}).get('typ') == 'pola_gra' else \
            d.get('styl', self.DOMYSLNE['styl'])
        super().ustaw_parametry({**d, 'styl': styl})

    def typ_zastosuj(self):
        return 'pola_gra' if self.parametry()['styl'] == 'gra' else 'pola'

    def plan(self, z, r, p, path):
        if sum(p[k] for k in ('zyto', 'zyto_kw', 'orka', 'ugor')) <= 0:
            p = {**p, 'zyto': ps.PARAMETRY['zyto']}             # wszystkie udziały 0: samo żyto
        pole = ps.Pola(z, r, styl=p['styl'], parametry=p)
        pole.podglad(path, tytul=f'Pola, ziarno {z}')
        st = pole.statystyka()
        import jezyk
        nw = st['niwy']
        linie = [f'niwy: uprawne {nw["uprawna"]}, łąki {nw["laka"]}, pastwiska {nw["pastwisko"]}']
        linie += [f'{jezyk.t(k)}: {v} ha' for k, v in st['ha'].items() if v and k != 'drogi']
        linie.append(f'dróg polnych {st["drogi_polne"]}, stogów {st["stogi"]}, wozów {st["wozy"]}, drzew {st["drzewa"]}')
        return '\n'.join(linie)


if __name__ == '__main__':
    import jezyk
    jezyk.przygotuj()
    o = OknoPol(None, sys.argv[1] if len(sys.argv) > 1 else None)
    o.top.mainloop()
