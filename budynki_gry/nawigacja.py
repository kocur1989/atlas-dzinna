# -*- coding: utf-8 -*-
r"""Kolizja budynków z gry postawionych w D'jinni (szablony zb_<id>, eksport.py) = dziury w nawigacji (2026-10-31).

Placeable nie ma kolizji, więc Geralt przeszedłby przez ściany. Jak przy drzewach (drzewa.py): po zapisaniu
modułu i Close Module w D'jinni uruchom „Zastosuj drzewa” (`python drzewa.py zastosuj`) albo ten skrypt - oba
robią to samo: dla każdego obszaru przygody z budynkami zb_* obrysy podstaw (budynki_gry\gra\<id>\obrys.json,
obrócone / przeskalowane / przesunięte jak placeable) są wycinane w .wob (nav_obrys.nav_cut_poly), zawsze od
zapamiętanej BAZY nawigacji (_obszary\drzewa\<tileset>), więc budynek można przesunąć / usunąć i zastosować znowu.
DRZWI jak w grze (drzwi(): ten sam przebieg): przy każdym budynku zb_* stają jego drzwi z gry (obrys.json['drzwi'])
jako prawdziwe drzwi na liście drzwi obszaru - kopia oryginału z modułu gry (model, nazwa, szablon, skrypt), bez
przejścia (LinkedTo / TargetModule puste, otwarte z zamka). Znak „zb:<UniqueID budynku>:<k>:<szablon>” w polu Comment:
kolejne „Zastosuj” tylko przesuwa je za budynkiem (LinkedTo, Tag, nazwa ustawione w D'jinni zostają), a drzwi
usuniętego budynku znikają. Przejście do wnętrza: w D'jinni ustaw drzwiom Linked To (tag punktu we wnętrzu).
usage: nawigacja.py [adv]        (= drzewa.py zastosuj [adv])"""
import json, math, os, sys, uuid
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
GRA_DIR = __import__('sciezki').zasob('budynki_gry', 'gra')
PREFIKS = 'zb_'
_obrysy = {}


def obrys(szablon):
    """obrys.json szablonu zb_<id> albo None"""
    s = szablon.lower()
    if s not in _obrysy:
        p = os.path.join(GRA_DIR, s[len(PREFIKS):], 'obrys.json')
        _obrysy[s] = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None
    return _obrysy[s]


def scal_pasy(polys):
    """pasy kratek płotów (prostokąty osiowe z budynki_gry/budynki_z_gry._obrysy) o tym samym zakresie x, leżące
    jeden nad drugim -> jeden prostokąt (mniej wycięć); pozostałe wielokąty bez zmian"""
    rect, inne = {}, []
    for P in polys:
        a = np.asarray(P, float)
        xs, ys = sorted(set(a[:, 0])), sorted(set(a[:, 1]))
        if len(a) == 4 and len(xs) == 2 and len(ys) == 2:
            rect.setdefault((xs[0], xs[1]), []).append((ys[0], ys[1]))
        else:
            inne.append(a)
    for (x0, x1), lst in rect.items():
        lst.sort()
        y0, y1 = lst[0]
        for a, b in lst[1:] + [(None, None)]:
            if a is not None and abs(a - y1) < 1e-6:
                y1 = b
                continue
            inne.append(np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]))
            if a is not None:
                y0, y1 = a, b
    return inne


def kat_obrotu(p):
    """obrót placeable wokół z (radiany): kwaternion OrientationW/X/Y/Z albo Bearing"""
    if 'OrientationW' in p:
        w, x, y, z = (float(p[k]) for k in ('OrientationW', 'OrientationX', 'OrientationY', 'OrientationZ'))
        return math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    return float(p['Bearing']) if 'Bearing' in p else 0.0


