# -*- coding: utf-8 -*-
r"""Dodatek do Blendera samodzielnego Kreatora obszarów (etap E): zip + instalacja w Blenderze użytkownika.

  zbuduj_zip()          blender_dodatek\w1_kreator_samodzielny\ -> w1_kreator_samodzielny.zip (obok tego pliku)
  zainstaluj(blender)   blender -b: instalacja zipa, włączenie, „Folder kreatora” = ten kreator, zapis ustawień
  zainstalowany(blender) czy dodatek leży w ustawieniach tej wersji Blendera (%APPDATA%\Blender Foundation\...)
Instalację robi Blender uruchomiony przez kreator, więc trafia do ustawień TEGO użytkownika Windows.
Zip można też zainstalować ręcznie: Edit > Preferences > Add-ons > Install from Disk, potem w ustawieniach
dodatku wskazać folder kreatora.
usage: dodatek_blendera.py [--zip | --instaluj]"""
import os, re, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
KREATOR = os.path.dirname(HERE)
NAZWA = 'w1_kreator_samodzielny'
ZRODLO = os.path.join(HERE, 'blender_dodatek', NAZWA)
ZIP = os.path.join(HERE, NAZWA + '.zip')

_SKRYPT = r'''
import bpy, sys
zip_, folder = sys.argv[sys.argv.index('--') + 1:][:2]
bpy.ops.preferences.addon_install(filepath=zip_, overwrite=True)
bpy.ops.preferences.addon_enable(module='{nazwa}')
bpy.context.preferences.addons['{nazwa}'].preferences.folder_kreatora = folder
bpy.ops.wm.save_userpref()
print('DODATEK: zainstalowany', bpy.app.version_string)
'''.format(nazwa=NAZWA)


def zbuduj_zip():
    with zipfile.ZipFile(ZIP, 'w', zipfile.ZIP_DEFLATED) as z:
        for kat, _, pliki in os.walk(ZRODLO):
            for f in pliki:
                if f.endswith('.py'):
                    p = os.path.join(kat, f)
                    z.write(p, os.path.join(NAZWA, os.path.relpath(p, ZRODLO)))
    return ZIP


def wersja_blendera(blender):
    """'5.0' z folderu (Blender Foundation\\Blender 5.0\\blender.exe), inaczej z blender --version"""
    m = re.search(r'(\d+\.\d+)', os.path.basename(os.path.dirname(blender)))
    if m:
        return m.group(1)
    try:
        out = subprocess.run([blender, '--version'], capture_output=True, text=True, timeout=60).stdout
        return re.search(r'Blender (\d+\.\d+)', out).group(1)
    except Exception:
        return None


def zainstalowany(blender):
    w = wersja_blendera(blender) if blender else None
    if not w:
        return False
    return os.path.isfile(os.path.join(os.environ.get('APPDATA', ''), 'Blender Foundation', 'Blender', w,
                                       'scripts', 'addons', NAZWA, '__init__.py'))


KOLIDUJACE = ('w1_obszar.py', 'w1_obszar')    # dodatek warsztatu: te same nazwy modułów co kreator


def katalog_dodatkow(blender):
    w = wersja_blendera(blender) if blender else None
    return os.path.join(os.environ.get('APPDATA', ''), 'Blender Foundation', 'Blender', w, 'scripts', 'addons') if w \
        else None


def jest_dodatek_warsztatu(blender):
    """u autora: dodatek warsztatu W1 w tym Blenderze -> „Otwórz w Blenderze” startuje bez dodatków użytkownika
    (--factory-startup), żeby moduły warsztatu i kreatora się nie mieszały"""
    k = katalog_dodatkow(blender)
    return bool(k) and any(os.path.exists(os.path.join(k, n)) for n in KOLIDUJACE)


def zainstaluj(blender):
    """-> (ok, komunikat)"""
    if not blender or not os.path.isfile(blender):
        return False, 'Nie znaleziono Blendera (Ustawienia kreatora).'
    zbuduj_zip()
    p = subprocess.run([blender, '-b', '--python-expr', _SKRYPT, '--', ZIP, KREATOR], capture_output=True,
                       text=True, encoding='utf-8', errors='replace', timeout=300,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if 'DODATEK: zainstalowany' not in p.stdout:
        return False, 'Blender nie zainstalował dodatku:\n' + (p.stdout + p.stderr)[-1500:]
    return True, f'Dodatek „W1 Kreator obszarów (samodzielny)” zainstalowany i włączony w Blenderze {wersja_blendera(blender)}.'


if __name__ == '__main__':
    sys.path.insert(0, KREATOR)
    sys.stdout.reconfigure(encoding='utf-8')
    if '--instaluj' in sys.argv:
        import sciezki
        print(zainstaluj(sciezki.BLENDER)[1])
    else:
        print('zapisano', zbuduj_zip())
