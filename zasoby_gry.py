# -*- coding: utf-8 -*-
r"""„Przygotuj zasoby” samodzielnego Kreatora obszarów (etap C): wszystko, co pochodzi z plików gry, powstaje
u użytkownika z JEGO instalacji, w folderze kreatora. Nic z tego nie trafia do paczki programu (zasady CDPR).

Kroki (każdy to osobny proces; wynik w kreator_standalone\...):
  drzwi     budynki_gry\cache\drzwi.json          drzwi i nazwy obszarów z Data\modules\!Final\*.mod
  katalog   budynki_gry\katalog.json + arkusze\    budynki z oficjalnych obszarów zewnętrznych + miniatury
  eksport   budynki_gry\gra\<id>\ zb_<id>.mdb/.wfx/.utp + obrys.json, wpisy _assety\z_gry\katalog.json
  siatki    budynki_gry\cache\blender\*.npz + tekstury\*.png   (podgląd w Blenderze; płoty biorą z nich przęsła)
  obrysy    obrys.json budynków: ganki / podcienie otwarte według nawigacji oryginalnego obszaru
  ploty     budynki_gry\gra\og01..og05             płoty i palisady (narzędzie Linia)
  podloze   _obszary\baza\podloze\*.png            miniatury tekstur podłoża (panel Blendera)
Na końcu zasoby.json: wersja, folder gry, data, liczby. gotowe() = komplet dla tej gry.
usage: zasoby_gry.py [--krok drzwi,katalog,...]    (bez argumentów: wszystkie kroki)
       zasoby_gry.py --stan"""
import json, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

WERSJA = 2                                   # 2: zaślepki murków (2026-11-23); podnieść, gdy zmieni się sposób eksportu (wymusza ponowne przygotowanie)
STAN = os.path.join(HERE, 'zasoby.json')
BUD = os.path.join(HERE, 'budynki_gry')
KAT_BUD = os.path.join(BUD, 'katalog.json')
KAT_Z_GRY = os.path.join(HERE, '_assety', 'z_gry', 'katalog.json')
WARIANTY = tuple(round(0.30 + 0.05 * i, 2) for i in range(20))       # jak budynki_gry\ogrodzenia.WARIANTY
PLOTY = (('og01', 'og02', 'og03', 'og04', 'og05', 'br01', 'og01s', 'og02s', 'og03s', 'og05s')
         + tuple(f'{og}_{int(round(f * 100)):03d}' for og in ('og01', 'og02', 'og03', 'og04', 'og05')
                 for f in WARIANTY if f != 1.0))
_PLOT = re.compile(r'^zb_(og\d\d|br\d\d)(s|_\d{3})?$')
WERSJA_PLOTOW = 5                            # 2026-11-23: v4 słupki osobno, v5 słupek = wyspa siatki + warianty długości
WERSJA_OBRYSOW = 1                           # 2026-11-23: ganki / podcienie otwarte według nawigacji z gry
WERSJA_JASKIN = 1                            # 2026-11-23: wejścia do jaskiń zb_wj* (wejscia_jaskin.py)
WERSJA_MURY = 1                              # 2026-11-24: mury miejskie zb_mm*/mb*/mg01 (mury_miejskie.py)
WERSJA_BAGNA = 1                             # 2026-11-24: detale bagien zb_bk* z gl25 (detale_bagien.py)
WERSJA_DRZWI = 2                             # 2026-11-23: drzwi bez ściany obok (wychodki, szopy) wyrzucone
import uruchom

# (klucz, opis, polecenie, udział w pasku postępu)
KROKI = [
    ('drzwi', 'Drzwi z modułów gry', ['budynki_gry/drzwi.py'], 2),
    ('katalog', 'Katalog budynków i miniatury', ['budynki_gry/katalog.py'], 14),
    ('eksport', 'Modele budynków', ['budynki_gry/eksport.py', '--wszystkie'], 62),
    ('drzwi_bud', 'Drzwi budynków bez ściany', ['budynki_gry/drzwi_filtr.py'], 3),
    ('siatki', 'Siatki i tekstury do Blendera', ['budynki_gry/siatki.py'], 14),
    ('obrysy', 'Obrysy budynków (nawigacja z gry)', ['budynki_gry/obrysy_nav.py'], 4),
    # po katalogu i eksporcie (oba piszą katalogi od nowa) i po obrysach (te biorą wyspy budynków z katalogu)
    ('jaskinie', 'Wejścia do jaskiń', ['budynki_gry/wejscia_jaskin.py'], 2),
    ('ploty', 'Płoty i palisady', ['budynki_gry/ogrodzenia.py'], 5),
    ('mury', 'Mury miejskie', ['budynki_gry/mury_miejskie.py'], 1),
    ('bagna', 'Detale bagien (konary, kłody, martwe pnie)', ['budynki_gry/detale_bagien.py'], 1),
    ('podloze', 'Miniatury podłoża', ['podloze.py', 'katalog'], 3),
]
_BUDYNEK = re.compile(r'^[a-z]{2}\d{3} zb_')          # eksport.py: jedna linia na budynek


