# -*- coding: utf-8 -*-
r"""Wzory do składania modułu WYŁĄCZNIE z plików gry (etap B samodzielnego kreatora) — zamiast przygoda.adv
i base_eksperyment.adv z warsztatu.

Budowa modułu (modul\budowa_modulu.py -> add_obszar.py) potrzebuje „doliny” jako wzoru nowego obszaru:
  module.ifo   z oficjalnego Data\modules\!Final\kaer_morhen.mod, wyczyszczony (bez zadań, postaci, skryptów),
               ustawienia jak w pustym module z D'jinni (base_eksperyment): doba od północy, bez skryptu odpoczynku
  kaer_morhen.are   obszar l08 (Zewnętrze Kaer Morhen) z tego samego pliku: światło, mgła, niebo, warstwy;
               poprawki jak w sprawdzonej dolinie przygody: cykl dnia i nocy, wiatr 3, ekran ładowania 7,
               odpoczynek dozwolony, bez muzyki, bez regionu mapy świata, bez skryptów
  kaer_morhen.git   pusty, tylko to, czego add_obszar szuka we wzorze: trigger przejścia (m0_tr_standard),
               waypoint (m0_wp_standard), niebo (m0_skybox_l08), dźwięki doliny (amb_l08_*, m0_eagle)
Obiekty powstają tak, jak stawia je D'jinni: pola szablonu z BIF-ów gry (.utp/.utw/.utt/.uts) + pola instancji
(pozycja, warstwa, UniqueID …). proto_efekt() = placeable z efektem (kominek m0_fireplace01) dla
_assety\obiekty_do_modulu.py.
Dolina wylatuje z gotowego modułu (budowa_modulu), więc jej teren (gl08) nie ma znaczenia.
usage: wzory_gry.py   sprawdza, czy wszystkie wzory dają się zbudować z tej instalacji gry"""
import datetime, os, sys, uuid
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import gff
from gff import F, S

T_ARE, T_GIT, T_IFO = 2012, 2023, 2014
T_SZABLON = {'utp': 2044, 'utw': 2058, 'utt': 2032, 'uts': 2035}
DOLINA = 'kaer_morhen'                  # nazwa, której szuka add_obszar.VALLEY
OBSZAR_GRY = 'l08'
MODUL_GRY = os.path.join('modules', '!Final', 'kaer_morhen.mod')
DZWIEKI = ('amb_l08_012', 'amb_l08_022', 'amb_l08_003', 'amb_l08_008', 'm0_eagle')   # add_obszar.SOUNDS

# pola instancji (nie ma ich w szablonie): (etykieta, typ GFF, wartość domyślna); None = resref szablonu
_POZ = [('InstanceEditable', 0, 1), ('TemplateResRef', 11, None), ('UniqueID', 10, ''), ('LayerId', 4, 1)]
_WEKTOR = [('XOrientation', 8, 0.0), ('YOrientation', 8, 1.0), ('ZOrientation', 8, 0.0),
           ('XPosition', 8, 0.0), ('YPosition', 8, 0.0), ('ZPosition', 8, 0.0)]
