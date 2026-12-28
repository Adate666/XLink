"""XLink 10.2 - application. Lancer : python xlink.py"""
import csv, json, os, queue, re, secrets, shutil, socket, subprocess, sys, threading, time, urllib.request
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox
from urllib.parse import quote

import customtkinter as ctk
import qrcode
from PIL import Image, ImageDraw, ImageFont, ImageTk

import i18n
from i18n import t
from server import Share, free_path
from features import Features
import screen
from ui import (BG, PEACH, WHITE, BLACK, CARD, CARD2, HERO, HOVER, MUTED, DARK_BG, DARK_PEACH, LIGHT, Card, font, icon, pill,
                segmented, splash, tile, toast)

CF_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
APP_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "XLink")
SETTINGS = os.path.join(APP_DIR, "settings.json")
HISTORY = os.path.join(APP_DIR, "historique.csv")
BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
PAGES = (("home", "Accueil"), ("devices", "Appareils"), ("note", "Messages"),
         ("activity", "Activité"), ("tools", "Outils"), ("settings", "Réglages"))


def local_ips():
    """Adresses du PC, la plus probable en premier (utile avec un VPN ou VirtualBox)."""
    found = []
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))        # aucun paquet envoyé
        found.append(s.getsockname()[0])
    except OSError:
        pass
    finally:
        s.close()
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    ips = [ip for ip in dict.fromkeys(found) if not ip.startswith(("127.", "169.254."))]
    return ips or ["127.0.0.1"]


def new_password():
    return "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(10))


def human(n):
    english = i18n.current == "en"
    for unit in (("B", "KB", "MB", "GB") if english else ("o", "Ko", "Mo", "Go")):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit in ("o", "B") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} " + ("TB" if english else "To")


def keep_awake(active):
    """Empêche Windows de se mettre en veille pendant un partage."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if active else 0))


def exposes_home(folder):
    """Vrai si le dossier est un disque entier, le dossier personnel ou l'un de ses parents."""
    real, home = os.path.realpath(folder), os.path.realpath(os.path.expanduser("~"))
    if os.path.dirname(real) == real:
        return True
    try:
        return os.path.normcase(os.path.commonpath([real, home])) == os.path.normcase(real)
    except ValueError:          # autre disque
        return False


def make_poster(logo, url, password):
    def face(size, bold=False):
        for name in (("segoeuib.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf", "DejaVuSans.ttf")):
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                pass
        return ImageFont.load_default(size)

    page = Image.new("RGB", (1240, 1754), DARK_BG)          # format A4
    draw = ImageDraw.Draw(page)
    mark = logo.resize((220, 220), Image.LANCZOS)
    page.paste(mark, (510, 110), mark)
    data = url + ("/#k=" + quote(password, safe="") if password else "")
    code = qrcode.QRCode(box_size=20, border=2)
    code.add_data(data)
    qr = code.make_image(fill_color=DARK_BG, back_color=LIGHT).get_image().convert("RGB")
    page.paste(qr.resize((760, 760), Image.NEAREST), (240, 640))

    def center(text, y, size, color=LIGHT, bold=False):
        while size > 20 and draw.textlength(text, font=face(size, bold)) > 1140:
            size -= 2
        draw.text((620, y), text, font=face(size, bold), fill=color, anchor="ma")

    center("XLink", 360, 90, DARK_PEACH, True)
    center(t("Connectez-vous"), 480, 54, LIGHT, True)
    center(t("Scannez le QR code ou ouvrez l'adresse"), 560, 34)
    center(url, 1450, 46, DARK_PEACH, True)
    if password:
        center(t("Mot de passe : {pw}", pw=password), 1540, 42)
    return page


