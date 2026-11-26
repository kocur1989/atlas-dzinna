# -*- coding: utf-8 -*-
r"""Panel „Dom niemożliwy” (zakładka Wiedźmin w widoku 3D): ręczna edycja pomieszczeń domu z domy\dwor.

Dom jest opisany w domy\dwor\dom_projekt.json (pokoje: wymiary, wysokość, tekstury, kształt L; przejścia). Geometrii
w pliku dom_niemozliwy.blend NIE zmienia się ręcznie: każdy pokój ma kopie za drzwiami sąsiadów, drzwi, strefy skoku
i nawigację, które muszą do siebie pasować — panel zmienia liczby w projekcie, a resztę przelicza generator:
  Przebuduj dom     -> domy\dwor\dom_niemozliwy_wgraj.py --tylko-blend  (ok. 40 s, potem „Wczytaj przebudowany plik”)
  Wgraj do gry      -> domy\dwor\dom_niemozliwy_wgraj.py                (ok. 4 min: wypał, nawigacja, obszar, moduł)
Oba idą w tle (Blender nie zamiera), postęp w panelu z pliku dom_niemozliwy_wgraj.status.
Ładowany z w1_blender.register()."""
import json, os, shutil, subprocess
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty

TOOLS = os.path.dirname(os.path.abspath(__file__))
DWOR = os.path.join(TOOLS, 'domy', 'dwor')
PROJEKT = os.path.join(DWOR, 'dom_projekt.json')
BLEND = os.path.join(DWOR, 'dom_niemozliwy.blend')
WGRAJ = os.path.join(DWOR, 'dom_niemozliwy_wgraj.py')
STATUS = os.path.join(DWOR, 'dom_niemozliwy_wgraj.status')
PYTHON = shutil.which('python')
BAY = 5.0                                                     # długość klatki schodowej w korytarzu (dom_niemozliwy.py)
# tekstury gry bez przezroczystości (sprawdzone); nazwa pliku -> opis
SCIANY = [('mur_wyz_02', 'jasny kamień (hol)'), ('mur_wyz_04', 'jasny kamień 2'), ('mur_wyz_17a', 'jasny tynk (kaplica)'),
          ('mur_wyz_03', 'kamień szary'), ('mur_wyz_05', 'kamień ciemny'), ('mur_sl_02', 'tynk ciepły'),
          ('mur_sl_03', 'tynk z listwą'), ('mur_sl_04', 'tynk jasny'), ('mur_sl_06', 'tynk z fryzem (korytarz)'),
          ('mur_slfresk_01', 'freski (salon)'), ('mur_chs_01', 'chata 1'), ('mur_chs_02', 'chata 2 (poddasze)'),
          ('mur_esciana', 'ściana elfia'), ('mur_esciana2', 'ściana elfia 2'), ('mur_stdw_01', 'stary dwór 1 (kuchnia)'),
          ('mur_stdw_02', 'stary dwór 2'), ('mur_stdw_03', 'stary dwór 3'), ('mur_domstara_01', 'stary dom (pracownia)'),
          ('mur_karscia_01', 'karczma jasna (łazienka)'), ('arc_boazeria2b', 'boazeria (biblioteka)'),
          ('arc_boazeria2c', 'boazeria ciemna (gabinet)'), ('mur_duzy1000', 'duży kamień (piwnica)'),
          ('mur_starawyz_01', 'stara Wyzima ciemna'), ('mur_kanal_01', 'kanały'), ('ob_crypt09_a', 'krypta')]
PODLOGI = [('pdg_bruk_10', 'bruk jasny (hol)'), ('pdg_bruk_02', 'bruk'), ('pdg_bruk_08', 'bruk kuchenny'),
           ('pdg_bruk_01', 'bruk ciemny (piwnica)'), ('pdg_mlyn_01', 'kamień (jadalnia)'), ('pdg_mlyn_02c', 'płyty (łazienka)'),
           ('pdg_deskbraz_03', 'deski brązowe'), ('pdg_drewniana_00', 'deski ciemne'), ('arc_staredechy', 'stare dechy'),
           ('mur_szach_14', 'szachownica (sala balowa)')]
_proc = {'p': None, 'co': ''}


