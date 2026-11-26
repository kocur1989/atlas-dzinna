# -*- coding: utf-8 -*-
r"""Moduł (.adv) gotowy do gry na KAŻDEJ instalacji (także czystej) po edycji w D'jinni.

D'jinni nie zna typów zasobów .oct (2095, kolizja) i .wob (2107, nawigacja): przy zapisie modułu zamienia je
w puste wpisy bez nazwy (typ 65535, 0 bajtów). U nas gra i tak działa, bo System\restype.ini ma dopisane
Path0="OVERRIDE:\Meshes" dla OCT/WOB i pliki leżą luzem w Data\Meshes. Na CZYSTEJ grze (oryginalny restype.ini)
tej ścieżki nie ma: obszar bez oct/wob w module = wyjście do pulpitu przy wczytywaniu (kolega, 2026-11-20).

Ten skrypt: usuwa puste wpisy 65535 i wkłada oct/wob każdego tilesetu z modułu z powrotem (z Data\Meshes).
Uruchamiać po każdej edycji w D'jinni, zanim moduł pójdzie do kogoś innego. Kopia obok: <plik>.przed_naprawa.
Moduł nie może być wtedy otwarty w D'jinni.
usage: napraw_modul.py <modul.adv> [...] [--bez-kopii]"""
import os, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
import gff
from sciezki import GRA
sys.stdout.reconfigure(encoding='utf-8')

T_ARE, T_OCT, T_WOB, PUSTY = 2012, 2095, 2107, 65535
EXT = {T_OCT: 'oct', T_WOB: 'wob'}


def tilesety(res):
    out = []
    for n, t, d in res:
        if t == T_ARE:
            ts = gff.read(d)[2]['Tileset'].lower()
            if ts and ts not in out:
                out.append(ts)
    return out


def napraw(adv, kopia=True):
    hdr, res = gff.read_erf(adv)
    zmiany = []
    zostaw = []
    for n, t, d in res:
        if t == PUSTY and not n and not d:
            zmiany.append("usunięty pusty wpis (oct/wob zepsuty przez zapis w D'jinni)")
        else:
            zostaw.append((n, t, d))
    jest = {(n.lower(), t) for n, t, d in zostaw}
    for ts in tilesety(zostaw):
        for t, ext in EXT.items():
            if (ts, t) in jest:
                continue
            luzem = os.path.join(GRA, 'Data', 'Meshes', f'{ts}.{ext}')
            if not os.path.exists(luzem):              # oficjalny tileset: oct/wob są w BIF-ach gry
                continue
            zostaw.append((ts, t, open(luzem, 'rb').read()))
            zmiany.append(f'włożony {ts}.{ext} z Data\\Meshes')
    if not zmiany:
        print(f'{os.path.basename(adv)}: w porządku, nic do zmiany')
        return 0
    if kopia:
        shutil.copyfile(adv, adv + '.przed_naprawa')
    tmp = adv + '.tmp'
    gff.write_erf(tmp, hdr, zostaw)
    os.replace(tmp, adv)
    print(f'{os.path.basename(adv)}: ' + '; '.join(zmiany))
    return len(zmiany)


def _spis(adv):
    """[(nazwa, typ, offset, rozmiar)] bez wczytywania całego modułu (moduły mają nawet 150 MB)"""
    import struct
    with open(adv, 'rb') as f:
        h = f.read(160)
        lc, lsz, cnt, off_loc, off_key, off_res, by, bd, desc = struct.unpack_from('<9I', h, 8)
        esz = 24
        f.seek(off_key)
        klucze = f.read(cnt * esz)
        f.seek(off_res)
        rl = f.read(cnt * 8)
    out = []
    for i in range(cnt):
        o = i * esz
        name = klucze[o:o + 16].split(b'\0')[0].decode('latin1')
        rtype = struct.unpack_from('<H', klucze, o + 20)[0]
        roff, rsize = struct.unpack_from('<II', rl, i * 8)
        out.append((name, rtype, roff, rsize))
    return out


def stan(adv):
    """stan modułu po D'jinni: {'puste': ile pustych wpisów (ślad zapisu w D'jinni), 'brak': [ts.oct / ts.wob]
    brakujące w module, a leżące luzem w Data\\Meshes (do włożenia), 'zepsuty': True/False}"""
    spis = _spis(adv)
    puste = sum(1 for n, t, o, s in spis if t == PUSTY and not n and not s)
    jest = {(n.lower(), t) for n, t, o, s in spis}
    tss = []
    with open(adv, 'rb') as f:
        for n, t, o, s in spis:
            if t == T_ARE:
                f.seek(o)
                ts = gff.read(f.read(s))[2]['Tileset'].lower()
                if ts and ts not in tss:
                    tss.append(ts)
    brak = [f'{ts}.{ext}' for ts in tss for t, ext in EXT.items()
            if (ts, t) not in jest and os.path.exists(os.path.join(GRA, 'Data', 'Meshes', f'{ts}.{ext}'))]
    return {'puste': puste, 'brak': brak, 'zepsuty': bool(puste or brak)}


def moduly_kreatora():
    """[(ts, nazwa mapy, moduł, ścieżka .adv)] modułów zbudowanych z map kreatora (folder modułów z Ustawień)"""
    import json
    from sciezki import MODULY
    mapy = os.path.join(EKS, 'mapy')
    out, byly = [], set()
    for fn in sorted(os.listdir(mapy)) if os.path.isdir(mapy) else []:
        if not fn.endswith('.json'):
            continue
        try:
            c = json.load(open(os.path.join(mapy, fn), encoding='utf-8-sig'))
        except (OSError, ValueError):
            continue
        m = c.get('MODUL')
        p = os.path.join(MODULY, f'{m}.adv') if m else None
        if p and os.path.isfile(p) and m.lower() not in byly:
            byly.add(m.lower())
            out.append((fn[:-5], c.get('NAME', fn[:-5]), m, p))
    return out


def zepsute_kreatora():
    """[(ts, nazwa, moduł, ścieżka, stan)] modułów kreatora uszkodzonych przez zapis w D'jinni"""
    out = []
    for ts, nazwa, m, p in moduly_kreatora():
        try:
            s = stan(p)
        except Exception:
            continue
        if s['zepsuty']:
            out.append((ts, nazwa, m, p, s))
    return out


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    for p in args:
        napraw(p, kopia='--bez-kopii' not in sys.argv)
