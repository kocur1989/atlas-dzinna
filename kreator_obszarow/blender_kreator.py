# -*- coding: utf-8 -*-
r"""Kreator obszarów — etap 3: mapa z kreatora w Blenderze i z powrotem (uruchamia okno kreatora).

  blender [<ts>_kreator.blend] --python blender_kreator.py -- <ts> <ts>_kreator.blend [--zapisz-i-wyjdz]

Po otwarciu (plik mapy mapy\<ts>.json + wysokości są prawdą, Blender je tylko pokazuje):
  teren       obiekt panelu „Wiedźmin” (sekcja 4): nowy albo wysokości odświeżone z pliku
  drogi       kolekcja „W1 <ts> drogi” (drogi z punktów panelu, sekcja 5) — z pliku od nowa
  drzewa      kolekcja „W1 <ts> drzewa” — z pliku od nowa
  strefy      kolekcja „W1 <ts> strefy” (gdy jej jeszcze nie ma)
  obiekty     kolekcja „W1 <ts> obiekty kreatora”: domy / płoty / skały z prawdziwymi siatkami i teksturami gry,
              właściwości w1_szablon + w1_kreator (zapis panelu je zachowuje)
Panel N > „W1 Kreator” > „Zapisz dla kreatora”: wysokości terenu -> .npy + drogi / drzewa / strefy / obiekty ->
plik mapy (to samo co „Zapisz do mapy” panelu, bez budowania). Okno kreatora samo zauważa zmianę i ją wczytuje.
Pozostałe obiekty sceny (np. dodane z biblioteki budynków) zostają w pliku .blend i też trafiają do mapy."""
import json, math, os, sys
import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
for p in (EKS, HERE):                   # kreator samodzielny PRZED warsztatem (dodatek W1 ładuje swoje moduły)
    while p in sys.path:
        sys.path.remove(p)
    sys.path.insert(0, p)
for _n, _m in list(sys.modules.items()):  # moduły o tych samych nazwach wczytane z warsztatu -> z kreatora
    _f = getattr(_m, '__file__', None)
    if _f and not os.path.abspath(_f).startswith(EKS + os.sep) and \
            os.path.isfile(os.path.join(EKS, *_n.split('.')) + '.py'):
        del sys.modules[_n]
OBSZARY = os.path.join(EKS, '_obszary')
import sciezki
TEX_BUD = sciezki.zasob('budynki_gry', 'tekstury')
TEX_WYP = sciezki.zasob('wyposazenie_gry', 'tekstury')
SIATKI = [sciezki.zasob('budynki_gry', 'cache', 'blender'), sciezki.zasob('wyposazenie_gry', 'cache')]


_MOJA_REJESTRACJA = []


def zarejestruj():
    """właściwości sceny i sekcja map (gdy nie zrobił tego dodatek warsztatu W1) + panel kreatora"""
    if not hasattr(bpy.types.Scene, 'w1_mapa'):
        import w1_blender
        w1_blender.register_kreator()
        _MOJA_REJESTRACJA.append('w1')
    if not hasattr(bpy.types.Scene, 'w1k_wybor'):
        bpy.types.Scene.w1k_wybor = bpy.props.EnumProperty(name='Mapa kreatora', items=_mapy_kreatora)
    for c in KLASY:
        if not hasattr(bpy.types, c.__name__):
            bpy.utils.register_class(c)


def wyrejestruj():
    for c in reversed(KLASY):
        if hasattr(bpy.types, c.__name__):
            bpy.utils.unregister_class(getattr(bpy.types, c.__name__))
    if hasattr(bpy.types.Scene, 'w1k_wybor'):
        del bpy.types.Scene.w1k_wybor
    if 'w1' in _MOJA_REJESTRACJA:
        import w1_blender
        w1_blender.unregister_kreator()
        _MOJA_REJESTRACJA.clear()


_LISTA = []