def projekt():
    try:
        return json.load(open(PROJEKT, encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _pokoje_items(self, context):
    d = projekt()
    if not d:
        return [('-', '(brak projektu domu)', '')]
    return [(n, f'{r["opis"]}  [{r["poziom"]}]', '') for n, r in d['pokoje'].items()]


def _enum(lista, wartosc):
    return wartosc if any(k == wartosc for k, _ in lista) else lista[0][0]


def _wczytaj_pola(self, context):
    d = projekt()
    sc = context.scene
    r = d and d['pokoje'].get(sc.w1dom_pokoj)
    if not r:
        return
    sc.w1dom_szer, sc.w1dom_gleb, sc.w1dom_wys = 2 * r['hx'], 2 * r['hy'], r['H']
    sc.w1dom_sci, sc.w1dom_pod = _enum(SCIANY, r['sci']), _enum(PODLOGI, r['pod'])
    sc.w1dom_L = bool(r.get('L'))


def zakresy(r):
    """(szer min, max, gleb min, max, wys min, max) dla pokoju; korytarze mają stałą szerokość (biegi schodów 4 m)"""
    typ = r['typ']
    klatki = len(r.get('schody', {}))
    if typ == 'korytarz':
        return 4.0, 4.0, klatki * BAY + 7.0, 30.0, 4.5, 6.0
    if typ == 'hol':
        return 13.0, 24.0, 10.0, 22.0, 6.5, 10.0
    if typ == 'labirynt':                                     # wymiary z obrazka (labirynt_z_obrazu.py)
        return 2 * r['hx'], 2 * r['hx'], 2 * r['hy'], 2 * r['hy'], 4.0, 6.0
    return 4.0, 22.0, 4.0, 22.0, 3.5, 9.0


def _odswiez():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


def _pilnuj():
    """co sekundę: postęp z pliku statusu; po zakończeniu procesu ostatni komunikat zostaje w panelu"""
    p = _proc['p']
    sc = bpy.data.scenes[0] if bpy.data.scenes else None
    try:
        tekst = open(STATUS, encoding='utf-8').read().strip()
    except OSError:
        tekst = ''
    if sc is not None and tekst:
        sc.w1dom_status = tekst
    _odswiez()
    if p is None or p.poll() is not None:
        if p is not None and p.returncode and sc is not None and not tekst.startswith('BŁĄD'):
            sc.w1dom_status = f'BŁĄD: {_proc["co"]} przerwane (kod {p.returncode}), szczegóły: domy\\dwor\\dom_niemozliwy_wgraj.log'
        _proc['p'] = None
        return None
    return 1.0


def _start(op, context, args, co):
    if _proc['p'] is not None and _proc['p'].poll() is None:
        op.report({'ERROR'}, f'Jeszcze trwa: {_proc["co"]}')
        return {'CANCELLED'}
    if not PYTHON:
        op.report({'ERROR'}, 'Brak systemowego Pythona (polecenie python)')
        return {'CANCELLED'}
    try:
        os.remove(STATUS)
    except OSError:
        pass
    _proc['p'] = subprocess.Popen([PYTHON, '-X', 'utf8', WGRAJ] + args, cwd=DWOR, creationflags=0x08000000,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _proc['co'] = co
    context.scene.w1dom_status = f'{co}: start…'
    if not bpy.app.timers.is_registered(_pilnuj):
        bpy.app.timers.register(_pilnuj, first_interval=1.0)
    return {'FINISHED'}


class W1DOM_OT_zapisz(bpy.types.Operator):
    bl_idname = 'w1dom.zapisz'
    bl_label = 'Zapisz zmiany pokoju'
    bl_description = 'Zapisuje wymiary, wysokość, tekstury i kształt wybranego pokoju w projekcie domu (dom_projekt.json)'

    def execute(self, context):
        sc = context.scene
        d = projekt()
        r = d and d['pokoje'].get(sc.w1dom_pokoj)
        if not r:
            self.report({'ERROR'}, 'Brak projektu domu albo pokoju')
            return {'CANCELLED'}
        s0, s1, g0, g1, w0, w1 = zakresy(r)
        szer = min(s1, max(s0, round(sc.w1dom_szer)))         # całe metry (połowy co 0,5 m = kratka nawigacji)
        gleb = min(g1, max(g0, round(sc.w1dom_gleb)))
        wys = min(w1, max(w0, round(sc.w1dom_wys * 2) / 2))
        uwagi = []
        if abs(szer - sc.w1dom_szer) > 0.01 or abs(gleb - sc.w1dom_gleb) > 0.01 or abs(wys - sc.w1dom_wys) > 0.01:
            uwagi.append(f'wymiary dopasowane do dozwolonych: {szer:g} x {gleb:g} m, wys. {wys:g} m')
        if r['typ'] == 'labirynt':
            szer, gleb = 2 * r['hx'], 2 * r['hy']
        r['hx'], r['hy'], r['H'] = szer / 2, gleb / 2, wys
        r['sci'], r['pod'] = sc.w1dom_sci, sc.w1dom_pod
        if r['typ'] not in ('hol', 'korytarz', 'labirynt'):
            r['L'] = 1.0 if sc.w1dom_L else 0.0
        with open(PROJEKT, 'w', encoding='utf-8') as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1)
        sc.w1dom_szer, sc.w1dom_gleb, sc.w1dom_wys = szer, gleb, wys
        sc.w1dom_status = f'Zapisano: {r["opis"]} {szer:g} x {gleb:g} m, wys. {wys:g} m. Teraz „Przebuduj dom”.'
        self.report({'INFO'}, sc.w1dom_status + (' (' + '; '.join(uwagi) + ')' if uwagi else ''))
        return {'FINISHED'}


class W1DOM_OT_z_zaznaczenia(bpy.types.Operator):
    bl_idname = 'w1dom.z_zaznaczenia'
    bl_label = 'Wybierz pokój zaznaczonego obiektu'
    bl_description = 'Ustawia w panelu pokój, do którego należy zaznaczony obiekt (ściany, podłoga, meble; także kopie)'

    def execute(self, context):
        o = context.active_object
        d = projekt()
        if not o or not d:
            self.report({'ERROR'}, 'Zaznacz obiekt pokoju')
            return {'CANCELLED'}
        n = o.name.split(' – ')[0].split(' (kopia przy')[0].strip()
        if n not in d['pokoje']:
            self.report({'ERROR'}, f'„{o.name}” nie należy do żadnego pokoju domu')
            return {'CANCELLED'}
        context.scene.w1dom_pokoj = n
        return {'FINISHED'}


class W1DOM_OT_pokaz(bpy.types.Operator):
    bl_idname = 'w1dom.pokaz'
    bl_label = 'Pokaż pokój'
    bl_description = 'Zaznacza prawdziwy pokój (bez kopii) i kieruje na niego widok'

    def execute(self, context):
        n = context.scene.w1dom_pokoj
        ob = [o for o in context.scene.objects if o.name.startswith(n + ' – ')]
        if not ob:
            self.report({'ERROR'}, 'Tego pokoju nie ma w otwartym pliku — otwórz dom_niemozliwy.blend')
            return {'CANCELLED'}
        for o in context.scene.objects:
            o.select_set(False)
        for o in ob:
            o.select_set(True)
        context.view_layer.objects.active = ob[0]
        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                region = next(r for r in area.regions if r.type == 'WINDOW')
                with context.temp_override(area=area, region=region):
                    bpy.ops.view3d.view_selected()
                break
        return {'FINISHED'}


class W1DOM_OT_z_podlogi(bpy.types.Operator):
    bl_idname = 'w1dom.z_podlogi'
    bl_label = 'Weź wymiary z podłogi'
    bl_description = ('Przeskaluj w widoku obiekt „<pokój> – podłoga” (S, potem X albo Y) i kliknij: jego wymiary trafią do pól '
                      'szerokość / głębokość (podłoga jest o 1 m szersza i głębsza niż wnętrze — mury)')

    def execute(self, context):
        n = context.scene.w1dom_pokoj
        o = context.scene.objects.get(n + ' – podłoga')
        if not o:
            self.report({'ERROR'}, 'Brak obiektu podłogi tego pokoju w otwartym pliku')
            return {'CANCELLED'}
        context.scene.w1dom_szer = max(4.0, round(o.dimensions.x - 1.0))
        context.scene.w1dom_gleb = max(4.0, round(o.dimensions.y - 1.0))
        self.report({'INFO'}, f'Z podłogi: {context.scene.w1dom_szer:g} x {context.scene.w1dom_gleb:g} m — teraz „Zapisz zmiany pokoju”')
        return {'FINISHED'}


class W1DOM_OT_przebuduj(bpy.types.Operator):
    bl_idname = 'w1dom.przebuduj'
    bl_label = 'Przebuduj dom (Blender)'
    bl_description = 'Buduje plik dom_niemozliwy.blend od nowa z projektu (ok. 40 s, w tle). Potem „Wczytaj przebudowany plik”'

    def execute(self, context):
        return _start(self, context, ['--tylko-blend'], 'przebudowa domu')


class W1DOM_OT_wczytaj(bpy.types.Operator):
    bl_idname = 'w1dom.wczytaj'
    bl_label = 'Wczytaj przebudowany plik'
    bl_description = 'Otwiera dom_niemozliwy.blend od nowa (niezapisane zmiany w otwartym pliku przepadają)'

    def execute(self, context):
        if not os.path.exists(BLEND):
            self.report({'ERROR'}, 'Brak pliku dom_niemozliwy.blend')
            return {'CANCELLED'}
        bpy.ops.wm.open_mainfile(filepath=BLEND)
        return {'FINISHED'}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)


class W1DOM_OT_wgraj(bpy.types.Operator):
    bl_idname = 'w1dom.wgraj'
    bl_label = 'Wgraj do gry'
    bl_description = ("Przebudowuje dom z projektu i wgrywa go do modułu dom_niemozliwy.adv (ok. 4 min, w tle). Moduł musi być "
                      "zamknięty w D'jinni")

    def execute(self, context):
        return _start(self, context, [], 'wgrywanie do gry')

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)


