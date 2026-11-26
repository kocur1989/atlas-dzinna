# -*- coding: utf-8 -*-
r"""Obszar jaskini z edytora w gotowym module przerobiony na jaskinię jak g31 (2026-11-24).

budowa_modulu.py robi obszar na wzór doliny (niebo, doba, dźwięki pleneru); tu, jak kanaly_obszar.py dla kanałów:
  .are  pola oświetlenia / mgły / dźwięku z oficjalnej jaskini l09_g31_01 (outskirts_1.mod): Flags 3 = wnętrze +
        podziemie, bez doby, ciemna mgła, EnvAudio jaskini (pogłos), brak słońca (postacie oświetlają tylko lampy)
  .git  bez nieba; w punktach OGNISK z edytora ognisko gry ob_fireplace01 (z jego skryptami: Igni zapala, deszcz
        gasi) i lampa ognia fx_light_02 nad nim; komory bez ogniska: neutralna lampa fx_light_04 nad środkiem
        (jaskinia zt_jsk test 4-6: bez lamp Geralt jest czarny); dźwięki jaskini g31 rozstawione po komorach
Pozycje z <ts>_info.json (jaskinia_buduj.py: ogniska / komory w świecie, z = podłoga).
usage: jaskinia_obszar.py --config <ts> [--tylko-mgla]   (--tylko-mgla: w gotowym module tylko mgła w .are, efekty
       lamp i ognisk bez cieni i słabe lampy korytarzy z <ts>_info.json, kopia w kopie\przygoda, reszta obiektów z D'jinni zostaje)"""
import json, os, sys, uuid
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
import gff
import add_obszar as ao
from sciezki import GRA, MODULY
sys.stdout.reconfigure(encoding='utf-8')

T_ARE, T_GIT = 2012, 2023
G31_MOD, G31 = 'outskirts_1.mod', 'l09_g31_01'
ARE_POLA = ['ClipTransitions', 'FogTransitions', 'SBFogTransitions', 'LighTransitions', 'ShadowClrTrans',
            'NightvisionThres', 'ColorFilter', 'WindPower', 'DayNightCycle', 'IsNight', 'GlowIntensity',
            'GlowThreshold', 'Flags', 'SafeDay', 'SafeNight', 'NoRest', 'AreaProperties', 'GrassDists']
LAMPA_OGNIA, LAMPA_KOMORY = 'fx_light_02', 'fx_light_04'
T_WFX = 2081
# Własne efekty świateł (luzem w Data\Meshes — gra czyta Data rekursywnie — i w module), test 2026-11-24:
#  - lampa komory: fx_light_04 ma Shadows=True — cienie na bieżąco, wylot tunelu rzucał na ściany ostre jasne łuki.
#    (fx_lightn użyty na chwilę to błysk pioruna: moc animowana do 31x.) zw_lampa01 = fx_light_04 bez cieni
#  - lampa korytarza: zw_lampa_kor = jak wyżej, zasięg 6 m, moc 0.3 (słaba, żeby wyloty korytarzy miały głębię, a nie
#    były czarnymi plamami na oświetlonej ścianie komory)
#  - ognisko: fx_fireplace01 ma światło z Shadows=True — cień polan na ścianie komory. zw_ognisko01 = bez cienia;
#    skrypty ogniska (ob_fireplace / ob_firerain / ob_fireonuse) nie znają nazwy efektu
# Szablony placeable zostają z gry (fx_light_04, ob_fireplace01), zmienia się tylko EffectName
CIEN_WYL = (b'<Property name="Shadows" flag="True">', b'<Property name="Shadows" flag="False">')



def _lampa(r, moc):
    return ('fx_light_04', [CIEN_WYL, (b'<Property name="Radius" value="10.000000">',
                                       b'<Property name="Radius" value="%.6f">' % r),
                            (b'value="0.721005"', b'value="%.6f"' % moc), (b'value="0.730000"', b'value="%.6f"' % moc)])


