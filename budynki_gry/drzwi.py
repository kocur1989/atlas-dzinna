# -*- coding: utf-8 -*-
r"""Drzwi (i ich polskie nazwy) w zewnętrznych obszarach modułów gry -> budynki_gry\cache\drzwi.json
{'drzwi': {tileset: [{'nazwa', 'tag', 'x', 'y', 'z', 'model', 'cel'}]}, 'obszary': {tileset: {obszar: nazwa}}}
(cel = LinkedTo); używa katalog.py do nazw budynków."""
import glob, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
import gff
from sciezki import GRA
sys.stdout.reconfigure(encoding='utf-8')
OUT = os.path.join(HERE, 'cache', 'drzwi.json')


def pl(loc):
    if not isinstance(loc, dict):
        return ''
    for k in (10, 0):
        if str(loc.get(k, '')).strip():
            return str(loc[k]).strip()
    return ''


def main():
    out, nazwy = {}, {}
    for mod in sorted(glob.glob(os.path.join(GRA, 'Data', 'modules', '!Final', '*.mod'))):
        h, resl = gff.read_erf(mod)
        R = {(n.lower(), t): d for n, t, d in resl}
        for (n, t), d in R.items():
            if t != 2012 or (n, 2023) not in R:
                continue
            are = gff.read(d)[2]
            ts = str(are['Tileset']).lower()
            if not ts.startswith('gl'):
                continue
            git = gff.read(R[(n, 2023)])[2]
            nazwy.setdefault(ts, {})[n] = pl(are['Name'])
            lst = out.setdefault(ts, [])
            seen = {(x['tag'], round(x['x'], 1), round(x['y'], 1)) for x in lst}
            for dr in git['Door List'] if 'Door List' in git else []:
                k = (str(dr['Tag']), round(dr['X'], 1), round(dr['Y'], 1))
                if k in seen:
                    continue
                seen.add(k)
                lst.append({'nazwa': pl(dr['LocName']), 'tag': k[0], 'x': dr['X'], 'y': dr['Y'], 'z': dr['Z'],
                            'model': str(dr['ModelName']), 'cel': str(dr['LinkedTo']), 'modul': os.path.basename(mod),
                            'obszar': n, 'obrot': float(dr['Bearing']), 'uid': str(dr['UniqueID']),
                            'szablon': str(dr['TemplateResRef'])})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({'drzwi': out, 'obszary': nazwy}, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    for ts, l in sorted(out.items()):
        print(ts, nazwy[ts], len(l))


if __name__ == '__main__':
    main()
