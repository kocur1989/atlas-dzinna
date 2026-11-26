# -*- coding: utf-8 -*-
r"""Biblioteka tilesetów: mapa z kreatora jako lokacja do wyboru w D'jinni, jak oficjalne GL45 / G01
(potwierdzone w D'jinni 2026-11-23 na zt_bib: teren, lightmapy, trawa, drzewa).

D'jinni: Module Explorer > Areas > Add New Area = okno plików *.set otwierane w Data\Meshes; oficjalne lokacje to
Data\Meshes\Locations\<NAZWA>\<nazwa>.set (reszta w BIF-ach). Tu do Data\Meshes\Locations\<TS>\ trafiają: .set, .mdb,
.vgm, lightmapy i tekstury dróg (<ts>_droga / <ts>_sciezka — własne nazwy, nic innego nie podmieniają);
kolizja i nawigacja (.oct / .wob) do Data\Meshes, jak przy każdej mapie (wymaga linii w restype.ini).
Lista plików: <folder>\pliki.txt (usuwanie usuwa dokładnie je), opis: <folder>\kreator.json.

Kopia w bibliotece ma WŁASNĄ nazwę: mapa zt_xxx -> zl_xxx, budowana osobno z tych samych wysokości, dróg, drzew,
trawy i wody, BEZ obiektów (budynki, płoty, skały stoją w .git obszaru modułu, a drzwi budynków w .set modułu).
Inaczej moduł mapy (zt_xxx w .adv, .set z drzwiami) i luźna kopia w Data (.set bez drzwi) miałyby tę samą nazwę —
D'jinni przy Edit Area mógłby wziąć luźną i skasować drzwi.

  zapisz(ts)      mapa ts -> zbuduj zl_xxx -> biblioteka (poprzednia wersja podmieniona)
  usun(zl)        z biblioteki (obszary D'jinni na tym tilesecie przestaną się wczytywać!)
  lista()         [(zl, opis)]
usage: biblioteka_tilesetow.py --zapisz <ts> | --usun <zl> | --lista"""
import json, os, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import sciezki

POMIN = {'zw_droga_01.dds', 'zw_sciezka_01.dds'}      # stare wspólne nazwy (mapy zbudowane przed 2026-11-23)
ROZSZ = ('.mdb', '.set', '.vgm', '.dds', '.oct', '.wob')


class BladBiblioteki(Exception):
    pass


def katalog():
    return os.path.join(sciezki.DATA, 'Meshes', 'Locations')


def folder(ts):
    return os.path.join(katalog(), ts.upper())


def jest(ts):
    try:
        return os.path.isfile(os.path.join(folder(ts), 'pliki.txt'))
    except sciezki.BrakSciezki:
        return False


def _build(ts):
    return os.path.join(HERE, '_obszary', ts)


WYTNIJ = ('KREATOR', 'MODUL', 'PO_MODULE', 'OBIEKTY', 'OBRYSY_Z_OBIEKTOW', 'BLOKADY_OKRAGLE', 'V_TRIGGER', 'V_ARRIVE',
          'V_FACE', 'ENTRY_DOOR')


def nazwa_w_bibliotece(ts):
    return ('zl_' + ts[3:]) if ts.lower().startswith('zt_') else (ts + 'l')[:16]


