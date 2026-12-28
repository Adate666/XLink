"""Charte graphique, icônes dessinées, écran de démarrage et composants."""
import time
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from i18n import t

# couleurs de la marque ; chaque paire = (thème clair, thème sombre)
DARK_BG, DARK_PEACH, LIGHT = "#18120d", "#f4c196", "#f4f4f4"      # pour les images et le QR code
BG, PEACH = (LIGHT, DARK_BG), ("#8a4f1f", DARK_PEACH)
WHITE, BLACK = (DARK_BG, LIGHT), ("#ffffff", "#000000")            # texte et champs
CARD, CARD2 = ("#ffffff", "#231a13"), ("#ece4dd", "#2e231a")
HERO, HOVER = ("#f8dcc5", "#3a2a1d"), ("#f4c196", "#443224")
MUTED = ("#6f5b4c", "#b8a392")


def font(size=13, weight="normal"):
    return ctk.CTkFont(family="Segoe UI", size=size, weight=weight)


def icon(name, color=PEACH, size=22):
    """Icônes au trait, dessinées en 96 px puis réduites."""
    light, dark = color if isinstance(color, tuple) else (color, color)
    return ctk.CTkImage(light_image=_draw(name, light, size), dark_image=_draw(name, dark, size),
                        size=(size, size))


def _draw(name, color, size):
    im = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = dict(fill=color, width=7)

    def line(*pts):
        d.line(pts, joint="curve", **s)

    def box(x0, y0, x1, y1, r=10):
        d.rounded_rectangle([x0, y0, x1, y1], radius=r, outline=color, width=7)

    def ring(x0, y0, x1, y1):
        d.ellipse([x0, y0, x1, y1], outline=color, width=7)

    if name == "home":
        line((12, 46), (48, 14), (84, 46)); line((22, 40), (22, 82), (74, 82), (74, 40))
        line((40, 82), (40, 58), (56, 58), (56, 82))
    elif name == "devices":
        box(28, 8, 68, 88); line((42, 76), (54, 76))
    elif name == "note":
        box(18, 12, 78, 84); line((32, 34), (64, 34)); line((32, 50), (64, 50)); line((32, 66), (50, 66))
    elif name == "activity":
        ring(12, 12, 84, 84); line((48, 28), (48, 50), (64, 60))
    elif name == "settings":
        for y, x in ((24, 62), (48, 32), (72, 56)):
            line((12, y), (84, y)); d.ellipse([x - 10, y - 10, x + 10, y + 10], fill=color)
    elif name == "folder":
        line((12, 26), (38, 26), (48, 36), (84, 36), (84, 76), (12, 76), (12, 26))
    elif name == "add":
        ring(10, 10, 86, 86); line((48, 30), (48, 66)); line((30, 48), (66, 48))
    elif name == "open":
        line((42, 18), (18, 18), (18, 78), (78, 78), (78, 54)); line((56, 16), (80, 16), (80, 40))
        line((78, 18), (46, 50))
    elif name == "send":
        line((12, 46), (84, 14), (58, 82), (44, 56), (12, 46)); line((44, 56), (84, 14))
    elif name == "clipboard":
        box(20, 18, 76, 86); box(34, 8, 62, 28, 6); line((34, 50), (62, 50)); line((34, 66), (62, 66))
    elif name == "globe":
        ring(10, 10, 86, 86); d.ellipse([32, 10, 64, 86], outline=color, width=7); line((12, 48), (84, 48))
    elif name == "link":
        box(8, 34, 54, 62, 14); box(42, 34, 88, 62, 14)
    elif name == "chat":
        box(10, 16, 86, 68, 18); line((30, 68), (26, 86), (48, 68))
    elif name == "tools":
        for x in (14, 54):
            for y in (14, 54):
                box(x, y, x + 28, y + 28, 7)
    return im.resize((size * 3, size * 3), Image.LANCZOS)


class Card(ctk.CTkFrame):
    def __init__(self, parent, title="", color=CARD, **kw):
        super().__init__(parent, fg_color=color, corner_radius=22, **kw)
        self.grid_columnconfigure(0, weight=1)
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        if title:
            ctk.CTkLabel(self, text=t(title), font=font(14, "bold"), text_color=WHITE).grid(
                row=0, column=0, sticky="w", padx=20, pady=(16, 0))
        self.body.grid(row=1, column=0, sticky="nsew", padx=18, pady=16)