def _mapy_kreatora(self, context):
    """projekty kreatora (mapy\\*.json z kluczem KREATOR), najnowsze pierwsze — dla listy w panelu"""
    out = []
    d = os.path.join(EKS, 'mapy')
    for fn in sorted(os.listdir(d), key=lambda f: -os.path.getmtime(os.path.join(d, f))) if os.path.isdir(d) else []:
        if fn.endswith('.json'):
            try:
                c = json.load(open(os.path.join(d, fn), encoding='utf-8-sig'))
            except ValueError:
                continue
            if 'KREATOR' in c:
                ts = c.get('TILESET', fn[:-5])
                out.append((ts, f'{c.get("NAME", ts)} ({ts})', ''))
    _LISTA[:] = out or [('', '(brak map kreatora)', '')]       # Blender trzyma odwołania do napisów
    return _LISTA


def _material(t, mats):
    if t in mats:
        return mats[t]
    mat = bpy.data.materials.get(f'zg {t}')
    if mat is None:
        mat = bpy.data.materials.new(f'zg {t}')
        if not mat.use_nodes:                                # Blender 5: zawsze na węzłach
            mat.use_nodes = True
        for folder in (TEX_BUD, TEX_WYP):
            p = os.path.join(folder, t + '.png')
            if os.path.exists(p):
                img = bpy.data.images.load(p, check_existing=True)
                nt = mat.node_tree
                tn = nt.nodes.new('ShaderNodeTexImage')
                tn.image = img
                bsdf = nt.nodes['Principled BSDF']
                nt.links.new(tn.outputs['Color'], bsdf.inputs['Base Color'])
                if img.channels == 4:
                    nt.links.new(tn.outputs['Alpha'], bsdf.inputs['Alpha'])
                    mat.blend_method = 'CLIP'
                break
    mats[t] = mat
    return mat


