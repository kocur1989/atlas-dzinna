# -*- coding: utf-8 -*-
r"""Jaskinia z edytora (mapy\<ts>.json, TYP 'jaskinia', klucz JASKINIA) -> pliki obszaru -> moduł (2026-11-24).

  1. jaskinia_gen.zbuduj: układ -> bryła -> gładka siatka (normalne do wnętrza, zamknięta)
  2. tekstury jaskini gry g31 (nieprzezroczyste DXT1, sprawdzone w zt_jsk): podłoga trn_jaskin_mk04, ściany i strop
     trn_jaskin_mk01 (mech / osobny strop przełączane na pojedynczych trójkątach dawały mozaikę, test 6)
  3. podziemia_mapa.zbuduj (wspólny z kanałami): model, walkmesh (podłoga 4 Stone, reszta 2), nawigacja, stała ciemna
     lightmapa; przybycie przy pierwszym WYJŚCIU, twarzą w głąb jaskini; info_extra: ogniska, wyjścia i komory (świat,
     z = podłoga pod punktem) dla modul\jaskinia_obszar.py
  4. mapa obszaru w stylu jaskini (mapa_obszaru, STYL_MAPY 'jaskinia')
  5. --modul: osobny moduł <MODUL>.adv z samą jaskinią (budowa_modulu.py -> jaskinia_obszar.py -> napraw_modul)
  słabe lampy korytarzy (2026-11-24): co ~LAMPA_KOR_CO m wzdłuż korytarzy, w najbliższym punkcie nawigacji (podłoga
  w środku przejścia, nie w skale) -> info 'lampy_korytarzy'
usage: jaskinia_buduj.py <ts> [--modul]
       jaskinia_buduj.py <ts> --lampy   (tylko dopisuje lampy korytarzy do gotowego <ts>_info.json, bez przebudowy;
                                        potem modul\jaskinia_obszar.py --config <ts> --tylko-mgla)"""
import json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding='utf-8')
import jaskinia_gen as jg

TEX_PODLOGA, TEX_SCIANA = 'trn_jaskin_mk04', 'trn_jaskin_mk01'


def _uruchom(args):
    import subprocess, uruchom
    p = subprocess.run(uruchom.polecenie(*args), cwd=HERE, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=uruchom.srodowisko(), creationflags=uruchom.BEZ_OKNA)
    print(p.stdout[-3000:], flush=True)
    if p.returncode != 0:
        print(p.stderr[-3000:], flush=True)
        raise SystemExit(f'{os.path.basename(args[0])} nie powiódł się')


def podloga_z(V, F, n, x, y):
    """wysokość podłogi (najniższy trójkąt podłogi pod / najbliżej punktu x, y)"""
    pod = n[:, 2] >= jg.PODLOGA_NZ
    c = V[F[pod]].mean(1)
    d = np.hypot(c[:, 0] - x, c[:, 1] - y)
    blisko = d < max(1.5, d.min() + 0.5)
    return float(c[blisko, 2].min())


from jaskinia_gen import nawigacja, NAV_KROK, NAV_POKOJ      # rzadka nawigacja (jak w plenerze)
LAMPA_KOR_CO = 11.0                 # m: odstęp słabych lamp w korytarzach (zasięg 8 m: kule zachodzą na siebie)
# stała lightmapa ścian: podziemia_mapa ma (5, 5, 8) = prawie czarno; brzeg kuli światła lampy był wtedy ostrą granicą
# z czernią („plamy cienia” na ścianach, test 2026-11-24) — trochę jaśniejsza podstawa łagodzi ten brzeg
LM_JASKINI = (3, 3, 4)             # jak g31 (ściany bez podstawy światła); (14,14,18) i (10,10,13) za jasno (test 2026-11-24)
LAMPA_KOR_OD_KOMORY = 3.0           # m za brzegiem komory (w komorze świeci jej lampa / ognisko)


def lampy_korytarzy(uk, nav_v):
    """-> [[x, y, z podłogi]] w układzie modelu: punkty co ~LAMPA_KOR_CO m na osi każdego korytarza (bez odcinków w
    komorach), przyciągnięte do najbliższego wierzchołka nawigacji"""
    out = []
    kom = uk.get('komory', [])
    for k in jg._przygotuj(uk):
        P = np.asarray(jg._gesto(k, 1.0)['pkt'], float)
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        a, b = 0.0, L[-1]
        for end, idx in ((0, 0), (1, -1)):
            for c in kom:
                if np.hypot(*(P[idx] - np.asarray(c['pkt'], float))) <= c['r'] * 0.9:
                    brzeg = c['r'] * (1 + jg.OBRYS_KOMORA) + LAMPA_KOR_OD_KOMORY
                    if end == 0:
                        a = max(a, brzeg)
                    else:
                        b = min(b, L[-1] - brzeg)
        if b - a < 4.0:
            continue
        n = max(1, int(round((b - a) / LAMPA_KOR_CO)))
        for i in range(n):
            t = a + (i + 0.5) * (b - a) / n
            q = np.array([np.interp(t, L, P[:, 0]), np.interp(t, L, P[:, 1])])
            j = int(np.argmin(np.hypot(nav_v[:, 0] - q[0], nav_v[:, 1] - q[1])))
            out.append(nav_v[j].tolist())
    return out


