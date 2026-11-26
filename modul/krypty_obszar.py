# -*- coding: utf-8 -*-
r"""Obszar krypty z generatora (krypty_siec.py) w gotowym module przerobiony na wnętrze jak krypty gry (g35).

budowa_modulu.py robi obszar na wzór doliny (niebo, doba, dźwięki pleneru); tu:
  .are  pola oświetlenia / mgły / dźwięku z oficjalnej krypty l09_g35_01 (outskirts_1.mod: Flags 3 = wnętrze +
        podziemie, bez doby, EnvAudio 5, muzyka 22); mgła ciemniejsza niż w g35 (MGLA: w długich korytarzach jasna
        mgła g35 dawała płaskie, jasne ściany w głębi — to samo co w jaskini, test 2026-11-24); światło postaci słabe
        jak w jaskini po teście (g35 ma (0, 0, 0):0 = Geralt czarny poza kulą lampy)
  .git  bez skyboxa; lampy fx_light_fire01 przy pochodniach (info['lampy']); pochodnie ob_torchwall01, sarkofagi,
        ołtarze, świece i kości z krypt gry (info['pochodnie'], info['obiekty']: x, y, z, kąt, szablon — szablon
        z .git krypt gry); dźwięki krypty l09_g35_01 w punktach info['dzwieki']; powrót (trigger) na podeście schodów
usage: krypty_obszar.py --config <ts>"""
import json, math, os, sys, uuid
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
import gff
import add_obszar as ao
from sciezki import GRA, MODULY
sys.stdout.reconfigure(encoding='utf-8')

T_ARE, T_GIT = 2012, 2023
WZOR = ('outskirts_1.mod', 'l09_g35_01')
# skąd brać szablony obiektów (pierwsze wystąpienie wygrywa)
ZRODLA = [('outskirts_1.mod', 'l09_g35_01'), ('village_4.mod', 'l23_g35_02'), ('oldmanor_5.mod', 'l12_g35_03'),
          ('oldmanor_5.mod', 'l12_g35_04'), ('oldmanor_5.mod', 'l12_g35_01')]
G31 = ('outskirts_1.mod', 'l09_g31_01')                 # struktura lampy (fx_light_01), jak w kanałach
ARE_POLA = ['ClipTransitions', 'FogTransitions', 'SBFogTransitions', 'LighTransitions', 'ShadowClrTrans',
            'NightvisionThres', 'ColorFilter', 'WindPower', 'DayNightCycle', 'IsNight', 'GlowIntensity',
            'GlowThreshold', 'Flags', 'SafeDay', 'SafeNight', 'NoRest', 'AreaProperties']
MGLA = '00:00-(0.06, 0.065, 0.08):12:70:12:70;23:00-(0.06, 0.065, 0.08):12:70:12:70'
SWIATLO_POSTACI = '00:00-(0.14, 0.14, 0.13):0.15;23:00-(0.14, 0.14, 0.13):0.15'


def _obszar(mod, nazwa, cache={}):
    if mod not in cache:
        cache[mod] = gff.read_erf(os.path.join(GRA, 'Data', 'modules', '!Final', mod))[1]
    res = cache[mod]
    are = next(gff.read(d)[2] for n, t, d in res if n.lower() == nazwa and t == T_ARE)
    git = next(gff.read(d)[2] for n, t, d in res if n.lower() == nazwa and t == T_GIT)
    return are, git