POLA_INSTANCJI = {
    'utp': [('MAXPlaceableID', 5, -1), ('MAXTemplate', 10, '')] + _POZ +
           [('ModelScale', 8, 1.0), ('OrientationW', 8, 1.0), ('OrientationX', 8, 0.0), ('OrientationY', 8, 0.0),
            ('OrientationZ', 8, 0.0), ('X', 8, 0.0), ('Y', 8, 0.0), ('Z', 8, 0.0)],
    'utw': _POZ + _WEKTOR,
    'utt': _POZ + [(k, t, 0.0 if k[0] in 'XY' and 'Orient' in k else v) for k, t, v in _WEKTOR] +
           [('Enabled', 0, 1), ('EAXChange', 0, 0), ('EAXVolume', 8, -1.0), ('EAXNewRoom', 2, 0),
            ('EAXTriggerOnly', 0, 1), ('SoundsEnable', 15, []), ('SoundsDisable', 15, []),
            ('SoundsFadeTime', 8, 0.5), ('SoundsReverseOf', 10, ''), ('SoundsTrigOnly', 0, 0)],
    'uts': [('Description', 12, {'strref': -1})] + [p for p in _POZ if p[0] != 'TemplateResRef'] +
           [('XPosition', 8, 0.0), ('YPosition', 8, 0.0), ('ZPosition', 8, 0.0), ('Priority', 0, 0),
            ('FadeAreaMusic', 0, 0), ('DailyScriptLst', 15, [])],
}
# kolejność pól, w jakiej D'jinni zapisuje obiekty w .git (pola spoza listy: na końcu)
KOLEJNOSC = {
    'utp': ['LocName', 'Tag', 'Description', 'Comment', 'MAXPlaceableID', 'MAXTemplate', 'InstanceEditable',
        'TemplateResRef', 'UniqueID', 'LayerId', 'ModelScale', 'OrientationW', 'OrientationX', 'OrientationY',
        'OrientationZ', 'X', 'Y', 'Z', 'Transition', 'Action', 'ModelName', 'EffectName', 'Plot', 'HP', 'Useable',
        'UseableWhenEmpty', 'Static', 'DontFadeOnCam', 'Hilight Placea', 'NoPreloadMdl', 'UsePhysics', 'PWKPhysics',
        'ImprovisedWeapon', 'Conversation', 'AnimationState', 'SoundAppType', 'UseInCombat', 'DoorCursor',
        'HasInventory', 'ItemList', 'StoreRef', 'TakeOnly', 'DailyScriptLst', 'OnClosed', 'OnDamaged', 'OnDeath',
        'OnHeartbeat', 'OnInvDisturbed', 'OnLock', 'OnMeleeAttacked', 'OnOpen', 'OnSpellCastAt', 'OnUnlock', 'OnUsed',
        'OnUserDefined', 'PhysicsMass', 'PhysicsMaterial', 'PhysicsPrimitive', 'PhysicsSensitive', 'PhysicsAffByWind',
        'PhysicsPushable', 'PhysicsSoundEnab', 'PhysicsSound', 'PhysicsAssetFile', 'PhysicsAssetName',
        'PhysicsJointStr', 'PhyDestructable', 'PhysicsRespawn', 'PhySubstAssetFil', 'PhySubstAssetNam',
        'PhySubstJStrengt', 'PhySubstModel', 'PhyReplAfterTime', 'PhyReplWhenColl', 'PhyDstrAfterTime',
        'PhyStartDestrCnt'],
    'utw': ['LocalizedName', 'Tag', 'Description', 'Comment', 'InstanceEditable', 'TemplateResRef', 'UniqueID', 'LayerId',
        'XOrientation', 'YOrientation', 'ZOrientation', 'XPosition', 'YPosition', 'ZPosition', 'Appearance',
        'DebugType', 'HasMapNote', 'MapNote', 'MapNoteType', 'MapNoteEnabled', 'DailyScriptLst'],
    'utt': ['LocalizedName', 'Tag', 'Description', 'Comment', 'InstanceEditable', 'TemplateResRef', 'UniqueID', 'LayerId',
        'XOrientation', 'YOrientation', 'ZOrientation', 'XPosition', 'YPosition', 'ZPosition', 'Type', 'Enabled',
        'HighlightHeight', 'Cursor', 'DailyScriptLst', 'OnClick', 'ScriptOnEnter', 'ScriptOnExit', 'ScriptHeartbeat',
        'ScriptUserDefine', 'AutoRemoveKey', 'KeyName', 'TargetModule', 'LinkedTo', 'LoadScreenID', 'Geometry',
        'EAXChange', 'EAXVolume', 'EAXNewRoom', 'EAXTriggerOnly', 'SoundsEnable', 'SoundsDisable', 'SoundsFadeTime',
        'SoundsReverseOf', 'SoundsTrigOnly'],
    'uts': ['LocName', 'Tag', 'Description', 'Comment', 'InstanceEditable', 'TemplateResRef', 'UniqueID', 'LayerId',
        'XPosition', 'YPosition', 'ZPosition', 'Sounds', 'Volume', 'Priority', 'Positional', 'RandomPosition',
        'MinDistance', 'MaxDistance', 'Elevation', 'RandomRangeY', 'RandomRangeX', 'FadeAreaMusic', 'DailyScriptLst',
        'Active', 'Times', 'Hours', 'Continuous', 'Random', 'Interval', 'IntervalVrtn', 'VolumeVrtn', 'PitchVariation',
        'Looping'],
}
# pola szablonu, które D'jinni dopisuje, gdy ich w szablonie nie ma
UZUPELNIJ = {'utp': [('DontFadeOnCam', 0, 0)]}
# dolina przygody (sprawdzona w grze) różni się od l08 tylko tym:
POPRAWKI_ARE = {'Tag': DOLINA, 'WorldmapRegion': 0, 'WindPower': 3, 'DayNightCycle': 1, 'LoadScreenID': 7,
                'NoRest': 0, 'RegMapOverride': '', 'Reg2daOverride': '', 'ActiveLayer': -1,
                'OnEnter': '', 'OnExit': '', 'OnHeartbeat': '', 'OnUserdefined': '', 'OnBattleBegin': '',
                'CamHelpersScript': ''}
