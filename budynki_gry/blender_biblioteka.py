# -*- coding: utf-8 -*-
r"""Budynki z gry (eksport.py) -> biblioteka Blendera budynki_gry\budynki_z_gry.blend (2026-10-31).

Każdy budynek = obiekt (siatka z zb_<id>.mdb w układzie obiektu: punkt = środek podstawy na ziemi, plus skrzydła
jego drzwi z gry tylko do podglądu - w grze drzwi są osobnymi obiektami, które stawia nawigacja.drzwi), materiały
z teksturami gry (budynki_gry\tekstury\<tekstura>.png, obok pliku, nie spakowane), właściwość w1_szablon = zb_<id>
(dodatek mapy: „Zbuduj moduł” stawia go jako placeable, obrys z obrys.json wycina nawigację). Obiekty są
ASSETAMI (katalog = obszar gry, podgląd = miniatura z arkusza), więc w Blenderze: Asset Browser -> biblioteka
z folderem budynki_gry (Edit > Preferences > File Paths > Asset Libraries) albo File > Append, i przeciągnij
budynek na mapę. Kolekcje: jedna na obszar.
Dwa kroki: zwykły Python (siatki -> cache\blender\<id>.npz, DDS -> PNG), potem ten sam plik w Blenderze 4.2
w tle (--blender) buduje .blend.
usage: blender_biblioteka.py [id ...]     (bez argumentów: wszystkie z katalog.json)"""
import io, json, os, subprocess, sys, uuid
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
if EKS not in sys.path:
    sys.path.insert(0, EKS)
KATALOG = os.path.join(HERE, 'katalog.json')
GRA_DIR = os.path.join(HERE, 'gra')
TEKSTURY = os.path.join(HERE, 'tekstury')
SIATKI = os.path.join(HERE, 'cache', 'blender')
ARKUSZE = os.path.join(HERE, 'arkusze')
WYNIK = os.path.join(HERE, 'budynki_z_gry.blend')
BLENDER = __import__('sciezki').BLENDER          # samodzielny kreator: ustawienie / wykryty
KATALOGI = os.path.join(HERE, 'blender_assets.cats.txt')
NS = uuid.UUID('5b0d3c5e-2f3a-4c1e-9a77-0b1d5e1f7a10')       # stałe UUID katalogów assetów (po nazwie obszaru)


