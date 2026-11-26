# -*- coding: utf-8 -*-
r"""Podgląd 3D mapy kreatora (MIASTA_PLAN.md, krok 4): scena jak „Otwórz w Blenderze” (teren, drogi, drzewa, budynki
z siatkami i teksturami gry) + render kilku ujęć bez zapisywania .blend.

  blender -b --factory-startup --python miasto_podglad_3d.py -- <ts> <folder_wyjscia>

Ujęcia (Workbench z teksturami, światło studyjne):
  gora   z góry na całe miasto, ukośnie od południowego wschodu
  rynek  z narożnika rynku na wysokości oczu (1,7 m), przez rynek
  ulica  ulica główna od bramy w stronę rynku, wysokość oczu
  mur    z traktu przed bramą na mur i miasto
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.join(HERE, 'kreator_obszarow')):
    if p not in sys.path:
        sys.path.insert(0, p)


def ziemia(x, y):
    sc = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    hit, loc, *_ = sc.ray_cast(dg, Vector((x, y, 500.0)), Vector((0, 0, -1)))
    return loc.z if hit else 0.0


def kamera(nazwa, oko, cel, lens=24.0):
    cam = bpy.data.objects.get(nazwa)
    if cam is None:
        cam = bpy.data.objects.new(nazwa, bpy.data.cameras.new(nazwa))
        bpy.context.scene.collection.objects.link(cam)
    cam.data.lens = lens
    cam.data.clip_end = 2000
    cam.location = Vector(oko)
    d = Vector(cel) - Vector(oko)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return cam


def main():
    argv = sys.argv[sys.argv.index('--') + 1:]
    ts, out = argv[0], os.path.abspath(argv[1])
    os.makedirs(out, exist_ok=True)
    import blender_kreator as bk
    import w1_blender as wb
    bk.zarejestruj()
    for n in bk.przygotuj(ts):
        print('KREATOR:', n)
    cfg = json.load(open(os.path.join(HERE, 'mapy', f'{ts}.json'), encoding='utf-8'))
    ox, oy = wb.OFFSET[0], wb.OFFSET[1]
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading
    sh.light = 'STUDIO'
    sh.color_type = 'TEXTURE'
    sh.show_shadows = True
    sh.show_cavity = True
    sc.display.shadow_focus = 0.3
    sc.render.resolution_x, sc.render.resolution_y = 1600, 900
    sc.render.image_settings.file_format = 'JPEG'
    sc.render.image_settings.quality = 88
    try:
        sc.world.color = (0.55, 0.62, 0.70)
    except AttributeError:
        pass
    m = (cfg.get('KREATOR') or {}).get('miasto') or {}
    drogi = cfg['DROGI']
    glowne = [d for d in drogi if d['nazwa'] == 'Ulica']
    trakty = [d for d in drogi if d['nazwa'] == 'Trakt']
    obs = [o for o in cfg.get('OBIEKTY', []) if o.get('kreator') == 'bud']
    P = np.array([o['pos'][:2] for o in obs]) if obs else np.zeros((1, 2))
    R = float(np.abs(P).max()) + 10
    uj = []
    # 1. z góry ukośnie
    uj.append(('gora', (ox + R * 0.9, oy - R * 1.1, R * 1.05), (ox, oy, 0), 28))
    # 2. ulica: od bramy (początek ulicy głównej) w stronę rynku
    if glowne:
        u = np.array(glowne[0]['pkt'])
        a, b = u[min(4, len(u) - 1)], u[min(14, len(u) - 1)]
        uj.append(('ulica', (ox + a[0], oy + a[1], None), (ox + b[0], oy + b[1], None), 20))
        # 3. rynek: koniec ulicy głównej, patrz przez rynek na drugi koniec innej ulicy
        e = u[-1]
        f = np.array(glowne[-1]['pkt'])[-1] if len(glowne) > 1 else -e
        uj.append(('rynek', (ox + e[0], oy + e[1], None), (ox + f[0], oy + f[1], None), 18))
    # 4. mur: z traktu 25 m przed bramą
    if trakty:
        t = np.array(trakty[0]['pkt'])
        dl = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(t, axis=0).T))])
        i = int(np.searchsorted(dl, 28.0))
        uj.append(('mur', (ox + t[i][0], oy + t[i][1], None), (ox + t[0][0], oy + t[0][1], None), 22))
    for nazwa, oko, cel, lens in uj:
        oko = list(oko)
        cel = list(cel)
        if oko[2] is None:
            oko[2] = ziemia(oko[0], oko[1]) + 1.7
        if cel[2] is None:
            cel[2] = ziemia(cel[0], cel[1]) + 2.5
        cam = kamera('kam_' + nazwa, oko, cel, lens)
        sc.camera = cam
        sc.render.filepath = os.path.join(out, f'{ts}_3d_{nazwa}.jpg')
        bpy.ops.render.render(write_still=True)
        print('RENDER:', sc.render.filepath)


main()