def budynki(git):
    """GIT obszaru -> [(szablon, wielokąt świata (k,2), z)] dla placeables zb_* z obrysem; [] bez budynków.
    Szablony zb_ bez obrysu na dysku są pomijane (np. zainstalowane z innego komputera)."""
    out = []
    for p in (git['Placeable List'] if 'Placeable List' in git else []):
        ref = str(p['TemplateResRef']).lower()
        if not ref.startswith(PREFIKS):
            continue
        o = obrys(ref)
        if not o:
            continue
        a = kat_obrotu(p)
        s = float(p['ModelScale']) if 'ModelScale' in p and float(p['ModelScale']) > 0 else 1.0
        R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        t = np.array([float(p['X']), float(p['Y'])])
        for poly in scal_pasy(o['obrysy']):
            out.append((ref, (np.asarray(poly, float) * s) @ R.T + t, float(p['Z'])))
    return out


_moduly = {}


def _drzwi_zrodlo(modul, obszar, uid):
    """struktura drzwi z modułu gry (Data/modules/!Final/<modul>, GIT <obszar>, UniqueID)"""
    k = (modul, obszar)
    if k not in _moduly:
        sys.path.insert(0, os.path.dirname(HERE))
        import gff
        from sciezki import GRA
        h, res = gff.read_erf(os.path.join(GRA, 'Data', 'modules', '!Final', modul))
        d = next(d for n, t, d in res if t == 2023 and n.lower() == obszar.lower())
        _moduly[k] = {str(x['UniqueID']): x for x in gff.read(d)[2]['Door List']}
    return _moduly[k].get(uid)


BAZA_ID = 700000000                    # MAXDoorID naszych drzwi: daleko od numerów z map gry (~1e6)


def drzwi(git, area, tileset=None):
    """drzwi budynków zb_* na liście drzwi GIT (zmienia git) -> (dodane, przesunięte, usunięte).
    Każde drzwi dostają WŁASNY MAXDoorID (BAZA_ID + kolejny numer): D'jinni przy otwarciu obszaru
    (AreaEditor::CAreaEditorData::SynchronizeWithSET) kasuje drzwi o powtórzonym MAXDoorID i te, których nie ma w
    .set tilesetu (sekcje [TILE0DOORn], set_z_drzwiami) — kopie drzwi z map gry miały numery z cudzych map i
    powtarzały się przy tym samym budynku postawionym kilka razy (wszystkie drzwi znikały po Edit Area, 2026-11-21).
    tileset: UniqueID w formie, jaką nadaje D'jinni (<tileset><MAXDoorID>).
    Comment = 'zb:<UniqueID budynku>:<k>:<szablon>'. Budynek z nowym UniqueID (np. mapa z Blendera budowana od
    nowa) przejmuje osierocone drzwi tego samego szablonu i numeru, więc ustawienia z D'jinni zostają."""
    lst = list(git['Door List']) if 'Door List' in git else []
    stare = {str(d['Comment']): d for d in lst if str(d['Comment']).startswith('zb:')}
    potrzebne = {}
    for p in (git['Placeable List'] if 'Placeable List' in git else []):
        ref = str(p['TemplateResRef']).lower()
        o = obrys(ref) if ref.startswith(PREFIKS) else None
        if not o or not o.get('drzwi'):
            continue
        a = kat_obrotu(p)
        s = float(p['ModelScale']) if 'ModelScale' in p and float(p['ModelScale']) > 0 else 1.0
        for k, d in enumerate(o['drzwi']):
            x, y = d['x'] * s, d['y'] * s
            potrzebne[f'zb:{p["UniqueID"]}:{k}:{ref}'] = (p, ref, k, d, (
                float(p['X']) + x * math.cos(a) - y * math.sin(a), float(p['Y']) + x * math.sin(a) + y * math.cos(a),
                float(p['Z']) + d['z'] * s, math.remainder(d['obrot'] + a, 2 * math.pi)))
    if not potrzebne and not stare:
        return 0, 0, 0
    sieroty = {k: d for k, d in stare.items() if k not in potrzebne}
    dodane = przesuniete = 0
    uzyte = []
    for key, (p, ref, k, d, (x, y, z, b)) in potrzebne.items():
        dr = stare.get(key)
        if dr is None:                             # osierocone drzwi tego szablonu / numeru (najbliższe)
            kand = [(math.hypot(float(v['X']) - x, float(v['Y']) - y), kk) for kk, v in sieroty.items()
                    if kk.split(':')[-2:] == [str(k), ref]]
            if kand:
                dr = sieroty.pop(min(kand)[1])
                dr['Comment'] = key
        if dr is None:
            src = _drzwi_zrodlo(d['modul'], d['obszar'], d['uid'])
            if src is None:
                continue
            dr = src.clone()
            for f, v in (('LinkedTo', ''), ('TargetModule', ''), ('Locked', 0), ('KeyRequired', 0), ('KeyName', ''),
                         ('Comment', key), ('Tag', f'{ref}_drzwi{k + 1}'[:32]), ('Plot', 0),
                         ('UniqueID', f'{uuid.uuid4()}-{area}##{area}')):
                if f in dr:
                    dr[f] = v
            if 'DailyScriptLst' in dr:
                dr['DailyScriptLst'] = []
            if 'LayerId' in dr and 'LayerId' in p:
                dr['LayerId'] = p['LayerId']
            dodane += 1
        elif max(abs(float(dr['X']) - x), abs(float(dr['Y']) - y), abs(float(dr['Z']) - z),
                 abs(float(dr['Bearing']) - b)) > 1e-4:
            przesuniete += 1
        dr['X'], dr['Y'], dr['Z'], dr['Bearing'] = x, y, z, b
        uzyte.append(dr)
    for i, dr in enumerate(uzyte):                 # kolejność stała (budynki w kolejności listy obiektów)
        if 'MAXDoorID' in dr:
            dr['MAXDoorID'] = BAZA_ID + i
        if 'MAXTemplate' in dr and 'TemplateResRef' in dr:
            dr['MAXTemplate'] = str(dr['TemplateResRef'])
        if tileset:
            dr['UniqueID'] = f'{tileset}{BAZA_ID + i}'
    nowa = [d for d in lst if not str(d['Comment']).startswith('zb:')] + uzyte
    if 'Door List' in git:
        git['Door List'] = nowa
    else:
        git.add('Door List', 15, nowa)
    return dodane, przesuniete, len(sieroty)


