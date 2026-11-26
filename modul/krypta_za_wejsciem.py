# -*- coding: utf-8 -*-
r"""Krypta z generatora za wejściem w plenerze (2026-11-24, KRYPTY_PLAN.md krok 4).

Wołane z jaskinie_gry.py, gdy mapa ma KRYPTA_ZA_WEJSCIEM {"ziarno", "rozmiar"} (bez tego klucza za wejściem jest
krypta z gry g35). Dla jednego wejścia:
  1. mapy\<ts_k>.json (TYP 'krypta', ZA_WEJSCIEM = mapa pleneru; okno „Krypta…” takich nie pokazuje)
  2. krypty_siec.buduj -> _obszary\<ts_k> (model, kolizja, nawigacja, lightmapy, mapa obszaru w stylu krypt)
  3. moduł tymczasowy _kz_<ts_k>.adv tą samą drogą co m_krypta_v1 (budowa_modulu + krypty_obszar + napraw_modul):
     obszar <cave> z przybyciem <cave>_wejscie u stóp schodów
  4. z niego zasoby obszaru (.are/.git) i wszystkie zasoby tilesetu (nazwa zawiera <ts_k>: mdb/set/oct/wob, lightmapy,
     map/mini/fog/reg) + przejście (trigger) na podeście u góry schodów -> waypoint przed wejściem w plenerze;
     moduł tymczasowy usuwany
-> lista zasobów (nazwa, typ, dane) do dołożenia do modułu pleneru"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
import gff
import add_obszar as ao
from sciezki import MODULY

T_ARE, T_GIT = 2012, 2023


def zbuduj(ts_k, cave, nazwa, krypta, wp_powrot, plener_nazwa, plener_ts):
    cfg = {'_opis': f'Krypta z generatora za wejściem na mapie {plener_ts} (jaskinie_gry.py, krok 4)',
           'TYP': 'krypta', 'ZA_WEJSCIEM': plener_ts, 'TILESET': ts_k, 'AREA': cave, 'NAME': nazwa,
           'MODUL': f'_kz_{ts_k}'[:16], 'HALF': 128.0, 'STEP': 1.0, 'GODZINA': 12,
           'KRYPTA': {'ziarno': int(krypta.get('ziarno', 1)), 'rozmiar': krypta.get('rozmiar', 'M')}}
    json.dump(cfg, open(os.path.join(EKS, 'mapy', ts_k + '.json'), 'w', encoding='utf-8'), ensure_ascii=False,
              indent=1)
    import krypty_siec
    krypty_siec.buduj(ts_k, cfg)
    krypty_siec.zbuduj_modul(ts_k, cfg)
    tmp = os.path.join(MODULY, cfg['MODUL'] + '.adv')
    _, res = gff.read_erf(tmp)
    os.remove(tmp)
    info = json.load(open(os.path.join(EKS, '_obszary', ts_k, f'{ts_k}_info.json')))
    out = []
    for n, t, d in res:
        if n.lower() == cave.lower() and t == T_GIT:
            ft, ver, git = gff.read(d)
            lay0 = git['WaypointList'][0]['LayerId']
            import wzory_gry
            _, wz = wzory_gry.wzor()
            dol = next(gff.read(dd)[2] for nn, tt, dd in wz if tt == T_GIT)
            proto = [x for x in dol['TriggerList'] if x['LinkedTo']][0]
            ao.AREA, ao.SUFFIX = cave, f'-{cave}##'
            tr = ao.trigger(proto, cave, tuple(info['wejscie']), (1.0, 2.0), wp_powrot, plener_nazwa, lay0)
            tr['Tag'] = f'{cave}_wyjscie'
            git['TriggerList'] = [tr]
            d = gff.write(git, ft, ver)
            out.append((n, t, d))
        elif n.lower() == cave.lower() and t == T_ARE:
            out.append((n, t, d))
        elif ts_k.lower() in n.lower():
            out.append((n, t, d))
    print(f'krypta z generatora {cave} ({nazwa}): tileset {ts_k}, ziarno {cfg["KRYPTA"]["ziarno"]} '
          f'({cfg["KRYPTA"]["rozmiar"]}), zasobów {len(out)}, wyjście na podeście -> {wp_powrot}')
    return out
