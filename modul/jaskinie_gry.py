# -*- coding: utf-8 -*-
r"""Jaskinia z gry za wejściem postawionym na mapie (2026-11-23, JASKINIE_PLAN.md droga A).

Wejście do jaskini to obiekt zb_wjNNN (budynki_gry\wejscia_jaskin.py) z drzwiami gry w otworze; obiekty_do_modulu
(nawigacja.drzwi) stawia te drzwi w GIT pleneru bez przejścia. Tu, w gotowym module <MODUL>.adv:
  - dla każdego wejścia nowy obszar <area>_jN na modelu jaskini gry (obrys.json['jaskinia'], dziś g31 — ten sam,
    którego gra używa we wszystkich jaskiniach): .are = oficjalne l09_g31_01 (outskirts_1.mod: Flags 3 = wnętrze +
    podziemie, bez doby, mgła i dźwięki jaskini) z naszą nazwą; .git = ten z l09_g31_01 bez rzeczy fabularnych:
    zostają skały, ziemia, gałęzie, ogniska (ze skryptami gry), światła, dym i dźwięki; bez skrzyń, przedmiotów Plot,
    zapadni, potworów (spawnpointy), triggerów i punktów akcji
  - drzwi jaskini door_g31_44497 (oryginalnie do Podgrodzia) -> LinkedTo = waypoint przed wejściem w plenerze;
    dwa pozostałe wyjścia g31 zamknięte (bez klucza)
  - waypoint przybycia w jaskini = oficjalny wp_l09_g31_01_from_l09_1 (tuż przy tych drzwiach) z naszym tagiem
  - drzwi wejścia w plenerze -> LinkedTo = ten waypoint; przed wejściem (2,5 m na zewnątrz) waypoint powrotu
  - module.ifo Mod_Area_list += obszary jaskiń
Wejścia bez obrys.json['jaskinia'] i budynki zostają bez zmian. Skrypt można puszczać wiele razy (jaskinie
poprzedniego przebiegu są zastępowane).
usage: jaskinie_gry.py --config <ts>"""
import json, math, os, sys, uuid, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
import gff
import add_obszar as ao
from sciezki import GRA, MODULY, zasob
sys.stdout.reconfigure(encoding='utf-8')

T_ARE, T_GIT, T_IFO = 2012, 2023, 2014
ZOSTAJA = ('ob_caverock', 'ob_dirt', 'ob_brancsim', 'ob_stickbig', 'ob_stone', 'ob_fireplace', 'ob_light_fire',
           'fx_light', 'fx_smoke', 'ob_skelepart', 'ob_skullvar', 'ob_caulbig')
# krypty (KRYPTY_PLAN.md droga A, 2026-11-24): gra ma jeden model krypty g35 dla 12 obszarów; każdy ma czynne inne
# z 5 wyjść i zawaliska ob_blocker35 (9 x 6 x 7,5 m = przekrój korytarza) w innych korytarzach -> inny układ.
# Warianty = obszary gry bez wnętrz fabularnych (laboratorium, kryjówka Salamandry, urządzone krypty Starego Dworu)
ZOSTAJA_KRYPTA = ('ob_blocker', 'ob_crypt', 'ob_sarc', 'ob_coffin', 'ob_skullvar', 'ob_skele', 'ob_g35corpse',
                  'ob_bonedog', 'ob_body', 'ob_handcut', 'ob_torchwall', 'ob_candle', 'ob_lampe', 'ob_altar', 'ob_urnmag',
                  'ob_stone', 'ob_caverock', 'ob_brancsim', 'ob_bush', 'ob_dirt', 'ob_cop', 'fx_light', 'fx_droprain',
                  'fx_smoke', 'ob_fireplace', 'ob_light_fire')
WZOR = {'g31': dict(modul='outskirts_1.mod', obszar='l09_g31_01', drzwi='door_g31_44497',
                    przybycie='wp_l09_g31_01_from_l09_1', nazwa='Jaskinia', zostaja=ZOSTAJA),
        'g35': dict(nazwa='Krypta', zostaja=ZOSTAJA_KRYPTA, bez_skryptow=True,
                    warianty=[('outskirts_1.mod', 'l09_g35_01'), ('village_4.mod', 'l17_g35_01'),
                              ('village_4.mod', 'l23_g35_02'), ('sewers.mod', 'l39_g35_01'),
                              ('sewers.mod', 'l04_g35_01'), ('sewers.mod', 'l04_g35_02'),
                              ('oldmanor_5.mod', 'l12_g35_01'), ('oldmanor_5.mod', 'l12_g35_02')])}