# Lampa komory o zasięgu dobranym do komory (test 2026-11-24: przy zasięgu 10 m ściany dalszych płatów komory leżały
# poza kulą światła — brzeg kuli na ścianie = ostra granica, za nią czerń jak „plama cienia”)
PROMIENIE_KOMOR = (10, 14, 18, 22, 26)
# moc lamp (fx_light_04 ma 0.73): przy zasięgu na całą komorę 0.73 dawało równo jasną jaskinię, a jaskinie gry są
# ciemne z plamami światła (porównanie z g31 w D'jinni, test 2026-11-24) — ogień zostaje głównym światłem
MOC_KOMORY, MOC_KORYTARZA = 0.45, 0.22
# Oświetlenie jak w jaskini gry (prośba użytkownika 2026-11-24 „zrób tak jak w oryginalnej, lampy i ognisko”): l09_g31_01
# (outskirts_1.mod, 150 x 100 m) ma tylko 3 ogniska + fx_light_02 + ob_light_fire01 i 3 słabe lampy fx_light_01 (r 10);
# korytarze bez lamp, ściany bez podstawy światła (texpaint bez lightmapy), postacie bez światła obszaru (0, 0, 0)
JAK_W_GRZE = True
if JAK_W_GRZE:
    MOC_KOMORY = 0.18                                 # słaba lampa (zasięg wg komory); 0.3 w każdej komorze = za jasno
LAMPY_CO = 35.0 if JAK_W_GRZE else 0.0                # m: lampa tylko w komorze dalej niż tyle od ogniska / innej lampy
                                                      # (g31: 3 lampy na 150 x 100 m)
LAMPY_KORYTARZY = not JAK_W_GRZE
EFEKTY = {f'zw_lampa{r:02d}' if r != 10 else 'zw_lampa01': _lampa(r, MOC_KOMORY) for r in PROMIENIE_KOMOR}
EFEKTY['zw_lampa_kor'] = _lampa(8.0, MOC_KORYTARZA)
EFEKTY['zw_ognisko01'] = ('fx_fireplace01', [CIEN_WYL])
# światło ognia (fx_light_02, pomarańczowe, bez cieni) o zasięgu wg komory: przy 14,8 m dalsze płaty komory z ogniskiem
# zostawały szarymi „plamami” na pomarańczowej ścianie (test 2026-11-24, m_jaskinia_v2)
PROMIENIE_OGNIA = (15, 18, 22, 26)
for _r in PROMIENIE_OGNIA[1:]:
    EFEKTY[f'zw_ogien{_r:02d}'] = ('fx_light_02', [(b'<Property name="Radius" value="14.832004">',
                                                     b'<Property name="Radius" value="%.6f">' % _r)])
OGNIE = {n for n in EFEKTY if n.startswith('zw_ogien')} | {LAMPA_OGNIA}
EFEKT_LAMPY, EFEKT_LAMPY_KOR, EFEKT_OGNISKA = 'zw_lampa01', 'zw_lampa_kor', 'zw_ognisko01'
LAMPY_KOMOR = {n for n in EFEKTY if n.startswith('zw_lampa') and n != EFEKT_LAMPY_KOR}
STARE_LAMPY = {'fx_light_04', 'fx_lightn'}           # wcześniejsze efekty lamp komór (podmiana w gotowych modułach)
LAMPA_KOR_Z = 3.0                                    # m nad podłogą korytarza
# światło postaci (LighTransitions): g31 ma (0, 0, 0):0 — postać widać tylko w kuli lampy, poza nią Geralt czarny
# (warsztat zt_jsk test 4 i kreator 2026-11-24). Szare światło otoczenia jak kanały l04, ścian z lightmapą nie rozjaśnia
SWIATLO_POSTACI = '00:00-(0.3, 0.29, 0.27):0.35;23:00-(0.3, 0.29, 0.27):0.35'
if JAK_W_GRZE:                                       # g31: (0, 0, 0) — odrobina, żeby Geralt poza ogniem nie był czarną sylwetką
    SWIATLO_POSTACI = '00:00-(0.14, 0.14, 0.13):0.15;23:00-(0.14, 0.14, 0.13):0.15'


