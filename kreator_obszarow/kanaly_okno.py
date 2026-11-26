# -*- coding: utf-8 -*-
r"""Okno kanałów (OKNA_PLAN.md etap 4, KANALY_PLAN.md „Przekazanie do głównej sesji kreatora”), na bazie
okno_generatora.py. Wcześniej kanały szły tylko z linii poleceń (kanaly.py --config <ts> --modul).

Mapa kanałów = mapy\<ts>.json z TYP 'kanaly' i kluczem KANAL {ziarno, rozmiar S/M/L, luki}. W oknie:
  lista kanałów + Nowe…    nowa mapa (wolny tileset zt_kn?, moduł m_<nazwa>)
  Rozmiar S / M / L        sieć 3 x 3, 4 x 5, 5 x 6 skrzyżowań (kanaly_siec.ROZMIARY)
  Ziarno + Losuj           każde ziarno = inny układ (komory, pomieszczenia, nisze, zejścia do wody, okna)
  Zaokrąglone zakręty      łuki w zakrętach L (wyłączone: kanciaste)
  Podgląd z wnętrza        od wejścia, z komory, na schody do wody i na okno (tekstury gry, bez detali)
  Zbuduj mapę i moduł      kanaly.py --config <ts> --modul w tle (detale z gl04 czytane z gry przy budowie)
usage: kanaly_okno.py [ts]"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
for _p in (EKS, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import okno_generatora as og

MAPY = og.MAPY


class OknoKanalow(og.OknoGeneratora):
    NAZWA, LISTA, NOWA, NOWA_NAZWA = 'Kanały', 'Kanały', 'Nowe kanały…', 'Kanały'
    TYP, KLUCZ, PRZEDROSTEK = 'kanaly', 'KANAL', 'zt_kn'
    ROZMIARY = [('S', 'małe (3 x 3 skrzyżowania)'), ('M', 'średnie (4 x 5)'), ('L', 'duże (5 x 6)')]
    ROZMIAR = 'M'
    PRZELACZNIKI = [('luki', 'Zaokrąglone zakręty (łuki)')]
    DOMYSLNE = {'luki': True}
    PODGLAD = 'Podgląd z wnętrza'
    POLECENIE_BUDOWY = 'kanaly.py'
    START = True                                  # lista „Start gracza”: przy wejściu albo miejsce z planu
    UWAGA = ('Moduł z samymi kanałami. Rzygacze, pajęczyny i kraty dochodzą przy budowie (z kanałów gry), plan ich '
             'nie pokazuje.')

    def jest_moja(self, cfg):
        """sieci kanałów; prosty tunel z kroku 1 (KANAL bez ziarna) zostaje poza oknem — zmiana w oknie
        zrobiłaby z niego sieć"""
        return cfg.get('TYP') == 'kanaly' and 'ziarno' in (cfg.get('KANAL') or {})

    def nowa_cfg(self, ts, nazwa, rozmiar):
        cfg = super().nowa_cfg(ts, nazwa, rozmiar)
        cfg.update(_opis='Kanały z generatora (kanaly_siec.py, okno „Kanały…”)', HALF=160.0)
        return cfg

    def _uklad(self, z, r, p):
        import kanaly_siec as KS
        U = KS.uklad(z, r)
        U['luki'] = bool(p.get('luki', True))
        P, opis = KS.rasteryzuj(U)
        return KS, U, P, opis

    def plan(self, z, r, p, path):
        KS, U, P, opis = self._uklad(z, r, p)
        self._starty_nowe = KS.miejsca_startu(U, opis)
        KS.plan_png(P, U, opis, path, start=KS.start_gracza(P, U, opis, p.get('start')))
        okna = opis.get('okna', [])
        return (f'skrzyżowań i komór {len(U["wezly"])}, tuneli {len(U["krawedzie"])}\n'
                f'pomieszczeń {len(opis["pomieszczenia"])}, nisz {len(opis["nisze"])}\n'
                f'zejść do wody {len(opis["zejscia"])} (ze schodami {sum(1 for q in opis["zejscia"] if q.get("schody"))})\n'
                f'okien pod sklepieniem {len(okna)} (ze smugą światła {sum(1 for q in okna if q.get("smuga"))})')

    def podglad_obrazy(self, z, r, p, kat):
        KS, U, P, opis = self._uklad(z, r, p)
        V, F, tex, uv, mat, woda, *_ = KS.siatka(P)
        path = os.path.join(kat, 'kanaly.png')
        KS.podglady(V, F, tex, uv, KS.woda_mesh(woda, self.ts or 'zt_kn0'), U, path, opis)
        pliki = [path] + [path.replace('.png', f'_{k}.png') for k in ('komora', 'schody', 'okno')]
        return [x for x in pliki if os.path.exists(x)]


if __name__ == '__main__':
    import jezyk
    jezyk.przygotuj()
    o = OknoKanalow(None, sys.argv[1] if len(sys.argv) > 1 else None)
    o.top.mainloop()
