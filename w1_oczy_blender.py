r"""Panel 'Wiedźmin 1 — oczy (suwaki)': Sims-like eye sliders on a character work file (2026-11-17). Moves the face
round both eyes (mirrored) and the eyeballs live; 'Zapisz' writes <folder of the .blend>\oczy_suwaki.json, which the
rebuild (twarz.py) applies the same way (oczy_suwaki.py) - slit, balls, lids and blinking follow the eye.
Works on the objects n_cialo / n_twarz / n_wlosy (face) and Oko_L / Oko_P (eyeballs) of the open file; the first
move stores their unchanged vertices in the attribute 'suwaki_baza' (every later move starts from those)."""
import json, os
import numpy as np
import bpy
from bpy.props import FloatProperty

import oczy_suwaki as OS

FACE = ('n_cialo', 'n_twarz', 'n_wlosy')
EYES = {'L': 'Oko_L', 'P': 'Oko_P'}
_busy = [False]


def _co(me):
    a = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', a)
    return a.reshape(-1, 3).astype(float)


def _base(ob):
    me = ob.data
    at = me.attributes.get('suwaki_baza')
    if at is None:
        at = me.attributes.new('suwaki_baza', 'FLOAT_VECTOR', 'POINT')
        at.data.foreach_set('vector', _co(me).astype(np.float32).ravel())
    a = np.empty(len(me.vertices) * 3, np.float32); at.data.foreach_get('vector', a)
    return a.reshape(-1, 3).astype(float)


def _centres(scene):
    """ball centres before any change: stored in the scene the first time (from Oko_L / Oko_P)"""
    if scene.get('w1_oczy_centra'):
        return {k: tuple(v) for k, v in json.loads(scene['w1_oczy_centra']).items()}
    c = {}
    for side, name in EYES.items():
        ob = bpy.data.objects.get(name)
        if ob is None:
            return None
        b = _base(ob)
        m = (b.min(0) + b.max(0)) / 2
        c[side] = (float(m[0]), float(m[2]), float(m[1]))
    scene['w1_oczy_centra'] = json.dumps(c)
    return c


def params_of(scene):
    return {k: getattr(scene, 'w1_oczy_' + k) for k in OS.DEFAULTS}


def apply(scene):
    eyes = _centres(scene)
    if eyes is None:
        return 'brak gałek Oko_L / Oko_P w pliku'
    p = params_of(scene)
    for name in FACE:
        ob = bpy.data.objects.get(name)
        if ob is None or ob.type != 'MESH':
            continue
        new = OS.deform(_base(ob), p, eyes)
        ob.data.vertices.foreach_set('co', new.astype(np.float32).ravel()); ob.data.update()
    for side, name in EYES.items():
        ob = bpy.data.objects.get(name)
        if ob is None:
            continue
        new = OS.ball(_base(ob), p, eyes[side], side)
        ob.data.vertices.foreach_set('co', new.astype(np.float32).ravel()); ob.data.update()
    return None


def _update(self, context):
    if _busy[0]:
        return
    msg = apply(context.scene)
    if msg:
        print('[oczy]', msg)


def _folder():
    return os.path.dirname(bpy.data.filepath) if bpy.data.filepath else ''


class W1_OT_oczy_zeruj(bpy.types.Operator):
    bl_idname = 'w1.oczy_zeruj'
    bl_label = 'Zeruj suwaki'
    bl_description = 'Wszystkie suwaki na wartości wyjściowe (oczy jak były)'

    def execute(self, context):
        _busy[0] = True
        for k, v in OS.DEFAULTS.items():
            setattr(context.scene, 'w1_oczy_' + k, v)
        _busy[0] = False
        apply(context.scene)
        return {'FINISHED'}


class W1_OT_oczy_zapisz(bpy.types.Operator):
    bl_idname = 'w1.oczy_zapisz'
    bl_label = 'Zapisz do przebudowy'
    bl_description = 'Zapisuje ustawienia do oczy_suwaki.json obok pliku .blend - przebudowa modelu (twarz.py) użyje ich'

    def execute(self, context):
        eyes = _centres(context.scene)
        if not _folder() or eyes is None:
            self.report({'ERROR'}, 'Zapisz najpierw plik .blend (folder postaci) i miej gałki Oko_L / Oko_P')
            return {'CANCELLED'}
        OS.save(_folder(), params_of(context.scene), eyes)
        self.report({'INFO'}, 'Zapisano ' + os.path.join(_folder(), 'oczy_suwaki.json'))
        return {'FINISHED'}


