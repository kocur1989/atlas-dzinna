# -*- coding: utf-8 -*-
r"""Osobna przygoda (moduł) z jednym obszarem z kreatora (mapy\<ts>.json) -> <NAZWA>.adv.

Moduł gry to module.ifo + .are + .git obszaru (modele, szablony, dźwięki biorą się z BIF-ów; nasze zasoby — model,
DDS, mapa — osadzone). Składanie bez ręcznej roboty w D'jinni:
  1. tymczasowy .adv: module.ifo + dolina kaer_morhen zbudowane z plików gry (wzory_gry.py: oficjalny
     kaer_morhen.mod + szablony z BIF-ów) jako wzór, którego potrzebuje add_obszar.py (niebo l08, doba, dźwięki,
     przejścia)
  2. add_obszar.py dokłada obszar z _obszary\<ts> (model, oct/wob, DDS, mapa obszaru)
  3. wzór doliny wylatuje: Mod_Area_list = [obszar], start modułu = przybycie obszaru, bez triggera do doliny
usage: budowa_modulu.py --config <ts> --nazwa <modul>   (--projekt: kilka obszarów w jednym module)"""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
import gff, add_obszar as ao
sys.stdout.reconfigure(encoding='utf-8')

from sciezki import MODULY as KATALOG
import wzory_gry                   # etap B: wzory z plików gry zamiast przygoda.adv / base_eksperyment.adv


def _kopia(dest, nazwa):
    """moduł składany od zera: poprzedni plik (z pracą w D'jinni) najpierw do kopii zapasowej"""
    if os.path.exists(dest):
        import shutil, time
        from sciezki import w_kopii
        kop = w_kopii('przygoda', time.strftime(f'{nazwa}_przed_przebudowa_%Y%m%d_%H%M%S.adv'))
        os.makedirs(os.path.dirname(kop), exist_ok=True)
        shutil.copyfile(dest, kop)
        print(f'kopia poprzedniego modułu: {kop}')


def main(config, nazwa):
    cfg = ao.load_config(config)
    build = os.path.join(EKS, '_obszary', ao.TILESET)
    info = json.load(open(os.path.join(build, f'{ao.TILESET}_info.json')))
    hdr, wzor = wzory_gry.wzor()
    if ao.V_AUTO:                     # dolina wylatuje z gotowego modułu: miejsce przejścia w niej bez znaczenia
        ao.V_AUTO = None
        ao.V_TRIGGER, ao.V_ARRIVE, ao.V_FACE = (1528.0, 1625.0, 0.0), (1522.0, 1620.0, 0.0), (-0.6, -0.8)
    tmp_in = os.path.join(KATALOG, f'{nazwa}.adv.wzor')
    tmp_out = os.path.join(KATALOG, f'{nazwa}.adv.obszar')
    gff.write_erf(tmp_in, hdr, wzor)
    ao.main(tmp_in, tmp_out, build)
    os.remove(tmp_in)

    h2, res = gff.read_erf(tmp_out)
    out = []
    for n, t, d in res:
        if n.lower() == ao.VALLEY and t in (ao.T_ARE, ao.T_GIT):
            continue                                       # wzór doliny już niepotrzebny
        if t == ao.T_IFO:
            ft, ver, m = gff.read(d)
            e = m['Mod_Area_list'][0].clone()
            e['Area_Name'] = ao.AREA
            m['Mod_Area_list'] = [e]
            m['Mod_Entry_Area'] = ao.AREA
            m['Mod_Entry_X'], m['Mod_Entry_Y'], m['Mod_Entry_Z'] = info['entry']
            m['Mod_Entry_Dir_X'], m['Mod_Entry_Dir_Y'] = info.get('face', (0.0, 1.0))   # nowa_mapa: bez 'face' -> północ
            m['Mod_Name'] = ao.L(ao.NAME)
            if 'GODZINA' in cfg:                           # godzina startu (base_eksperyment: 0 = noc)
                m['Mod_StartHour'] = int(cfg['GODZINA'])
            d = gff.write(m, ft, ver)
        elif n.lower() == ao.AREA and t == ao.T_GIT:
            ft, ver, g = gff.read(d)
            g['TriggerList'] = []                          # bez przejścia do doliny (nie ma jej w tym module)
            d = gff.write(g, ft, ver)
        out.append((n, t, d))
    dest = os.path.join(KATALOG, f'{nazwa}.adv')
    _kopia(dest, nazwa)
    gff.write_erf(dest, hdr, out)
    os.remove(tmp_out)
    print(f'przygoda {dest}: {len(out)} zasobów, {os.path.getsize(dest) / 2**20:.0f} MB; obszar {ao.AREA} '
          f'({ao.NAME}), start {[round(v, 1) for v in info["entry"]]}')


