# -*- coding: utf-8 -*-
r"""Ekran startowy kreatora (obraz grafika\ekran_startowy.png, 960 x 540): pokazuje się od razu po starcie,
zanim wczytają się ciężkie biblioteki (numpy, scipy), i znika, gdy okno kreatora albo przewodnik jest gotowy
— nie wcześniej niż po MIN_S sekundach (życzenie autora: 5 s), a okno kreatora pokazuje się dopiero po nim.
Klik albo Esc zamyka go od razu (okno pokazuje się wtedy też od razu).
Hasło i wersja są dopisywane przez program (język z ustawień, wersja z wersja.py), nie siedzą w obrazku.
Wyłączenie: Ustawienia -> „Pokazuj ekran startowy” (ustawienia.json: "ekran_startowy": "nie").
Tylko tkinter + json: moduł ma być lekki, bo działa przed importem okna kreatora.
usage: ekran_startowy.py   (podgląd: pokazuje ekran na 4 s)"""
import os, sys, time
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
OBRAZ = os.path.join(HERE, 'grafika', 'ekran_startowy.png')
MIN_S = 5.0                                       # s: ekran startowy co najmniej tyle (życzenie autora)
# tabliczka na obrazku (piksele obrazu 960 x 540): środek i dolny pasek pod ikonami
HASLO_XY, WERSJA_XY, STATUS_XY = (480, 343), (480, 374), (480, 467)
HASLO_MAX = 300                                   # szerokość wnętrza tabliczki między ozdobnikami


def wlaczony():
    try:
        import sciezki
        return sciezki.wczytaj().get('ekran_startowy', 'tak') != 'nie'
    except Exception:
        return True


class EkranStartowy:
    def __init__(self, root):
        import jezyk
        if not jezyk.zapisany():                       # pierwsze uruchomienie: język systemu, jak przewodnik
            jezyk.ustaw(jezyk.jezyk_systemu())
        else:
            jezyk.ustaw(jezyk.zapisany())
        self.t = jezyk.t
        self.start = time.time()
        self.img = tk.PhotoImage(master=root, file=OBRAZ)
        w, h = self.img.width(), self.img.height()
        d = self.d = tk.Toplevel(root)
        d.overrideredirect(True)
        d.attributes('-topmost', True)
        d.geometry(f'{w}x{h}+{(d.winfo_screenwidth() - w) // 2}+{max(0, (d.winfo_screenheight() - h) // 2 - 40)}')
        c = self.c = tk.Canvas(d, width=w, height=h, highlightthickness=0, bd=0, cursor='arrow')
        c.pack()
        c.create_image(0, 0, image=self.img, anchor='nw')
        import wersja
        haslo = self.t('Wypowiedz życzenie — dostaniesz mapę')
        from tkinter import font as tkfont
        px = 24                                        # największa czcionka, przy której hasło mieści się w tabliczce
        while px > 14 and tkfont.Font(root=root, family='Georgia', size=-px, slant='italic').measure(haslo) > HASLO_MAX:
            px -= 1
        self._tekst(HASLO_XY, haslo, ('Georgia', -px, 'italic'), '#c9eef8')
        self._tekst(WERSJA_XY, f'{self.t("Kreator obszarów")}  •  {self.t("wersja")} {wersja.WERSJA}',
                    ('Segoe UI', -13), '#e0bd72')
        self.id_status = self._tekst(STATUS_XY, self.t('Wczytywanie…'), ('Segoe UI', -12), '#b5dbe8')
        for zd in ('<Button-1>', '<Escape>'):
            d.bind(zd, lambda e: self.zamknij_teraz())
        d.focus_force()
        self.zywy = True
        self._potem = None                             # co pokazać po zniknięciu ekranu (okno kreatora)
        self.odswiez()

    def _tekst(self, xy, tekst, czc, kolor):
        """tekst z cieniem (czytelny na jasnych i ciemnych miejscach obrazu); zwraca (cień, tekst)"""
        x, y = xy
        cien = self.c.create_text(x + 1, y + 2, text=tekst, font=czc, fill='#05080c')
        return cien, self.c.create_text(x, y, text=tekst, font=czc, fill=kolor)

    def odswiez(self):
        if self.zywy:
            try:
                self.d.update()
            except tk.TclError:
                self.zywy = False

    def status(self, tekst):
        """krótki opis, co się teraz wczytuje (tłumaczony)"""
        if self.zywy:
            for i in self.id_status:
                self.c.itemconfigure(i, text=self.t(tekst))
            self.odswiez()

    def zamknij_teraz(self):
        if self.zywy:
            self.zywy = False
            self.d.destroy()
        p, self._potem = self._potem, None             # klik / Esc przed czasem: okno i tak ma się pokazać
        if p:
            p()

    def zamknij(self, potem=None):
        """zamyka, gdy minie MIN_S od pokazania; potem() woła tuż przed zamknięciem"""
        def koniec():
            self.zamknij_teraz()                       # zamyka ekran i woła potem()
        if not self.zywy:
            if potem:
                potem()
            return
        self._potem = potem
        zostalo = int(max(0.0, MIN_S - (time.time() - self.start)) * 1000)
        self.d.after(zostalo, koniec)


def pokaz(root):
    """EkranStartowy albo None (wyłączony w ustawieniach, brak obrazu, błąd) — start nigdy przez to nie pada"""
    if not wlaczony() or not os.path.isfile(OBRAZ):
        return None
    try:
        return EkranStartowy(root)
    except Exception as e:
        print('ekran startowy:', e)
        return None


if __name__ == '__main__':
    sys.path.insert(0, HERE)
    r = tk.Tk()
    r.withdraw()
    e = pokaz(r)
    if e:
        r.after(2000, lambda: e.status('Otwieranie okna…'))
        r.after(4000, r.destroy)
        r.mainloop()
