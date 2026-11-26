# -*- coding: utf-8 -*-
r"""Obszar kanałów w gotowym module przerobiony na wnętrze jak oficjalne kanały Wyzimy l04 (sewers.mod).

budowa_modulu.py robi obszar na wzór doliny (niebo, doba, dźwięki pleneru); tu:
  .are  pola oświetlenia / mgły / dźwięku przepisane z l04 (Flags 3 = wnętrze + podziemie, bez doby, EnvAudio 6,
        muzyka 14 / bitwa 5); mgła, światło postaci i filtr koloru z pory dziennej l04 przez całą dobę (w nocy l04
        ma światło (0, 0, 0):0 — postacie byłyby czarne, jak w teście jaskini 4)
  .git  bez skyboxa; dźwięki amb_l04_* rozstawione wzdłuż tunelu; lampy dynamiczne LAMPA co LAMPY_CO m na osi
        (model nie ma świateł: szkielet gl36 ma je wyłączone; jaskinia: lampy oświetlają postacie, test 4-6);
        sieć kanałów (kanaly_siec.py): lampy i dźwięki z punktów info['lampy'] / info['dzwieki'] (lampa: x, y, z,
        szablon: fx_light_fire01 przy pochodniach, fx_light_04 przy oknach); obiekty z l04: pochodnie ob_torchwall01
        (info['pochodnie']: x, y, z, kąt), gruz pod ubytkami (ob_stone02-04, ob_debris01), krople fx_droprain01/02,
        mgła fx_fog_new_04 nad wodą
usage: kanaly_obszar.py --config <ts>"""
import json, os, sys, uuid
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
import gff
import add_obszar as ao
from sciezki import GRA, MODULY
sys.stdout.reconfigure(encoding='utf-8')

T_ARE, T_GIT = 2012, 2023
L04_MOD, L04 = 'sewers.mod', 'l04'
G31_MOD, G31 = 'outskirts_1.mod', 'l09_g31_01'
ARE_POLA = ['ClipTransitions', 'FogTransitions', 'SBFogTransitions', 'LighTransitions', 'ShadowClrTrans',
            'NightvisionThres', 'ColorFilter', 'WindPower', 'DayNightCycle', 'IsNight', 'GlowIntensity',
            'GlowThreshold', 'Flags', 'SafeDay', 'SafeNight', 'NoRest', 'AreaProperties']
DZIEN = ('FogTransitions', 'LighTransitions', 'ColorFilter')      # pora dzienna l04 przez całą dobę
GRUZ = ['ob_stone02', 'ob_stone03', 'ob_stone04', 'ob_debris01', 'ob_stone04', 'ob_boardsma03']
KROPLE = ['fx_droprain01', 'fx_droprain02']
DZWIEKI = ['amb_l04_007', 'amb_l04_003', 'amb_l04_009', 'amb_l04_001', 'amb_l04_007', 'amb_l04_005']
LAMPA = 'fx_light_04'               # prawie biała x0.72, zasięg 10 m (jaskinia test 5); wzór struktury: fx_light_01 z g31
LAMPY_CO = 12.0
LAMPA_Z = 4.5


def _mod(nazwa, obszar):
    h, res = gff.read_erf(os.path.join(GRA, 'Data', 'modules', '!Final', nazwa))
    are = next(gff.read(d)[2] for n, t, d in res if n.lower() == obszar and t == T_ARE)
    git = next(gff.read(d)[2] for n, t, d in res if n.lower() == obszar and t == T_GIT)
    return are, git


def _caly_dzien(v):
    """'07:00-X;20:00-X;21:00-Y;06:00-Y' -> X o 07:00 i 21:00 (ta sama wartość przez całą dobę)"""
    wpisy = [w for w in str(v).split(';') if w]
    x = wpisy[0].split('-', 1)[1]
    return ';'.join(w.split('-', 1)[0] + '-' + x for w in wpisy)