POPRAWKI_MUZYKI = {'MusicDay': 0, 'MusicNight': 0}
# module.ifo pustego modułu z D'jinni
POPRAWKI_IFO = {'Mod_MinPerHour': 0, 'Mod_StartDay': 0, 'Mod_StartHour': 0, 'Mod_StartMonth': 0,
                'Mod_StartYear': 0, 'Mod_OnPlrRest': '', 'Mod_Tag': '', 'Mod_IsSaveGame': 0,
                'Mod_Entry_Dir_X': 0.0, 'Mod_Entry_Dir_Y': 1.0}
LISTY_IFO = ('QuestBase_list', 'Quest_list', 'StoryNPC_list', 'MonsterNPC_list', 'Mod_CacheNSSList')
LISTY_GIT = ('ActPtList', 'Door List', 'Placeable List', 'SoundList', 'SpawnpointList', 'TriggerList',
             'WaypointList')


class BrakWzoru(Exception):
    pass


_res = None


def _zasoby_gry():
    global _res
    if _res is None:
        import w1res
        _res = w1res.ResIndex()
    return _res


def _modul_gry():
    import sciezki
    p = os.path.join(sciezki.DATA, MODUL_GRY)
    if not os.path.isfile(p):
        raise BrakWzoru(f'Brak pliku gry {p} — sprawdź folder gry w Ustawieniach.')
    return gff.read_erf(p)[1]


def _z_modulu(res, nazwa, typ):
    try:
        return next(gff.read(d) for n, t, d in res if n.lower() == nazwa and t == typ)
    except StopIteration:
        raise BrakWzoru(f'{MODUL_GRY}: brak {nazwa} (typ {typ})') from None


def instancja(resref, rodzaj):
    """obiekt jak postawiony w D'jinni: pola szablonu <resref>.<rodzaj> z BIF-ów gry + pola instancji"""
    r = _zasoby_gry()
    typ = T_SZABLON[rodzaj]
    if not r.has(resref, typ):
        raise BrakWzoru(f'brak szablonu {resref}.{rodzaj} w plikach gry')
    t = gff.read(r.get(resref, typ))[2]
    s = S(0, [F(f.label, f.type, f.value) for f in t.clone().fields])
    for etyk, typ_pola, wart in POLA_INSTANCJI[rodzaj]:
        if etyk in s:
            continue
        s.add(etyk, typ_pola, resref if wart is None else (list(wart) if isinstance(wart, list) else
                                                           dict(wart) if isinstance(wart, dict) else wart))
    for etyk, typ_pola, wart in UZUPELNIJ.get(rodzaj, []):
        if etyk not in s:
            s.add(etyk, typ_pola, wart)
    if 'TemplateResRef' in s:
        s['TemplateResRef'] = resref
    poz = {k: i for i, k in enumerate(KOLEJNOSC[rodzaj])}
    s.fields.sort(key=lambda f: poz.get(f.label, len(poz)))
    if 'UniqueID' in s:
        s['UniqueID'] = str(uuid.uuid4())
    return s


