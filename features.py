"""Fonctions de la version 10 côté PC : transferts, envois ciblés, discussion, outils, zone de notification."""
import os, re, subprocess, sys, threading, time, webbrowser
from tkinter import filedialog, messagebox

import customtkinter as ctk
import qrcode
from PIL import Image

import screen
import tools
from i18n import t
from server import AVATARS
from ui import (BG, PEACH, WHITE, BLACK, CARD, CARD2, HERO, HOVER, MUTED, DARK_BG, LIGHT, Card, font,
                pill, segmented, toast)

VERSION = "10.2"
CONTROL_MINUTES = 10
RIGHTS = {"": "Droits par défaut", "read": "Voir", "write": "Voir et envoyer", "drop": "Déposer seulement"}


class Features:
    """Ajouté à App ; utilise ses widgets et sa file d'événements."""

    def init_features(self, saved):
        get = saved.get
        self.items = []                       # sélection de fichiers à la place d'un dossier
        self.profiles = dict(get("profiles", {}))
        self.theme = ctk.StringVar(value=get("theme", "dark"))
        self.owner_name = ctk.StringVar(value=get("owner_name", "PC"))
        self.owner_avatar = ctk.StringVar(value=get("owner_avatar", "🙂"))
        self.owner_photo = get("owner_photo", "")
        self.repo = ctk.StringVar(value=get("repo", ""))
        self.to_tray = ctk.BooleanVar(value=get("to_tray", True))
        self.defender = ctk.BooleanVar(value=get("defender", True))
        self.by_sender = ctk.BooleanVar(value=get("by_sender", False))
        self.show_screen = ctk.BooleanVar(value=False)      # jamais mémorisé : choix à chaque fois
        self.tray = self.banner = None
        self.transfer_widgets, self.chat_seen, self.offer_sig, self.download_sig = {}, -1, None, None
        ctk.set_appearance_mode(self.theme.get())

    def feature_settings(self):
        data = {k: getattr(self, k).get() for k in
                ("theme", "owner_name", "owner_avatar", "repo", "to_tray", "defender", "by_sender")}
        data.update(owner_photo=self.owner_photo, profiles=self.profiles)
        return data

    def inbox_folder(self):
        return os.path.join(os.path.expanduser("~"), "Downloads", "XLink")

    def apply_owner(self):
        if self.share:
            photo = self.owner_photo if os.path.isfile(self.owner_photo) else None
            self.share.owner = {"name": self.owner_name.get().strip()[:24] or "PC",
                                "avatar": self.owner_avatar.get(), "photo": photo}

    # ---------- sélection de fichiers et glisser-déposer ----------
    def share_files(self):
        if self.share:
            return toast(self.root, t("Arrêtez d'abord le partage"))
        files = filedialog.askopenfilenames()
        if files:
            self.use_selection(list(files))

    def use_selection(self, paths):
        self.items = [os.path.abspath(p) for p in paths]
        self.update_state()

    def clear_selection(self):
        self.items = []
        self.update_state()

    def enable_drop(self):
        """Glisser-déposer : facultatif, l'application fonctionne sans."""
        try:
            from tkinterdnd2 import DND_FILES, TkinterDnD
            TkinterDnD._require(self.root)
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind("<<Drop>>", lambda e: self.dropped(self.root.tk.splitlist(e.data)))
        except Exception:
            pass

    def dropped(self, paths):
        paths = [p for p in paths if os.path.exists(p)]
        if not paths:
            return
        if self.share:                         # pendant le partage : on ajoute au dossier
            target = self.share.inbox
            threading.Thread(target=self.copy_files, args=(paths, target), daemon=True).start()
        elif len(paths) == 1 and os.path.isdir(paths[0]):
            self.items = []
            self.folder.set(os.path.abspath(paths[0]))
            self.update_state()
        else:
            self.use_selection(paths)

    # ---------- transferts, envois et compteur ----------
    def build_transfers(self, page):
        live = Card(page, t("Transferts en cours"))
        live.grid(row=0, column=0, sticky="ew", padx=(0, 6), pady=(0, 14))
        live.body.grid_columnconfigure(0, weight=1)
        self.transfer_box = ctk.CTkFrame(live.body, fg_color="transparent")
        self.transfer_box.grid(row=0, column=0, sticky="ew")
        self.transfer_box.grid_columnconfigure(0, weight=1)
        self.no_transfer = self.caption(live.body, t("Aucun transfert en cours."))
        self.no_transfer.grid(row=1, column=0, sticky="w")
        self.transfer_widgets = {}

    def build_followup(self, page):
        sent = Card(page, t("Mes envois et demandes"))
        sent.grid(row=3, column=0, sticky="ew", padx=(0, 6))
        self.offer_label = ctk.CTkLabel(sent.body, text=t("Rien pour le moment."), font=font(12), text_color=MUTED,
                                        justify="left", anchor="w", wraplength=700)
        self.offer_label.pack(fill="x")
        top = Card(page, t("Les plus téléchargés"))
        top.grid(row=4, column=0, sticky="ew", padx=(0, 6), pady=14)
        self.download_label = ctk.CTkLabel(top.body, text=t("Rien pour le moment."), font=font(12), text_color=MUTED,
                                           justify="left", anchor="w")
        self.download_label.pack(fill="x")
        self.offer_sig = self.download_sig = None

    def refresh_transfers(self):
        items = dict(self.share.transfer_list()) if self.share else {}
        for key in list(self.transfer_widgets):
            if key not in items:
                self.transfer_widgets.pop(key)[0].destroy()
        for key, d in items.items():
            if key not in self.transfer_widgets:
                frame = ctk.CTkFrame(self.transfer_box, fg_color="transparent")
                frame.grid(sticky="ew", pady=4)
                frame.grid_columnconfigure(0, weight=1)
                label = ctk.CTkLabel(frame, text="", font=font(12), text_color=WHITE, anchor="w")
                label.grid(row=0, column=0, sticky="ew")
                bar = ctk.CTkProgressBar(frame, progress_color=PEACH, fg_color=BLACK)
                bar.grid(row=1, column=0, sticky="ew")
                pill(frame, t("Annuler"), lambda k=key: self.share and self.share.cancel_transfer(k),
                     width=100).grid(row=0, column=1, rowspan=2, padx=(10, 0))
                self.transfer_widgets[key] = (frame, label, bar)
            _, label, bar = self.transfer_widgets[key]
            arrow = "⬇" if d["way"] == "out" else "⬆"
            part = f"{min(100, d['done'] * 100 // d['total'])} %" if d["total"] else self.human(d["done"])
            label.configure(text=f"{arrow} {d['who']} · {d['name'][:45]} · {part} · {self.human(d['speed'])}/s")
            bar.set(min(1, d["done"] / d["total"]) if d["total"] else 0)
        if items:
            self.no_transfer.grid_remove()
        else:
            self.no_transfer.grid()

    def refresh_followup(self):
        lines = []
        names = {token: self.share.display(token) for token, _ in self.share.devices()}
        for o in reversed(self.share.offers[-12:]):
            if o["from"]:
                continue
            who = names.get(o["to"], t("Appareil parti")) if o["to"] else t("Tous")
            state = ", ".join(f"{names.get(k, t('Appareil parti'))} : {t(v)}" for k, v in o["status"].items())
            what = o["name"] if o["kind"] == "files" else t("Demande : {text}", text=o["text"])
            lines.append(f"{what} → {who}" + (f"  ({state})" if state else "  (" + t("en attente") + ")"))
        if lines != self.offer_sig:
            self.offer_sig = lines
            self.offer_label.configure(text="\n".join(lines) or t("Rien pour le moment."))
        top = sorted(self.share.downloads.items(), key=lambda kv: -kv[1])[:8]
        if top != self.download_sig:
            self.download_sig = top
            self.download_label.configure(text="\n".join(f"{n} × {name[:60]}" for name, n in top)
                                          or t("Rien pour le moment."))

    # ---------- envois vers un appareil ----------
    def send_to(self, token, folder=False):
        if not self.share:
            return toast(self.root, t("Démarrez d'abord le partage"))
        if folder:
            chosen = filedialog.askdirectory()
            paths = [chosen] if chosen else []
            if chosen and self.exposes_home(chosen):
                return messagebox.showerror("XLink", t("Trop risqué : choisissez un dossier dédié, pas un disque ni votre dossier personnel."))
        else:
            paths = list(filedialog.askopenfilenames() or [])
        if not paths or not self.share:
            return
        for path in paths:
            self.share.offer(token, self.share.owner["name"], path)
        self.record(t("Envoi préparé : {name}", name=", ".join(os.path.basename(p) for p in paths)))
        toast(self.root, t("Envoyé : visible dans « Reçus » sur l'appareil"))

    def request_file(self, token):
        text = ctk.CTkInputDialog(title="XLink", text=t("Que demandez-vous ? (ex. votre photo)")).get_input()
        if text and self.share:
            self.share.offer(token, self.share.owner["name"], text=text.strip())
            toast(self.root, t("Demande envoyée"))

    def set_rights(self, token, label):
        value = next(k for k, v in RIGHTS.items() if t(v) == label)
        if self.share:
            self.share.set_rights(token, value or None)
            self.record(t("Droits de {who} : {rights}", who=self.share.display(token), rights=label))

    def device_actions(self, body, token):
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.grid(row=2, column=0, columnspan=4, sticky="w", pady=(10, 0))
        pill(row, t("Envoyer des fichiers"), lambda: self.send_to(token), width=160).pack(side="left")
        pill(row, t("Envoyer un dossier"), lambda: self.send_to(token, True), width=150).pack(side="left", padx=6)
        pill(row, t("Demander un fichier"), lambda: self.request_file(token), width=160).pack(side="left")
        menu = ctk.CTkOptionMenu(row, values=[t(v) for v in RIGHTS.values()], width=170,
                                 command=lambda label, k=token: self.set_rights(k, label), fg_color=CARD2,
                                 button_color=HERO, button_hover_color=HOVER, text_color=WHITE,
                                 corner_radius=16, dropdown_fg_color=BLACK, dropdown_text_color=WHITE)
        current = self.share.sessions[token]["rights"] or ""
        menu.set(t(RIGHTS[current]))
        if self.share.sessions[token]["until"]:
            menu.set(t("Invité (voir)"))
            menu.configure(state="disabled")
        menu.pack(side="left", padx=6)

    # ---------- discussion ----------
    def build_chat(self, page):
        card = Card(page, t("Discussion avec les appareils"))
        card.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=14)
        card.body.grid_columnconfigure(0, weight=1)
        self.chat_box = self.textbox(card.body, 220)
        self.chat_box.grid(row=0, column=0, columnspan=3, sticky="ew")
        self.chat_box.configure(state="disabled")
        self.chat_box.bind("<ButtonRelease-1>", self.reply_click)
        self.caption(card.body, t("Cliquez sur un message pour répondre en privé.")).grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.chat_lines = []
        self.chat_text = ctk.StringVar()
        self.chat_to, self.chat_targets = ctk.StringVar(value=t("Tous")), {}
        to = ctk.CTkFrame(card.body, fg_color="transparent")
        to.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.caption(to, t("Destinataire")).pack(side="left", padx=(0, 8))
        self.chat_menu = ctk.CTkOptionMenu(to, variable=self.chat_to, values=[t("Tous")], width=240,
                                           fg_color=CARD2, button_color=HERO, button_hover_color=HOVER,
                                           text_color=WHITE, corner_radius=16, dropdown_fg_color=BLACK,
                                           dropdown_text_color=WHITE)
        self.chat_menu.pack(side="left")
        field = self.entry(card.body, self.chat_text)
        field.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        field.bind("<Return>", lambda e: self.say())
        pill(card.body, t("Envoyer"), self.say, primary=True, width=110).grid(row=1, column=1, padx=8, pady=(10, 0))
        pill(card.body, t("Copier le dernier"), self.copy_last, width=140).grid(row=1, column=2, pady=(10, 0))
        self.chat_seen = -1

    def say(self):
        if not self.share:
            return toast(self.root, t("Démarrez d'abord le partage"))
        chosen, token = self.chat_to.get(), None
        if chosen != t("Tous"):
            token = self.chat_targets.get(chosen)
            if token not in self.share.sessions or token is None:
                return toast(self.root, t("Ce destinataire n'est plus connecté"))
        self.share.say(self.share.owner["name"], self.chat_text.get(), self.share.owner["avatar"], to=token)
        self.chat_text.set("")

    def reply_click(self, event):
        if self.chat_box.tag_ranges("sel"):          # l'utilisateur sélectionne du texte à copier
            return
        line = int(self.chat_box.index(f"@{event.x},{event.y}").split(".")[0]) - 1
        if 0 <= line < len(self.chat_lines):
            self.reply_to(self.chat_lines[line])

    def reply_to(self, message):
        token = message["token"]
        if not self.share or token is None:          # nos propres messages
            return
        self.refresh_recipients()
        label = next((name for name, k in self.chat_targets.items() if k == token), None)
        if not label:                                # parti : l'envoi sera refusé, pas diffusé
            label = f"{message['avatar']} {message['who']} " + t("(parti)")
            self.chat_targets[label] = token
        self.chat_to.set(label)
        toast(self.root, t("Réponse privée à {who}", who=message["who"]))

    def copy_last(self):
        visible = self.share.pc_chat() if self.share else []
        if visible:
            self.copy(visible[-1]["text"], t("Texte copié"))

    def refresh_recipients(self):
        targets = {}
        for token, d in self.share.devices():
            if d["ok"] and not d["until"] and time.time() - d["last"] < 20:
                label = f"{d['avatar']} {self.share.display(token)}"
                n = 2
                while label in targets:
                    label, n = f"{d['avatar']} {self.share.display(token)} ({n})", n + 1
                targets[label] = token
        chosen = self.chat_to.get()
        old = self.chat_targets.get(chosen)
        if old:                  # le choix suit l'appareil même s'il change de pseudo
            chosen = next((label for label, k in targets.items() if k == old), chosen)
            targets.setdefault(chosen, old)
        if targets != self.chat_targets:
            self.chat_targets = targets
            self.chat_menu.configure(values=[t("Tous"), *targets])
        if chosen != self.chat_to.get():
            self.chat_to.set(chosen)

    def refresh_chat(self):
        if not self.share or self.share.chat_n == self.chat_seen:
            return
        self.chat_seen = self.share.chat_n
        self.chat_box.configure(state="normal")
        self.chat_box.delete("1.0", "end")
        texts, self.chat_lines = [], []
        for m in self.share.pc_chat():
            text = (f"🔒 {m['who']} → {m['toname']} : " if m["to"] else f"{m['who']} : ") + m["text"]
            texts.append(text)
            self.chat_lines += [m] * (text.count("\n") + 1)      # ligne affichée -> message
        self.chat_box.insert("1.0", "\n".join(texts))
        self.chat_box.see("end")
        self.chat_box.configure(state="disabled")

    # ---------- page Outils ----------
    def build_tools(self, page):
        page.grid_columnconfigure(0, weight=1)

        def card(row, title, note):
            box = Card(page, t(title))
            box.grid(row=row, column=0, sticky="ew", padx=(0, 6), pady=(0, 14))
            ctk.CTkLabel(box.body, text=t(note), font=font(12), text_color=MUTED, justify="left",
                         anchor="w", wraplength=700).pack(fill="x", pady=(0, 8))
            line = ctk.CTkFrame(box.body, fg_color="transparent")
            line.pack(fill="x")
            return box.body, line

        _, line = card(0, "Accès rapide", "Un lien pour un seul fichier (1 heure), un code invité en lecture seule "
                       "(1 heure), ou un QR code pour rejoindre votre Wi-Fi.")
        pill(line, t("Lien d'un fichier"), self.single_link, primary=True, width=150).pack(side="left")
        pill(line, t("Code invité"), self.guest_code, width=130).pack(side="left", padx=8)
        pill(line, t("QR du Wi-Fi"), self.wifi_qr, width=130).pack(side="left")

        body, line = card(1, "Mon écran sur le téléphone", "Wi-Fi local uniquement. Les appareils acceptés voient "
                          "votre écran principal. Le contrôle est donné à un seul appareil, pendant 10 minutes.")
        self.switch(line, t("Montrer mon écran"), self.show_screen, self.toggle_screen).pack(side="left")
        pill(line, t("Donner le contrôle…"), self.give_control, width=190).pack(side="left", padx=12)
        pill(line, t("Arrêter le contrôle"), self.stop_control, width=170).pack(side="left")

        _, line = card(2, "Écran du téléphone Android sur le PC", "Utilise scrcpy (outil libre). Activez les options "
                       "développeur puis le débogage USB ou sans fil sur le téléphone. Ne fonctionne pas avec l'iPhone.")
        pill(line, t("Afficher (USB)"), lambda: self.mirror(), primary=True, width=140).pack(side="left")
        pill(line, t("Associer en Wi-Fi…"), self.pair_phone, width=170).pack(side="left", padx=8)
        pill(line, t("Afficher en Wi-Fi…"), self.connect_phone, width=170).pack(side="left")

        _, line = card(3, "Mises à jour", "Indiquez votre dépôt GitHub (nom/projet). XLink compare les versions et "
                       "ouvre la page de téléchargement ; rien n'est installé tout seul.")
        self.entry(line, self.repo, width=260).pack(side="left")
        pill(line, t("Vérifier"), self.check_update, width=110).pack(side="left", padx=8)
        ctk.CTkLabel(line, text=f"XLink {VERSION}", font=font(12), text_color=MUTED).pack(side="left")

    def qr_window(self, title, data, caption):
        window = ctk.CTkToplevel(self.root)
        window.title(title)
        window.configure(fg_color=BG)
        window.resizable(False, False)
        code = qrcode.QRCode(box_size=10, border=2)
        code.add_data(data)
        image = code.make_image(fill_color=DARK_BG, back_color=LIGHT).get_image().convert("RGB")
        window.image = ctk.CTkImage(image, size=(260, 260))
        ctk.CTkLabel(window, text="", image=window.image).pack(padx=30, pady=(24, 10))
        ctk.CTkLabel(window, text=caption, font=font(13), text_color=WHITE, wraplength=300).pack(padx=20)
        pill(window, t("Copier"), lambda: self.copy(data), primary=True).pack(pady=18)
        window.after(100, window.lift)
        return window

    def single_link(self):
        if not self.share or not self.base_url:
            return toast(self.root, t("Démarrez d'abord le partage"))
        path = filedialog.askopenfilename()
        if not path or not self.share:
            return
        key = self.share.add_link(path, minutes=60)
        self.record(t("Lien créé pour {name}", name=os.path.basename(path)))
        self.qr_window("XLink", f"{self.base_url}/f/{key}",
                       t("{name}\nValable 1 heure, sans mot de passe, tant que le partage est actif.",
                         name=os.path.basename(path)))

    def guest_code(self):
        if not self.share or not self.base_url:
            return toast(self.root, t("Démarrez d'abord le partage"))
        if not self.share.password:
            return toast(self.root, t("Sans mot de passe, un code invité est inutile"))
        code = self.share.add_guest(60)
        self.record(t("Code invité créé (1 heure)"))
        self.qr_window("XLink", f"{self.base_url}/#k={code}",
                       t("Code invité : {code}\nLecture seule pendant 1 heure.", code=code))

    def wifi_qr(self):
        ssid = ctk.CTkInputDialog(title="XLink", text=t("Nom du réseau Wi-Fi")).get_input()
        if not ssid:
            return
        password = ctk.CTkInputDialog(title="XLink", text=t("Mot de passe du Wi-Fi (non enregistré)")).get_input()
        if password is None:
            return
        self.qr_window("Wi-Fi", tools.wifi_payload(ssid, password), t("Scannez pour rejoindre « {ssid} »", ssid=ssid))

    # ---------- écran et contrôle du PC ----------
    def toggle_screen(self):
        if self.show_screen.get():
            if not self.share or self.share.internet:
                self.show_screen.set(False)
                return toast(self.root, t("Démarrez d'abord un partage en Wi-Fi local"))
            if not self.share.password and not self.share.approval:
                self.show_screen.set(False)
                return toast(self.root, t("Mettez un mot de passe ou validez les appareils"))
            self.share.screen = screen.capture
            self.record(t("Partage d'écran activé"))
        else:
            self.stop_control()
            if self.share and self.share.screen:
                self.share.screen = None
                self.record(t("Partage d'écran arrêté"))

    def give_control(self):
        if not self.share or not self.share.screen:
            return toast(self.root, t("Activez d'abord « Montrer mon écran »"))
        devices = [(token, self.share.display(token)) for token, d in self.share.devices()
                   if d["ok"] and not d["until"] and time.time() - d["last"] < 20]
        if not devices:
            return toast(self.root, t("Aucun appareil connecté pour le moment."))
        window = ctk.CTkToplevel(self.root)
        window.title("XLink")
        window.configure(fg_color=BG)
        ctk.CTkLabel(window, text=t("Quel appareil peut contrôler ce PC ?\nNe l'accordez qu'à une personne de confiance."),
                     font=font(13), text_color=WHITE).pack(padx=26, pady=(20, 10))
        for token, name in devices:
            pill(window, name, lambda k=token, n=name, w=window: (w.destroy(), self.start_control(k, n)),
                 width=260).pack(pady=4, padx=26)
        ctk.CTkLabel(window, text="").pack(pady=4)
        window.after(100, window.lift)

    def start_control(self, token, name):
        if not self.share or not self.share.screen:
            return
        self.stop_control()
        self.share.on_input = screen.apply
        self.share.control, self.share.control_until = token, time.time() + CONTROL_MINUTES * 60
        self.record(t("Contrôle du PC donné à {who}", who=name))
        banner = self.banner = ctk.CTkToplevel(self.root)
        banner.title("XLink")
        banner.configure(fg_color=HERO)
        banner.attributes("-topmost", True)
        banner.protocol("WM_DELETE_WINDOW", self.stop_control)
        ctk.CTkLabel(banner, text=t("● {who} contrôle ce PC", who=name), font=font(14, "bold"),
                     text_color=WHITE).pack(side="left", padx=16, pady=14)
        pill(banner, t("Arrêter"), self.stop_control, primary=True, width=110).pack(side="left", padx=(0, 14))

    def stop_control(self):
        if self.share and self.share.control:
            self.share.control = None
            self.record(t("Contrôle du PC terminé"))
        if self.banner:
            self.banner.destroy()
            self.banner = None

    # ---------- écran Android (scrcpy) ----------
    def with_scrcpy(self, action):
        """Exécute action(chemin de scrcpy) en arrière-plan, après téléchargement accepté."""
        exe = tools.find_scrcpy(self.app_dir)
        if not exe and (sys.platform != "win32" or not messagebox.askyesno(
                "XLink", t("Télécharger scrcpy (outil libre officiel) depuis GitHub ?"))):
            return

        def work():
            try:
                path = exe
                if not path:
                    self.events.put(("note", None, t("Téléchargement de scrcpy…")))
                    path = tools.install_scrcpy(self.app_dir)
                action(path)
            except Exception as e:
                self.events.put(("note", None, t("scrcpy : échec ({e})", e=e)))

        threading.Thread(target=work, daemon=True).start()

    def mirror(self, address=None):
        def run(exe):
            if address:
                self.events.put(("note", None, tools.adb(exe, "connect", address)))
            process = subprocess.Popen([exe] + (["-s", address] if address else []), cwd=os.path.dirname(exe),
                                       creationflags=tools.NO_WINDOW)
            time.sleep(4)
            if process.poll() is not None:
                self.events.put(("note", None, t("scrcpy s'est fermé : vérifiez le débogage et autorisez ce PC sur le téléphone")))
        self.with_scrcpy(run)

    def ask(self, text):
        value = ctk.CTkInputDialog(title="XLink", text=text).get_input()
        return (value or "").strip()

    def pair_phone(self):
        address = self.ask(t("Débogage sans fil > Associer avec un code.\nAdresse IP:port affichée :"))
        if not tools.valid_address(address):
            return address and toast(self.root, t("Adresse invalide"))
        code = self.ask(t("Code d'association à 6 chiffres :"))
        if re.fullmatch(r"\d{6}", code):
            self.with_scrcpy(lambda exe: self.events.put(("note", None, tools.adb(exe, "pair", address, code))))

    def connect_phone(self):
        address = self.ask(t("Adresse IP:port de l'écran « Débogage sans fil » :"))
        if tools.valid_address(address):
            self.mirror(address)
        elif address:
            toast(self.root, t("Adresse invalide"))

    # ---------- mises à jour et antivirus ----------
    def check_update(self):
        repo = self.repo.get().strip()
        repo = re.sub(r"^https://github\.com/|\.git$|/$", "", repo)
        if not repo:
            return toast(self.root, t("Indiquez votre dépôt GitHub (nom/projet)"))

        def work():
            try:
                tag, url = tools.latest_release(repo)
                self.events.put(("update", None, (tag, url)))
            except Exception:
                self.events.put(("note", None, t("Vérification impossible : dépôt introuvable ou sans version publiée")))

        threading.Thread(target=work, daemon=True).start()

    def show_update(self, tag, url):
        if not tools.newer(tag, VERSION):
            return toast(self.root, t("XLink est à jour"))
        if messagebox.askyesno("XLink", t("La version {tag} est disponible. Ouvrir la page ?", tag=tag)):
            webbrowser.open(url)

    def scan(self, path):
        if not self.defender.get() or sys.platform != "win32":
            return

        def work():
            if tools.defender_scan(path) is False:
                self.events.put(("note", None, t("⚠ Defender signale le fichier reçu : {name}. Ne l'ouvrez pas.",
                                                 name=os.path.basename(path))))

        threading.Thread(target=work, daemon=True).start()

    # ---------- profils de partage ----------
    def build_profiles(self, parent):
        card = Card(parent, t("Profils de partage"))
        card.grid(row=3, column=0, sticky="ew", pady=14)
        card.body.grid_columnconfigure(0, weight=1)
        self.profile_menu = ctk.CTkOptionMenu(card.body, values=[t("Aucun profil")], command=self.load_profile,
                                              fg_color=CARD2, button_color=HERO, button_hover_color=HOVER,
                                              text_color=WHITE, corner_radius=16, dropdown_fg_color=BLACK,
                                              dropdown_text_color=WHITE)
        self.locked(self.profile_menu)
        self.profile_menu.grid(row=0, column=0, sticky="ew")
        pill(card.body, t("Enregistrer"), self.save_profile, width=120).grid(row=0, column=1, padx=6)
        pill(card.body, t("Supprimer"), self.delete_profile, width=110).grid(row=0, column=2)
        self.list_profiles()

    def list_profiles(self, selected=None):
        names = sorted(self.profiles)
        self.profile_menu.configure(values=names or [t("Aucun profil")])
        self.profile_menu.set(selected or t("Choisir un profil") if names else t("Aucun profil"))

    PROFILE_KEYS = ("folder", "mode", "access", "approval", "minutes", "max_mb")

    def save_profile(self):
        name = self.ask(t("Nom du profil"))[:30]
        if name:
            self.profiles[name] = {k: getattr(self, k).get() for k in self.PROFILE_KEYS}
            self.list_profiles(name)
            self.save_settings()

    def load_profile(self, name):
        data = self.profiles.get(name)
        if not data or self.share:
            return
        self.items = []
        for key in self.PROFILE_KEYS:
            if key in data:
                getattr(self, key).set(data[key])
        self.root.after(50, self.change_language)      # redessine les sélecteurs
        self.root.after(80, lambda: (self.show("home"), self.list_profiles(name)))

    def delete_profile(self):
        if self.profiles.pop(self.profile_menu.get(), None) is not None:
            self.list_profiles()
            self.save_settings()

    # ---------- réglages ----------
    def build_identity(self, page):
        me = Card(page, t("Mon profil (visible par les appareils)"))
        me.grid(row=2, column=0, sticky="ew", padx=(0, 6))
        row = ctk.CTkFrame(me.body, fg_color="transparent")
        row.pack(fill="x")
        self.entry(row, self.owner_name, width=200).pack(side="left")
        ctk.CTkOptionMenu(row, variable=self.owner_avatar, values=list(AVATARS), width=80,
                          command=lambda v: self.apply_owner(), fg_color=CARD2, button_color=HERO,
                          button_hover_color=HOVER, text_color=WHITE, dropdown_fg_color=BLACK,
                          dropdown_text_color=WHITE).pack(side="left", padx=8)
        pill(row, t("Choisir une photo"), self.choose_photo, width=160).pack(side="left")
        pill(row, t("Retirer la photo"), self.remove_photo, width=140).pack(side="left", padx=8)

    def choose_photo(self):
        path = filedialog.askopenfilename(filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp")])
        if path:
            try:
                with Image.open(path) as image:
                    small = image.convert("RGB")
                    small.thumbnail((256, 256))
                    os.makedirs(self.app_dir, exist_ok=True)
                    self.owner_photo = os.path.join(self.app_dir, "profil.jpg")
                    small.save(self.owner_photo)
            except (OSError, ValueError):
                return toast(self.root, t("Image illisible"))
            self.apply_owner()
            toast(self.root, t("Photo enregistrée"))

    def remove_photo(self):
        self.owner_photo = ""
        self.apply_owner()

    def set_theme(self):
        ctk.set_appearance_mode(self.theme.get())
        self.save_settings()

    # ---------- zone de notification ----------
    def hide_to_tray(self):
        """Réduit près de l'horloge ; False si c'est impossible sur ce système."""
        try:
            import pystray
            if not self.tray:
                put = lambda what: lambda *a: self.events.put(("tray", None, what))
                menu = pystray.Menu(pystray.MenuItem(t("Ouvrir XLink"), put("open"), default=True),
                                    pystray.MenuItem(t("Arrêter le partage"), put("stop")),
                                    pystray.MenuItem(t("Quitter"), put("quit")))
                self.tray = pystray.Icon("XLink", self.logo.resize((64, 64)), "XLink", menu)
                self.tray.run_detached()
        except Exception:
            self.tray = None
            return False
        self.root.withdraw()
        return True

    def restore(self):
        if self.tray:
            self.tray.stop()
            self.tray = None
        self.root.deiconify()
        self.root.lift()

    def notify(self, message):
        if self.tray:
            try:
                self.tray.notify(message, "XLink")
            except Exception:
                pass