def efekt_ognia(r):
    """światło ognia 1,5 m nad ogniskiem w środku komory o promieniu r"""
    trzeba = 1.35 * r + 5.0
    rr = next((x for x in PROMIENIE_OGNIA if x >= trzeba), PROMIENIE_OGNIA[-1])
    return LAMPA_OGNIA if rr == 15 else f'zw_ogien{rr:02d}'


def efekt_komory(r):
    """lampa komory o promieniu r (m; nad środkiem, 4 m nad podłogą): płaty boczne sięgają do ~1,45 r, strop wyżej"""
    trzeba = 1.3 * r + 4.0
    rr = next((x for x in PROMIENIE_KOMOR if x >= trzeba), PROMIENIE_KOMOR[-1])
    return 'zw_lampa01' if rr == 10 else f'zw_lampa{rr:02d}'


def efekty():
    """-> [(nazwa, 2081, bajty)] własnych efektów; każdy zapisany też luzem w Data/Meshes"""
    import w1res
    ri = w1res.ResIndex()
    out = []
    for nazwa, (wzor, zam) in EFEKTY.items():
        d = ri.get(wzor, T_WFX)
        for a, b in zam:
            assert d.count(a) >= 1, f'{wzor}: brak {a!r}'
            d = d.replace(a, b)
        p = os.path.join(GRA, 'Data', 'Meshes', nazwa + '.wfx')
        if not os.path.exists(p) or open(p, 'rb').read() != d:
            open(p, 'wb').write(d)
        out.append((nazwa, T_WFX, d))
    return out


def _z_efektami(out):
    nazwy = set(EFEKTY)
    return [r for r in out if not (r[0].lower() in nazwy and r[1] == T_WFX)] + efekty()
LAMPA_OGNIA_Z, LAMPA_KOMORY_Z = 1.5, 4.0
# mgła: g31 ma szarozieloną (0.19, 0.27, 0.22) od 10 do 80 m — w małej g31 niewidoczna, w naszej (100+ m, długie tunele,
# wysokie sale) dalekie ściany dostawały płaski jasny kolor mgły = „światło wychodzące z tunelu” (test m_jaskinia_opis
# 2026-11-24); w jaskini dal ma ginąć w ciemności
MGLA_KOLOR, MGLA_OD, MGLA_DO = (0.03, 0.035, 0.035), 15, 90
MGLA = ';'.join(f'{t}-({MGLA_KOLOR[0]}, {MGLA_KOLOR[1]}, {MGLA_KOLOR[2]}):{MGLA_OD}:{MGLA_DO}' for t in ('00:00', '23:00'))


def _g31():
    h, res = gff.read_erf(os.path.join(GRA, 'Data', 'modules', '!Final', G31_MOD))
    are = next(gff.read(d)[2] for n, t, d in res if n.lower() == G31 and t == T_ARE)
    git = next(gff.read(d)[2] for n, t, d in res if n.lower() == G31 and t == T_GIT)
    return are, git


def _wzor(git, ref):
    return next(p for p in git['Placeable List'] if str(p['TemplateResRef']).lower() == ref).clone()