def main(config):
    cfg = json.load(open(os.path.join(EKS, 'mapy', config + '.json'), encoding='utf-8-sig'))
    ts, area = cfg['TILESET'], cfg['AREA'].lower()
    info = json.load(open(os.path.join(EKS, '_obszary', ts, f'{ts}_info.json')))
    adv = os.path.join(MODULY, cfg['MODUL'] + '.adv')
    l04_are, l04_git = _mod(L04_MOD, L04)
    _, g31_git = _mod(G31_MOD, G31)
    ao.AREA = area
    hdr, res = gff.read_erf(adv)
    out = []
    os_x, os_y0, os_y1 = info.get('os_tunelu', [1500.0, 1476.0, 1524.0])
    for n, t, d in res:
        if n.lower() == area and t == T_ARE:
            ft, ver, are = gff.read(d)
            for k in ARE_POLA:
                src = l04_are.f(k)
                if k in are:
                    are.f(k).value = src.value.clone() if isinstance(src.value, gff.S) else src.value
                else:
                    are.add(k, src.type, src.value)
            for k in DZIEN:
                are[k] = _caly_dzien(are[k])
            d = gff.write(are, ft, ver)
        elif n.lower() == area and t == T_GIT:
            ft, ver, git = gff.read(d)
            lay0 = git['WaypointList'][0]['LayerId']
            lampa = next(p for p in g31_git['Placeable List'] if str(p['TemplateResRef']).lower() == 'fx_light_01').clone()
            lampa['TemplateResRef'] = lampa['EffectName'] = LAMPA
            lampa['LocName'] = {'strref': -1, 0: LAMPA, 2: LAMPA, 10: LAMPA}
            pl = []
            k = int((os_y1 - os_y0) // LAMPY_CO)
            punkty = info.get('lampy') or [(os_x, os_y0 + (i + 0.5) * (os_y1 - os_y0) / k, LAMPA_Z) for i in range(k)]
            for pt in punkty:
                x, y, z = pt[:3]
                p = lampa.clone()
                if len(pt) > 3:                           # szablon lampy z info (ogień pochodni / białe okna)
                    p['TemplateResRef'] = p['EffectName'] = pt[3]
                    p['LocName'] = {'strref': -1, 0: pt[3], 2: pt[3], 10: pt[3]}
                p['UniqueID'], p['LayerId'] = f'{uuid.uuid4()}-{area}##{area}', lay0
                p['X'], p['Y'], p['Z'] = x, y, z
                pl.append(p)
            # obiekty z l04 (krok 3): pochodnie, gruz, krople, mgła
            import math, random
            los = random.Random(len(info.get('gruz', [])) * 7 + 1)
            wzory = {}
            for o in l04_git['Placeable List']:
                wzory.setdefault(str(o['TemplateResRef']).lower(), o)

            def wstaw(szablon, x, y, z, kat=None):
                if szablon not in wzory:
                    return
                o = wzory[szablon].clone()
                o['UniqueID'], o['LayerId'] = f'{uuid.uuid4()}-{area}##{area}', lay0
                o['X'], o['Y'], o['Z'] = x, y, z
                kat = los.uniform(0, 2 * math.pi) if kat is None else kat
                o['OrientationW'], o['OrientationX'], o['OrientationY'], o['OrientationZ'] =                     math.cos(kat / 2), 0.0, 0.0, math.sin(kat / 2)
                pl.append(o)
            for x, y, z, kat in info.get('pochodnie', []):
                wstaw('ob_torchwall01', x, y, z, kat)
            # gruz / śmieci: nie (test 2026-11-24: każdy gracz dokłada sam); pochodnie, krople i mgła zostają
            for x, y, z in info.get('krople', []):
                wstaw(los.choice(KROPLE), x, y, z)
            for x, y, z in info.get('mgla', []):
                wstaw('fx_fog_new_04', x, y, z)
            git['Placeable List'] = pl                     # bez skyboxa
            snd = []
            punkty = info.get('dzwieki') or [(os_x + (-3.0 if i % 2 else 3.0),
                                              os_y0 + (i + 0.5) * (os_y1 - os_y0) / len(DZWIEKI), 3.0)
                                             for i in range(len(DZWIEKI))]
            for i, (x, y, z) in enumerate(punkty):
                tpl = DZWIEKI[i % len(DZWIEKI)]
                o = next(s for s in l04_git['SoundList'] if str(s['TemplateResRef']).lower() == tpl).clone()
                o['UniqueID'], o['LayerId'] = f'{uuid.uuid4()}-{area}##{area}', lay0
                o['XPosition'], o['YPosition'], o['ZPosition'] = x, y, z
                snd.append(o)
            git['SoundList'] = snd
            if info.get('wejscie'):                       # sieć: powrót na końcu korytarza wejścia, za plecami
                for t in git['TriggerList']:              # (add_obszar stawia go 5,5 m na południe od przybycia)
                    if str(t['LinkedTo']).lower().endswith('_powrot'):
                        t['XPosition'], t['YPosition'], t['ZPosition'] = info['wejscie']
                        for p, (x, y) in zip(t['Geometry'], ((-1.0, 1.5), (-1.0, -1.5), (1.0, -1.5), (1.0, 1.5))):
                            p['PointX'], p['PointY'] = x, y
            d = gff.write(git, ft, ver)
        out.append((n, t, d))
    gff.write_erf(adv + '.nowy', hdr, out)
    os.replace(adv + '.nowy', adv)
    print(f'kanały {area}: wnętrze jak {L04} (Flags 3, mgła i światło dzienne przez całą dobę), '
          f'obiekty (lampy, pochodnie, gruz, krople, mgła) {len(pl)}, dźwięki {len(snd)}, bez nieba')


if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[a.index('--config') + 1])