def _siatka(szablon, mats):
    """siatka szablonu (zb_<id> budynek / odcinek, ob_* skała z gry) z cache npz, wspólna dla wszystkich kopii"""
    me = bpy.data.meshes.get(f'kreator {szablon}')
    if me:
        return me
    nazwa = szablon[3:] if szablon.startswith('zb_') else szablon
    p = next((os.path.join(d, nazwa + '.npz') for d in SIATKI if os.path.exists(os.path.join(d, nazwa + '.npz'))), None)
    me = bpy.data.meshes.new(f'kreator {szablon}')
    if p is None:                                           # brak siatki: sześcian 1 m, żeby obiekt był widać
        me.from_pydata([(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (0, 1)], [],
                       [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
        return me
    z = np.load(p)
    me.from_pydata(z['v'].tolist(), [], z['f'].tolist())
    lay = me.uv_layers.new(name='UV_tekstura')
    lay.data.foreach_set('uv', z['uv'][z['f'].reshape(-1)].astype(np.float32).ravel())
    for t in z['tex']:
        me.materials.append(_material(str(t), mats))
    me.polygons.foreach_set('material_index', z['m'].astype(np.int32))
    me.update()
    return me


def wczytaj_obiekty(ts, cfg):
    import w1_blender as wb
    import w1_mapa_blender as wm
    stara = bpy.data.collections.get(f'W1 {ts} obiekty kreatora')
    if stara:
        for o in list(stara.objects):
            bpy.data.objects.remove(o)
        bpy.data.collections.remove(stara)
    coll = wm._map_coll(ts, 'obiekty kreatora')
    mats = {}
    n = 0
    for o in cfg.get('OBIEKTY', []):
        if not o.get('kreator'):
            continue                                        # obiekty spoza kreatora są w pliku .blend
        ob = bpy.data.objects.new(o.get('nazwa') or o['szablon'], _siatka(o['szablon'], mats))
        x, y, z = o['pos']
        ob.location = (x + wb.OFFSET[0], y + wb.OFFSET[1], z)
        ob.rotation_mode = 'QUATERNION'
        ob.rotation_quaternion = o['quat']
        s = float(o.get('skala', 1.0))
        ob.scale = (s, s, s)
        ob['w1_szablon'] = o['szablon']
        ob['w1_kreator'] = str(o['kreator'])
        coll.objects.link(ob)
        n += 1
    return n


def _wyczysc(ts, co, klucz):
    c = bpy.data.collections.get(f'W1 {ts} {co}')
    if c:
        for o in list(c.objects):
            if any(o.get(k) for k in klucz):
                bpy.data.objects.remove(o)


def przygotuj(ts):
    import w1_blender as wb
    import w1_mapa_blender as wm
    ctx = bpy.context
    sc = ctx.scene
    sc.w1_mapa = ts
    cfg = json.load(open(os.path.join(EKS, 'mapy', ts + '.json'), encoding='utf-8-sig'))
    notes = []
    teren = wb._newmap_object(ctx, ts)
    H = np.load(os.path.join(OBSZARY, ts, f'{ts}_wysokosci.npy'))
    if teren is not None and len(teren.data.vertices) == H.size:
        co = np.zeros(len(teren.data.vertices) * 3, np.float32)
        teren.data.vertices.foreach_get('co', co)
        co = co.reshape(-1, 3)
        co[:, 2] = H.ravel()
        teren.data.vertices.foreach_set('co', co.ravel())
        teren.data.update()
        notes.append('teren: wysokości odświeżone z pliku')
    else:
        if teren is not None:                                # inna siatka (np. inny rozmiar): od nowa
            root = bpy.data.collections.get(f'W1 {ts}')
            bpy.data.objects.remove(teren)
            if root and not root.all_objects:
                bpy.data.collections.remove(root)
        if not sc.objects.get('W1 kamera kreatora'):
            for o in list(sc.objects):                       # pusta scena startowa: kostka, kamera, światło
                if o.name in ('Cube', 'Camera', 'Light'):
                    bpy.data.objects.remove(o)
        r, err = wb.import_newmap(ctx)
        notes += (r or []) + err
    _wyczysc(ts, 'drogi', ('w1_typ', 'w1_droga'))
    _wyczysc(ts, 'drzewa', ('w1_drzewo',))
    if cfg.get('DROGI'):
        r, err = wm.roads_from_config(ctx)
        notes += (r or []) + err
    if cfg.get('DRZEWA'):
        r, err = wm.trees_from_config(ctx)
        notes += (r or []) + err
    try:
        wm.zones_ensure(ctx)
    except Exception as ex:                                  # strefy to tylko wygoda w Blenderze
        notes.append(f'strefy: {ex}')
    notes.append(f'obiekty kreatora: {wczytaj_obiekty(ts, cfg)}')
    return notes


def zapisz_dla_kreatora(ctx):
    """wysokości terenu -> .npy, reszta (drogi, drzewa, strefy, obiekty) -> plik mapy; bez budowania"""
    import w1_blender as wb
    import w1_mapa_blender as wm
    ts = ctx.scene.w1_mapa.strip().lower()
    ctx.view_layer.update()                                  # aktualne położenia obiektów (matrix_world)
    teren = wb._newmap_object(ctx, ts)
    if teren is None:
        return ['brak terenu mapy w scenie']
    n = int(teren['w1_n'])
    if len(teren.data.vertices) != n * n:
        return [f'siatka terenu ma {len(teren.data.vertices)} wierzchołków zamiast {n * n} — nie dodawaj ani nie usuwaj '
                'wierzchołków (Ctrl+Z)']
    if wm.terrain_moved(teren):
        return ['teren jest przesunięty / obrócony — przywróć go na miejsce (panel „drogi, trawa, drzewa”)']
    co = np.zeros(n * n * 3, np.float32)
    teren.data.vertices.foreach_get('co', co)
    H = co.reshape(-1, 3)[:, 2].astype(np.float64).reshape(n, n)
    p = os.path.join(OBSZARY, ts, f'{ts}_wysokosci.npy')
    np.save(p + '.tmp.npy', H)
    os.replace(p + '.tmp.npy', p)
    return ['wysokości zapisane'] + wm.save_to_config(ctx)


class W1K_OT_zapisz(bpy.types.Operator):
    bl_idname = 'w1k.zapisz'
    bl_label = 'Zapisz dla kreatora'
    bl_description = ('Teren (wysokości), drogi, drzewa, strefy i obiekty -> plik mapy; okno kreatora samo to '
                      'wczyta. Zapisuje też plik .blend')

    def execute(self, context):
        if context.object and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        msg = zapisz_dla_kreatora(context)
        if bpy.data.filepath:
            bpy.ops.wm.save_mainfile()
        for m in msg:
            self.report({'INFO'}, m)
        context.scene['w1k_ostatnio'] = ' | '.join(msg)
        return {'FINISHED'}


class W1K_OT_wczytaj(bpy.types.Operator):
    bl_idname = 'w1k.wczytaj'
    bl_label = 'Wczytaj z kreatora'
    bl_description = ('Teren, drogi, drzewa, strefy i obiekty mapy z plików kreatora (to, co widać w oknie kreatora); '
                      'zmiany w Blenderze niezapisane „Zapisz dla kreatora” przepadną')

    def execute(self, context):
        ts = (context.scene.w1k_wybor or context.scene.w1_mapa).strip()
        if not ts or not os.path.isfile(os.path.join(EKS, 'mapy', ts + '.json')):
            self.report({'ERROR'}, 'wybierz mapę kreatora')
            return {'CANCELLED'}
        if context.object and context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for m in przygotuj(ts):
            self.report({'INFO'}, m)
        context.scene['w1k_ostatnio'] = f'wczytano {ts}'
        return {'FINISHED'}


class W1K_PT_panel(bpy.types.Panel):
    bl_label = 'W1 Kreator'
    bl_idname = 'W1K_PT_panel'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'W1 Kreator'

    def draw(self, context):
        lay = self.layout
        lay.label(text=f'Mapa: {context.scene.w1_mapa}')
        lay.operator('w1k.zapisz', icon='FILE_TICK')
        row = lay.row(align=True)
        row.prop(context.scene, 'w1k_wybor', text='')
        row.operator('w1k.wczytaj', text='', icon='FILE_REFRESH')
        col = lay.column(align=True)
        for t in ('Teren: rzeźb tylko w osi Z.', 'Domy, płoty, skały: G przesuwa, R Z obraca.',
                  'Potem „Zapisz dla kreatora”:', 'okno kreatora wczyta zmiany samo.'):
            col.label(text=t)
        if context.scene.get('w1k_ostatnio'):
            lay.label(text=str(context.scene['w1k_ostatnio'])[:90])


KLASY = (W1K_OT_zapisz, W1K_OT_wczytaj, W1K_PT_panel)


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    if not argv:
        print('KREATOR: podaj <ts> <plik.blend>')
        return
    ts, blend = argv[0], argv[1] if len(argv) > 1 else None
    zarejestruj()
    notes = przygotuj(ts)
    for n in notes:
        print('KREATOR:', n)
    if blend:
        bpy.ops.wm.save_as_mainfile(filepath=blend)
        print('KREATOR: zapisano', blend)
    if '--zapisz-i-wyjdz' in argv:
        if '--test-przesun' in argv:                         # test obiegu: przesuń pierwszy dom o 5 m, podnieś teren
            ob = next(o for o in bpy.context.scene.objects if o.get('w1_kreator') == 'bud')
            ob.location.x += 5.0
            t = __import__('w1_blender')._newmap_object(bpy.context, ts)
            co = np.zeros(len(t.data.vertices) * 3, np.float32)
            t.data.vertices.foreach_get('co', co)
            co = co.reshape(-1, 3)
            co[:, 2] += 0.5
            t.data.vertices.foreach_set('co', co.ravel())
            t.data.update()
            for m in zapisz_dla_kreatora(bpy.context):
                print('KREATOR zapis:', m)
        return
    # interaktywnie: panel kreatora na wierzchu
    for area in bpy.context.screen.areas if bpy.context.screen else []:
        if area.type == 'VIEW_3D':
            for sp in area.spaces:
                if sp.type == 'VIEW_3D':
                    sp.show_region_ui = True


if __name__ == '__main__':                  # blender --python blender_kreator.py; dodatek tylko importuje moduł
    main()
