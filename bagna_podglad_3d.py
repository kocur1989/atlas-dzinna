# -*- coding: utf-8 -*-
r"""Podgląd 3D mapy bagien (BAGNA_PLAN.md, krok 5): scena jak „Otwórz w Blenderze” (teren, ścieżki, drzewa, obiekty
z siatkami i teksturami gry) + płaska tafla bagna na poziomie lustra + render kilku ujęć (bez zapisu .blend).

  blender -b --factory-startup --python bagna_podglad_3d.py -- <ts> <folder_wyjscia>

Ujęcia (Workbench z teksturami, wysokość oczu 1,7 m):
  wejscie  z traktu przy wejściu w stronę osady i bagna
  kladka   z pierwszej kładki wzdłuż niej
  woda     z brzegu wyspy przez wodę w stronę środka mapy
  gora     z góry ukośnie na całe bagno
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


def ziemia(x, y, pomin=None):
    sc = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    o = Vector((x, y, 500.0))
    for _ in range(4):
        hit, loc, nrm, idx, obj, mat = sc.ray_cast(dg, o, Vector((0, 0, -1)))
        if not hit:
            return 0.0
        if pomin is None or obj != pomin:
            return loc.z
        o = Vector((x, y, loc.z - 0.01))
    return 0.0


def kamera(nazwa, oko, cel, lens=22.0):
    cam = bpy.data.objects.get(nazwa)
    if cam is None:
        cam = bpy.data.objects.new(nazwa, bpy.data.cameras.new(nazwa))
        bpy.context.scene.collection.objects.link(cam)
    cam.data.lens = lens
    cam.location = Vector(oko)
    cam.rotation_euler = (Vector(cel) - Vector(oko)).to_track_quat('-Z', 'Y').to_euler()
    return cam


def material(nazwa, rgb):
    """materiał jednego koloru widoczny w Workbench / TEXTURE (aktywny węzeł obrazu)"""
    img = bpy.data.images.new(nazwa, 4, 4)
    img.pixels = [rgb[0], rgb[1], rgb[2], 1.0] * 16
    img.pack()
    mat = bpy.data.materials.new(nazwa)
    mat.use_nodes = True
    mat.diffuse_color = (rgb[0], rgb[1], rgb[2], 1.0)
    nt = mat.node_tree
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = img
    nt.nodes.active = tex
    bsdf = nt.nodes.get('Principled BSDF')
    if bsdf:
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    return mat


def bryla(nazwa, V, F, mat):
    me = bpy.data.meshes.new(nazwa)
    me.from_pydata(V, [], F)
    me.uv_layers.new()
    ob = bpy.data.objects.new(nazwa, me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(mat)
    return ob


def tafla(x0, y0, x1, y1, z):
    """płaska tafla bagna (ciemna zielonobrązowa woda) na poziomie lustra"""
    return bryla('bagno_tafla', [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [(0, 1, 2, 3)],
                 material('bagno_woda', (0.19, 0.23, 0.15)))


def kladki(kl, ox, oy, L):
    """kładki i pomost jako proste deski (w grze: kod mostów rzek)"""
    mat = material('kladka_deski', (0.32, 0.22, 0.13))
    for i, k in enumerate(kl):
        a = math.radians(k['azymut'])
        t, n = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        c = np.array(k['pkt']) + (ox, oy)
        hL, hW = k['dlugosc'] / 2, k['szerokosc'] / 2
        z1, z0 = L + 0.35, L + 0.13
        V = []
        for zz in (z0, z1):
            for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                p = c + t * su * hL + n * sv * hW
                V.append((float(p[0]), float(p[1]), zz))
        F = [(4, 5, 6, 7), (0, 3, 2, 1), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        bryla(f'kladka_{i}', V, F, mat)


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
    half = float(cfg['HALF'])
    bagno = (cfg.get('WODA') or {}).get('bagno') or {}
    L = float(bagno.get('poziom', 5.0))
    woda = tafla(ox - half, oy - half, ox + half, oy + half, L)
    kladki(bagno.get('kladki') or [], ox, oy, L)
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading
    sh.light = 'STUDIO'
    sh.color_type = 'TEXTURE'
    sh.show_shadows = True
    sh.show_cavity = True
    sc.display.shadow_focus = 0.3
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    sc.render.image_settings.file_format = 'JPEG'
    sc.render.image_settings.quality = 88
    try:
        sc.world.color = (0.42, 0.46, 0.40)              # mglista szarozielona pogoda jak w l25
    except AttributeError:
        pass
    obrys = np.array((cfg.get('KREATOR') or {}).get('obszar_gry') or [[0, 0]])
    R = float(np.abs(obrys).max()) + 10
    uj = [('gora', (ox + R * 0.85, oy - R * 1.05, L + R * 0.9), (ox, oy, L), 26)]
    drogi = cfg.get('DROGI') or []
    trakt = next((d for d in drogi if d.get('typ') == 'droga'), None)
    if trakt:                                            # z traktu w głąb, ostatni kawałek przed osadą
        t = np.array(trakt['pkt'])
        a, b = t[max(0, len(t) - 12)], t[-1]
        uj.append(('wejscie', (ox + a[0], oy + a[1], None), (ox + b[0], oy + b[1], None), 20))
    kl = [k for k in bagno.get('kladki') or [] if not k.get('pomost')]
    if kl:
        k = max(kl, key=lambda k: k['dlugosc'])
        az = math.radians(k['azymut'])
        e = np.array([math.cos(az), math.sin(az)]) * k['dlugosc'] / 2
        c = np.array(k['pkt'])
        uj.append(('kladka', (ox + c[0] - e[0], oy + c[1] - e[1], L + 0.35 + 1.7),
                   (ox + c[0] + 3 * e[0], oy + c[1] + 3 * e[1], L + 1.5), 20))
    # brzeg wyspy patrzący przez wodę: punkt lądu przy wodzie najbliżej ~1/3 drogi od środka do obrysu
    try:
        im = bpy.data.images.load(os.path.join(HERE, bagno['maska']))      # Blender bez PIL: maska przez bpy
        w_, h_ = im.size
        px = np.array(im.pixels[:], np.float32).reshape(h_, w_, -1)[..., 0]  # wiersz 0 = dół (południe)
        M = px > 0.5
        r = 2 * half / w_
        brzeg = np.zeros_like(M)
        brzeg[1:-1, 1:-1] = ~M[1:-1, 1:-1] & (M[:-2, 1:-1] | M[2:, 1:-1] | M[1:-1, :-2] | M[1:-1, 2:])
        ii, jj = np.nonzero(brzeg)
        P = np.column_stack([(jj + 0.5) * r - half, (ii + 0.5) * r - half])
        cel = obrys.mean(0)
        k = int(np.argmin(np.abs(np.hypot(*(P - cel).T) - R * 0.35)))
        p = P[k]
        uj.append(('woda', (ox + p[0], oy + p[1], None), (ox + cel[0], oy + cel[1], L + 1.0), 20))
    except Exception as ex:
        print('woda: brak ujęcia', ex)
    for nazwa, oko, cel, lens in uj:
        oko, cel = list(oko), list(cel)
        if oko[2] is None:
            oko[2] = max(ziemia(oko[0], oko[1], pomin=woda), L) + 1.7
        if cel[2] is None:
            cel[2] = max(ziemia(cel[0], cel[1], pomin=woda), L) + 1.5
        sc.camera = kamera('kam_' + nazwa, oko, cel, lens)
        sc.render.filepath = os.path.join(out, f'{ts}_3d_{nazwa}.jpg')
        bpy.ops.render.render(write_still=True)
        print('RENDER:', sc.render.filepath)


main()
