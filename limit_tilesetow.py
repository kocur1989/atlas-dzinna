r"""Tileset limit of a module (.adv): at most 24 DIFFERENT tilesets over all areas of Mod_Area_list — 64 with the
engine patch (patch_tilesety.py; the limit lives in the executables, not in the module file).

Found 2026-10-22 by bisection in D'jinni (Game > Play): with a 25th distinct tileset the module does not start —
'Cannot recover from errors, during module loading process. Error id: 3', the Aurora log ends with
'CExoResMan::RemoveKeyTable. Key Table CURRENTGAME:przygoda Not Found.' (a good start logs 'Key Table  Not Found.'
there). Even a tiny official tileset (g25: 14 collision faces, 9 KB model) as the 25th fails; another area on an
already used tileset (copy of pagorki) or dropping one area from Mod_Area_list makes it start again. Ruled out:
file size (226 MB padded OK), resource count (707 OK), DDS count (272 OK), area count (27 OK), collision faces,
memory. Areas sharing a tileset count once (jaskinia_km, jaskinia_podgrod, l09_g31_01 = one g31).
The original przygoda (23 areas) uses 21 tilesets -> room for 3 new maps.
usage: limit_tilesetow.py <adv>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gff

T_ARE, T_IFO = 2012, 2014


def engine_limit():
    """24 for the original executables, 64 once patch_tilesety.py has been applied to BOTH djinni!.exe and witcher.exe"""
    import patch_tilesety
    return 64 if all(patch_tilesety.check_patched(p) for p in patch_tilesety.EXES) else 24


LIMIT = engine_limit()


def tilesets(adv=None, res=None):
    """{tileset: [areas]} of every area in Mod_Area_list (in list order)"""
    if res is None:
        res = gff.read_erf(adv)[1]
    emb = {(n.lower(), t): d for n, t, d in res}
    ifo = gff.read(emb[('module', T_IFO)])[2]
    out = {}
    for a in ifo['Mod_Area_list']:
        an = a['Area_Name'].lower()
        if (an, T_ARE) in emb:
            ts = gff.read(emb[(an, T_ARE)])[2]['Tileset'].lower()
            out.setdefault(ts, []).append(an)
    return out


def report(ts):
    lines = [f'{i + 1:2d}. {t:10s} {", ".join(a)}' for i, (t, a) in enumerate(ts.items())]
    lines.append(f'różnych tilesetów: {len(ts)} / limit {LIMIT}')
    return lines


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    t = tilesets(sys.argv[1])
    print('\n'.join(report(t)))
    sys.exit(0 if len(t) <= LIMIT else 1)