_CELE = None
ZNAK = 'zw_jaskinia'                         # Comment obiektów i waypointów tego skryptu
PRZED = 2.5                                  # m: waypoint powrotu przed drzwiami wejścia


def _wzor(model, wariant=0):
    """-> (are, git, w): w = WZOR[model] z modul/obszar wariantu; dla wariantów drzwi (ModelName) i waypoint przybycia
    odczytane z obszaru gry: czynne drzwi = jedyne z LinkedTo, przybycie = waypoint wp_<obszar>_from_..."""
    w = dict(WZOR[model])
    if 'warianty' in w:
        w['modul'], w['obszar'] = w['warianty'][wariant % len(w['warianty'])]
    h, res = gff.read_erf(os.path.join(GRA, 'Data', 'modules', '!Final', w['modul']))
    are = next(gff.read(d) for n, t, d in res if n.lower() == w['obszar'] and t == T_ARE)
    git = next(gff.read(d) for n, t, d in res if n.lower() == w['obszar'] and t == T_GIT)
    if 'warianty' in w:
        g = git[2]
        w['drzwi'] = next(str(d['ModelName']).lower() for d in g['Door List'] if str(d['LinkedTo']))
        w['przybycie'] = next(str(x['Tag']) for x in g['WaypointList']
                              if str(x['Tag']).lower().startswith(f'wp_{w["obszar"]}_from_'))
    return are, git, w


