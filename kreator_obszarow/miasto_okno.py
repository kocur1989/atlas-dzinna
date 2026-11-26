# -*- coding: utf-8 -*-
r"""Okno miasta (OKNA_PLAN.md etap 4, MIASTA_PLAN.md krok 4), na bazie okno_generatora.py.

Mapa miasta = zwykła mapa kreatora typu „Miasto za murami” (generator.Miasto, miasto_siec.py). Okno ustawia to, co
wcześniej szło tylko z ziarna; parametry w mapie pod kluczem MIASTO {ziarno, promien, bramy, podmurna, budynki}:
  lista miast + Nowe…      nowa mapa (nazwa, rozmiar mały / średni)
  Ziarno + Losuj           każde ziarno = inny układ ulic, rynku i działek
  Wielkość miasta          promień muru jako część obszaru gry (domyślnie 78%)
  Bramy                    z ziarna albo 2 / 3 / 4
  Ulica pod murem          z ziarna, tak, nie
  Kamienice z gry          pierzeje i oficyny z budynków gry (bez: same działki na planie)
  Zastosuj                 mapa od nowa (generator.py --typ miasto --parametry; ręczne zmiany przepadają)
  Zbuduj mapę i moduł      generator.py --projekt <ts> --modul w tle
usage: miasto_okno.py [ts]"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
for _p in (EKS, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import okno_generatora as og

MAPY = og.MAPY
_P = {'promien': 0.78, 'bramy': 0, 'podmurna': 'auto', 'budynki': True}       # = generator.Miasto.PARAMETRY


class OknoMiasta(og.OknoGeneratora):
    NAZWA, LISTA, NOWA, NOWA_NAZWA = 'Miasto', 'Miasta', 'Nowe miasto…', 'Miasto'
    TYP, KLUCZ, PLENER = 'miasto', 'MIASTO', True
    ROZMIARY = [('maly', 'małe (mapa 256 m)'), ('sredni', 'średnie (mapa 512 m)')]
    ROZMIAR, ROZMIAR_W_PANELU = 'maly', False
    SUWAKI = [('promien', 'Wielkość miasta w murach', 0.6, 0.9, 0.02, lambda v: f'{v * 100:.0f}% obszaru gry')]
    WYBORY = [('bramy', 'Bramy w murze', [(0, 'z ziarna'), (2, '2 bramy'), (3, '3 bramy'), (4, '4 bramy')]),
              ('podmurna', 'Ulica pod murem', [('auto', 'z ziarna'), ('tak', 'tak'), ('nie', 'nie')])]
    PRZELACZNIKI = [('budynki', 'Kamienice i oficyny z gry')]
    DOMYSLNE = dict(_P)
    UWAGA = 'Bez kamienic z gry plan pokazuje same działki; w mapie zostają wtedy puste podwórza.'

    def plan(self, z, r, p, path):
        import generator as G
        import miasto_siec as ms
        R = G.ROZMIARY[r]
        kw = dict(half=R['HALF'], promien=R['graj'] * float(p['promien']), bramy=int(p['bramy']) or None,
                  podmurna={'tak': True, 'nie': False}.get(p['podmurna']))
        uw = ''
        try:
            m = ms.Miasto(z, budynki=bool(p['budynki']), **kw)
        except Exception as e:                       # brak zasobów z gry (kamienice): plan bez budynków
            m = ms.Miasto(z, budynki=False, **kw)
            uw = '\n\n' + f'Bez kamienic: {e}'
        m.podglad(path, tytul=f'Miasto, ziarno {z}')
        from collections import Counter
        import jezyk
        cu = Counter(u['rodzaj'] for u in m.ulice)
        nazwy = {'glowna': 'główne', 'podmurna': 'podmurna', 'boczna': 'boczne', 'zaulek': 'zaułki', 'trakt': 'trakty'}
        ulice = ', '.join(f'{jezyk.t(nazwy.get(k, k))} {v}' for k, v in cu.items())
        linie = [f'mur ok. {m.R:.0f} m od środka, bram {m.n_bram}', f'ulice: {ulice}',
                 f'kwartałów {len(m.kwartaly)}, działek {len(m.dzialki)}']
        if m.obiekty:
            linie.append(f'budynków z gry {len(m.obiekty)}')
        return '\n'.join(linie) + uw


if __name__ == '__main__':
    import jezyk
    jezyk.przygotuj()
    o = OknoMiasta(None, sys.argv[1] if len(sys.argv) > 1 else None)
    o.top.mainloop()