class W1DOM_OT_losuj(bpy.types.Operator):
    bl_idname = 'w1dom.losuj'
    bl_label = 'Wylosuj NOWY dom'
    bl_description = 'Losuje cały dom od nowa z podanego ziarna. Obecny projekt (z ręcznymi zmianami) zostaje zastąpiony'

    def execute(self, context):
        return _start(self, context, ['--tylko-blend', f'--ziarno={context.scene.w1dom_ziarno}'], 'losowanie nowego domu')

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)


class W1DOM_PT_panel(bpy.types.Panel):
    bl_label = 'Dom niemożliwy'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Wiedźmin'
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        sc = context.scene
        lay = self.layout
        d = projekt()
        if not d:
            lay.label(text='Brak domy\\dwor\\dom_projekt.json', icon='ERROR')
            return
        if os.path.normcase(bpy.data.filepath) != os.path.normcase(BLEND):
            lay.operator('w1dom.wczytaj', text='Otwórz dom_niemozliwy.blend', icon='FILE_FOLDER')
        b = lay.box()
        b.label(text='Pomieszczenie', icon='HOME')
        b.prop(sc, 'w1dom_pokoj', text='')
        w = b.row(align=True)
        w.operator('w1dom.z_zaznaczenia', text='Z zaznaczenia', icon='RESTRICT_SELECT_OFF')
        w.operator('w1dom.pokaz', text='Pokaż', icon='VIEWZOOM')
        r = d['pokoje'].get(sc.w1dom_pokoj)
        if r:
            s0, s1, g0, g1, w0, w1 = zakresy(r)
            k = b.column(align=True)
            wiersz = k.row(align=True)
            wiersz.enabled = s0 != s1
            wiersz.prop(sc, 'w1dom_szer')
            k.prop(sc, 'w1dom_gleb')
            k.prop(sc, 'w1dom_wys')
            b.label(text=f'dozwolone: {s0:g}–{s1:g} x {g0:g}–{g1:g} m, wys. {w0:g}–{w1:g} m')
            b.operator('w1dom.z_podlogi', icon='FULLSCREEN_ENTER')
            b.prop(sc, 'w1dom_sci')
            b.prop(sc, 'w1dom_pod')
            if r['typ'] not in ('hol', 'korytarz', 'labirynt'):
                b.prop(sc, 'w1dom_L')
            b.operator('w1dom.zapisz', icon='CHECKMARK')
        b = lay.box()
        b.label(text='Dom', icon='MOD_BUILD')
        b.operator('w1dom.przebuduj', icon='FILE_REFRESH')
        b.operator('w1dom.wczytaj', icon='IMPORT')
        b.operator('w1dom.wgraj', icon='EXPORT')
        w = b.row(align=True)
        w.prop(sc, 'w1dom_ziarno')
        w.operator('w1dom.losuj', text='Wylosuj', icon='MOD_PARTICLES')
        if sc.w1dom_status:
            b = lay.box()
            tekst = sc.w1dom_status
            b.alert = tekst.startswith('BŁĄD')
            while tekst:                                      # zawijanie co ~44 znaki
                kaw = tekst[:44]
                if len(tekst) > 44 and ' ' in kaw:
                    kaw = kaw[:kaw.rindex(' ')]
                b.label(text=kaw)
                tekst = tekst[len(kaw):].lstrip()


