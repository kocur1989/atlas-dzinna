# -*- coding: utf-8 -*-
r"""Buduje exe samodzielnego Kreatora obszarów (etap D) PyInstallerem, w trybie folderu (onedir):

  kreator.exe            okno (bez konsoli)
  kreator_konsola.exe    to samo wejście z konsolą: procesy w tle (kreator_konsola.exe --uruchom <skrypt>)
  _internal\             Python + numpy, scipy, pillow, tkinter (wspólne dla obu exe)

Kod kreatora NIE jest w exe: zostaje na dysku obok (kreator.py dodaje katalogi kodu do sys.path), więc ścieżki
od __file__, mapy, ustawienia i zasoby działają jak w Pythonie. Biblioteki, które trzeba spakować, skrypt zbiera
sam: importy ze wszystkich plików .py kreatora (ast), bez modułów kreatora i bez tych tylko dla Blendera.
Wynik: kreator.exe, kreator_konsola.exe, _internal\ w folderze kreatora (w .gitignore); robocze pliki
w _budowa_exe\.
usage: buduj_exe.py [--sprawdz]   (--sprawdz: tylko lista bibliotek)"""
import ast, importlib.util, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROBOCZY = os.path.join(HERE, '_budowa_exe')
NAZWA = 'KreatorObszarow'
TYLKO_BLENDER = {'bpy', 'bmesh', 'mathutils', 'bpy_extras', 'gpu', 'gpu_extras', 'bl_ui', 'addon_utils'}
NIEPOTRZEBNE = {'keystone'}                 # tylko łatka exe tilesetów (patch_tilesety), kreator jej nie robi
POMIN_KATALOGI = {'_wydanie', '__pycache__', '_budowa_exe', 'mapy', '_obszary', 'kopie', 'paczki', '_internal'}


def pliki_kodu():
    for kat, podk, pliki in os.walk(HERE):
        podk[:] = [d for d in podk if d not in POMIN_KATALOGI and not d.startswith('.')]
        for f in pliki:
            if f.endswith('.py'):
                yield os.path.join(kat, f)


def biblioteki():
    """moduły do spakowania (pełne nazwy z kropkami), które istnieją w tym Pythonie"""
    wlasne = {os.path.splitext(os.path.basename(p))[0] for p in pliki_kodu()}
    znalezione = set()
    for p in pliki_kodu():
        try:
            drzewo = ast.parse(open(p, encoding='utf-8-sig').read())
        except SyntaxError as ex:
            raise SystemExit(f'{p}: {ex}')
        for n in ast.walk(drzewo):
            if isinstance(n, ast.Import):
                znalezione.update(a.name for a in n.names)
            elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                znalezione.add(n.module)
                znalezione.update(f'{n.module}.{a.name}' for a in n.names)   # from scipy import ndimage
    out = set()
    for m in znalezione:
        gora = m.split('.')[0]
        if gora in wlasne or gora in TYLKO_BLENDER or gora in NIEPOTRZEBNE or gora.startswith('budynki_gry'):
            continue
        try:
            if importlib.util.find_spec(m) is not None:
                out.add(m)
        except (ImportError, ValueError, AttributeError):
            pass                              # 'from x import funkcja' -> x.funkcja to nie moduł
    out.update({'tkinter', 'tkinter.ttk', 'tkinter.messagebox', 'tkinter.filedialog', 'PIL.ImageTk', 'ctypes.wintypes'})
    return sorted(out), sorted(wlasne)


SPEC = r'''# -*- mode: python ; coding: utf-8 -*-
# wygenerowane przez buduj_exe.py — nie edytować
a = Analysis([{wejscie!r}], pathex=[], binaries=[], datas=[], hiddenimports={ukryte!r},
             excludes={wyklucz!r}, noarchive=False)
pyz = PYZ(a.pure)
okno = EXE(pyz, a.scripts, [], exclude_binaries=True, name='kreator', console=False, upx=False)
konsola = EXE(pyz, a.scripts, [], exclude_binaries=True, name='kreator_konsola', console=True, upx=False)
coll = COLLECT(okno, konsola, a.binaries, a.datas, upx=False, name={nazwa!r})
'''


def buduj():
    ukryte, wlasne = biblioteki()
    os.makedirs(ROBOCZY, exist_ok=True)
    spec = os.path.join(ROBOCZY, NAZWA + '.spec')
    wyklucz = sorted(TYLKO_BLENDER | NIEPOTRZEBNE | set(wlasne))
    open(spec, 'w', encoding='utf-8').write(SPEC.format(wejscie=os.path.join(HERE, '_start_exe.py'), ukryte=ukryte,
                                                         wyklucz=wyklucz, nazwa=NAZWA))
    print(f'biblioteki do exe: {len(ukryte)}; PyInstaller…', flush=True)
    p = subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--log-level', 'WARN',
                        '--distpath', os.path.join(ROBOCZY, 'dist'), '--workpath', os.path.join(ROBOCZY, 'build'),
                        spec], cwd=ROBOCZY)
    if p.returncode:
        raise SystemExit('PyInstaller nie powiódł się')
    dist = os.path.join(ROBOCZY, 'dist', NAZWA)
    for f in ('kreator.exe', 'kreator_konsola.exe'):
        shutil.copy2(os.path.join(dist, f), os.path.join(HERE, f))
    cel = os.path.join(HERE, '_internal')
    if os.path.isdir(cel):
        shutil.rmtree(cel)
    shutil.copytree(os.path.join(dist, '_internal'), cel)
    mb = sum(os.path.getsize(os.path.join(k, f)) for k, _, fs in os.walk(cel) for f in fs) / 2 ** 20
    print(f'gotowe: kreator.exe, kreator_konsola.exe, _internal\\ ({mb:.0f} MB) w {HERE}')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if '--sprawdz' in sys.argv:
        u, w = biblioteki()
        print(len(u), 'bibliotek:', ', '.join(u))
        print(len(w), 'własnych modułów (zostają na dysku)')
    else:
        buduj()
