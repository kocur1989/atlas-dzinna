# -*- coding: utf-8 -*-
"""Dodatek do Blendera: panel „W1 Kreator” samodzielnego Kreatora obszarów (Wiedźmin 1).

Cienki loader: kod zostaje w folderze kreatora (ustawienie dodatku „Folder kreatora”, wpisuje je przycisk
„Dodatek do Blendera” w kreatorze). Po włączeniu: panel N > W1 Kreator — lista map kreatora, „Wczytaj z kreatora”,
„Zapisz dla kreatora”. Okno kreatora („Otwórz w Blenderze”) działa także bez tego dodatku."""

bl_info = {
    'name': 'W1 Kreator obszarów (samodzielny)',
    'author': 'D\'jinni Unbound',
    'version': (1, 0, 0),
    'blender': (4, 2, 0),
    'location': 'Widok 3D > panel N > W1 Kreator',
    'description': 'Mapy Kreatora obszarów Wiedźmina 1: teren, drogi, drzewa, budynki z gry — wczytanie i zapis',
    'category': 'Import-Export',
}

import os, sys
import bpy

KATALOGI_KODU = ('', 'kreator_obszarow', '_assety', 'modul', 'budynki_gry')
KOLIDUJACE = ('w1_obszar',)                  # dodatek warsztatu D'jinni Unbound (ładuje _eksperyment)
_modul = None


def _folder():
    try:
        return bpy.context.preferences.addons[__name__].preferences.folder_kreatora
    except (KeyError, AttributeError):
        return ''


def jest_kreator(d):
    return bool(d) and os.path.isfile(os.path.join(d, 'kreator_obszarow', 'blender_kreator.py'))


def zaladuj():
    """folder kreatora -> sys.path, blender_kreator -> rejestracja panelu; zwraca opis błędu albo ''"""
    global _modul
    import addon_utils
    kolizja = [m for m in KOLIDUJACE if addon_utils.check(m)[1]]       # [1] = włączony w tej sesji
    if kolizja:                                  # te same nazwy modułów (w1_blender, w1_mapa_blender, sciezki...)
        return (f'Włączony jest dodatek warsztatu W1 ({", ".join(kolizja)}) z tymi samymi modułami. Wyłącz go, '
                'żeby używać panelu samodzielnego kreatora („Otwórz w Blenderze” w kreatorze działa i tak).')
    d = bpy.path.abspath(_folder())
    if not jest_kreator(d):
        return 'Ustaw „Folder kreatora” w ustawieniach dodatku (folder z kreator.exe / kreator.py).'
    for k in reversed(KATALOGI_KODU):
        p = os.path.normpath(os.path.join(d, k))
        if p not in sys.path:
            sys.path.insert(0, p)
    try:
        import blender_kreator
        blender_kreator.zarejestruj()
        _modul = blender_kreator
    except Exception as ex:                       # nie blokuje Blendera: błąd widać w ustawieniach dodatku
        return f'{type(ex).__name__}: {ex}'
    return ''


_BLAD = ['']


class W1K_Preferencje(bpy.types.AddonPreferences):
    bl_idname = __name__

    folder_kreatora: bpy.props.StringProperty(name='Folder kreatora', subtype='DIR_PATH',
                                              description='Folder samodzielnego Kreatora obszarów (z kreator.exe)')

    def draw(self, context):
        lay = self.layout
        lay.prop(self, 'folder_kreatora')
        if _modul is not None:
            lay.label(text='Panel W1 Kreator jest aktywny (widok 3D, klawisz N).', icon='CHECKMARK')
        else:
            lay.label(text=_BLAD[0] or 'Panel nieaktywny.', icon='ERROR')
            lay.operator('w1k.dodatek_zaladuj', icon='FILE_REFRESH')


class W1K_OT_zaladuj(bpy.types.Operator):
    bl_idname = 'w1k.dodatek_zaladuj'
    bl_label = 'Załaduj kreator z folderu'

    def execute(self, context):
        _BLAD[0] = zaladuj()
        if _BLAD[0]:
            self.report({'ERROR'}, _BLAD[0])
            return {'CANCELLED'}
        return {'FINISHED'}


def _po_starcie():
    if _modul is None:
        _BLAD[0] = zaladuj()
    return None


def register():
    bpy.utils.register_class(W1K_Preferencje)
    bpy.utils.register_class(W1K_OT_zaladuj)
    bpy.app.timers.register(_po_starcie, first_interval=0.2)       # ustawienia dodatku są już wczytane


def unregister():
    global _modul
    if _modul is not None:
        try:
            _modul.wyrejestruj()
        except Exception:
            pass
        _modul = None
    bpy.utils.unregister_class(W1K_OT_zaladuj)
    bpy.utils.unregister_class(W1K_Preferencje)