CLASSES = (W1DOM_OT_zapisz, W1DOM_OT_z_zaznaczenia, W1DOM_OT_pokaz, W1DOM_OT_z_podlogi, W1DOM_OT_przebuduj,
           W1DOM_OT_wczytaj, W1DOM_OT_wgraj, W1DOM_OT_losuj, W1DOM_PT_panel)
PROPS = {
    'w1dom_pokoj': EnumProperty(name='Pomieszczenie', items=_pokoje_items, update=_wczytaj_pola),
    'w1dom_szer': FloatProperty(name='Szerokość (X, m)', default=8.0, min=4.0, max=80.0, step=100, precision=1),
    'w1dom_gleb': FloatProperty(name='Głębokość (Y, m)', default=8.0, min=4.0, max=80.0, step=100, precision=1),
    'w1dom_wys': FloatProperty(name='Wysokość (m)', default=4.5, min=3.5, max=10.0, step=50, precision=1),
    'w1dom_sci': EnumProperty(name='Ściany', items=[(k, o, k) for k, o in SCIANY]),
    'w1dom_pod': EnumProperty(name='Podłoga', items=[(k, o, k) for k, o in PODLOGI]),
    'w1dom_L': BoolProperty(name='Kształt L (zamurowany narożnik)', default=False),
    'w1dom_ziarno': IntProperty(name='Ziarno', default=11, min=1, max=9999),
    'w1dom_status': StringProperty(name='Stan', default=''),
}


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