class App(Features):
    app_dir = APP_DIR
    human = staticmethod(human)
    exposes_home = staticmethod(exposes_home)
    MENU_KEYS = ((r"Software\Classes\Directory\shell\XLink", "%1"),
                 (r"Software\Classes\Directory\Background\shell\XLink", "%V"))

    def __init__(self, root):
        self.root = root
        self.share = self.tunnel = self.end = None
        self.events = queue.Queue()             # les threads parlent à l'interface par ici
        self.run_id, self.base_url, self.note_seen, self.last_refresh = 0, "", 0, 0
        self.device_sig, self.locked_widgets, self.lines = None, [], []
        self.received = []
        root.title("XLink")
        root.configure(fg_color=BG)
        scale = ctk.ScalingTracker.get_window_scaling(root)
        w = min(1120, int(root.winfo_screenwidth() / scale) - 40)
        h = min(760, int(root.winfo_screenheight() / scale) - 90)
        root.geometry(f"{w}x{h}")
        root.minsize(min(980, w), min(600, h))

        saved = self.load_settings()
        get = saved.get
        self.lang = tk.StringVar(value=get("lang") or i18n.system_language())
        i18n.set_language(self.lang.get())
        self.recent = [f for f in get("recent", []) if isinstance(f, str)][:6]
        self.folder = tk.StringVar(value=get("folder", ""))
        self.mode = tk.StringVar(value=get("mode", "local"))
        self.password = tk.StringVar(value=new_password())      # jamais enregistré
        self.access = tk.StringVar(value=get("access", "write"))
        self.approval = tk.BooleanVar(value=get("approval", False))
        self.auto = tk.BooleanVar(value=get("auto", True))
        self.welcome = tk.BooleanVar(value=get("welcome", True))
        self.port = tk.StringVar(value=get("port", "8000"))
        self.max_mb = tk.StringVar(value=get("max_mb", "2048"))
        self.minutes = tk.StringVar(value=get("minutes", "60"))
        self.data_cap = tk.StringVar(value=get("data_cap", "0"))
        self.url, self.ip = tk.StringVar(), tk.StringVar()

        self.init_features(saved)
        try:
            self.logo = Image.open(os.path.join(BASE, "logo.png")).convert("RGBA")
        except OSError:
            self.logo = Image.new("RGBA", (256, 256), DARK_PEACH)
        self.photo_icon = ImageTk.PhotoImage(self.logo)
        root.iconphoto(True, self.photo_icon)
        if sys.platform == "win32":             # sinon CustomTkinter impose sa propre icône
            try:
                root.iconbitmap(os.path.join(BASE, "icon.ico"))
                root.iconbitmap(default=os.path.join(BASE, "icon.ico"))
            except tk.TclError:
                pass

        root.grid_columnconfigure(1, weight=1)
        root.grid_rowconfigure(1, weight=1)
        self.build()
        for keys, action in ((("<Control-o>", "<Control-O>"), self.choose_if_stopped),
                             (("<Control-Return>",), self.toggle)):
            for key in keys:
                root.bind(key, lambda e, f=action: f())
        for i, (page, _) in enumerate(PAGES, start=1):
            root.bind(f"<Control-Key-{i}>", lambda e, p=page: self.show(p))

        if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]):    # lancé par clic droit
            self.folder.set(os.path.abspath(sys.argv[1]))
        self.folder.trace_add("write", lambda *a: self.folder_changed())
        self.enable_drop()
        self.update_state()
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.tick()

    def folder_changed(self):
        self.items = []
        self.update_state()

    def build(self):
        """Construit toute l'interface (aussi après un changement de langue)."""
        self.locked_widgets, self.device_sig, self.last_refresh = [], None, 0
        self.build_sidebar()
        self.build_header()
        self.pages = {}
        for key, _ in PAGES:
            self.pages[key] = ctk.CTkScrollableFrame(self.root, fg_color=BG, corner_radius=0,
                                                     scrollbar_button_color=CARD2,
                                                     scrollbar_button_hover_color=HOVER)
        self.build_home(self.pages["home"])
        self.build_devices(self.pages["devices"])
        self.build_note(self.pages["note"])
        self.build_activity(self.pages["activity"])
        self.build_tools(self.pages["tools"])
        self.build_settings(self.pages["settings"])
        self.show("home")
        self.update_state()

    def change_language(self):
        i18n.set_language(self.lang.get())
        text = self.note.get("1.0", "end-1c")
        for widget in self.root.winfo_children():
            widget.destroy()
        self.build()
        self.note.insert("1.0", text)
        self.render_history()
        self.render_received()
        self.chat_seen = -1
        self.lock(self.share is not None)
        if self.share:
            if len(self.ips.cget("values")) > 1 and self.mode.get() == "local":
                self.ips.configure(values=local_ips())
                self.ips.grid()
            self.draw_qr()
        self.show("settings")
        self.save_settings()

    def choose_if_stopped(self):
        if not self.share:
            self.choose()

    # ---------- structure : barre latérale et en-tête ----------
    def build_sidebar(self):
        bar = ctk.CTkFrame(self.root, width=104, fg_color=BG, corner_radius=0)
        bar.grid(row=0, column=0, rowspan=2, sticky="ns")
        ctk.CTkLabel(bar, text="", image=ctk.CTkImage(self.logo, size=(44, 44))).pack(pady=(14, 6), padx=26)
        self.nav = {}
        for key, label in PAGES:
            button = ctk.CTkButton(bar, text="", image=icon(key, WHITE, 24), width=70, height=36,
                                   corner_radius=18, fg_color="transparent", hover_color=CARD2,
                                   command=lambda k=key: self.show(k))
            button.pack(pady=(4, 0))
            text = ctk.CTkLabel(bar, text=t(label), font=font(12), text_color=MUTED, height=18)
            text.pack()
            self.nav[key] = (button, text)

    def build_header(self):
        head = ctk.CTkFrame(self.root, fg_color=BG, corner_radius=0)
        head.grid(row=0, column=1, sticky="ew", padx=(6, 24), pady=(18, 8))
        self.title = ctk.CTkLabel(head, text="", font=font(24, "bold"), text_color=WHITE)
        self.title.pack(side="left")
        self.status = ctk.CTkLabel(head, text=t("○ Hors ligne"), font=font(13, "bold"), fg_color=CARD2,
                                   corner_radius=18, height=36, text_color=MUTED)
        self.status.pack(side="right", ipadx=14)

    def show(self, key):
        for k, page in self.pages.items():
            page.grid_forget()
            button, text = self.nav[k]
            selected = k == key
            button.configure(fg_color=HERO if selected else "transparent")
            text.configure(text_color=WHITE if selected else MUTED)
        self.pages[key].grid(row=1, column=1, sticky="nsew", padx=(0, 8), pady=(0, 8))
        self.page = key
        self.title.configure(text=t(dict(PAGES)[key]))

    def locked(self, widget):
        """Réglage non modifiable pendant le partage."""
        self.locked_widgets.append(widget)
        return widget

    def caption(self, parent, text):
        return ctk.CTkLabel(parent, text=text, font=font(12), text_color=MUTED, height=18)

    def switch(self, parent, text, variable, command=None):
        return ctk.CTkSwitch(parent, text=text, variable=variable, command=command, font=font(13),
                             text_color=WHITE, progress_color=PEACH, fg_color=BLACK,
                             button_color=WHITE, button_hover_color=PEACH)

    def entry(self, parent, variable, **kw):
        return ctk.CTkEntry(parent, textvariable=variable, height=36, corner_radius=18, fg_color=BLACK,
                            border_color=HERO, text_color=WHITE, font=font(13), **kw)

    # ---------- pages ----------
    def build_home(self, page):
        page.grid_columnconfigure(0, weight=3)
        page.grid_columnconfigure(1, weight=2)
        left = ctk.CTkFrame(page, fg_color="transparent")
        right = ctk.CTkFrame(page, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        right.grid(row=0, column=1, sticky="nsew", padx=(7, 6))
        left.grid_columnconfigure(0, weight=1)
        right.grid_columnconfigure(0, weight=1)

        hero = Card(left, color=HERO)
        hero.grid(row=0, column=0, sticky="ew")
        body = hero.body
        body.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(body, text="", image=icon("folder", PEACH, 54)).grid(row=0, column=0, rowspan=2, padx=(4, 16))
        self.folder_name = ctk.CTkLabel(body, text="", font=font(20, "bold"), text_color=WHITE, anchor="w")
        self.folder_name.grid(row=0, column=1, sticky="ew")
        self.folder_info = ctk.CTkLabel(body, text="", font=font(12), text_color=MUTED, anchor="w")
        self.folder_info.grid(row=1, column=1, sticky="ew")
        self.button = pill(body, "", self.toggle, primary=True, width=170, height=44)
        self.button.grid(row=0, column=2, rowspan=2, padx=(10, 0))
        self.combo = ctk.CTkComboBox(body, variable=self.folder, values=self.recent or [""], height=36,
                                     corner_radius=18, fg_color=BLACK, border_color=HERO, button_color=HERO,
                                     button_hover_color=HOVER, dropdown_fg_color=BLACK,
                                     dropdown_text_color=WHITE, dropdown_hover_color=HOVER,
                                     text_color=WHITE, font=font(13))
        self.combo.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(14, 0))
        self.locked(self.combo)
        self.locked(pill(body, t("Choisir un dossier"), self.choose, width=170)).grid(row=2, column=2, padx=(10, 0), pady=(14, 0))

        quick = Card(left, t("Actions rapides"))
        quick.grid(row=1, column=0, sticky="ew", pady=14)
        actions = ((t("Ajouter des fichiers"), "add", self.add_files), (t("Ouvrir le dossier"), "open", self.open_folder),
                   (t("Presse-papiers → Notes"), "clipboard", self.send_clipboard),
                   (t("Copier le lien"), "link", lambda: self.copy(self.url.get(), t("Lien copié"))),
                   (t("Copier l'invitation"), "send", self.invite), (t("Voir comme visiteur"), "globe", self.preview),
                   (t("Partager des fichiers"), "note", self.share_files), (t("Annuler la sélection"), "folder", self.clear_selection),
                   (t("Envoyer à tous"), "send", lambda: self.send_to(None)))
        for i, (text, name, command) in enumerate(actions):
            quick.body.grid_columnconfigure(i % 3, weight=1, uniform="tiles")
            tile(quick.body, text, name, command).grid(row=i // 3, column=i % 3, sticky="ew", padx=4, pady=4)

        options = Card(left, t("Options du partage"))
        options.grid(row=2, column=0, sticky="ew")
        o = options.body
        o.grid_columnconfigure(0, weight=1)
        self.caption(o, t("Portée")).grid(row=0, column=0, sticky="w")
        self.locked(segmented(o, {"local": t("Wi-Fi local"), "internet": t("Internet")}, self.mode)).grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=(2, 10))
        self.caption(o, t("Les visiteurs peuvent")).grid(row=2, column=0, sticky="w")
        segmented(o, {"read": t("Voir"), "write": t("Voir et envoyer"), "drop": t("Déposer seulement")},
                  self.access, self.set_access).grid(row=3, column=0, columnspan=2, sticky="ew", pady=(2, 10))
        self.caption(o, t("Mot de passe")).grid(row=4, column=0, sticky="w")
        self.locked(self.entry(o, self.password)).grid(row=5, column=0, sticky="ew", pady=(2, 10))
        self.locked(pill(o, t("Nouveau"), lambda: self.password.set(new_password()), width=100)).grid(
            row=5, column=1, padx=(8, 0), pady=(2, 10))
        self.switch(o, t("Valider chaque nouvel appareil"), self.approval, self.set_approval).grid(
            row=6, column=0, columnspan=2, sticky="w")

        self.build_profiles(left)
        qr = Card(right, t("Scanner pour se connecter"))
        qr.grid(row=0, column=0, sticky="ew")
        qr.body.grid_columnconfigure(0, weight=1)
        self.qr = ctk.CTkLabel(qr.body, text=t("Démarrez le partage\npour afficher le QR code"), width=250,
                               height=250, fg_color=BLACK, corner_radius=18, text_color=MUTED, font=font(13))
        self.qr.grid(row=0, column=0)
        self.entry(qr.body, self.url, justify="center", state="readonly").grid(row=1, column=0, sticky="ew", pady=(10, 0))
        self.ips = ctk.CTkOptionMenu(qr.body, variable=self.ip, values=[""], command=self.pick_ip,
                                     fg_color=CARD2, button_color=HERO, button_hover_color=HOVER,
                                     text_color=WHITE, corner_radius=16, dropdown_fg_color=BLACK)
        self.ips.grid(row=2, column=0, pady=(8, 0))
        self.ips.grid_remove()
        pill(qr.body, t("Exporter l'affiche"), self.poster).grid(row=3, column=0, sticky="ew", pady=(10, 0))

        stats = Card(right, t("En direct"))
        stats.grid(row=1, column=0, sticky="ew", pady=14)
        self.stat = {}
        for i, (key, text) in enumerate((("online", t("Connectés")), ("in", t("Reçus")), ("out", t("Envoyés")))):
            stats.body.grid_columnconfigure(i, weight=1, uniform="stats")
            value = ctk.CTkLabel(stats.body, text="0", font=font(22, "bold"), text_color=PEACH)
            value.grid(row=0, column=i)
            self.caption(stats.body, text).grid(row=1, column=i)
            self.stat[key] = value

        recent = Card(right, t("Activité récente"))
        recent.grid(row=2, column=0, sticky="ew")
        recent.body.grid_columnconfigure(0, weight=1)
        self.latest = ctk.CTkLabel(recent.body, text=t("Rien pour le moment."), font=font(12), text_color=MUTED,
                                   justify="left", anchor="w", wraplength=300)
        self.latest.grid(row=0, column=0, sticky="ew")

    def build_devices(self, page):
        page.grid_columnconfigure(0, weight=1)
        top = Card(page)
        top.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        top.body.grid_columnconfigure(0, weight=1)
        self.switch(top.body, t("Valider chaque nouvel appareil avant de lui donner accès"),
                    self.approval, self.set_approval).grid(row=0, column=0, sticky="w")
        pill(top.body, t("Déconnecter tous"), self.kick, width=160).grid(row=0, column=1)
        self.device_list = ctk.CTkFrame(page, fg_color="transparent")
        self.device_list.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=12)
        self.device_list.grid_columnconfigure(0, weight=1)

    def textbox(self, parent, height):
        return ctk.CTkTextbox(parent, height=height, corner_radius=16, fg_color=BLACK, text_color=WHITE,
                              font=font(13), border_width=1, border_color=HERO, wrap="word")

    def build_note(self, page):
        page.grid_columnconfigure(0, weight=1)
        card = Card(page, t("Texte partagé entre le PC et les visiteurs"))
        card.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        card.body.grid_columnconfigure(0, weight=1)
        self.note = self.textbox(card.body, 340)
        self.note.grid(row=0, column=0, columnspan=3, sticky="ew")
        pill(card.body, t("Publier"), self.publish, primary=True, width=140).grid(row=1, column=0, sticky="e", pady=(12, 0))
        pill(card.body, t("Copier"), lambda: self.copy(self.note.get("1.0", "end-1c"), t("Texte copié")),
             width=110).grid(row=1, column=1, padx=8, pady=(12, 0))
        pill(card.body, t("Effacer"), self.clear_note, width=110).grid(row=1, column=2, pady=(12, 0))
        self.build_chat(page)

    def build_activity(self, page):
        page.grid_columnconfigure(0, weight=1)
        self.build_transfers(page)
        self.build_followup(page)
        card = Card(page, t("Historique de cette session"))
        card.grid(row=1, column=0, sticky="ew", padx=(0, 6))
        card.body.grid_columnconfigure(0, weight=1)
        self.journal = self.textbox(card.body, 400)
        self.journal.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.journal.configure(state="disabled")
        pill(card.body, t("Exporter l'historique (CSV)"), self.export, width=230).grid(row=1, column=0, sticky="e", pady=(12, 0))
        pill(card.body, t("Effacer"), self.clear_history, width=110).grid(row=1, column=1, padx=(8, 0), pady=(12, 0))
        files = Card(page, t("Fichiers reçus"))
        files.grid(row=2, column=0, sticky="ew", padx=(0, 6), pady=14)
        files.body.grid_columnconfigure(0, weight=1)
        self.received_box = ctk.CTkFrame(files.body, fg_color="transparent")
        self.received_box.grid(row=0, column=0, sticky="ew")
        self.received_box.grid_columnconfigure(0, weight=1)
        self.render_received()

    def render_received(self):
        for widget in self.received_box.winfo_children():
            widget.destroy()
        if not self.received:
            self.caption(self.received_box, t("Aucun fichier reçu pour le moment.")).grid(row=0, column=0, sticky="w")
        for i, path in enumerate(self.received[:15]):
            ctk.CTkLabel(self.received_box, text=os.path.basename(path)[:70], font=font(13), text_color=WHITE,
                         anchor="w").grid(row=i, column=0, sticky="ew", pady=2)
            pill(self.received_box, t("Montrer"), lambda p=path: self.reveal(p), width=100).grid(row=i, column=1)

    def reveal(self, path):
        """Montre le fichier dans son dossier, sans jamais l'exécuter."""
        if sys.platform == "win32" and os.path.exists(path):
            subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
        elif os.path.isdir(os.path.dirname(path)):
            subprocess.Popen(["xdg-open", os.path.dirname(path)])

    def poster(self):
        """Affiche PNG à imprimer ou projeter : logo, QR code, adresse."""
        if not self.share or not self.url.get():
            return toast(self.root, t("Démarrez d'abord le partage"))
        pw = self.share.password
        if pw and not messagebox.askyesno("XLink", t("Inclure le mot de passe sur l'affiche ?\nQuiconque la voit pourra entrer.")):
            pw = ""
        target = filedialog.asksaveasfilename(defaultextension=".png", initialfile="affiche_xlink.png",
                                              filetypes=[("PNG", "*.png")])
        if not target:
            return
        try:
            make_poster(self.logo, self.base_url, pw).save(target)
            toast(self.root, t("Affiche enregistrée"))
        except OSError as e:
            messagebox.showerror("XLink", t("Export impossible : {e}", e=e))

    def build_settings(self, page):
        page.grid_columnconfigure(0, weight=1)
        card = Card(page, t("Limites et réseau"))
        card.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        card.body.grid_columnconfigure(0, weight=1)
        for r, (text, var) in enumerate(((t("Taille maximale par fichier (Mo)"), self.max_mb),
                                         (t("Arrêt automatique (minutes, 0 = jamais)"), self.minutes),
                                         (t("Port"), self.port),
                                         (t("Plafond de données en mode Internet (Mo, 0 = aucun)"), self.data_cap))):
            ctk.CTkLabel(card.body, text=text, font=font(13), text_color=WHITE).grid(row=r, column=0, sticky="w")
            self.locked(self.entry(card.body, var, width=110, justify="center")).grid(row=r, column=1, pady=4)
        app = Card(page, t("Application"))
        app.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=14)
        self.caption(app.body, t("Langue")).pack(anchor="w")
        segmented(app.body, i18n.LANGUAGES, self.lang,
                  lambda: self.root.after(50, self.change_language)).pack(anchor="w", pady=(2, 10))
        self.switch(app.body, t("Connexion automatique par QR code"), self.auto, self.draw_qr).pack(anchor="w", pady=4)
        self.switch(app.body, t("Écran de bienvenue au démarrage"), self.welcome).pack(anchor="w", pady=4)
        self.switch(app.body, t("Réduire près de l'horloge à la fermeture pendant un partage"), self.to_tray).pack(anchor="w", pady=4)
        self.switch(app.body, t("Analyser les fichiers reçus avec Windows Defender"), self.defender).pack(anchor="w", pady=4)
        self.locked(self.switch(app.body, t("Classer les fichiers reçus par expéditeur"), self.by_sender)).pack(anchor="w", pady=4)
        self.caption(app.body, t("Thème")).pack(anchor="w", pady=(8, 0))
        segmented(app.body, {"dark": "Sombre", "light": "Clair"}, self.theme, self.set_theme).pack(anchor="w", pady=(2, 4))
        self.build_identity(page)
        if sys.platform == "win32" and getattr(sys, "frozen", False):
            self.menu_button = pill(app.body, "", self.toggle_menu, width=320)
            self.menu_button.pack(anchor="w", pady=(10, 0))
            self.menu_label()
        self.caption(app.body, t("Raccourcis : Ctrl+O dossier · Ctrl+Entrée démarrer/arrêter · Ctrl+1 à 6 pages")).pack(
            anchor="w", pady=(10, 0))

    # ---------- affichage de l'état ----------
    def update_state(self):
        folder, online = self.folder.get().strip(), self.share is not None
        name = os.path.basename(os.path.normpath(folder)) if folder else t("Aucun dossier choisi")
        if self.items:
            name = t("{n} élément(s) choisi(s)", n=len(self.items))
        self.folder_name.configure(text=name if len(name) <= 24 else name[:23] + "…")
        self.folder_info.configure(text=t("Partage en cours") if online else
                                   t("Prêt à partager") if os.path.isdir(folder) or self.items else t("Choisissez un dossier dédié"))
        self.button.configure(text=t("■  Arrêter") if online else t("▶  Démarrer"),
                              fg_color=WHITE if online else PEACH)

    def lock(self, locked):
        for widget in self.locked_widgets:
            widget.configure(state="disabled" if locked else "normal")

    # ---------- réglages et historique ----------
    def load_settings(self):
        try:
            with open(SETTINGS, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_settings(self):
        data = {k: getattr(self, k).get() for k in
                ("lang", "folder", "mode", "access", "approval", "auto", "welcome", "port", "max_mb", "minutes", "data_cap")}
        data["recent"] = self.recent
        data.update(self.feature_settings())
        try:
            os.makedirs(APP_DIR, exist_ok=True)
            with open(SETTINGS, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except OSError:
            pass

    def record(self, text):
        line = time.strftime("%H:%M  ") + text
        self.lines = [line] + self.lines[:499]
        self.render_history()
        if text[:1] in "=+-@":                   # pas de formule dans Excel
            text = "'" + text
        try:
            os.makedirs(APP_DIR, exist_ok=True)
            with open(HISTORY, "a", newline="", encoding="utf-8-sig" if not os.path.exists(HISTORY) else "utf-8") as f:
                csv.writer(f, delimiter=";").writerow([time.strftime("%Y-%m-%d %H:%M:%S"), text])
        except OSError:
            pass

    def render_history(self):
        self.journal.configure(state="normal")
        self.journal.delete("1.0", "end")
        self.journal.insert("1.0", "\n".join(self.lines))
        self.journal.configure(state="disabled")
        self.latest.configure(text="\n".join(self.lines[:5]) or t("Rien pour le moment."))

    def export(self):
        if not os.path.isfile(HISTORY):
            return messagebox.showinfo("XLink", t("L'historique est vide."))
        target = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="historique_xlink.csv",
                                              filetypes=[("CSV", "*.csv")])
        if target:
            try:
                shutil.copyfile(HISTORY, target)
                toast(self.root, t("Historique exporté"))
            except OSError as e:
                messagebox.showerror("XLink", t("Export impossible : {e}", e=e))

    def clear_history(self):
        if messagebox.askyesno("XLink", t("Effacer tout l'historique ?")):
            try:
                os.remove(HISTORY)
            except OSError:
                pass
            self.lines = []
            self.journal.configure(state="normal")
            self.journal.delete("1.0", "end")
            self.journal.configure(state="disabled")
            self.latest.configure(text=t("Rien pour le moment."))

    # ---------- actions ----------
    def log(self, text):
        self.events.put(("log", self.run_id, text))

    def choose(self):
        d = filedialog.askdirectory()
        if d:
            self.folder.set(d)

    def open_folder(self):
        d = self.share.inbox if self.share else self.folder.get()
        if not os.path.isdir(d):
            return toast(self.root, t("Choisissez d'abord un dossier"))
        if hasattr(os, "startfile"):
            os.startfile(os.path.realpath(d))
        else:
            subprocess.Popen(["xdg-open", d])

    def add_files(self):
        folder = self.share.inbox if self.share else self.folder.get()
        if not os.path.isdir(folder):
            return toast(self.root, t("Choisissez d'abord un dossier"))
        files = filedialog.askopenfilenames()
        if files:
            threading.Thread(target=self.copy_files, args=(files, folder), daemon=True).start()

    def copy_files(self, files, folder):
        for source in files:
            temp = os.path.join(folder, f".xlink-{secrets.token_hex(8)}.part")
            try:
                if os.path.isdir(source):
                    if os.path.realpath(folder).startswith(os.path.realpath(source) + os.sep):
                        continue
                    shutil.copytree(source, free_path(folder, os.path.basename(source)))
                else:
                    shutil.copyfile(source, temp)
                    os.rename(temp, free_path(folder, os.path.basename(source)))
                self.events.put(("note", None, t("Ajouté au partage : {name}", name=os.path.basename(source))))
            except OSError as e:
                if os.path.exists(temp):
                    os.remove(temp)
                self.events.put(("note", None, t("Copie impossible : {name} ({e})", name=os.path.basename(source), e=e.strerror)))

    def copy(self, text, message=t("Copié")):
        if not text:
            return toast(self.root, t("Rien à copier : démarrez d'abord le partage"))
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        toast(self.root, message)

    def invite(self):
        url, pw = self.url.get(), self.share.password if self.share else ""
        self.copy(url and t("Accède à mes fichiers : {url}", url=url) + ("\n" + t("Mot de passe : {pw}", pw=pw) if pw else ""),
                  t("Invitation copiée"))

    def preview(self):
        if not self.share or not self.url.get():
            return toast(self.root, t("Démarrez d'abord le partage"))
        url = self.url.get()
        if self.share.password:
            url += "/#k=" + quote(self.share.password, safe="")
        webbrowser.open(url)

    def send_clipboard(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            return toast(self.root, t("Le presse-papiers ne contient pas de texte"))
        self.note.delete("1.0", "end")
        self.note.insert("1.0", text)
        if self.share:
            self.publish()
        else:
            toast(self.root, t("Texte placé dans Notes"))

    def publish(self):
        if not self.share:
            return toast(self.root, t("Le texte sera publié au démarrage du partage"))
        self.share.set_note(self.note.get("1.0", "end-1c"))
        self.note_seen = self.share.note_version
        self.record(t("Bloc-notes publié"))
        toast(self.root, t("Texte publié"))

    def clear_note(self):
        self.note.delete("1.0", "end")
        if self.share:
            self.publish()

    def act(self, method, token):
        if self.share:
            getattr(self.share, method)(token)
            self.last_refresh = 0

    def kick(self):
        if not self.share:
            return toast(self.root, t("Aucun partage en cours"))
        pw = new_password() if self.share.password else ""
        self.share.disconnect_all(pw)
        if pw:
            self.password.set(pw)
        self.draw_qr()
        self.record(t("Tous les visiteurs sont déconnectés") + (" (nouveau mot de passe)" if pw else ""))
        toast(self.root, t("Visiteurs déconnectés"))

    def set_access(self):
        if self.share:
            self.share.access = self.access.get()

    def set_approval(self):
        if self.share:
            self.share.set_approval(self.approval.get())

    def pick_ip(self, ip):
        self.show_url(f"http://{ip}:{self.live_port}")

    # ---------- menu clic droit de Windows ----------
    def menu_installed(self):
        import winreg
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.MENU_KEYS[0][0]))
            return True
        except OSError:
            return False

    def menu_label(self):
        self.menu_button.configure(text=t("Retirer du clic droit") if self.menu_installed()
                                else t("Ajouter « Partager avec XLink » au clic droit"))

    def toggle_menu(self):
        import winreg
        try:
            installed = self.menu_installed()
            for key, arg in self.MENU_KEYS:
                if installed:
                    for k in (key + r"\command", key):
                        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, k)
                else:
                    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
                        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, t("Partager avec XLink"))
                        winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, sys.executable)
                    winreg.SetValue(winreg.HKEY_CURRENT_USER, key + r"\command", winreg.REG_SZ,
                                    f'"{sys.executable}" "{arg}"')
        except OSError as e:
            messagebox.showerror("XLink", t("Modification impossible : {e}", e=e))
        self.menu_label()

    # ---------- démarrage et arrêt ----------
    def toggle(self):
        self.stop() if self.share else self.start()

    def start(self):
        folder, internet = self.folder.get().strip(), self.mode.get() == "internet"
        password = self.password.get()
        try:
            port, max_mb, minutes = int(self.port.get()), int(self.max_mb.get()), int(self.minutes.get())
            cap = int(self.data_cap.get())
            assert 1024 <= port <= 65526 and max_mb > 0 and minutes >= 0 and cap >= 0
        except (ValueError, AssertionError):
            return messagebox.showerror("XLink", t("Réglages : port (1024-65526), taille, durée ou plafond invalide."))
        items = [p for p in self.items if os.path.exists(p)]
        if not items and (not folder or not os.path.isdir(folder)):
            return toast(self.root, t("Choisissez d'abord un dossier"))
        if any(exposes_home(p) for p in ([p for p in items if os.path.isdir(p)] if items else [folder])):
            return messagebox.showerror("XLink", t("Trop risqué : choisissez un dossier dédié, pas un disque ni votre dossier personnel."))
        if internet and len(password) < 8:
            return messagebox.showerror("XLink", t("Mode Internet : mot de passe de 8 caractères minimum."))
        if not password and not messagebox.askyesno("XLink", t("Sans mot de passe, tout le Wi-Fi aura accès. Continuer ?")):
            return
        exe = self.find_cloudflared() if internet else None
        if internet and not exe and not messagebox.askyesno(
                "XLink", t("Le mode Internet nécessite cloudflared (outil officiel Cloudflare).\nLe télécharger maintenant depuis GitHub ?")):
            return
        inbox = None
        if items:
            try:
                inbox = self.inbox_folder()
                os.makedirs(inbox, exist_ok=True)
            except OSError as e:
                return messagebox.showerror("XLink", t("Modification impossible : {e}", e=e))
        self.run_id += 1
        run = self.run_id
        share = Share(None if items else folder, password, self.access.get(), max_mb, internet, self.log,
                      items=items, inbox=inbox, sort_by_sender=self.by_sender.get(),
                      on_chat=lambda who, text, token: token and self.events.put(("chat", run, f"{who} : {text}")),
                      on_file=lambda path: self.events.put(("file", run, path)),
                      approval=self.approval.get(),
                      on_pending=lambda: self.events.put(("pending", run, None)))
        try:
            port = share.start(port)
        except OSError:
            return messagebox.showerror("XLink", t("Ports occupés. Changez le port dans Réglages."))
        self.share, self.live_port, self.note_seen = share, port, 0
        self.chat_seen = -1
        self.apply_owner()
        self.cap = cap * 1024 * 1024 if internet else 0
        self.retries, self.connected = 0, False
        keep_awake(True)
        self.record(t("Partage démarré ({mode})", mode=t("Internet" if internet else "Wi-Fi local")))
        text = self.note.get("1.0", "end-1c")
        if text:
            share.set_note(text)
            self.note_seen = share.note_version
        self.save_settings()
        self.end = time.time() + minutes * 60 if minutes else None
        share.ends = self.end
        if not items:
            self.recent = [folder] + [f for f in self.recent if f != folder][:5]
        self.combo.configure(values=self.recent)
        self.lock(True)
        self.update_state()
        self.save_settings()
        if internet:
            self.status.configure(text=t("◌ Création du lien Internet…"), text_color=PEACH)
            self.qr.configure(text=t("Création du lien…"))
            threading.Thread(target=self.run_tunnel, args=(run, exe, port), daemon=True).start()
        else:
            found = local_ips()
            self.ips.configure(values=found)
            self.ip.set(found[0])
            if len(found) > 1:
                self.ips.grid()
            self.show_url(f"http://{found[0]}:{port}")

    def find_cloudflared(self):
        for p in (os.path.join(APP_DIR, "cloudflared.exe"),
                  os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "cloudflared.exe")):
            if os.path.isfile(p):
                return p
        return None

    def run_tunnel(self, run_id, exe, port):
        try:
            if not exe:
                self.log(t("Téléchargement de cloudflared…"))
                os.makedirs(APP_DIR, exist_ok=True)
                exe = os.path.join(APP_DIR, "cloudflared.exe")
                urllib.request.urlretrieve(CF_URL, exe + ".tmp")
                os.replace(exe + ".tmp", exe)
            if run_id != self.run_id:
                return
            proc = subprocess.Popen(
                [exe, "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                text=True, errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.tunnel = proc
            if run_id != self.run_id:              # arrêt demandé entre-temps
                proc.kill()
            found = False
            for line in proc.stdout:               # on vide la sortie jusqu'à la fin
                m = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", line)
                if m and not found:
                    found = True
                    self.events.put(("url", run_id, m.group()))
            self.events.put(("fail", run_id, t("Le tunnel s'est fermé. Vérifiez votre connexion Internet.")))
        except Exception as e:
            self.events.put(("fail", run_id, t("Mode Internet impossible : {e}", e=e)))

    def reconnect(self):
        """Le tunnel est tombé : on en ouvre un autre (l'adresse change)."""
        self.retries += 1
        self.base_url = ""
        self.url.set("")
        self.set_qr(None, t("Reconnexion…"))
        self.status.configure(text=t("◌ Reconnexion Internet…"), text_color=PEACH)
        self.record(t("Lien Internet perdu, nouvel essai {n}/3 (l'adresse va changer)", n=self.retries))
        run, exe, port = self.run_id, self.find_cloudflared(), self.live_port

        def retry():
            if run == self.run_id:
                threading.Thread(target=self.run_tunnel, args=(run, exe, port), daemon=True).start()

        self.root.after(5000 * self.retries, retry)

    def show_url(self, url):
        self.base_url = url
        self.url.set(url)
        self.draw_qr()

    def set_qr(self, image, text=""):
        # CustomTkinter ne sait pas retirer une image : on en met une transparente
        blank = image is None
        image = image or Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        self.qr_image = ctk.CTkImage(image, size=(1, 1) if blank else (226, 226))
        self.qr.configure(image=self.qr_image, text=text)

    def draw_qr(self):
        if not self.share or not self.base_url:
            return
        data = self.base_url
        if self.auto.get() and self.share.password:
            data += "/#k=" + quote(self.share.password, safe="")
        code = qrcode.QRCode(box_size=12, border=2)
        code.add_data(data)
        self.set_qr(code.make_image(fill_color=DARK_BG, back_color=LIGHT).get_image().convert("RGBA"))

    def stop(self):
        self.run_id += 1
        self.stop_control()
        self.show_screen.set(False)
        if self.tunnel:
            self.tunnel.kill()
            self.tunnel = None
        if self.share:
            self.share.stop()
            self.share = None
            self.record(t("Partage arrêté"))
            keep_awake(False)
        self.refresh_transfers()
        self.end, self.base_url, self.device_sig = None, "", None
        self.lock(False)
        self.url.set("")
        self.ips.grid_remove()
        self.set_qr(None, t("Démarrez le partage\npour afficher le QR code"))
        for widget in self.device_list.winfo_children():
            widget.destroy()
        self.nav["devices"][1].configure(text=t("Appareils"))
        self.stat["online"].configure(text="0")
        self.status.configure(text=t("○ Hors ligne"), text_color=MUTED)
        self.update_state()

    def refresh_devices(self):
        """Une carte par appareil ; reconstruite seulement si quelque chose change."""
        now, rows = time.time(), []
        for token, d in self.share.devices():
            idle = int(now - d["last"])
            seen = t("en ligne") if idle < 15 else t("inactif depuis {n} min", n=idle // 60) if idle >= 60 else t("inactif")
            label = f"{d['avatar']} {d['pseudo']} · {d['name']}" if d["pseudo"] else d["name"]
            rows.append((token, label, d["ip"], d["ok"], seen, d["rights"]))
        waiting = sum(not r[3] for r in rows)
        self.nav["devices"][1].configure(text=t("Appareils ({n})", n=waiting) if waiting else t("Appareils"))
        blocked = sorted(self.share.blocked.items())
        if (rows, blocked) == self.device_sig:
            return
        self.device_sig = (rows, blocked)
        for widget in self.device_list.winfo_children():
            widget.destroy()
        if not rows and not blocked:
            ctk.CTkLabel(self.device_list, text=t("Aucun appareil connecté pour le moment."),
                         font=font(13), text_color=MUTED).grid(pady=30)
        for i, (token, name, ip, ok, seen, _) in enumerate(sorted(rows, key=lambda r: r[3])):
            card = Card(self.device_list, color=CARD if ok else HERO)
            card.grid(row=i, column=0, sticky="ew", pady=4)
            b = card.body
            b.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(b, text="", image=icon("devices", PEACH, 30)).grid(row=0, column=0, rowspan=2, padx=(0, 14))
            ctk.CTkLabel(b, text=name, font=font(15, "bold"), text_color=WHITE, anchor="w").grid(row=0, column=1, sticky="w")
            self.caption(b, f"{ip} · " + (seen if ok else t("attend votre accord"))).grid(row=1, column=1, sticky="w")
            if not ok:
                pill(b, t("Accepter"), lambda t=token: self.act("approve", t), primary=True, width=110).grid(
                    row=0, column=2, rowspan=2, padx=(0, 8))
            pill(b, t("Bloquer") if ok else t("Refuser"), lambda t=token: self.act("block", t), width=100).grid(
                row=0, column=3, rowspan=2)
            if ok:
                self.device_actions(b, token)
        for i, (ip, name) in enumerate(blocked, start=len(rows)):
            card = Card(self.device_list, color=CARD)
            card.grid(row=i, column=0, sticky="ew", pady=4)
            b = card.body
            b.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(b, text="", image=icon("devices", MUTED, 30)).grid(row=0, column=0, rowspan=2, padx=(0, 14))
            ctk.CTkLabel(b, text=name, font=font(15, "bold"), text_color=MUTED, anchor="w").grid(row=0, column=1, sticky="w")
            self.caption(b, f"{ip} · " + t("Bloqué")).grid(row=1, column=1, sticky="w")
            pill(b, t("Autoriser de nouveau"), lambda a=ip: self.act("unblock", a), primary=True, width=190).grid(
                row=0, column=2, rowspan=2)

    def tick(self):
        while not self.events.empty():
            kind, run_id, data = self.events.get()
            if kind == "note":                     # indépendant du partage en cours
                self.record(data)
                toast(self.root, data)
            elif kind == "tray":
                if data == "stop":
                    self.stop()
                else:
                    self.restore()
                    if data == "quit":
                        return self.close(force_quit=True)
            elif kind == "update":
                self.show_update(*data)
            elif run_id != self.run_id:
                continue
            elif kind == "log":
                self.record(data)
            elif kind == "file":
                self.root.bell()                   # signal sonore : fichier reçu
                self.received = [data] + self.received[:99]
                self.render_received()
                toast(self.root, t("Nouveau fichier reçu"))
                self.notify(t("Nouveau fichier reçu"))
                self.scan(data)
            elif kind == "chat":
                self.root.bell()
                self.notify(data[:200])
                if getattr(self, "page", "") != "note":
                    toast(self.root, data[:120])
            elif kind == "pending":                # un appareil attend une réponse
                self.root.bell()
                self.restore()
                self.show("devices")
                toast(self.root, t("Un appareil demande l'accès"))
                self.last_refresh = 0
            elif kind == "url":
                self.connected = True
                self.root.bell()
                self.show_url(data)
                self.record(t("Lien Internet prêt (patientez quelques secondes)"))
            elif kind == "fail" and self.connected and self.retries < 3:
                self.reconnect()
            elif kind == "fail":
                self.stop()
                messagebox.showerror("XLink", data)
        left = int(self.end - time.time()) if self.end else None
        used = self.share.stats["octets_recus"] + self.share.stats["octets_envoyes"] if self.share else 0
        if self.share and self.cap and used >= self.cap:
            self.stop()
            self.record(t("Plafond de données atteint : partage arrêté"))
            toast(self.root, t("Plafond de données atteint : partage arrêté"))
        elif left is not None and left <= 0:
            self.stop()
            toast(self.root, t("Partage arrêté automatiquement"))
        elif self.share:
            if self.share.note_version != self.note_seen:
                self.note_seen = self.share.note_version
                self.note.delete("1.0", "end")
                self.note.insert("1.0", self.share.note)
            if time.time() - self.last_refresh > 1:
                self.last_refresh = time.time()
                self.refresh_devices()
                self.refresh_followup()
                self.refresh_recipients()
                if self.share.control and time.time() > self.share.control_until:
                    self.stop_control()
                st = self.share.stats
                self.stat["online"].configure(text=str(self.share.active()))
                self.stat["in"].configure(text=human(st["octets_recus"]))
                self.stat["out"].configure(text=human(st["octets_envoyes"]))
                if self.base_url:
                    timer = f" · {left // 60:02d}:{left % 60:02d}" if left is not None else ""
                    self.status.configure(text=t("● En ligne{timer}", timer=timer), text_color=PEACH)
        if self.share:
            self.refresh_transfers()
            self.refresh_chat()
        self.root.after(300, self.tick)

    def close(self, force_quit=False):
        if not force_quit and self.share and self.to_tray.get() and self.hide_to_tray():
            return self.notify(t("XLink continue de partager près de l'horloge"))
        if self.share and not messagebox.askyesno("XLink", t("Un partage est en cours. Quitter et couper l'accès ?")):
            return
        self.save_settings()
        self.stop()
        self.root.destroy()


def main():
    if sys.platform == "win32":     # icône correcte dans la barre des tâches
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KashTech.XLink")
        ctypes.windll.kernel32.CreateMutexW(None, False, "XLinkRunning")    # repéré par l'installateur
    ctk.set_appearance_mode("dark")
    window = ctk.CTk()
    window.withdraw()
    app = App(window)
    if app.welcome.get():
        splash(window, app.logo, window.deiconify)
    else:
        window.deiconify()
    window.mainloop()


if __name__ == "__main__":
    main()