def main(config):
    cfg = json.load(open(os.path.join(EKS, 'mapy', config + '.json'), encoding='utf-8-sig'))
    ts, area = cfg['TILESET'], cfg['AREA'].lower()
    info = json.load(open(os.path.join(EKS, '_obszary', ts, f'{ts}_info.json')))
    adv = os.path.join(MODULY, cfg['MODUL'] + '.adv')
    w_are, w_git = _obszar(*WZOR)
    _, g31_git = _obszar(*G31)
    wzory = {}
    for src in ZRODLA:
        for o in _obszar(*src)[1]['Placeable List']:
            wzory.setdefault(str(o['TemplateResRef']).lower(), o)
    ao.AREA = area
    hdr, res = gff.read_erf(adv)
    out, pl, snd, brak = [], [], [], set()
    for n, t, d in res:
        if n.lower() == area and t == T_ARE:
            ft, ver, are = gff.read(d)
            for k in ARE_POLA:
                if k not in w_are:
                    continue
                src = w_are.f(k)
                if k in are:
                    are.f(k).value = src.value.clone() if isinstance(src.value, gff.S) else src.value
                else:
                    are.add(k, src.type, src.value)
            are.f('FogTransitions').value = MGLA
            are.f('LighTransitions').value = SWIATLO_POSTACI
            d = gff.write(are, ft, ver)
        elif n.lower() == area and t == T_GIT:
            ft, ver, git = gff.read(d)
            lay0 = git['WaypointList'][0]['LayerId']
            lampa = next(p for p in g31_git['Placeable List'] if str(p['TemplateResRef']).lower() == 'fx_light_01')

            def nowy(proto, x, y, z, kat=0.0):
                o = proto.clone()
                o['UniqueID'], o['LayerId'] = f'{uuid.uuid4()}-{area}##{area}', lay0
                o['X'], o['Y'], o['Z'] = x, y, z
                o['OrientationW'], o['OrientationX'], o['OrientationY'], o['OrientationZ'] = \
                    math.cos(kat / 2), 0.0, 0.0, math.sin(kat / 2)
                pl.append(o)
                return o
            for x, y, z, szablon in info.get('lampy', []):
                o = nowy(lampa, x, y, z)
                o['TemplateResRef'] = o['EffectName'] = szablon
                o['LocName'] = {'strref': -1, 0: szablon, 2: szablon, 10: szablon}
            for x, y, z, kat in info.get('pochodnie', []):
                nowy(wzory['ob_torchwall01'], x, y, z, kat)
            for x, y, z, kat, szablon in info.get('obiekty', []):
                if szablon not in wzory:
                    brak.add(szablon)
                    continue
                o = nowy(wzory[szablon], x, y, z, kat)
                if 'Plot' in o:
                    o['Plot'] = 0
            git['Placeable List'] = pl                   # bez skyboxa
            for i, (x, y, z) in enumerate(info.get('dzwieki', [])):
                o = w_git['SoundList'][i % len(w_git['SoundList'])].clone()
                o['UniqueID'], o['LayerId'] = f'{uuid.uuid4()}-{area}##{area}', lay0
                o['XPosition'], o['YPosition'], o['ZPosition'] = x, y, z
                snd.append(o)
            git['SoundList'] = snd
            if info.get('wejscie'):                      # powrót na podeście u góry schodów
                for tr in git['TriggerList']:
                    if str(tr['LinkedTo']).lower().endswith('_powrot'):
                        tr['XPosition'], tr['YPosition'], tr['ZPosition'] = info['wejscie']
                        for p, (x, y) in zip(tr['Geometry'], ((-1.0, 2.0), (-1.0, -2.0), (1.0, -2.0), (1.0, 2.0))):
                            p['PointX'], p['PointY'] = x, y
            d = gff.write(git, ft, ver)
        out.append((n, t, d))
    gff.write_erf(adv + '.nowy', hdr, out)
    os.replace(adv + '.nowy', adv)
    print(f'krypta {area}: wnętrze jak {WZOR[1]} (Flags 3, ciemniejsza mgła, słabe światło postaci), obiektów {len(pl)}'
          f' (lampy {len(info.get("lampy", []))}, pochodnie {len(info.get("pochodnie", []))}), dźwięki {len(snd)}'
          + (f'; brak szablonów: {sorted(brak)}' if brak else ''))


if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[a.index('--config') + 1])