def set_z_drzwiami(tekst, git):
    """tekst .set tilesetu + GIT -> tekst z sekcjami [TILE0DOORn] naszych drzwi (Comment 'zb:'), jak w .set map gry
    (pozycja = świat - 1500, obrót wokół z = Bearing, ModelName, TemplateName, UniqueID = MAXDoorID). Sekcje drzwi
    z gry (UniqueID < BAZA_ID) zostają, nasze poprzednie są zastępowane; numery sekcji ciągłe."""
    import re
    nl = '\r\n' if '\r\n' in tekst else '\n'
    czesci = re.split(r'(?m)^(?=\[)', tekst.replace('\r\n', '\n'))
    zostaw, nr = [], 0
    for c in czesci:
        if re.match(r'\[TILE0DOOR\d+\]', c):
            u = re.search(r'(?m)^UniqueID=(\d+)', c)
            if u and int(u.group(1)) >= BAZA_ID:
                continue
            c = re.sub(r'^\[TILE0DOOR\d+\]', f'[TILE0DOOR{nr}]', c)
            nr += 1
        zostaw.append(c)
    out = ''.join(zostaw).rstrip('\n') + '\n'
    for d in (git['Door List'] if 'Door List' in git else []):
        if not str(d['Comment']).startswith('zb:') or 'MAXDoorID' not in d:
            continue
        b = float(d['Bearing'])
        out += '\n'.join([
            '', f'[TILE0DOOR{nr}]',
            f'X={float(d["X"]) - 1500.0:.6f}', f'Y={float(d["Y"]) - 1500.0:.6f}', f'Z={float(d["Z"]):.6f}',
            'OrientationX=0.000000', 'OrientationY=0.000000',
            f'OrientationZ={math.sin(b / 2):.6f}', f'OrientationW={math.cos(b / 2):.6f}',
            f'ModelName={d["ModelName"]}', f'TemplateName={d["TemplateResRef"]}',
            f'UniqueID={int(d["MAXDoorID"])}', ''])
        nr += 1
    return out.replace('\n', nl)


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(HERE))
    import drzewa
    a = sys.argv[1:]
    try:
        print('\n'.join(drzewa.zastosuj(a[0] if a else drzewa.ADV)))
    except SystemExit as ex:
        print('BŁĄD:', ex)
        sys.exit(1)