def trigger_przejscia():
    """trigger przejścia do innego obszaru (Type 1, kursor przejścia) z kwadratem 2 x 2 m"""
    t = instancja('m0_tr_standard', 'utt')
    t['Type'], t['Cursor'] = 1, 1
    t['LinkedTo'] = 'wzor'
    t['Geometry'] = [S(0, [F('PointX', 8, x), F('PointY', 8, y), F('PointZ', 8, 0.0)])
                     for x, y in ((-1.0, 1.0), (-1.0, -1.0), (1.0, -1.0), (1.0, 1.0))]
    return t


def proto_efekt():
    """placeable z efektem (pola jak kominek przygody m0_fireplace01) — obiekty_do_modulu nadpisuje go szablonem"""
    return instancja('m0_fireplace01', 'utp')


def naglowek():
    d = datetime.date.today()
    return (b'MOD V1.0', d.year - 1900, d.timetuple().tm_yday - 1, 0, b'')


def module_ifo(res=None):
    res = res or _modul_gry()
    ft, ver, m = _z_modulu(res, 'module', T_IFO)
    for k in LISTY_IFO:
        m[k] = []
    for k, v in POPRAWKI_IFO.items():
        if k in m:
            m[k] = v
    e = m['Mod_Area_list'][0].clone()
    e['Area_Name'] = DOLINA
    m['Mod_Area_list'] = [e]
    m['Mod_Entry_Area'] = DOLINA
    return ft, ver, m


def dolina(res=None):
    """[(kaer_morhen, ARE, bajty), (kaer_morhen, GIT, bajty)]"""
    res = res or _modul_gry()
    fa, va, a = _z_modulu(res, OBSZAR_GRY, T_ARE)
    for k, v in POPRAWKI_ARE.items():
        if k in a:
            a[k] = v
    if 'AreaProperties' in a:
        for k, v in POPRAWKI_MUZYKI.items():
            if k in a['AreaProperties']:
                a['AreaProperties'][k] = v
    a['Name'] = {'strref': -1, 10: 'Dolina Kaer Morhen', 0: 'Dolina Kaer Morhen', 6: 'Dolina Kaer Morhen'}
    a['LayersList'] = [a['LayersList'][0]]
    a['LayerLastUsedId'] = a['LayersList'][0]['LayerId']
    fg, vg, g = _z_modulu(res, OBSZAR_GRY, T_GIT)
    g.fields = [f for f in g.fields if not isinstance(f.value, list) or f.label in LISTY_GIT]   # bez 'List'
    for k in LISTY_GIT:
        if k not in g:
            g.add(k, 15, [])
        g[k] = []
    g['TriggerList'] = [trigger_przejscia()]
    g['WaypointList'] = [instancja('m0_wp_standard', 'utw')]
    g['Placeable List'] = [instancja('m0_skybox_l08', 'utp')]
    g['SoundList'] = [instancja(s, 'uts') for s in DZWIEKI]
    return [(DOLINA, T_ARE, gff.write(a, fa, va)), (DOLINA, T_GIT, gff.write(g, fg, vg))]


def wzor():
    """(nagłówek, zasoby) modułu-wzoru: module.ifo + dolina — to, co budowa_modulu składała z base_eksperyment
    i przygody"""
    res = _modul_gry()
    ft, ver, m = module_ifo(res)
    return naglowek(), [('module', T_IFO, gff.write(m, ft, ver))] + dolina(res)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    hdr, zas = wzor()
    for n, t, d in zas:
        print(f'{n:12} {t}  {len(d):7} B')
    g = gff.read(zas[2][2])[2]
    print('dolina:', {k: len(g[k]) for k in LISTY_GIT})
    p = proto_efekt()
    print('proto z efektem:', p['TemplateResRef'], p['EffectName'], len(p.fields), 'pól')
    print('OK: wzory zbudowane z plików gry')