def _ile_budynkow():
    try:
        return len(json.load(open(KAT_BUD, encoding='utf-8')))
    except (OSError, ValueError):
        return 0


def stan():
    """co jest na dysku: {'budynki', 'modele', 'ploty', 'miniatury', 'zapis'}"""
    gra = os.path.join(BUD, 'gra')
    zg = {}
    try:
        zg = json.load(open(KAT_Z_GRY, encoding='utf-8'))
    except (OSError, ValueError):
        pass
    zapis = {}
    try:
        zapis = json.load(open(STAN, encoding='utf-8'))
    except (OSError, ValueError):
        pass
    return dict(budynki=_ile_budynkow(),
                modele=sum(1 for k in zg if k.startswith('zb_') and not _PLOT.match(k)),
                ploty=sum(1 for p in PLOTY if os.path.isfile(os.path.join(gra, p, 'obrys.json'))),
                zapis=zapis)


def gotowe():
    """komplet zasobów zrobiony tą wersją kreatora z tej instalacji gry"""
    s = stan()
    z = s['zapis']
    try:
        import sciezki
        gra = os.path.normcase(sciezki.GRA)
    except Exception:
        return False
    return (z.get('wersja') == WERSJA and os.path.normcase(z.get('gra', '')) == gra and z.get('pelne')
            and s['budynki'] > 0 and s['modele'] >= s['budynki'] * 0.9 and s['ploty'] >= 5)   # 5 = płoty z wersji 1


def ploty_aktualne():
    """płoty i bramy zrobione obecną wersją (po zmianie modułów płotów wystarczy krok 'ploty', kilka sekund)"""
    return stan()['zapis'].get('wersja_ploty', 1) == WERSJA_PLOTOW and stan()['ploty'] == len(PLOTY)


def kroki_do_odswiezenia():
    """szybkie kroki zasobów zrobione starszą wersją kreatora (bez ponownego eksportu budynków)"""
    z = stan()['zapis']
    out = []
    if z.get('wersja_drzwi', 1) != WERSJA_DRZWI:
        out.append('drzwi_bud')
    if z.get('wersja_obrysy', 0) != WERSJA_OBRYSOW:
        out.append('obrysy')
    try:                                       # wejścia do jaskiń: nowe w tej wersji albo zniknęły z katalogu
        jest = 'wj002' in json.load(open(KAT_BUD, encoding='utf-8'))
    except (OSError, ValueError):
        jest = False
    if z.get('wersja_jaskinie', 0) != WERSJA_JASKIN or not jest:
        out.append('jaskinie')
    if not ploty_aktualne():
        out.append('ploty')
    if z.get('wersja_mury', 0) != WERSJA_MURY or not os.path.isfile(os.path.join(BUD, 'gra', 'mg01', 'obrys.json')):
        out.append('mury')
    if z.get('wersja_bagna', 0) != WERSJA_BAGNA or not os.path.isfile(os.path.join(BUD, 'gra', 'bk001', 'obrys.json')):
        out.append('bagna')
    return out