def main(config):
    cfg = json.load(open(os.path.join(EKS, 'mapy', config + '.json'), encoding='utf-8-sig'))
    ts, area = cfg['TILESET'], cfg['AREA'].lower()
    info = json.load(open(os.path.join(EKS, '_obszary', ts, f'{ts}_info.json')))
    adv = os.path.join(MODULY, cfg['MODUL'] + '.adv')
    g31_are, g31_git = _g31()
    hdr, res = gff.read_erf(adv)
    out, pl, snd = [], [], []
    for n, t, d in res:
        if n.lower() == area and t == T_ARE:
            ft, ver, are = gff.read(d)
            for k in ARE_POLA:
                if k not in g31_are:
                    continue
                src = g31_are.f(k)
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

            def postaw(p, x, y, z):
                p['UniqueID'], p['LayerId'] = f'{uuid.uuid4()}-{area}##{area}', lay0
                p['X'], p['Y'], p['Z'] = x, y, z
                pl.append(p)
            ognisko = _wzor(g31_git, 'ob_fireplace01')
            ognisko['EffectName'] = EFEKT_OGNISKA
            lampa_ognia = _wzor(g31_git, 'fx_light_02')
            lampa = _wzor(g31_git, 'fx_light_01')
            lampa['TemplateResRef'] = LAMPA_KOMORY
            lampa['EffectName'] = EFEKT_LAMPY
            lampa_kor = lampa.clone()
            lampa_kor['EffectName'] = EFEKT_LAMPY_KOR
            lampa['LocName'] = {'strref': -1, 0: LAMPA_KOMORY, 2: LAMPA_KOMORY, 10: LAMPA_KOMORY}
            ogniska = info.get('ogniska', [])
            kom = info.get('komory', [])
            for x, y, z in ogniska:
                postaw(ognisko.clone(), x, y, z)
                q = lampa_ognia.clone()
                q['EffectName'] = efekt_ognia(min(kom, key=lambda c: (c[0] - x) ** 2 + (c[1] - y) ** 2)[3] if kom else 10)
                postaw(q, x, y, z + LAMPA_OGNIA_Z)
            lampy = 0
            swiatla = [(ox, oy) for ox, oy, _ in ogniska]
            # od komory najdalszej od światła: lampa, jeśli najbliższe ognisko / lampa dalej niż LAMPY_CO
            kolej = sorted(info.get('komory', []), key=lambda c: -min([((c[0] - a) ** 2 + (c[1] - b) ** 2) ** 0.5
                                                                       for a, b in swiatla] or [1e9]))
            for x, y, z, r in kolej:
                if any(((x - ox) ** 2 + (y - oy) ** 2) ** 0.5 < r for ox, oy, _ in ogniska):
                    continue                                   # komora z ogniskiem ma już światło
                if LAMPY_CO and swiatla and min(((x - a) ** 2 + (y - b) ** 2) ** 0.5 for a, b in swiatla) < LAMPY_CO:
                    continue
                swiatla.append((x, y))
                q = lampa.clone()
                q['EffectName'] = efekt_komory(r)
                postaw(q, x, y, z + LAMPA_KOMORY_Z)
                lampy += 1
            for x, y, z in (info.get('lampy_korytarzy', []) if LAMPY_KORYTARZY else []):
                postaw(lampa_kor.clone(), x, y, z + LAMPA_KOR_Z)
            git['Placeable List'] = pl                         # bez nieba
            komory = info.get('komory') or [info['entry'] + [5.0]]
            for i, s in enumerate(g31_git['SoundList']):
                o = s.clone()
                x, y, z, _ = komory[i % len(komory)]
                o['UniqueID'], o['LayerId'] = f'{uuid.uuid4()}-{area}##{area}', lay0
                o['XPosition'], o['YPosition'], o['ZPosition'] = x + (i // len(komory)) * 2.0, y, z + 3.0
                snd.append(o)
            git['SoundList'] = snd
            d = gff.write(git, ft, ver)
        out.append((n, t, d))
    out = _z_efektami(out)
    gff.write_erf(adv + '.nowy', hdr, out)
    os.replace(adv + '.nowy', adv)
    print(f'jaskinia {area}: wnętrze jak {G31} (Flags 3, ciemno, pogłos), mgła ciemna {MGLA_OD}-{MGLA_DO} m, ogniska {len(info.get("ogniska", []))}, '
          f'lampy w komorach {lampy}, w korytarzach {len(info.get("lampy_korytarzy", [])) if LAMPY_KORYTARZY else 0}, dźwięki {len(snd)}, bez nieba')


def tylko_mgla(config):
    import shutil, time
    cfg = json.load(open(os.path.join(EKS, 'mapy', config + '.json'), encoding='utf-8-sig'))
    area, adv = cfg['AREA'].lower(), os.path.join(MODULY, cfg['MODUL'] + '.adv')
    ts = cfg['TILESET']
    info = json.load(open(os.path.join(EKS, '_obszary', ts, f'{ts}_info.json')))
    kop = os.path.join(EKS, 'kopie', 'przygoda')
    os.makedirs(kop, exist_ok=True)
    shutil.copy2(adv, os.path.join(kop, f"{cfg['MODUL']}_przed_mgla_{time.strftime('%Y%m%d_%H%M%S')}.adv"))
    hdr, res = gff.read_erf(adv)
    out, lampy = [], 0
    for n, t, d in res:
        if n.lower() == area and t == T_ARE:
            ft, ver, are = gff.read(d)
            are.f('FogTransitions').value = MGLA
            are.f('LighTransitions').value = SWIATLO_POSTACI
            d = gff.write(are, ft, ver)
        elif n.lower() == area and t == T_GIT:
            ft, ver, git = gff.read(d)
            pl, wzor = [], None
            komory = info.get('komory', [])
            for p in git['Placeable List']:
                ef = str(p['EffectName']).lower() if 'EffectName' in p else ''
                if ef == EFEKT_LAMPY_KOR:
                    continue                                   # lampy korytarzy stawiane od nowa niżej
                if ef in STARE_LAMPY or ef in LAMPY_KOMOR:
                    x, y = float(p['X']), float(p['Y'])
                    r = min(komory, key=lambda c: (c[0] - x) ** 2 + (c[1] - y) ** 2)[3] if komory else 8.0
                    p['EffectName'] = efekt_komory(r)
                    wzor = p
                    lampy += 1
                elif ef == 'fx_fireplace01':
                    p['EffectName'] = EFEKT_OGNISKA
                    lampy += 1
                elif ef in OGNIE:
                    x, y = float(p['X']), float(p['Y'])
                    p['EffectName'] = efekt_ognia(min(komory, key=lambda c: (c[0] - x) ** 2 + (c[1] - y) ** 2)[3]
                                                  if komory else 10)
                    lampy += 1
                pl.append(p)
            kor = 0
            if wzor is not None and LAMPY_KORYTARZY:
                lay0 = git['WaypointList'][0]['LayerId']
                for x, y, z in info.get('lampy_korytarzy', []):
                    q = wzor.clone()
                    q['EffectName'] = EFEKT_LAMPY_KOR
                    q['TemplateResRef'] = LAMPA_KOMORY
                    q['UniqueID'], q['LayerId'] = f'{uuid.uuid4()}-{area}##{area}', lay0
                    q['X'], q['Y'], q['Z'] = x, y, z + LAMPA_KOR_Z
                    pl.append(q)
                    kor += 1
            git['Placeable List'] = pl
            d = gff.write(git, ft, ver)
        out.append((n, t, d))
    out = _z_efektami(out)
    gff.write_erf(adv + '.nowy', hdr, out)
    os.replace(adv + '.nowy', adv)
    print(f'{cfg["MODUL"]}: mgła {area} = {MGLA}; lampy komór i ogniska bez cieni ({EFEKT_LAMPY}, {EFEKT_OGNISKA}): '
          f'{lampy}; słabe lampy korytarzy ({EFEKT_LAMPY_KOR}): {kor}')


if __name__ == '__main__':
    a = sys.argv[1:]
    if '--tylko-mgla' in a:
        tylko_mgla(a[a.index('--config') + 1])
    else:
        main(a[a.index('--config') + 1])
