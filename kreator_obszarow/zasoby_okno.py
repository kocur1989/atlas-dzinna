# -*- coding: utf-8 -*-
r"""Okno „Zasoby z gry” samodzielnego Kreatora obszarów: przygotowanie budynków, płotów i miniatur
z plików gry użytkownika (zasoby_gry.py) z paskiem postępu. Otwiera się samo, gdy zasobów brak.
usage: zasoby_okno.py"""
import os, queue, sys, threading
import tkinter as tk
from tkinter import ttk, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
EKS = os.path.dirname(HERE)
if EKS not in sys.path:
    sys.path.insert(0, EKS)
import zasoby_gry

if HERE not in sys.path:
    sys.path.insert(0, HERE)
from wyglad import C, PX                 # wspólny wygląd okien (wyglad.py)
OPIS = ('Kreator stawia budynki, płoty i palisady z modeli gry. Te modele robi się raz, tutaj, z Twojej\n'
        'instalacji Wiedźmina (nie ma ich w paczce programu). Trwa to kilka–kilkanaście minut\n'
        'i zajmuje ok. 300 MB w folderze kreatora. Teren, drogi i drzewa działają i bez tego.')


class Zasoby:
    def __init__(self, master, po_zakonczeniu=None, od_razu=False):
        self.po = po_zakonczeniu
        self.q = queue.Queue()
        self.watek = None
        self.stop = False
        d = self.d = tk.Toplevel(master, bg=C['bg'])
        d.title('Atlas Dżinna — zasoby z gry')
        if master.winfo_viewable():
            d.transient(master)
        d.resizable(False, False)
        tk.Label(d, text='Zasoby z gry', bg=C['bg'], fg=C['accent'], font=('Segoe UI', 11, 'bold')).pack(
            anchor='w', padx=12, pady=(12, 2))
        tk.Label(d, text=OPIS, bg=C['bg'], fg=C['dim'], justify='left').pack(anchor='w', padx=12)
        s = zasoby_gry.stan()
        teraz = (f'Teraz: {s["modele"]} budynków, {s["ploty"]} / {len(zasoby_gry.PLOTY)} płotów'
                 + (f' (przygotowane {s["zapis"].get("data")})' if s['zapis'] else ''))
        self.l_stan = tk.Label(d, text=teraz + ('  — gotowe' if zasoby_gry.gotowe() else '  — brak kompletu'),
                               bg=C['bg'], fg=C['ok'] if zasoby_gry.gotowe() else C['bad'])
        self.l_stan.pack(anchor='w', padx=12, pady=(8, 4))
        self.pasek = ttk.Progressbar(d, length=560, maximum=1000)
        self.pasek.pack(padx=12, pady=4)
        self.l_krok = tk.Label(d, text='', bg=C['bg'], fg=C['fg'], anchor='w')
        self.l_krok.pack(fill='x', padx=12)
        self.log = tk.Text(d, width=78, height=8, bg=C['panel'], fg=C['dim'], relief='flat', font=('Consolas', 8),
                           state='disabled')
        self.log.pack(padx=12, pady=6)
        dol = tk.Frame(d, bg=C['bg'])
        dol.pack(anchor='e', padx=12, pady=(0, 12))
        self.b_start = ttk.Button(dol, text='Przygotuj' if not zasoby_gry.gotowe() else 'Przygotuj od nowa',
                                  command=self.start)
        self.b_start.pack(side='left', padx=4)
        self.b_stop = ttk.Button(dol, text='Przerwij', command=self.przerwij, state='disabled')
        self.b_stop.pack(side='left', padx=4)
        ttk.Button(dol, text='Zamknij', command=self.zamknij).pack(side='left', padx=4)
        d.protocol('WM_DELETE_WINDOW', self.zamknij)
        d.after(100, self._pompa)
        if od_razu:
            d.after(300, self.start)

    def _loguj(self, t):
        self.log.config(state='normal')
        self.log.insert('end', t + '\n')
        self.log.see('end')
        self.log.config(state='disabled')

    def start(self):
        if self.watek and self.watek.is_alive():
            return
        self.stop = False
        self.b_start.config(state='disabled')
        self.b_stop.config(state='normal')

        def praca():
            try:
                ok, msg = zasoby_gry.przygotuj(postep=lambda u, o: self.q.put(('postep', u, o)),
                                               log=lambda l: self.q.put(('log', l)), przerwij=lambda: self.stop)
            except Exception as ex:
                ok, msg = False, f'{type(ex).__name__}: {ex}'
            self.q.put(('koniec', ok, msg))
        self.watek = threading.Thread(target=praca, daemon=True)
        self.watek.start()

    def przerwij(self):
        self.stop = True
        self.b_stop.config(state='disabled')

    def _pompa(self):
        try:
            while True:
                r, *a = self.q.get_nowait()
                if r == 'postep':
                    self.pasek['value'] = int(a[0] * 1000)
                    self.l_krok.config(text=f'{a[0] * 100:.0f}%  {a[1]}')
                elif r == 'log':
                    self._loguj(a[0])
                elif r == 'koniec':
                    ok, msg = a
                    self.b_start.config(state='normal')
                    self.b_stop.config(state='disabled')
                    self.l_stan.config(text=msg if ok else 'Nie udało się — szczegóły w okienku powyżej.',
                                       fg=C['ok'] if ok else C['bad'])
                    self._loguj(msg)
                    if self.po:
                        self.po(ok)
        except queue.Empty:
            pass
        if self.d.winfo_exists():
            self.d.after(100, self._pompa)

    def zamknij(self):
        if self.watek and self.watek.is_alive():
            if not messagebox.askyesno('Zasoby z gry', 'Przygotowanie trwa. Przerwać i zamknąć?', parent=self.d):
                return
            self.stop = True
        self.d.destroy()


if __name__ == '__main__':
    root = tk.Tk()
    root.withdraw()
    z = Zasoby(root)
    z.d.bind('<Destroy>', lambda e: root.destroy() if e.widget is z.d else None)
    root.mainloop()