def przygotuj(kroki=None, postep=None, log=None, przerwij=None):
    """postep(ułamek 0..1, opis), log(linia), przerwij() -> True = stop. Zwraca (ok, komunikat)."""
    import sciezki
    gra = sciezki.GRA                                       # BrakSciezki, gdy gry nie ma — zanim cokolwiek ruszy
    wybrane = [k for k in KROKI if not kroki or k[0] in kroki]
    if not kroki or 'eksport' in kroki:                    # pełny eksport: stare wpisy z_gry od nowa
        if os.path.isfile(KAT_Z_GRY):
            os.remove(KAT_Z_GRY)
    razem = sum(k[3] for k in wybrane)
    zrobione = 0.0
    log = log or (lambda l: print(l, flush=True))
    postep = postep or (lambda u, o: None)
    t0 = time.time()
    env = uruchom.srodowisko()
    for klucz, opis, cmd, waga in wybrane:
        postep(zrobione / razem, opis)
        log(f'== {opis}')
        n_bud = max(_ile_budynkow(), 1)
        licz = 0
        p = subprocess.Popen(uruchom.polecenie(*cmd), cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding='utf-8', errors='replace', env=env, creationflags=uruchom.BEZ_OKNA)
        ostatnie = []
        for linia in p.stdout:
            linia = linia.rstrip()
            ostatnie = (ostatnie + [linia])[-30:]
            if klucz == 'eksport':
                if _BUDYNEK.match(linia) or linia.startswith('BŁĄD'):
                    licz += 1
                    postep((zrobione + waga * min(licz / n_bud, 1.0)) / razem, f'{opis}: {licz} / {n_bud}')
                    if licz % 25 == 0 or linia.startswith('BŁĄD'):
                        log(linia)
                    continue
            log(linia)
            if przerwij and przerwij():
                p.kill()
                return False, 'przerwano'
        if p.wait() != 0:
            return False, f'krok „{opis}” nie udał się:\n' + '\n'.join(ostatnie[-12:])
        if klucz == 'eksport':                     # eksport.py nie przerywa na pojedynczym budynku: sprawdź wynik
            m = next((re.match(r'gotowe: (\d+) / (\d+)', l) for l in reversed(ostatnie) if l.startswith('gotowe:')),
                     None)
            if not m or int(m.group(1)) < 0.9 * int(m.group(2)):
                bledy = [l for l in ostatnie if l.startswith(('BŁĄD', '  '))][-8:]
                return False, (f'krok „{opis}”: ' + (f'udało się tylko {m.group(1)} z {m.group(2)} budynków' if m
                                                     else 'brak podsumowania') + '\n' + '\n'.join(bledy))
        zrobione += waga
    s = stan()
    pelne = not kroki or set(kroki) >= {k[0] for k in KROKI}
    stary = stan()['zapis']
    zapis = dict(wersja=WERSJA, gra=gra, data=time.strftime('%Y-%m-%d %H:%M'), pelne=bool(pelne or gotowe()),
                 wersja_ploty=WERSJA_PLOTOW if (not kroki or 'ploty' in kroki) else stary.get('wersja_ploty', 1),
                 wersja_drzwi=WERSJA_DRZWI if (not kroki or 'drzwi_bud' in kroki) else stary.get('wersja_drzwi', 1),
                 wersja_obrysy=WERSJA_OBRYSOW if (not kroki or 'obrysy' in kroki) else stary.get('wersja_obrysy', 0),
                 wersja_jaskinie=WERSJA_JASKIN if (not kroki or 'jaskinie' in kroki) else stary.get('wersja_jaskinie', 0),
                 wersja_mury=WERSJA_MURY if (not kroki or 'mury' in kroki) else stary.get('wersja_mury', 0),
                 wersja_bagna=WERSJA_BAGNA if (not kroki or 'bagna' in kroki) else stary.get('wersja_bagna', 0),
                 budynki=s['budynki'], modele=s['modele'], ploty=s['ploty'], sekundy=round(time.time() - t0))
    json.dump(zapis, open(STAN, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    postep(1.0, 'gotowe')
    return True, f'zasoby gotowe: {s["modele"]} budynków, {s["ploty"]} płotów ({zapis["sekundy"] // 60} min)'


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if '--stan' in sys.argv:
        print(json.dumps(stan(), ensure_ascii=False, indent=1), '\ngotowe:', gotowe())
        raise SystemExit
    kr = sys.argv[sys.argv.index('--krok') + 1].split(',') if '--krok' in sys.argv else None
    ost = [-1.0]

    def pokaz(u, opis):
        if u - ost[0] >= 0.02 or u >= 1.0:
            ost[0] = u
            print(f'[{u * 100:5.1f}%] {opis}', flush=True)
    ok, msg = przygotuj(kr, postep=pokaz)
    print(msg)
    raise SystemExit(0 if ok else 1)
