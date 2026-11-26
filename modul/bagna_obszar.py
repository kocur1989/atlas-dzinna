# -*- coding: utf-8 -*-
r"""Obszar bagien (typ 'bagna', BAGNA_PLAN.md) w gotowym module przerobiony na wzór „Lasu na Bagnach” l25 (marshland.mod).

budowa_modulu.py robi obszar na wzór doliny Kaer Morhen (niebo, doba, dźwięki doliny); tu:
  .are  mgła, światło, cienie, filtr koloru, odległości trawy i drzew, poświata z l25 (żółtozielona mgła rano,
        niebieskawy świt); doba, flagi i skrypty zostają z doliny (OnEnter l25 to skrypt zadań gry: nie)
  .git  dźwięki doliny (amb_l08_*, m0_eagle) zastąpione dźwiękami bagna z l25: szum bagna, żaby i bąble gazu nad
        wodą, ptaki bagienne i wrony, skrzypienie drewna przy chatach; rozstawione po wodzie / lądzie mapy
usage: bagna_obszar.py --config <ts>"""
import json, math, os, random, sys, uuid
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
import gff
from sciezki import GRA, MODULY
sys.stdout.reconfigure(encoding='utf-8')

T_ARE, T_GIT = 2012, 2023
L25_MOD, L25 = 'marshland.mod', 'l25'
ARE_POLA = ['ClipTransitions', 'FogTransitions', 'SBFogTransitions', 'LighTransitions', 'ShadowClrTrans',
            'NightvisionThres', 'STreeLODMultTran', 'GrassDists', 'ColorFilter', 'WindPower', 'GlowIntensity',
            'GlowThreshold']
# szablon dźwięku l25, gdzie (woda / lad / chaty / srodek), ile na ha obszaru gry (l25: 11 ha)
DZWIEKI = [('amb_l25_011', 'srodek', 0.18), ('amb_l25_004', 'woda', 0.55), ('amb_l25_010', 'woda', 1.4),
           ('amb_l25_001', 'lad', 0.45), ('amb_l25_013', 'lad', 0.35), ('amb_l25_008', 'lad', 1.0),
           ('amb_l25_019', 'lad', 0.5), ('amb_l25_005', 'woda', 0.1), ('amb_l25_002', 'lad', 0.1),
           ('amb_l25_018', 'chaty', 0.0)]
DOLINA = ('amb_l08_', 'm0_eagle', 'amb_l25_')     # dźwięki doliny i poprzedniego przebiegu (bez podwajania)
OFF = 1500.0


def _mod(nazwa, obszar):
    h, res = gff.read_erf(os.path.join(GRA, 'Data', 'modules', '!Final', nazwa))
    are = next(gff.read(d)[2] for n, t, d in res if n.lower() == obszar and t == T_ARE)
    git = next(gff.read(d)[2] for n, t, d in res if n.lower() == obszar and t == T_GIT)
    return are, git


def main(config):
    from PIL import Image
    cfg = json.load(open(os.path.join(EKS, 'mapy', config + '.json'), encoding='utf-8-sig'))
    ts, area = cfg['TILESET'], cfg['AREA'].lower()
    adv = os.path.join(MODULY, cfg['MODUL'] + '.adv')
    half, step = float(cfg['HALF']), float(cfg['STEP'])
    H = np.load(os.path.join(EKS, '_obszary', ts, f'{ts}_wysokosci.npy'))
    bagno = cfg['WODA']['bagno']
    L = float(bagno['poziom'])
    M = np.asarray(Image.open(os.path.join(EKS, bagno['maska'])).convert('L'))[::-1] > 127     # wiersz 0 = południe
    res_m = 2 * half / M.shape[1]

    def z_at(x, y):
        i = int(np.clip(round((y + half) / step), 0, H.shape[0] - 1))
        j = int(np.clip(round((x + half) / step), 0, H.shape[1] - 1))
        return float(H[i, j])

    def woda(x, y):
        return bool(M[int(np.clip((y + half) / res_m, 0, M.shape[0] - 1)), int(np.clip((x + half) / res_m, 0, M.shape[1] - 1))])
    obrys = np.array((cfg.get('KREATOR') or {}).get('obszar_gry') or [[-half / 2, -half / 2], [half / 2, -half / 2],
                                                                     [half / 2, half / 2], [-half / 2, half / 2]])
    import strefy
    los = random.Random(int((cfg.get('KREATOR') or {}).get('ziarno', 1)) * 31 + 5)
    lo, hi = obrys.min(0), obrys.max(0)

    def punkt(gdzie, proby=400):
        for _ in range(proby):
            x, y = los.uniform(lo[0], hi[0]), los.uniform(lo[1], hi[1])
            if not strefy.in_poly(np.array([x]), np.array([y]), obrys.tolist())[0]:
                continue
            if gdzie == 'woda' and not woda(x, y):
                continue
            if gdzie == 'lad' and woda(x, y):
                continue
            return x, y
        return None
    pole_ha = float(strefy.in_poly(*np.meshgrid(np.arange(lo[0], hi[0], 4.0), np.arange(lo[1], hi[1], 4.0)),
                                   obrys.tolist()).sum()) * 16 / 1e4
    l25_are, l25_git = _mod(L25_MOD, L25)
    wzory = {}
    for s in l25_git['SoundList']:
        wzory.setdefault(str(s['TemplateResRef']).lower(), s)
    chaty = [o['pos'][:2] for o in cfg.get('OBIEKTY', []) if o.get('kreator') == 'bud']
    hdr, res = gff.read_erf(adv)
    out, snd = [], []
    for n, t, d in res:
        if n.lower() == area and t == T_ARE:
            ft, ver, are = gff.read(d)
            for k in ARE_POLA:
                src = l25_are.f(k)
                if k in are:
                    are.f(k).value = src.value.clone() if isinstance(src.value, gff.S) else src.value
                else:
                    are.add(k, src.type, src.value)
            d = gff.write(are, ft, ver)
        elif n.lower() == area and t == T_GIT:
            ft, ver, git = gff.read(d)
            stare = list(git['SoundList']) if 'SoundList' in git else []
            lay0 = (stare[0]['LayerId'] if stare else git['WaypointList'][0]['LayerId'])
            snd = [s for s in stare if not str(s['TemplateResRef']).lower().startswith(DOLINA)]
            for tpl, gdzie, na_ha in DZWIEKI:
                if tpl not in wzory:
                    continue
                if gdzie == 'chaty':
                    pts = [tuple(p) for p in chaty]
                elif gdzie == 'srodek':
                    pts = [punkt('woda') for _ in range(max(1, round(na_ha * pole_ha)))]
                else:
                    pts = [punkt(gdzie) for _ in range(max(1, round(na_ha * pole_ha)))]
                for p in pts:
                    if p is None:
                        continue
                    x, y = p
                    o = wzory[tpl].clone()
                    o['UniqueID'], o['LayerId'] = f'{uuid.uuid4()}-{area}##{area}', lay0
                    o['XPosition'], o['YPosition'] = x + OFF, y + OFF
                    o['ZPosition'] = max(z_at(x, y), L) + 1.5
                    snd.append(o)
            git['SoundList'] = snd
            d = gff.write(git, ft, ver)
        out.append((n, t, d))
    gff.write_erf(adv + '.nowy', hdr, out)
    os.replace(adv + '.nowy', adv)
    print(f'bagna {area}: mgła, światło i filtr jak {L25} (Las na Bagnach), dźwięki bagna {len(snd)} '
          f'(obszar gry {pole_ha:.1f} ha)')


if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[a.index('--config') + 1])