def main_projekt(projekt):
    """mapy/<projekt>.json: kilka obszarów w jednej przygodzie (pierwszy = start), przejścia między nimi:
    drzwi = krata z modelem <ts>_d<k> (drzwi_brama.py), wejscie = trigger na linii przejścia; po każdej
    stronie waypoint '<obszar>_<rola>', na który przychodzi się z drugiej strony"""
    import uuid
    pr = json.load(open(os.path.join(EKS, 'mapy', projekt + '.json'), encoding='utf-8-sig'))
    nazwa = pr['nazwa']
    cfgs = {ts: json.load(open(os.path.join(EKS, 'mapy', ts + '.json'), encoding='utf-8-sig')) for ts in pr['obszary']}
    area = {ts: c['AREA'] for ts, c in cfgs.items()}
    hdr, wzor = wzory_gry.wzor()
    cur = os.path.join(KATALOG, f'{nazwa}.adv.wzor')
    gff.write_erf(cur, hdr, wzor)
    info = {}
    for i, ts in enumerate(pr['obszary']):
        ao.load_config(ts)
        build = os.path.join(EKS, '_obszary', ts)
        info[ts] = json.load(open(os.path.join(build, f'{ts}_info.json')))
        nxt = os.path.join(KATALOG, f'{nazwa}.adv.krok{i}')
        ao.main(cur, nxt, build)
        os.remove(cur)
        cur = nxt

    h2, res = gff.read_erf(cur)
    km = next(gff.read(d)[2] for n, t, d in res if n.lower() == ao.VALLEY and t == ao.T_GIT)
    trig_proto = [t for t in km['TriggerList'] if t['LinkedTo']][0]
    dg, dproto = meta_test_door()
    out = []
    modele = []
    for n, t, d in res:
        if n.lower() == ao.VALLEY and t in (ao.T_ARE, ao.T_GIT):
            continue
        ts = next((k for k, a in area.items() if a == n.lower()), None)
        if t == ao.T_IFO:
            ft, ver, m = gff.read(d)
            e0 = m['Mod_Area_list'][0]
            lista = []
            for k in pr['obszary']:
                e = e0.clone()
                e['Area_Name'] = area[k]
                lista.append(e)
            m['Mod_Area_list'] = lista
            st = pr['obszary'][0]
            m['Mod_Entry_Area'] = area[st]
            m['Mod_Entry_X'], m['Mod_Entry_Y'], m['Mod_Entry_Z'] = info[st]['entry']
            m['Mod_Entry_Dir_X'], m['Mod_Entry_Dir_Y'] = info[st]['face']
            m['Mod_Name'] = ao.L(pr.get('nazwa_gry', 'Nowa przygoda'))
            d = gff.write(m, ft, ver)
        elif ts and t == ao.T_GIT:
            ft, ver, g = gff.read(d)
            a_ = area[ts]
            lay0 = g['WaypointList'][0]['LayerId']
            wp_proto = g['WaypointList'][0]
            g['TriggerList'] = []                              # bez przejścia do doliny
            drzwi, trig, wpl = [], [], []
            for p in info[ts].get('przejscia', []):
                cel_a = area[p['cel']]
                cel_nazwa = cfgs[p['cel']]['NAME']
                if p['typ'] == 'drzwi':
                    dr = next(x for x in info[ts]['drzwi'] if x['rola'] == p['rola'])
                    x = dproto.clone()
                    x['LocName'] = ao.L(cel_nazwa)
                    x['Tag'] = f'{a_}_{p["rola"]}_drzwi'
                    x['UniqueID'] = f'{uuid.uuid4()}-{a_}##{a_}'
                    x['LayerId'] = lay0
                    x['X'], x['Y'], x['Z'] = dr['pozycja']
                    x['Bearing'] = dr['bearing']
                    x['ModelName'] = dr['model']
                    x['Locked'] = 0
                    x['DoorUsable'] = 1
                    x['AllowDoorFading'] = 0
                    x['LinkedTo'] = f'{cel_a}_{p["rola"]}'
                    x['TargetModule'] = ''
                    x['LoadScreenID'] = 0
                    for f in x.fields:
                        if f.label.startswith('On') and isinstance(f.value, str):
                            f.value = ''
                    drzwi.append(x)
                    modele.append((ts, dr['model']))
                else:
                    sx, sy, sz = p['srodek']
                    x = ao.trigger(trig_proto, a_, (sx, sy, sz), (1.0, 1.0), f'{cel_a}_{p["rola"]}', cel_nazwa, lay0)
                    x['Tag'] = f'{a_}_{p["rola"]}_przejscie'
                    x['UniqueID'] = f'{uuid.uuid4()}-{a_}##{a_}'
                    pts = []
                    for (px, py, pz) in p['trigger']:
                        q = x['Geometry'][0].clone()
                        q['PointX'], q['PointY'], q['PointZ'] = px - sx, py - sy, 0.0
                        pts.append(q)
                    x['Geometry'] = pts
                    trig.append(x)
                wpl.append(ao.waypoint(wp_proto, a_, f'{a_}_{p["rola"]}', p['przybycie'], p['kier'], lay0))
                print(f'- {a_}: {p["typ"]} {p["rola"]} -> {cel_a}_{p["rola"]} ({cel_nazwa}), przybycie tu {[round(v, 1) for v in p["przybycie"]]}')
            if 'Door List' in g:
                g['Door List'] = drzwi
            elif drzwi:
                g.add('Door List', dg.f('Door List').type, drzwi)
            g['TriggerList'] = trig
            g['WaypointList'] = g['WaypointList'] + wpl
            d = gff.write(g, ft, ver)
        out.append((n, t, d))
    nazwy = {n.lower() for n, t, d in out if t in (2070, 2052)}
    for ts, mdl in modele:
        for ext, typ in (('mdb', 2070), ('dwk', 2052)):
            if mdl not in nazwy or True:
                out = [(n, t, d) for n, t, d in out if not (n.lower() == mdl and t == typ)]
                out.append((mdl, typ, open(os.path.join(EKS, '_obszary', ts, f'{mdl}.{ext}'), 'rb').read()))
    dest = os.path.join(KATALOG, f'{nazwa}.adv')
    _kopia(dest, nazwa)
    gff.write_erf(dest, hdr, out)
    os.remove(cur)
    print(f'przygoda {dest}: obszary {[area[k] for k in pr["obszary"]]}, {len(out)} zasobów, '
          f'{os.path.getsize(dest) / 2**20:.0f} MB; start {area[pr["obszary"][0]]} {[round(v, 1) for v in info[pr["obszary"][0]]["entry"]]}')


def meta_test_door():
    import meta_test
    return meta_test.door_proto()


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', default='zt_gkl')
    ap.add_argument('--nazwa', default='nowy_modul')
    ap.add_argument('--projekt', default=None, help='mapy/<projekt>.json: kilka obszarów + przejścia (np. moj_projekt)')
    a = ap.parse_args()
    if a.projekt:
        main_projekt(a.projekt)
    else:
        main(a.config, a.nazwa)