class W1_OT_oczy_wczytaj(bpy.types.Operator):
    bl_idname = 'w1.oczy_wczytaj'
    bl_label = 'Wczytaj zapisane'
    bl_description = 'Ustawia suwaki z oczy_suwaki.json obok pliku .blend'

    def execute(self, context):
        p = OS.load(_folder()) if _folder() else None
        if p is None:
            self.report({'ERROR'}, 'Brak oczy_suwaki.json obok pliku')
            return {'CANCELLED'}
        _busy[0] = True
        for k in OS.DEFAULTS:
            setattr(context.scene, 'w1_oczy_' + k, p[k])
        _busy[0] = False
        apply(context.scene)
        return {'FINISHED'}


class W1_PT_oczy(bpy.types.Panel):
    bl_label = 'Wiedźmin 1 — oczy (suwaki)'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Wiedźmin'
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        s = context.scene
        col = self.layout.column(align=True)
        if not all(bpy.data.objects.get(n) for n in EYES.values()):
            col.label(text='Otwórz plik postaci z gałkami Oko_L / Oko_P', icon='ERROR')
            return
        col.label(text='Oba oczy naraz (lustrzanie)')
        for k in ('x', 'z', 'glebokosc', 'obrot'):
            col.prop(s, 'w1_oczy_' + k, slider=True)
        col.separator()
        for k in ('szerokosc', 'wysokosc', 'wielkosc', 'galka'):
            col.prop(s, 'w1_oczy_' + k, slider=True)
        col.separator()
        col.operator('w1.oczy_zeruj', icon='LOOP_BACK')
        row = col.row(align=True)
        row.operator('w1.oczy_zapisz', icon='FILE_TICK')
        row.operator('w1.oczy_wczytaj', icon='FILE_FOLDER')
        col.label(text='Po zapisaniu: przebudowa modelu (Claude)')


PROPS = {
    'w1_oczy_x': FloatProperty(name='Rozstaw (mm)', default=0, soft_min=-5, soft_max=5, step=10, update=_update,
                               description='Oczy dalej od nosa (+) lub bliżej (-)'),
    'w1_oczy_z': FloatProperty(name='Wysokość położenia (mm)', default=0, soft_min=-5, soft_max=5, step=10,
                               update=_update, description='Oczy wyżej (+) lub niżej (-)'),
    'w1_oczy_glebokosc': FloatProperty(name='Głębokość (mm)', default=0, soft_min=-4, soft_max=4, step=10,
                                       update=_update, description='Oczy wysunięte do przodu (+) lub głębiej osadzone (-)'),
    'w1_oczy_obrot': FloatProperty(name='Obrót (°)', default=0, soft_min=-20, soft_max=20, step=50, update=_update,
                                   description='Zewnętrzny kącik wyżej (+, „kocie oko”) lub niżej (-)'),
    'w1_oczy_szerokosc': FloatProperty(name='Szerokość (%)', default=100, soft_min=70, soft_max=130, step=100,
                                       update=_update, description='Oko szersze / węższe (kącik do kącika)'),
    'w1_oczy_wysokosc': FloatProperty(name='Otwarcie (%)', default=100, soft_min=60, soft_max=140, step=100,
                                      update=_update, description='Oko bardziej / mniej otwarte (powieka do powieki)'),
    'w1_oczy_wielkosc': FloatProperty(name='Wielkość całego oka (%)', default=100, soft_min=75, soft_max=125, step=100,
                                      update=_update, description='Całe oko z gałką i oprawą większe / mniejsze'),
    'w1_oczy_galka': FloatProperty(name='Gałka oczna (%)', default=100, soft_min=80, soft_max=120, step=100,
                                   update=_update, description='Sama gałka (tęczówka) większa / mniejsza'),
}
CLASSES = (W1_OT_oczy_zeruj, W1_OT_oczy_zapisz, W1_OT_oczy_wczytaj, W1_PT_oczy)


def register():
    for k, p in PROPS.items():
        setattr(bpy.types.Scene, k, p)
    for c in CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
    for k in PROPS:
        delattr(bpy.types.Scene, k)