def _obrys(szablon):
    p = zasob('budynki_gry', 'gra', szablon[3:], 'obrys.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None


def podziemie(szablon):
    """model podziemia gry za drzwiami obiektu albo None: obrys.json['jaskinia'] (wejścia do jaskiń zb_wj*) albo
    budynek z drzwiami, które w grze prowadzą do krypty g35 (cache\\drzwi.json 'cel' = wp_lNN_g35_NN_from_...,
    np. zb_cb047 krypta z cmentarza na bagnach, zb_cw012 krypta z cmentarza wyzimskiego)"""
    global _CELE
    if not str(szablon).startswith('zb_'):
        return None
    o = _obrys(szablon)
    if not o:
        return None
    if o.get('jaskinia'):
        return o['jaskinia']
    if _CELE is None:
        try:
            dz = json.load(open(zasob('budynki_gry', 'cache', 'drzwi.json'), encoding='utf-8'))['drzwi']
            _CELE = {x['uid']: str(x.get('cel', '')).lower() for v in dz.values() for x in v}
        except (OSError, ValueError, KeyError):
            _CELE = {}
    for d in o.get('drzwi', []):
        if '_g35_' in _CELE.get(d.get('uid'), ''):
            return 'g35'
    return None


def _szerokosc_drzwi(model):
    import mdb
    from w1res import ResIndex
    m = mdb.Model(ResIndex().get(model, 2070))
    xs = [v[0] for n in m.nodes if getattr(n, 'mesh', None) and n.mesh['verts'][1] for v in m.vertices(n)]
    return max(xs) if xs else 2.0


def jaskinia(model, cave, nazwa, wp_tag, wp_powrot_tag, plener_nazwa, wariant=0):
    """-> (are, git, obszar gry) obszaru jaskini (gff (ft, ver, struct))"""
    (fa, va, are), (fg, vg, git), w = _wzor(model, wariant)
    are['Name'] = ao.L(nazwa)
    are['Tag'] = cave
    for f in are.fields:                              # OnEnter q1005_cave: skrypt zadania z rozdziału 1 precz
        if f.label.startswith('On') and isinstance(f.value, str) and (
                f.value.lower().startswith('q') or w.get('bez_skryptow')):   # krypty: map_41, mcs4_02... z modułów gry
            f.value = ''
    pl = [p for p in git['Placeable List']
          if str(p['TemplateResRef']).lower().startswith(w['zostaja']) and not int(p['Plot'])
          and not ('HasInventory' in p and int(p['HasInventory']))]
    for p in pl:
        p['UniqueID'] = f'{uuid.uuid4()}-{cave}##{cave}'
    git['Placeable List'] = pl
    for k in ('SpawnpointList', 'TriggerList', 'ActPtList'):
        if k in git:
            git[k] = []
    wp = next(x for x in git['WaypointList'] if str(x['Tag']) == w['przybycie']).clone()
    wp['Tag'] = wp_tag
    wp['LocalizedName'] = ao.L(wp_tag)
    wp['UniqueID'] = f'{uuid.uuid4()}-{cave}##{cave}'
    git['WaypointList'] = [wp]
    for d in git['Door List']:
        # UniqueID (<tileset><MAXDoorID> z .set g31) bez zmian; skrypty zadań gry precz: drzwi do Podgrodzia mają
        # OnClick q1001_mid (zadanie z rozdziału 1 przejmuje kliknięcie -> wyjście nie działało, test 2026-11-23);
        # zostają tylko skrypty drzwi ogólne (dr_auto_close itp.)
        for f in d.fields:
            if f.label.startswith('On') and isinstance(f.value, str) and f.value.lower().startswith('q'):
                f.value = ''
        if str(d['ModelName']).lower() == w['drzwi'].lower():
            d['LinkedTo'] = wp_powrot_tag
            d['TargetModule'] = ''
            d['LocName'] = ao.L(plener_nazwa)
            d['Tag'] = f'{cave}_wyjscie'
            d['Locked'] = 0
        else:                                         # pozostałe wyjścia g31 (Podgrodzie, dom g28): zamknięte
            d['LinkedTo'] = ''
            d['TargetModule'] = ''
            d['Locked'] = 1
            if 'KeyRequired' in d:
                d['KeyRequired'] = 1
            if 'KeyName' in d:
                d['KeyName'] = 'zw_brak_klucza'
    return (fa, va, are), (fg, vg, git), w['obszar']


def main(config):
    cfg = json.load(open(os.path.join(EKS, 'mapy', config + '.json'), encoding='utf-8-sig'))
    adv = os.path.join(MODULY, cfg['MODUL'] + '.adv')
    area = cfg['AREA'].lower()
    hdr, res = gff.read_erf(adv)
    gi = next(i for i, (n, t, d) in enumerate(res) if n.lower() == area and t == T_GIT)
    ft, ver, g = gff.read(res[gi][2])
    # poprzednie jaskinie tego skryptu: obszary <area>_jN z module.ifo i z zasobów
    stare = {n.lower() for n, t, d in res if t == T_ARE and n.lower().startswith(area[:12] + '_j')}
    res = [(n, t, d) for n, t, d in res if not (t in (T_ARE, T_GIT) and n.lower() in stare)]
    # krypty z generatora poprzedniego przebiegu: zasoby tilesetów <TILESET>k<N> (mdb/set/oct/wob, lightmapy, mapy)
    import re
    wz_k = re.compile(re.escape(cfg['TILESET'].lower() + 'k') + r'\d')
    res = [(n, t, d) for n, t, d in res if not wz_k.search(n.lower())]
    gi = next(i for i, (n, t, d) in enumerate(res) if n.lower() == area and t == T_GIT)
    g['WaypointList'] = [w for w in g['WaypointList'] if str(w['Comment']) != ZNAK] if 'Comment' in g['WaypointList'][0] \
        else [w for w in g['WaypointList'] if not str(w['Tag']).startswith(f'{area}_z_')]
    wp_proto = g['WaypointList'][0]
    lay0 = wp_proto['LayerId']
    nowe, k = [], 0
    pl = {str(p['UniqueID']): p for p in (g['Placeable List'] if 'Placeable List' in g else [])}
    zrobione = {}                                     # puid obiektu -> (wp_in, nazwa): drzwi dwuskrzydłowe = 1 obszar
    ile_modeli = {}
    for d in (g['Door List'] if 'Door List' in g else []):
        c = str(d['Comment'])
        if not c.startswith('zb:'):
            continue
        _, puid, nr, szablon = c.split(':', 3)
        model = podziemie(szablon)
        if not model:
            continue
        o = _obrys(szablon)
        if puid in zrobione:                          # drugie skrzydło tych samych drzwi (zb_cb047)
            d['LinkedTo'], nazwa = zrobione[puid]
            d['TargetModule'] = ''
            d['Locked'] = 0
            d['LocName'] = ao.L(nazwa)
            continue
        k += 1
        ile_modeli[model] = ile_modeli.get(model, 0) + 1
        cave = f'{area[:12]}_j{k}'
        wp_in, wp_out = f'{cave}_wejscie', f'{area}_z_{cave}'[:32]
        nazwa = f'{WZOR[model]["nazwa"]}' + (f' {ile_modeli[model]}' if ile_modeli[model] > 1 else '')
        zrobione[puid] = (wp_in, nazwa)
        # wariant krypty: z konfiguracji mapy (KRYPTA_WARIANT 1..8) albo stały dla obiektu (z jego UniqueID)
        wariant = int(cfg['KRYPTA_WARIANT']) - 1 if cfg.get('KRYPTA_WARIANT') else zlib.crc32(puid.encode())
        # przed drzwiami: prostopadle do osi drzwi, po stronie z dala od środka obiektu wejścia
        b = float(d['Bearing'])
        ax = (math.cos(b), math.sin(b))
        sz = _szerokosc_drzwi(str(d['ModelName']))
        mx, my = float(d['X']) + ax[0] * sz / 2, float(d['Y']) + ax[1] * sz / 2
        nx, ny = -ax[1], ax[0]
        p = pl.get(puid)
        if p is not None:
            sx, sy = o.get('srodek', [0.0, 0.0])
            a = math.atan2(2 * (float(p['OrientationW']) * float(p['OrientationZ']) + float(p['OrientationX']) * float(p['OrientationY'])),
                           1 - 2 * (float(p['OrientationY']) ** 2 + float(p['OrientationZ']) ** 2))
            cx = float(p['X']) + sx * math.cos(a) - sy * math.sin(a)
            cy = float(p['Y']) + sx * math.sin(a) + sy * math.cos(a)
            if (mx - cx) * nx + (my - cy) * ny < 0:
                nx, ny = -nx, -ny
        pos = (mx + nx * PRZED, my + ny * PRZED, float(d['Z']))
        w = ao.waypoint(wp_proto, area, wp_out, pos, (nx, ny), lay0)
        if 'Comment' in w:
            w['Comment'] = ZNAK
        g['WaypointList'] = g['WaypointList'] + [w]
        d['LinkedTo'] = wp_in
        d['TargetModule'] = ''
        d['Locked'] = 0
        d['LocName'] = ao.L(nazwa)
        kgen = cfg.get('KRYPTA_ZA_WEJSCIEM') if model == 'g35' else None
        if kgen:                                      # krypta z generatora (krypta_za_wejsciem.py, krok 4)
            import krypta_za_wejsciem as kz
            kr = dict(kgen)
            kr['ziarno'] = int(kr.get('ziarno', 1)) + k - 1       # każde wejście: inny układ
            nowe += kz.zbuduj(f'{cfg["TILESET"]}k{k}', cave, nazwa, kr, wp_out, cfg.get('NAME', area), cfg['TILESET'])
            print(f'krypta {cave} (z generatora, {nazwa}): wejście {szablon} przy ({pos[0]:.1f}, {pos[1]:.1f}), '
                  f'drzwi -> {wp_in}, powrót -> {wp_out}')
            continue
        (fa, va, are), (fg, vg, git), zrodlo = jaskinia(model, cave, nazwa, wp_in, wp_out, cfg.get('NAME', area),
                                                        wariant)
        nowe += [(cave, T_ARE, gff.write(are, fa, va)), (cave, T_GIT, gff.write(git, fg, vg))]
        print(f'jaskinia {cave} ({model} z {zrodlo}, {nazwa}): wejście {szablon} przy ({pos[0]:.1f}, {pos[1]:.1f}), '
              f'drzwi -> {wp_in}, powrót -> {wp_out}; obiektów {len(git["Placeable List"])}, '
              f'dźwięków {len(git["SoundList"])}')
    if not k and not stare:
        print('jaskinie z gry: brak wejść na mapie')
        return
    res[gi] = (res[gi][0], T_GIT, gff.write(g, ft, ver))
    jaskinie = [n for n, t, d in nowe if t == T_ARE]
    for i, (n, t, d) in enumerate(res):
        if t == T_IFO:
            f2, v2, ifo = gff.read(d)
            lista = [e for e in ifo['Mod_Area_list'] if str(e['Area_Name']).lower() not in stare]
            for cave in jaskinie:
                e = lista[0].clone()
                e['Area_Name'] = cave
                lista.append(e)
            ifo['Mod_Area_list'] = lista
            res[i] = (n, t, gff.write(ifo, f2, v2))
    res += nowe
    gff.write_erf(adv + '.nowy', hdr, res)
    os.replace(adv + '.nowy', adv)
    print(f'{os.path.basename(adv)}: jaskiń z gry {k}' + (f' (poprzednie usunięte: {sorted(stare)})' if stare else ''))


if __name__ == '__main__':
    a = sys.argv[1:]
    main(a[a.index('--config') + 1])