def przygotuj(ids):
    """zwykły Python: zb_<id>.mdb -> npz (v, f, uv Blendera, indeks materiału) + tekstury PNG"""
    sys.path.insert(0, EKS)
    import numpy as np
    import mdb, bif_get
    from area_geom import qrot, world_transform
    from w1res import ResIndex, T_MDB
    r = ResIndex()
    from PIL import Image
    from sciezki import GRA
    os.makedirs(SIATKI, exist_ok=True)
    os.makedirs(TEKSTURY, exist_ok=True)
    tex_all = set()
    for bid in ids:
        m = mdb.Model(open(os.path.join(GRA_DIR, bid, f'zb_{bid}.mdb'), 'rb').read())
        V, F, UV, M, tex = [], [], [], [], []
        base = 0
        for n in m.nodes:
            if n.tname != 'trimesh':
                continue
            t = m.tex_strings(n)[1].split()[-1].lower()              # 'texture tex <nazwa>'
            if t not in tex:
                tex.append(t)
            v = np.array(m.vertices(n), np.float32).reshape(-1, 3)
            uv = np.array(m.uvs(n, 0), np.float32).reshape(-1, 2)
            f = np.array(m.faces(n), np.int64).reshape(-1, 3)
            uv[:, 1] = 1.0 - uv[:, 1]                                 # gra: v w dół -> Blender: v w górę
            V.append(v); UV.append(uv); F.append(f + base); M.append(np.full(len(f), tex.index(t)))
            base += len(v)
        # drzwi z gry (w grze to osobne obiekty, stawiane przy budynku przez nawigacja.drzwi): tu tylko do podglądu
        o = json.load(open(os.path.join(GRA_DIR, bid, 'obrys.json'), encoding='utf-8'))
        for d in o.get('drzwi', []):
            dm = mdb.Model(r.get(d['model'], T_MDB))
            c, s_ = np.cos(d['obrot']), np.sin(d['obrot'])
            R = np.array([[c, -s_, 0], [s_, c, 0], [0, 0, 1]])
            for n in dm.nodes:
                if n.tname != 'trimesh' or 'coll' in n.name.lower() or not n.mesh['verts'][1]:
                    continue
                t = (dm.diffuse_name(n) or next((x.split()[-1] for x in dm.tex_strings(n) if x.startswith('texture')),
                                                '')).lower()
                v = np.array(dm.vertices(n), np.float32).reshape(-1, 3)
                uv = np.array(dm.uvs(n, 0), np.float32).reshape(-1, 2)
                f = np.array(dm.faces(n), np.int64).reshape(-1, 3)
                if not t or t == 'null' or len(uv) != len(v):
                    continue
                if t not in tex:
                    tex.append(t)
                q, tr = world_transform(n)
                if abs(q[0]) < 0.999999:
                    v = np.array([qrot(q, x) for x in v], np.float32)
                v = (v + np.array(tr)) @ R.T + [d['x'], d['y'], d['z']]
                uv[:, 1] = 1.0 - uv[:, 1]
                V.append(v.astype(np.float32)); UV.append(uv); F.append(f + base); M.append(np.full(len(f), tex.index(t)))
                base += len(v)
        np.savez_compressed(os.path.join(SIATKI, bid + '.npz'), v=np.concatenate(V), f=np.concatenate(F),
                            uv=np.concatenate(UV), m=np.concatenate(M), tex=np.array(tex))
        tex_all.update(tex)
    brak = []
    for t in sorted(tex_all):
        out = os.path.join(TEKSTURY, t + '.png')
        if os.path.exists(out):
            continue
        for ext in ('.dds', '.tga'):
            try:
                Image.open(io.BytesIO(bif_get.get(GRA, t + ext))).save(out)
                break
            except (Exception, SystemExit):
                continue
        else:
            brak.append(t)
    print(f'siatki {len(ids)}, tekstury {len(tex_all)} (brak: {", ".join(brak) or "-"})', flush=True)