def zbuduj_wersje(ts, log=print):
    r"""mapa ts -> osobny build zl_xxx (sam teren) w _obszary\zl_xxx; -> nazwa"""
    import uruchom
    mapy = os.path.join(HERE, 'mapy')
    cfg = json.load(open(os.path.join(mapy, ts + '.json'), encoding='utf-8-sig'))
    zl = nazwa_w_bibliotece(ts)
    c = {k: v for k, v in cfg.items() if k not in WYTNIJ}
    c['TILESET'] = zl
    wys = os.path.join(_build(ts), f'{ts}_wysokosci.npy')
    if not os.path.isfile(wys):
        raise BladBiblioteki(f'Brak wysokości mapy {ts}.')
    out = _build(zl)
    os.makedirs(out, exist_ok=True)
    kolor = os.path.join(_build(ts), f'{ts}_kolor.npy')
    if os.path.isfile(kolor):
        shutil.copy2(kolor, os.path.join(out, f'{zl}_kolor.npy'))
    pcfg = os.path.join(mapy, zl + '.json')                 # bez klucza KREATOR: okno kreatora go nie pokazuje
    json.dump(c, open(pcfg, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    try:
        log(f'budowa terenu {zl} (bez obiektów)…')
        p = subprocess.run(uruchom.polecenie('nowa_mapa.py', out, '--config', zl, '--heights', wys), cwd=HERE,
                           capture_output=True, text=True, encoding='utf-8', errors='replace',
                           env=uruchom.srodowisko(), creationflags=uruchom.BEZ_OKNA)
    finally:
        os.remove(pcfg)
    if p.returncode != 0:
        raise BladBiblioteki(f'budowa {zl} nie udała się:\n' + (p.stdout + p.stderr)[-1500:])
    return zl


def pliki_tilesetu(ts):
    bud = _build(ts)
    if not os.path.isfile(os.path.join(bud, ts + '.set')):
        raise BladBiblioteki(f'Mapa {ts} nie jest zbudowana (brak {ts}.set) — najpierw „Zbuduj mapę i moduł”.')
    out = []
    for f in sorted(os.listdir(bud)):
        p = os.path.join(bud, f)
        fl = f.lower()
        if os.path.isfile(p) and fl not in POMIN and fl.startswith(ts.lower()) and fl.endswith(ROZSZ):
            out.append(p)
    if any(f.lower() in POMIN for f in os.listdir(bud)):
        raise BladBiblioteki(f'Mapa {ts} ma starą wspólną teksturę dróg (zw_droga_01) — zbuduj ją jeszcze raz, '
                             'dostanie własną nazwę tekstury.')
    return out


def _cudze(ts):
    """pliki <ts>.* / <ts>_* w Data, które nie są naszą kopią biblioteki (inny mod, oficjalna gra)"""
    nasze = set()
    lista = os.path.join(folder(ts), 'pliki.txt')
    if os.path.isfile(lista):
        nasze = {os.path.normcase(p) for p in open(lista, encoding='utf-8').read().split('\n') if p}
    meshes = os.path.normcase(os.path.join(sciezki.DATA, 'Meshes'))
    zle = []
    for kat, _, fs in os.walk(sciezki.DATA):
        for f in fs:
            fl = f.lower()
            if not (fl.startswith(ts.lower() + '.') or fl.startswith(ts.lower() + '_')):
                continue
            p = os.path.normcase(os.path.join(kat, f))
            if p in nasze or (os.path.normcase(kat) == meshes and fl in (ts.lower() + '.oct', ts.lower() + '.wob')):
                continue                                # nasze albo oct/wob z budowy modułu (zawsze tam leżą)
            zle.append(os.path.join(kat, f))
    return zle


def zapisz(mapa, nazwa=None, log=print):
    """mapa kreatora (zt_xxx) -> zl_xxx w bibliotece; -> komunikat"""
    if not nazwa:
        try:
            nazwa = json.load(open(os.path.join(HERE, 'mapy', mapa + '.json'), encoding='utf-8-sig')).get('NAME')
        except (OSError, ValueError):
            pass
    ts = zbuduj_wersje(mapa, log)
    zrodla = pliki_tilesetu(ts)
    zle = _cudze(ts)
    if zle:
        raise BladBiblioteki('Nazwa tilesetu jest już zajęta w Data przez inne pliki:\n  ' + '\n  '.join(zle[:8]))
    if jest(ts):
        usun(ts, cicho=True)
    cel = folder(ts)
    os.makedirs(cel, exist_ok=True)
    meshes = os.path.join(sciezki.DATA, 'Meshes')
    zapis = []
    for p in zrodla:
        f = os.path.basename(p)
        dst = os.path.join(meshes if f.lower().endswith(('.oct', '.wob')) else cel, f)
        shutil.copy2(p, dst)
        zapis.append(dst)
    open(os.path.join(cel, 'pliki.txt'), 'w', encoding='utf-8').write('\n'.join(zapis) + '\n')
    opis = dict(tileset=ts, mapa=mapa, nazwa=nazwa or ts, data=time.strftime('%Y-%m-%d %H:%M'), plikow=len(zapis),
                set=os.path.join(cel, ts + '.set'))
    json.dump(opis, open(os.path.join(cel, 'kreator.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return (f'{ts} w bibliotece: {len(zapis)} plików. D\'jinni: Module Explorer > Areas > Add New Area > '
            f'Locations > {ts.upper()} > {ts}.set')


def usun(ts, cicho=False):
    cel = folder(ts)
    lista = os.path.join(cel, 'pliki.txt')
    if not os.path.isfile(lista):
        raise BladBiblioteki(f'{ts} nie ma w bibliotece')
    n = 0
    for p in open(lista, encoding='utf-8').read().split('\n'):
        if p and os.path.isfile(p):
            os.remove(p)
            n += 1
    for f in ('pliki.txt', 'kreator.json'):
        if os.path.isfile(os.path.join(cel, f)):
            os.remove(os.path.join(cel, f))
    if os.path.isdir(cel) and not os.listdir(cel):
        os.rmdir(cel)
    return f'{ts}: usunięto z biblioteki {n} plików'


def lista():
    out = []
    try:
        k = katalog()
    except sciezki.BrakSciezki:
        return out
    for d in sorted(os.listdir(k)) if os.path.isdir(k) else []:
        p = os.path.join(k, d, 'kreator.json')
        if os.path.isfile(p):
            try:
                out.append((d.lower(), json.load(open(p, encoding='utf-8'))))
            except ValueError:
                out.append((d.lower(), {}))
    return out


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    a = sys.argv[1:]
    try:
        if a[:1] == ['--zapisz'] and len(a) > 1:
            print(zapisz(a[1]))
        elif a[:1] == ['--usun'] and len(a) > 1:
            print(usun(a[1]))
        else:
            for ts, o in lista():
                print(f'{ts:10} {o.get("nazwa", "")}  ({o.get("data", "?")}, {o.get("plikow", "?")} plików)')
    except BladBiblioteki as ex:
        raise SystemExit(str(ex))