def tylko_lampy(ts):
    p_cfg = os.path.join(HERE, 'mapy', ts + '.json')
    uk = json.load(open(p_cfg, encoding='utf-8-sig'))['JASKINIA']
    V, F, _, _ = jg.zbuduj(uk, uk.get('krok', jg.KROK))
    n = jg.normalne_trojkatow(V, F)
    nav_v, nav_f = nawigacja(V, F, n)
    import podziemia_mapa as pm
    off = np.asarray(pm.OFFSET, float)
    p_info = os.path.join(HERE, '_obszary', ts, f'{ts}_info.json')
    info = json.load(open(p_info))
    info['lampy_korytarzy'] = [[round(float(v), 3) for v in np.asarray(q) + off] for q in lampy_korytarzy(uk, nav_v)]
    json.dump(info, open(p_info, 'w'))
    print(f'{ts}: lampy korytarzy {len(info["lampy_korytarzy"])}', flush=True)


def buduj(ts, modul=False):
    import podziemia_mapa as pm
    p_cfg = os.path.join(HERE, 'mapy', ts + '.json')
    cfg = json.load(open(p_cfg, encoding='utf-8-sig'))
    uk = cfg.get('JASKINIA') or {}
    if not uk.get('komory') and not uk.get('korytarze'):
        raise SystemExit('jaskinia pusta: narysuj komory i korytarze w edytorze')
    if cfg.get('STYL_MAPY') != 'jaskinia':                 # mapa obszaru i minimapa jak w jaskiniach gry
        cfg['STYL_MAPY'] = 'jaskinia'
        json.dump(cfg, open(p_cfg, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    V, F, podloga, inf = jg.zbuduj(uk, uk.get('krok', jg.KROK))
    (ntr, nkaw, pole), ostrz = jg.sprawdz(V, F, uk)
    for o in ostrz:
        print('UWAGA:', o, flush=True)
    n = jg.normalne_trojkatow(V, F)
    tex = np.where(n[:, 2] >= jg.PODLOGA_NZ, TEX_PODLOGA, TEX_SCIANA).tolist()
    off = np.asarray(pm.OFFSET, float)

    def swiat(p):
        return [round(float(p[0] + off[0]), 3), round(float(p[1] + off[1]), 3),
                round(podloga_z(V, F, n, p[0], p[1]) + off[2], 3)]
    # przybycie: przy pierwszym wyjściu, twarzą w stronę drugiego punktu jego korytarza (w głąb jaskini)
    wy = uk.get('wyjscia') or []
    if wy:
        e = np.asarray(wy[0]['pkt'], float)
        cel = None
        for k in uk.get('korytarze', []):
            P = np.asarray(k['pkt'], float)
            for a, b in ((0, 1), (-1, -2)):
                if np.linalg.norm(P[a] - e) < 4.0:
                    cel = P[b]
        cel = cel if cel is not None else (np.asarray(uk['komory'][0]['pkt'], float) if uk.get('komory') else e + [0, 1])
        face = (cel - e) / max(np.linalg.norm(cel - e), 1e-9)
        e = e + face * 3.0                                  # 3 m w głąb: kamera za plecami nie w ścianie przedsionka
        entry = [e[0], e[1], podloga_z(V, F, n, *e)]
    else:
        c0 = uk['komory'][0] if uk.get('komory') else dict(pkt=uk['korytarze'][0]['pkt'][0], z=0.0)
        entry, face = [c0['pkt'][0], c0['pkt'][1], c0.get('z', 0.0)], np.array([0.0, 1.0])
    nav_v, nav_f = nawigacja(V, F, n)
    extra = dict(jaskinia=True,
                 lampy_korytarzy=[[round(float(v), 3) for v in np.asarray(q) + off] for q in lampy_korytarzy(uk, nav_v)],
                 ogniska=[swiat(o['pkt']) for o in uk.get('ogniska', [])],
                 wyjscia=[swiat(o['pkt']) for o in wy],
                 komory=[swiat(c['pkt']) + [float(c['r'])] for c in uk.get('komory', [])])
    out = os.path.join(HERE, '_obszary', ts)
    print(f'nawigacja rzadka: {len(nav_f)} trójkątów co {NAV_KROK} m, pokoje {NAV_POKOJ} m', flush=True)
    info = pm.zbuduj(out, ts, V, F, tex, entry=entry, face=tuple(face), info_extra=extra, nav=(nav_v, nav_f),
                     room=NAV_POKOJ, lm=LM_JASKINI)
    import mapa_obszaru
    mapa_obszaru.build(ts)
    print(f'jaskinia {ts} ({cfg.get("NAME", ts)}): {len(uk.get("komory", []))} komór, '
          f'{len(uk.get("korytarze", []))} korytarzy, {len(F)} trójkątów, podłoga {pole:.0f} m²; zapisano w {out}',
          flush=True)
    if modul:
        _uruchom([os.path.join(HERE, 'modul', 'budowa_modulu.py'), '--config', ts, '--nazwa', cfg['MODUL']])
        _uruchom([os.path.join(HERE, 'modul', 'jaskinia_obszar.py'), '--config', ts])
        sys.path.insert(0, os.path.join(HERE, 'kreator_obszarow'))
        import napraw_modul                                # oct/wob muszą być w module
        from sciezki import MODULY
        napraw_modul.napraw(os.path.join(MODULY, cfg['MODUL'] + '.adv'), kopia=False)
        tmp = os.path.join(MODULY, cfg['MODUL'] + '.adv.obszar')
        if os.path.exists(tmp):
            os.remove(tmp)
        print(f'moduł {cfg["MODUL"]}.adv gotowy (start przy wyjściu jaskini)', flush=True)
    return info


if __name__ == '__main__':
    a = sys.argv[1:]
    if '--lampy' in a:
        tylko_lampy(a[0])
    else:
        buduj(a[0], '--modul' in a)