def zbuduj(ids):
    """w Blenderze: npz -> obiekty / materiały / assety -> WYNIK"""
    import bpy
    import numpy as np
    kat = json.load(open(KATALOG, encoding='utf-8'))
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    obszary = {}
    for bid in ids:
        b = kat[bid]
        obszary.setdefault(b['obszar_pl'], []).append(bid)
    linie = ['VERSION 1', '']
    mats = {}

    def material(t):
        if t in mats:
            return mats[t]
        mat = bpy.data.materials.new(f'zg {t}')
        mat.use_nodes = True
        p = os.path.join(TEKSTURY, t + '.png')
        if os.path.exists(p):
            img = bpy.data.images.load(p, check_existing=True)
            img.filepath = '//' + os.path.relpath(p, HERE).replace('\\', '/')
            nt = mat.node_tree
            tn = nt.nodes.new('ShaderNodeTexImage')
            tn.image = img
            bsdf = nt.nodes['Principled BSDF']
            nt.links.new(tn.outputs['Color'], bsdf.inputs['Base Color'])
            if img.depth == 32 or img.channels == 4:                 # okna / szpice palisad: przezroczystość
                nt.links.new(tn.outputs['Alpha'], bsdf.inputs['Alpha'])
                mat.blend_method = 'CLIP'
        mats[t] = mat
        return mat
    y_obszaru = 0.0                      # każdy obszar we własnym pasie wzdłuż -Y (wcześniej wszystkie od 0,0 - nachodziły)
    for nazwa_obszaru, lst in obszary.items():
        cid = str(uuid.uuid5(NS, nazwa_obszaru))
        linie.append(f'{cid}:Budynki z gry/{nazwa_obszaru}:Budynki z gry-{nazwa_obszaru}')
        coll = bpy.data.collections.new(f'Budynki: {nazwa_obszaru}')
        bpy.context.scene.collection.children.link(coll)
        for k, bid in enumerate(lst):
            b = kat[bid]
            z = np.load(os.path.join(SIATKI, bid + '.npz'))
            me = bpy.data.meshes.new(f'zb_{bid}')
            me.from_pydata(z['v'].tolist(), [], z['f'].tolist())
            lay = me.uv_layers.new(name='UV_tekstura')
            loops = z['f'].reshape(-1)
            lay.data.foreach_set('uv', z['uv'][loops].astype(np.float32).ravel())
            for t in z['tex']:
                me.materials.append(material(str(t)))
            me.polygons.foreach_set('material_index', z['m'].astype(np.int32))
            me.update()
            ob = bpy.data.objects.new(f'{bid} {b["nazwa"]}', me)
            ob['w1_szablon'] = f'zb_{bid}'
            ob['w1_obszar_gry'] = f'{b["obszar"]} ({nazwa_obszaru})'
            coll.objects.link(ob)
            ob.location = ((k % 10) * 70.0, y_obszaru - (k // 10) * 70.0, 0.0)  # siatka 70 m, żeby się nie nakładały
            ob.asset_mark()
            ob.asset_data.catalog_id = cid
            ob.asset_data.description = (f'{b["nazwa"]} - {nazwa_obszaru} ({b["obszar"]}), {b["rozmiar"][0]:.0f} x '
                                         f'{b["rozmiar"][1]:.0f} m, wys. {b["rozmiar"][2]:.0f} m; szablon zb_{bid}')
            for tag in (nazwa_obszaru, b.get('rodzaj', '')):
                if tag:
                    ob.asset_data.tags.new(tag, skip_if_exists=True)
            png = os.path.join(ARKUSZE, b['obszar'], bid + '.png')
            if os.path.exists(png):
                try:
                    with bpy.context.temp_override(id=ob):
                        bpy.ops.ed.lib_id_load_custom_preview(filepath=png)
                except Exception as ex:                             # podgląd to tylko wygoda
                    print('podgląd', bid, ex)
        coll.hide_viewport = False
        y_obszaru -= ((len(lst) + 9) // 10) * 70.0 + 140.0          # rzędy tego obszaru + przerwa 140 m
    for c in list(bpy.data.collections)[1:]:                       # w pliku widoczna tylko pierwsza kolekcja
        bpy.context.view_layer.layer_collection.children[c.name].hide_viewport = True
    open(KATALOGI, 'w', encoding='utf-8').write('\n'.join(linie) + '\n')
    bpy.ops.wm.save_as_mainfile(filepath=WYNIK, compress=True, relative_remap=True)
    print(f'zapisano {WYNIK}: {len(ids)} budynków, {len(mats)} materiałów, {len(obszary)} obszarów', flush=True)


if __name__ == '__main__':
    if '--blender' in sys.argv:
        a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
        kat = json.load(open(KATALOG, encoding='utf-8'))
        zbuduj([x for x in a if x in kat] or list(kat))
    else:
        sys.stdout.reconfigure(encoding='utf-8')
        kat = json.load(open(KATALOG, encoding='utf-8'))
        ids = sys.argv[1:] or list(kat)
        przygotuj(ids)
        p = subprocess.run([BLENDER, '-b', '--factory-startup', '-P', os.path.abspath(__file__), '--', '--blender', *ids],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        print('\n'.join(l for l in p.stdout.splitlines() if l.startswith(('zapisano', 'podgląd', 'Error', 'Traceback'))
                        or 'Error' in l))
        if p.returncode != 0 or 'zapisano' not in p.stdout:
            print(p.stdout[-3000:], p.stderr[-3000:])
            sys.exit(1)