def pill(parent, text, command, primary=False, **kw):
    options = dict(corner_radius=18, height=36, font=font(13, "bold" if primary else "normal"),
                   fg_color=PEACH if primary else CARD2, hover_color=WHITE if primary else HOVER,
                   text_color=BG if primary else WHITE, text_color_disabled=MUTED)
    options.update(kw)
    return ctk.CTkButton(parent, text=t(text), command=command, **options)


def tile(parent, text, icon_name, command):
    """Grande tuile d'action rapide."""
    return ctk.CTkButton(parent, text=t(text), image=icon(icon_name, size=26), compound="top",
                         command=command, height=88, width=120, corner_radius=18, fg_color=CARD2,
                         hover_color=HOVER, text_color=WHITE, font=font(12))


def segmented(parent, choices, variable, command=None):
    """Sélecteur en pastilles ; choices = {valeur interne: libellé}."""
    choices = {value: t(label) for value, label in choices.items()}
    labels = {label: value for value, label in choices.items()}

    def pick(label):
        variable.set(labels[label])
        if command:
            command()

    seg = ctk.CTkSegmentedButton(parent, values=list(choices.values()), command=pick, height=34,
                                 corner_radius=17, font=font(12), fg_color=BLACK, unselected_color=BLACK,
                                 unselected_hover_color=HOVER, selected_color=HERO,
                                 selected_hover_color=HOVER, text_color=WHITE, text_color_disabled=MUTED)
    seg.set(choices.get(variable.get(), list(choices.values())[0]))
    return seg


def toast(root, message):
    """Notification discrète en bas à droite."""
    old = getattr(root, "_toast", None)
    if old is not None and old.winfo_exists():
        old.destroy()
    box = ctk.CTkFrame(root, fg_color=PEACH, corner_radius=16)
    ctk.CTkLabel(box, text=message, text_color=BG, font=font(13, "bold"), wraplength=360).pack(padx=18, pady=10)
    box.place(relx=1, rely=1, x=-18, y=-18, anchor="se")
    root._toast = box
    root.after(3500, lambda: box.winfo_exists() and box.destroy())


def splash(root, logo, done, duration=2.2):
    """Écran de bienvenue avec le logo, puis ouverture de la fenêtre. Un clic le passe."""
    scale = ctk.ScalingTracker.get_window_scaling(root)
    w, h = int(440 * scale), int(330 * scale)
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.geometry(f"{w}x{h}+{(win.winfo_screenwidth() - w) // 2}+{(win.winfo_screenheight() - h) // 2}")
    c = tk.Canvas(win, width=w, height=h, bg=DARK_BG, highlightthickness=1, highlightbackground=HERO[1])
    c.pack()
    n = int(112 * scale)
    win.logo = ImageTk.PhotoImage(logo.resize((n, n), Image.LANCZOS))
    c.create_image(w // 2, int(95 * scale), image=win.logo)
    hour = time.localtime().tm_hour
    hello = t("Bonsoir" if hour >= 18 or hour < 5 else "Bonjour")
    c.create_text(w // 2, int(188 * scale), text=t("{hello}, bienvenue sur XLink", hello=hello), fill=WHITE[1],
                  font=("Segoe UI", 17, "bold"))
    c.create_text(w // 2, int(220 * scale), text=t("Vos fichiers, partagés en un clic."), fill=MUTED[1],
                  font=("Segoe UI", 11))
    x0, x1, y = int(100 * scale), w - int(100 * scale), int(272 * scale)
    c.create_line(x0, y, x1, y, fill=CARD2[1], width=int(6 * scale), capstyle="round")
    bar = c.create_line(x0, y, x0 + 1, y, fill=DARK_PEACH, width=int(6 * scale), capstyle="round")
    start, closed = time.time(), []

    def close(_=None):
        if not closed:
            closed.append(True)
            win.destroy()
            done()

    def step():
        if closed:
            return
        p = min(1, (time.time() - start) / duration)
        c.coords(bar, x0, y, x0 + 1 + (x1 - x0 - 1) * (1 - (1 - p) ** 2), y)
        if p < 1:
            win.after(16, step)
        else:
            win.after(150, close)

    c.bind("<Button-1>", close)
    step()
