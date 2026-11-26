# -*- coding: utf-8 -*-
r"""Paczka modułu z kreatora dla innej osoby (czysta gra + D'jinni) -> kreator_obszarow\paczki\<modul>\ + .zip

Zawartość:
  Moduly\<modul>.adv                 do C:\Users\Public\Documents\The Witcher (oct/wob w środku: czysta gra)
  Gra\Data\Meshes\<ts>.oct/.wob      do folderu gry (gdy D'jinni przy zapisie wytnie oct/wob z modułu)
  Gra\dopisz_restype.bat/.ps1        dopisuje Path0="OVERRIDE:\Meshes" dla OCT/WOB w System\restype.ini (kopia obok)
  CZYTAJ.txt
usage: paczka.py <modul>      np. paczka.py m_polana_probna"""
import os, shutil, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
sys.path.insert(0, EKS)
sys.path.insert(0, HERE)
import gff, napraw_modul
from sciezki import GRA
sys.stdout.reconfigure(encoding='utf-8')

from sciezki import MODULY as KATALOG

PS1 = r'''# Dopisuje Path0="OVERRIDE:\Meshes" dla OCT i WOB w System\restype.ini (kopia: restype.ini.przed_oct_wob).
# Dzieki temu gra i D'jinni czytaja kolizje (.oct) i nawigacje (.wob) nowych map z Data\Meshes,
# takze gdy D'jinni przy zapisie modulu wytnie je z pliku .adv.
param([string]$Gra = $PSScriptRoot)
$ini = Join-Path $Gra 'System\restype.ini'
if (-not (Test-Path $ini)) { Write-Host "Nie znaleziono $ini - skopiuj ten plik do folderu z gra (tam gdzie System i Data)."; exit 1 }
$lines = [IO.File]::ReadAllLines($ini)
$out = New-Object System.Collections.Generic.List[string]
$n = 0
for ($i = 0; $i -lt $lines.Count; $i++) {
    $out.Add($lines[$i])
    if ($lines[$i] -match '^\s*Extension=\.(oct|wob)\s*$') {
        $next = ''
        if ($i + 1 -lt $lines.Count) { $next = $lines[$i + 1] }
        if ($next -notmatch '^\s*Path0=') { $out.Add('Path0="OVERRIDE:\Meshes"'); $n++ }
    }
}
if ($n -eq 0) { Write-Host 'restype.ini juz ma sciezke dla OCT i WOB - nic do zmiany.'; exit 0 }
Copy-Item $ini "$ini.przed_oct_wob" -Force
[IO.File]::WriteAllLines($ini, $out.ToArray(), (New-Object System.Text.ASCIIEncoding))
Write-Host "Gotowe: dopisano $n linie w $ini (kopia: restype.ini.przed_oct_wob)."
'''

BAT = '@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0dopisz_restype.ps1"\r\npause\r\n'

CZYTAJ = '''{nazwa} - nowa mapa z Kreatora obszarow (D'jinni Unbound, wersja testowa)

INSTALACJA
1. Folder "Moduly": plik {modul}.adv skopiuj do
   C:\\Users\\Public\\Documents\\The Witcher
   (tam, gdzie gra i D'jinni trzymaja przygody).
2. Folder "Gra": jego zawartosc skopiuj do folderu z gra (tam, gdzie sa System i Data),
   zgodz sie na scalenie folderu Data.
3. W folderze gry uruchom dopisz_restype.bat (raz). Dopisuje dwie linie w System\\restype.ini
   i robi kopie restype.ini.przed_oct_wob.

DLACZEGO PUNKT 2 I 3
D'jinni przy zapisie modulu wycina z niego pliki kolizji (.oct) i nawigacji (.wob) nowej mapy.
Czysta gra bez nich wychodzi do pulpitu przy wczytywaniu obszaru. Punkty 2 i 3 sprawiaja, ze gra
bierze te pliki z Data\\Meshes, wiec mozna spokojnie edytowac i zapisywac modul w D'jinni.

URUCHOMIENIE
Gra: menu Przygody -> {modul}. D'jinni: File -> Open -> {modul}.adv, potem Game -> Play.
Nazwa pliku modulu moze miec najwyzej 16 znakow (inaczej D'jinni w kolko pyta o zapis przy Play).
'''


def main(modul):
    adv = os.path.join(KATALOG, modul + '.adv')
    hdr, res = gff.read_erf(adv)
    ts_list = napraw_modul.tilesety(res)
    are = next(gff.read(d)[2] for n, t, d in res if t == napraw_modul.T_ARE)
    nazwa = modul
    try:
        ifo = next(gff.read(d)[2] for n, t, d in res if n == 'module')
        nazwa = next(v for k, v in ifo['Mod_Name'].items() if k != 'strref' and v) or modul
    except Exception:
        pass
    out = os.path.join(HERE, 'paczki', modul)
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(os.path.join(out, 'Moduly'))
    os.makedirs(os.path.join(out, 'Gra', 'Data', 'Meshes'))
    dst = os.path.join(out, 'Moduly', modul + '.adv')
    shutil.copyfile(adv, dst)
    napraw_modul.napraw(dst, kopia=False)          # w paczce zawsze z oct/wob w środku
    for ts in ts_list:
        for ext in ('oct', 'wob'):
            src = os.path.join(GRA, 'Data', 'Meshes', f'{ts}.{ext}')
            if os.path.exists(src):
                shutil.copyfile(src, os.path.join(out, 'Gra', 'Data', 'Meshes', f'{ts}.{ext}'))
    with open(os.path.join(out, 'Gra', 'dopisz_restype.ps1'), 'w', encoding='ascii', newline='\r\n') as fh:
        fh.write(PS1)
    with open(os.path.join(out, 'Gra', 'dopisz_restype.bat'), 'wb') as fh:
        fh.write(BAT.encode('ascii'))
    with open(os.path.join(out, 'CZYTAJ.txt'), 'w', encoding='utf-8-sig', newline='\r\n') as fh:
        fh.write(CZYTAJ.format(nazwa=nazwa, modul=modul))
    z = out + '.zip'
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(out):
            for f in files:
                p = os.path.join(root, f)
                zf.write(p, os.path.relpath(p, os.path.dirname(out)))
    print(f'paczka: {out}\nzip: {z} ({os.path.getsize(z) / 1e6:.1f} MB); tilesety {ts_list}, obszar {are["Tag"]}')


if __name__ == '__main__':
    main(sys.argv[1])
