"""XLink - serveur de partage temporaire d'un dossier."""
import hmac, io, ipaddress, json, os, re, secrets, shutil, socket, tempfile, threading, time, zipfile
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

from PIL import Image, ImageOps

from i18n import t
from web import LOGIN_PAGE, APP_PAGE, DROP_PAGE, WAIT_PAGE, BLOCKED_PAGE

LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")
CHUNK_MAX = 9 * 1024 * 1024          # le navigateur envoie des morceaux de 8 Mo
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(10)), *(f"LPT{i}" for i in range(10))}


NOTE_MAX = 20000
CHAT_MAX = 2000
AVATARS = ("🙂", "😎", "🦊", "🐼", "🦁", "🐸", "🚀", "⭐", "🌿", "🔥", "🎧", "📚")
RIGHTS = ("read", "write", "drop")
VIEWABLE = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif",
            ".webp": "image/webp", ".bmp": "image/bmp", ".mp4": "video/mp4", ".webm": "video/webm",
            ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".wav": "audio/wav",
            ".pdf": "application/pdf", ".txt": "text/plain; charset=utf-8",
            ".md": "text/plain; charset=utf-8", ".log": "text/plain; charset=utf-8",
            ".csv": "text/plain; charset=utf-8"}   # jamais de HTML ni de SVG


def hidden(name):
    return name.startswith(".")      # inclut les fichiers .xlink-*.part


def safe_name(name):
    """Nom de fichier reçu -> nom sûr sous Windows."""
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().rstrip(". ").lstrip(".")
    if not name:
        name = "fichier"
    if name.split(".")[0].strip().upper() in RESERVED:
        name = "_" + name
    stem, ext = os.path.splitext(name)
    return stem[:150] + ext[:20]


def free_path(folder, name):
    """Chemin libre dans le dossier : n'écrase jamais un fichier existant."""
    stem, ext = os.path.splitext(name)
    path, n = os.path.join(folder, name), 1
    while os.path.lexists(path):
        path, n = os.path.join(folder, f"{stem} ({n}){ext}"), n + 1
    return path


def device_name(agent):
    system = next((label for key, label in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"),
                  ("Windows", "Windows"), ("Mac OS", "Mac"), ("Linux", "Linux")) if key in agent), t("Appareil"))
    browser = next((label for key, label in (("Edg", "Edge"), ("OPR", "Opera"), ("Firefox", "Firefox"),
                   ("Chrome", "Chrome"), ("Safari", "Safari")) if key in agent), "")
    return f"{system} · {browser}" if browser else system


class Share:
    def __init__(self, root, password="", access="write", max_mb=2048,
                 internet=False, log=print, on_file=None, approval=False, on_pending=None,
                 items=None, inbox=None, sort_by_sender=False, on_chat=None):
        self.root = os.path.realpath(root) if root else None
        self.items = {}                   # partage d'une sélection : nom affiché -> chemin réel
        for path in items or []:
            real = os.path.realpath(path)
            name, n = os.path.basename(real), 1
            while name in self.items:
                stem, ext = os.path.splitext(os.path.basename(real))
                name, n = f"{stem} ({n}){ext}", n + 1
            self.items[name] = real
        self.inbox = os.path.realpath(inbox) if inbox else self.root
        self.sort_by_sender, self.on_chat = sort_by_sender, on_chat
        self.transfers, self.links, self.guests, self.downloads = {}, {}, {}, {}
        self.offers, self.chat, self.chat_n, self.cancelled = [], [], 0, set()
        self.owner = {"name": "PC", "avatar": "🙂", "photo": None}
        self.relay = None                 # dossier temporaire des envois entre appareils
        self.screen, self.on_input = None, None      # fonctions fournies par l'application
        self.control, self.control_until = None, 0
        self.password = password
        self.access = access              # "read", "write" ou "drop" (dépôt seul)
        self.thumbs, self.thumb_slots = {}, threading.Semaphore(2)
        self.max_bytes = max_mb * 1024 * 1024
        self.internet = internet
        self.log = log
        self.on_file = on_file
        self.done, self.blocked = set(), {}     # blocked : adresse -> nom de l'appareil
        self.approval, self.on_pending = approval, on_pending
        self.stats = {"recus": 0, "octets_recus": 0, "envoyes": 0, "octets_envoyes": 0}
        self.note, self.note_version = "", 0
        self.ends = None                  # heure de l'arrêt automatique
        self.sessions, self.fails, self.uploads, self.sockets = {}, {}, {}, set()
        self.lock = threading.Lock()
        self.httpd = None

    # ---------- cycle de vie ----------
    def start(self, port):
        host = "127.0.0.1" if self.internet else "0.0.0.0"
        for candidate in (range(port, port + 10) if port else [0]):   # port occupé : le suivant
            try:
                self.httpd = Server((host, candidate), Handler, self)
                break
            except OSError:
                if candidate >= port + 9:
                    raise
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return self.httpd.server_address[1]

    def stop(self):
        if not self.httpd:
            return
        self.httpd.shutdown()
        self.httpd.server_close()
        with self.lock:
            self.sessions.clear()
            for s in list(self.sockets):        # coupe aussi les transferts en cours
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        time.sleep(0.3)
        self.control, self.screen = None, None
        for up in list(self.uploads.values()):
            try:
                os.remove(up["part"])
            except OSError:
                pass
        self.uploads.clear()
        if self.relay:
            shutil.rmtree(self.relay, ignore_errors=True)
            self.relay = None
        self.httpd = None

    def thumbnail(self, full):
        """Miniature JPEG d'une image, gardée en mémoire. None si illisible."""
        st = os.stat(full)
        key = (full, st.st_mtime_ns, st.st_size)
        if key not in self.thumbs:
            if st.st_size > 40 * 1024 * 1024:
                return None
            with self.thumb_slots:
                try:
                    with Image.open(full) as im:
                        if im.width * im.height > 60_000_000:
                            return None
                        im.draft("RGB", (192, 192))
                        small = ImageOps.exif_transpose(im).convert("RGB")
                        small.thumbnail((96, 96))
                        out = io.BytesIO()
                        small.save(out, "JPEG", quality=75)
                except Exception:          # fichier abîmé ou faux format
                    return None
            if len(self.thumbs) >= 500:
                self.thumbs.clear()
            self.thumbs[key] = out.getvalue()
        return self.thumbs[key]

    # ---------- visiteurs et bloc-notes ----------
    def active(self):
        now = time.time()
        with self.lock:
            return sum(d["ok"] and d["ip"] not in self.blocked and now - d["last"] < 15 for d in self.sessions.values())

    def new_session(self, ip, agent, guest=None):
        """Crée la session d'un appareil. Renvoie son jeton, ou None si la file est pleine."""
        token = secrets.token_urlsafe(24)
        with self.lock:
            now = time.time()
            if len(self.sessions) >= 200:      # libère les appareils partis depuis longtemps
                for old in [k for k, d in self.sessions.items() if now - d["last"] > (3600 if d["ok"] else 300)]:
                    del self.sessions[old]
            waiting = [d["ip"] for d in self.sessions.values() if not d["ok"] and d["ip"] not in self.blocked]
            if len(self.sessions) >= 200 or (self.approval and (len(waiting) >= 20 or waiting.count(ip) >= 3)):
                return None
            self.sessions[token] = {"ip": ip, "name": device_name(agent), "ok": not self.approval,
                                    "last": time.time(), "peer": secrets.token_hex(6), "pseudo": "",
                                    "avatar": "🙂", "rights": None,
                                    "until": guest["until"] if guest else None}
        self.log(t("{ip} ({name}) demande l'accès" if self.approval else "{ip} ({name}) connecté",
                   ip=ip, name=device_name(agent)))
        if self.approval and self.on_pending:
            self.on_pending()
        return token

    def devices(self):
        with self.lock:
            return [(token, dict(d)) for token, d in self.sessions.items() if d["ip"] not in self.blocked]

    def approve(self, token):
        with self.lock:
            device = self.sessions.get(token)
            if device:
                device["ok"] = True
        if device:
            self.log(t("{ip} ({name}) accepté", ip=device["ip"], name=device["name"]))

    def block(self, token):
        with self.lock:
            device = self.sessions.get(token)
            if not device:
                return
            ip = device["ip"]
            self.blocked[ip] = device["name"]     # la session est gardée pour un déblocage immédiat
        self.log(t("{ip} bloqué", ip=ip))

    def unblock(self, ip):
        with self.lock:
            if self.blocked.pop(ip, None) is None:
                return
            for d in self.sessions.values():
                if d["ip"] == ip:
                    d["ok"] = True                # autorisé par le propriétaire
        self.log(t("{ip} autorisé de nouveau", ip=ip))

    def set_approval(self, value):
        self.approval = value
        if not value:
            with self.lock:
                for d in self.sessions.values():
                    d["ok"] = True

    # ---------- droits, profils, invités ----------
    def access_of(self, token):
        device = self.sessions.get(token) or {}
        if device.get("until"):
            return "read"
        return device.get("rights") or self.access

    def set_rights(self, token, rights):
        with self.lock:
            if token in self.sessions:
                self.sessions[token]["rights"] = rights if rights in RIGHTS else None

    def display(self, token):
        device = self.sessions.get(token) or {}
        return device.get("pseudo") or device.get("name") or t("Appareil")

    def set_profile(self, token, pseudo, avatar):
        with self.lock:
            device = self.sessions.get(token)
            if device:
                device["pseudo"] = " ".join(str(pseudo).split())[:24]
                device["avatar"] = avatar if avatar in AVATARS else "🙂"

    def peer_token(self, peer):
        with self.lock:
            return next((k for k, d in self.sessions.items() if d["peer"] == peer and d["ok"]
                         and d["ip"] not in self.blocked), None)

    def add_guest(self, minutes):
        """Code invité : lecture seule, expire tout seul."""
        code = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(8))
        with self.lock:
            self.guests[code] = {"until": time.time() + minutes * 60}
        return code

    def find_guest(self, body):
        with self.lock:
            for code, guest in list(self.guests.items()):
                if guest["until"] < time.time():
                    del self.guests[code]
                elif hmac.compare_digest(body, code.encode()):
                    return guest
        return None

    # ---------- lien vers un seul fichier ----------
    def add_link(self, path, minutes=60, max_count=0):
        key = secrets.token_urlsafe(18)
        with self.lock:
            self.links[key] = {"path": os.path.realpath(path), "until": time.time() + minutes * 60,
                               "max": max_count, "count": 0}
        return key

    # ---------- transferts en cours ----------
    def begin(self, ip, who, name, way, total, done=0):
        key = secrets.token_hex(6)
        with self.lock:
            self.transfers[key] = {"ip": ip, "who": who, "name": name, "way": way, "total": total,
                                   "done": done, "t0": time.time(), "from": done, "cancel": False,
                                   "at": time.time()}
        return key

    def progress(self, key, size):
        """Avance un transfert ; False si le PC l'a annulé."""
        with self.lock:
            item = self.transfers.get(key)
            if not item:
                return False
            item["done"] += size
            item["at"] = time.time()
            return not item["cancel"]

    def end_transfer(self, key):
        with self.lock:
            self.transfers.pop(key, None)

    def cancel_transfer(self, key):
        with self.lock:
            item = self.transfers.get(key)
            if not item:
                return
            item["cancel"] = True
            upload = item.get("upload")
            if upload:
                up = self.uploads.pop(upload, None)
                self.cancelled.add(upload)
                self.transfers.pop(key, None)
                if up:
                    try:
                        os.remove(up["part"])
                    except OSError:
                        pass

    def transfer_list(self):
        now = time.time()
        with self.lock:
            for key, item in list(self.transfers.items()):
                if item["way"] == "in" and now - item["at"] > 30:     # envoi abandonné par le navigateur
                    del self.transfers[key]
            return [(k, dict(d, speed=(d["done"] - d["from"]) / max(0.5, now - d["t0"])))
                    for k, d in self.transfers.items()]

    # ---------- envois ciblés, demandes et discussion ----------
    def offer(self, to, sender, path=None, text="", sender_token=None):
        """Met un fichier, un dossier ou une demande à disposition d'un appareil (to=None : tous)."""
        item = {"id": secrets.token_hex(8), "to": to, "sender": sender, "from": sender_token,
                "kind": "files" if path else "request", "path": os.path.realpath(path) if path else None,
                "name": os.path.basename(os.path.realpath(path)) if path else "", "text": text[:200],
                "status": {}, "time": int(time.time())}
        item["isdir"] = bool(path) and os.path.isdir(item["path"])
        item["size"] = os.path.getsize(item["path"]) if path and not item["isdir"] else 0
        with self.lock:
            self.offers = (self.offers + [item])[-100:]
        return item

    def offers_for(self, token):
        with self.lock:
            found = [o for o in self.offers if o["to"] in (None, token) and o["from"] != token]
            for o in found:
                o["status"].setdefault(token, "vu")
        return found

    def say(self, who, text, avatar="🙂", token=None, to=None):
        """token=None : le PC. to=None : tous ; "pc" ou le jeton d'un appareil : message privé."""
        text = str(text).strip()[:CHAT_MAX]
        if not text:
            return
        with self.lock:
            self.chat_n += 1
            self.chat = (self.chat + [{"n": self.chat_n, "who": who, "avatar": avatar, "text": text,
                                       "token": token, "to": to,
                                       "toname": "PC" if to == "pc" else self.display(to) if to else "",
                                       "time": int(time.time())}])[-200:]
        if self.on_chat and to in (None, "pc"):      # le PC ignore les privés entre appareils
            self.on_chat(who, text, token)

    def pc_chat(self):
        """Ce que le PC a le droit d'afficher : public, adressé au PC ou écrit par lui."""
        with self.lock:
            return [m for m in self.chat if m["to"] in (None, "pc") or m["token"] is None]

    def count(self, files_key, bytes_key, size, files=1):
        with self.lock:
            self.stats[files_key] += files
            self.stats[bytes_key] += size

    def disconnect_all(self, password):
        with self.lock:
            self.password = password
            self.sessions.clear()
            self.guests.clear()
            self.control = None

    def set_note(self, text):
        with self.lock:
            self.note = text[:NOTE_MAX]
            self.note_version += 1

    def seconds_left(self):
        return max(0, int(self.ends - time.time())) if self.ends else None

    def drop_stale_uploads(self):
        """Supprime les envois abandonnés depuis 10 minutes (appelé sous verrou)."""
        for key, up in list(self.uploads.items()):
            if time.time() - up["at"] > 3600:
                try:
                    os.remove(up["part"])
                except OSError:
                    pass
                del self.uploads[key]

    # ---------- chemins ----------
    def resolve(self, rel):
        """Chemin demandé -> chemin réel, ou None s'il sort du dossier partagé."""
        parts = [p for p in rel.split("/") if p]
        if any(hidden(p) or "\\" in p or ":" in p or "\x00" in p for p in parts):
            return None
        base = self.root
        if self.items:
            if not parts or parts[0] not in self.items:
                return None
            base, parts = self.items[parts[0]], parts[1:]
        full = os.path.realpath(os.path.join(base, *parts))
        return full if self.within(base, full) else None

    @staticmethod
    def within(base, full):
        try:
            return os.path.commonpath([base, full]) == base
        except (ValueError, TypeError):
            return False

    def inside(self, full):
        if self.items:
            return any(self.within(p, full) for p in self.items.values())
        return self.within(self.root, full)

    # ---------- anti force brute ----------
    def locked(self, ip):
        now = time.time()
        with self.lock:
            for k in list(self.fails):
                self.fails[k] = [when for when in self.fails[k] if now - when < 300]
                if not self.fails[k]:
                    del self.fails[k]
            return len(self.fails.get(ip, [])) >= 5 or sum(map(len, self.fails.values())) >= 50


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"   # sous Windows, évite deux serveurs sur le même port

    def __init__(self, address, handler, share):
        self.share = share
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        with self.share.lock:
            self.share.sockets.add(request)
        super().process_request(request, client_address)

    def shutdown_request(self, request):
        with self.share.lock:
            self.share.sockets.discard(request)
        super().shutdown_request(request)

    def handle_error(self, request, client_address):
        pass                                 # client parti en cours de transfert


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "XLink"
    sys_version = ""
    timeout = 120

    def log_message(self, *args):
        pass

    @property
    def share(self):
        return self.server.share

    def client_ip(self):
        ip = self.client_address[0]
        if self.share.internet:              # derrière cloudflared
            ip = self.headers.get("CF-Connecting-IP", ip)
        return ip

    def reply(self, code, body=b"", ctype="application/json", headers=()):
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype if ctype.startswith("image/") else ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def error(self, code, message):
        self.close_connection = True
        self.reply(code, {"error": message})

    def host_ok(self):
        """Bloque le « DNS rebinding » : seuls une IP, localhost ou le tunnel sont admis."""
        host = urlsplit("//" + self.headers.get("Host", "")).hostname or ""
        if self.share.internet and host.endswith(".trycloudflare.com"):
            return True
        if host == "localhost":
            return True
        try:
            ipaddress.ip_address(host)
            return True
        except ValueError:
            return False

    def session(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except Exception:
            return None
        token = cookie["xlink"].value if "xlink" in cookie else ""
        with self.share.lock:
            device = self.share.sessions.get(token)
            if not device or device["ip"] in self.share.blocked:
                return None
            if device["until"] and device["until"] < time.time():
                return None
            device["last"] = time.time()
        return token

    def approved(self):
        token = self.session()
        device = self.share.sessions.get(token) if token else None
        return token if device and device["ok"] else None

    def cookie(self, token):
        value = f"xlink={token}; HttpOnly; SameSite=Strict; Path=/"
        return ("Set-Cookie", value + ("; Secure" if self.share.internet else ""))

    # ---------- GET ----------
    def do_GET(self):
        if not self.host_ok():
            return self.error(403, "Hôte refusé")
        url = urlsplit(self.path)
        rel = parse_qs(url.query).get("path", [""])[0]
        if self.client_ip() in self.share.blocked:
            self.close_connection = True
            return self.reply(403, BLOCKED_PAGE, "text/html")
        if url.path == "/logo.png":
            try:
                with open(LOGO, "rb") as f:
                    return self.reply(200, f.read(), "image/png")
            except OSError:
                return self.error(404, "Introuvable")
        if url.path.startswith("/f/"):
            return self.send_link(url.path[3:])
        token, headers = self.session(), []
        if url.path == "/":
            if not token and not self.share.password:
                token = self.share.new_session(self.client_ip(), self.headers.get("User-Agent", ""))
                headers = [self.cookie(token)] if token else []
            device = self.share.sessions.get(token) if token else None
            if not device:
                page = LOGIN_PAGE
            elif not device["ok"]:
                page = WAIT_PAGE
            else:
                page = DROP_PAGE if self.share.access_of(token) == "drop" else APP_PAGE
            return self.reply(200, page, "text/html", headers)
        if url.path == "/api/wait":
            device = self.share.sessions.get(token) if token else None
            status = "refused" if not device else "ok" if device["ok"] else "pending"
            return self.reply(200, {"status": status})
        token = self.approved()
        if not token:
            return self.error(401, "Connexion requise")
        access = self.share.access_of(token)
        if url.path == "/api/state":
            return self.reply(200, {"access": access, "max": self.share.max_bytes,
                                    "left": self.share.seconds_left()})
        try:
            if url.path == "/api/poll":
                return self.poll(token, parse_qs(url.query))
            if url.path == "/owner.jpg" and self.share.owner["photo"]:
                data = self.share.thumbnail(self.share.owner["photo"])
                if data:
                    return self.reply(200, data, "image/jpeg")
            if url.path == "/screen.jpg":
                return self.send_screen(token)
            if url.path == "/inbox/get":
                return self.send_offer(token, parse_qs(url.query).get("id", [""])[0])
        except (ConnectionError, TimeoutError):
            self.close_connection = True
            return
        except OSError:
            return self.error(403, "Accès impossible")
        if access == "drop":                  # aucun accès aux fichiers
            return self.error(403, "Dépôt uniquement")
        if url.path == "/api/note":
            return self.reply(200, {"text": self.share.note, "v": self.share.note_version})
        if self.share.items and not rel.strip("/"):
            try:
                if url.path == "/api/list":
                    return self.send_list(None, access)
                if url.path == "/zip":
                    return self.send_zip(None, parse_qs(url.query).get("f", []))
            except (ConnectionError, TimeoutError):
                self.close_connection = True
                return
        full = self.share.resolve(rel)
        if full is None or not os.path.exists(full):
            return self.error(404, "Introuvable")
        try:
            if url.path == "/api/list" and os.path.isdir(full):
                return self.send_list(full, access)
            if url.path == "/download" and os.path.isfile(full):
                return self.send_file(full)
            if url.path == "/thumb" and os.path.isfile(full):
                data = self.share.thumbnail(full)
                if data:
                    return self.reply(200, data, "image/jpeg")
            if url.path == "/view" and os.path.isfile(full):
                kind = VIEWABLE.get(os.path.splitext(full)[1].lower())
                if kind:
                    return self.send_file(full, kind)
            if url.path == "/zip" and os.path.isdir(full):
                return self.send_zip(full, parse_qs(url.query).get("f", []))
        except (ConnectionError, TimeoutError):
            self.close_connection = True
            return
        except OSError:
            return self.error(403, "Accès impossible")
        self.error(404, "Introuvable")

    do_HEAD = do_GET

    def send_list(self, full, access):
        items = []
        if full is None:                       # racine d'une sélection de fichiers
            entries = list(self.share.items.items())
        else:
            with os.scandir(full) as it:
                entries = [(e.name, e.path) for e in it]
        for name, path in entries:
            if hidden(name) or not self.share.inside(os.path.realpath(path)):
                continue
            try:
                st = os.stat(path)
                items.append({"name": name, "dir": os.path.isdir(path), "size": st.st_size,
                              "time": int(st.st_mtime)})
            except OSError:
                continue
        items.sort(key=lambda i: (not i["dir"], i["name"].lower()))
        self.reply(200, {"items": items, "upload": access != "read", "access": access,
                         "note": self.share.note_version, "left": self.share.seconds_left(),
                         "max": self.share.max_bytes})

    def poll(self, token, query):
        """Profil, appareils, envois reçus, messages : une seule requête régulière."""
        share = self.share
        try:
            since = int(query.get("since", ["0"])[0])
        except ValueError:
            since = 0
        me = share.sessions[token]
        guest, access = bool(me["until"]), share.access_of(token)
        with share.lock:
            peers = [] if guest or access != "write" else [
                {"id": d["peer"], "name": d["pseudo"] or d["name"], "avatar": d["avatar"]}
                for k, d in share.sessions.items() if k != token and d["ok"]
                and d["ip"] not in share.blocked and time.time() - d["last"] < 20]
            chat = [] if guest else [
                {"n": m["n"], "who": m["who"], "avatar": m["avatar"], "text": m["text"],
                 "mine": m["token"] == token, "private": m["to"] is not None, "toname": m["toname"],
                 "from": share.sessions.get(m["token"], {}).get("peer", "") if m["token"] else "pc"}
                for m in share.chat if m["n"] > since
                and (m["to"] is None or token in (m["to"], m["token"]))]
            contacts = [] if guest else [
                {"id": d["peer"], "name": d["pseudo"] or d["name"], "avatar": d["avatar"]}
                for k, d in share.sessions.items() if k != token and d["ok"] and not d["until"]
                and d["ip"] not in share.blocked and time.time() - d["last"] < 20]
        inbox = [{k: o[k] for k in ("id", "sender", "kind", "name", "text", "size", "isdir")}
                 for o in share.offers_for(token)]
        screen = bool(share.screen) and not share.internet and not guest
        self.reply(200, {"access": access, "max": share.max_bytes, "guest": guest,
                         "me": {"pseudo": me["pseudo"], "avatar": me["avatar"]},
                         "owner": {"name": share.owner["name"], "avatar": share.owner["avatar"],
                                   "photo": bool(share.owner["photo"])},
                         "avatars": AVATARS, "peers": peers, "contacts": contacts, "inbox": inbox, "chat": chat,
                         "screen": screen, "control": screen and share.control == token
                         and time.time() < share.control_until})

    def send_screen(self, token):
        share = self.share
        if not share.screen or share.internet or share.sessions[token]["until"]:
            return self.error(403, "Écran non partagé")
        data = share.screen()
        if not data:
            return self.error(503, "Écran indisponible")
        self.reply(200, data, "image/jpeg")

    def send_offer(self, token, offer_id):
        item = next((o for o in self.share.offers_for(token) if o["id"] == offer_id), None)
        if not item or item["kind"] != "files" or not os.path.exists(item["path"]):
            return self.error(404, "Introuvable")
        if item["isdir"]:
            complete = self.send_zip(item["path"], [], base=item["path"])
        else:
            complete = self.send_file(item["path"])
        if complete:
            item["status"][token] = "téléchargé"
            self.share.log(t("{who} a reçu {name}", who=self.share.display(token), name=item["name"]))

    def send_link(self, key):
        with self.share.lock:
            link = self.share.links.get(key)
            if link and (link["until"] < time.time() or (link["max"] and link["count"] >= link["max"])):
                del self.share.links[key]
                link = None
            if link and self.command != "HEAD" and not self.headers.get("Range"):
                link["count"] += 1
        if not link or not os.path.isfile(link["path"]):
            return self.error(404, "Lien expiré ou introuvable")
        try:
            self.send_file(link["path"])
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except OSError:
            self.error(403, "Accès impossible")

    def attachment(self, name):
        return "attachment; filename*=UTF-8''" + quote(name, safe="")

    def send_file(self, full, inline=None):
        with open(full, "rb") as f:
            size = os.fstat(f.fileno()).st_size
            start, end, code = 0, size - 1, 200
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            if m and any(m.groups()):
                a, b = m.groups()
                if a:
                    start, end = int(a), min(int(b), size - 1) if b else size - 1
                else:
                    start = max(0, size - int(b))
                if start > end or start >= size:
                    return self.reply(416, headers=[("Content-Range", f"bytes */{size}")])
                code = 206
            length = end - start + 1
            self.send_response(code)
            self.send_header("Content-Type", inline or "application/octet-stream")
            self.send_header("Content-Length", str(length))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Disposition",
                             "inline" if inline else self.attachment(os.path.basename(full)))
            self.send_header("X-Content-Type-Options", "nosniff")
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            key = None
            if not inline:
                name = os.path.basename(full)
                self.share.log(t("{ip} télécharge {name}", ip=self.client_ip(), name=name))
                if start == 0:
                    self.share.count("envoyes", "octets_envoyes", 0)
                    with self.share.lock:
                        self.share.downloads[name] = self.share.downloads.get(name, 0) + 1
                key = self.share.begin(self.client_ip(), self.who(), name, "out", size, start)
            f.seek(start)
            try:
                while length > 0:
                    data = f.read(min(262144, length))
                    if not data:
                        self.close_connection = True
                        return False
                    self.wfile.write(data)
                    length -= len(data)
                    if key:
                        self.share.count("envoyes", "octets_envoyes", len(data), 0)
                        if not self.share.progress(key, len(data)):
                            self.close_connection = True      # annulé sur le PC
                            return False
                return True
            finally:
                if key:
                    self.share.end_transfer(key)

    def who(self):
        token = self.session()
        return self.share.display(token) if token else self.client_ip()

    def send_zip(self, full, chosen, base=None):
        """ZIP à la volée. full=None : la sélection entière. base : dossier envoyé à un appareil."""
        name = (os.path.basename(full or "") or "partage") + ".zip"
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition", self.attachment(name))
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command == "HEAD":
            return False
        self.share.log(t("{ip} télécharge {name}", ip=self.client_ip(), name=name))
        roots = ([(n, p) for n, p in self.share.items.items() if not chosen or n in chosen]
                 if full is None else [("", full)])
        allowed = (lambda p: self.share.within(base, p)) if base else self.share.inside
        key = self.share.begin(self.client_ip(), self.who(), name, "out", 0)

        def files():
            for prefix, top in roots:
                if os.path.isfile(top):
                    yield prefix, top
                    continue
                for folder, dirs, names in os.walk(top):
                    if chosen and full is not None and folder == full:   # sélection du visiteur
                        dirs[:] = [d for d in dirs if d in chosen]
                        names = [n for n in names if n in chosen]
                    dirs[:] = [d for d in dirs if not hidden(d)
                               and allowed(os.path.realpath(os.path.join(folder, d)))]
                    for n in names:
                        p = os.path.join(folder, n)
                        if not hidden(n) and allowed(os.path.realpath(p)):
                            rel = os.path.relpath(p, top).replace(os.sep, "/")
                            yield (f"{prefix}/{rel}" if prefix else rel), p

        try:
            with zipfile.ZipFile(self.wfile, "w", zipfile.ZIP_STORED, allowZip64=True,
                                 strict_timestamps=False) as z:
                for arc, p in files():
                    try:
                        src = open(p, "rb")
                    except OSError:
                        continue
                    with src, z.open(arc, "w", force_zip64=True) as dst:
                        while data := src.read(262144):
                            dst.write(data)
                            self.share.count("envoyes", "octets_envoyes", len(data), 0)
                            if not self.share.progress(key, len(data)):
                                raise ConnectionAbortedError      # annulé sur le PC
                        self.share.count("envoyes", "octets_envoyes", 0)
        finally:
            self.share.end_transfer(key)
        return True

    # ---------- POST ----------
    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self.error(411, "Longueur manquante")
        if not 0 <= length <= CHUNK_MAX:
            return self.error(413, "Requête trop grande")
        body = self.rfile.read(length)
        if len(body) != length:
            self.close_connection = True
            return
        # L'en-tête personnalisé empêche un autre site d'agir à la place du visiteur
        if not self.host_ok() or self.headers.get("X-XLink") != "1":
            return self.error(403, "Requête refusée")
        url = urlsplit(self.path)
        if self.client_ip() in self.share.blocked:
            return self.error(403, "Accès bloqué")
        if url.path == "/api/login":
            return self.login(body)
        token = self.approved()
        if not token:
            return self.error(401, "Connexion requise")
        access = self.share.access_of(token)
        guest = bool(self.share.sessions[token]["until"])
        if url.path in ("/api/note", "/api/mkdir") and access == "read":
            return self.error(403, "Le partage est en lecture seule")
        if url.path in ("/api/note", "/api/mkdir") and access == "drop":
            return self.error(403, "Dépôt uniquement")
        if url.path in ("/api/profile", "/api/chat", "/api/input"):
            if guest:
                return self.error(403, "Réservé aux appareils connectés avec le mot de passe")
            try:
                data = json.loads(body.decode("utf-8"))
                assert isinstance(data, dict)
            except (ValueError, AssertionError):
                return self.error(400, "Requête invalide")
            if url.path == "/api/profile":
                self.share.set_profile(token, data.get("pseudo", ""), data.get("avatar", ""))
            elif url.path == "/api/chat":
                device = self.share.sessions[token]
                wanted, to = str(data.get("to") or ""), None
                if wanted:
                    to = "pc" if wanted == "pc" else self.share.peer_token(wanted)
                    if not to or (to != "pc" and self.share.sessions[to]["until"]):
                        # surtout ne pas rabattre un message privé sur « tous »
                        return self.error(404, "Ce destinataire n'est plus connecté")
                self.share.say(self.share.display(token), data.get("text", ""), device["avatar"], token, to)
            else:
                if (self.share.internet or self.share.control != token or not self.share.on_input
                        or time.time() > self.share.control_until):
                    return self.error(403, "Contrôle non autorisé")
                self.share.on_input(data)
            return self.reply(200, {"ok": True})
        if url.path == "/api/note":
            self.share.set_note(body.decode("utf-8", "replace"))
            self.share.log(t("{ip} a modifié le bloc-notes", ip=self.client_ip()))
            return self.reply(200, {"v": self.share.note_version})
        if url.path == "/api/mkdir":
            q = parse_qs(url.query)
            folder = self.share.resolve(q.get("dir", [""])[0])
            name = safe_name(q.get("name", [""])[0])
            if not folder or not os.path.isdir(folder):
                return self.error(400, "Requête invalide")
            try:
                os.mkdir(os.path.join(folder, name))
            except FileExistsError:
                return self.error(409, "Ce nom existe déjà")
            except OSError:
                return self.error(500, "Création impossible")
            self.share.log(t("{ip} a créé le dossier {name}", ip=self.client_ip(), name=name))
            return self.reply(200, {"ok": True})
        if url.path == "/api/upload":
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                return self.upload(token, query, body)
            except OSError:
                return self.error(500, "Écriture impossible sur le PC")
        self.error(404, "Introuvable")

    def login(self, body):
        ip = self.client_ip()
        if self.share.locked(ip):
            return self.error(429, "Trop d'essais. Réessayez dans 5 minutes.")
        guest = None
        if not hmac.compare_digest(body, self.share.password.encode()):
            guest = self.share.find_guest(body)
        if not guest and not hmac.compare_digest(body, self.share.password.encode()):
            with self.share.lock:
                self.share.fails.setdefault(ip, []).append(time.time())
            self.share.log(t("{ip} : mot de passe refusé", ip=ip))
            return self.error(401, "Mot de passe incorrect")
        token = self.share.new_session(ip, self.headers.get("User-Agent", ""), guest)
        if not token:
            return self.error(429, "Trop d'appareils. Réessayez plus tard.")
        self.reply(200, {"ok": True}, headers=[self.cookie(token)])

    def upload_target(self, token, q):
        """Dossier de destination d'un envoi -> (dossier, destinataire, demande) ou une erreur."""
        share = self.share
        access = share.access_of(token)
        request = next((o for o in share.offers_for(token)
                        if o["id"] == q.get("req") and o["kind"] == "request"), None)
        if q.get("to"):
            peer = share.peer_token(q["to"])
            if access != "write" or not peer or share.sessions[token]["until"]:
                return (403, "Envoi vers cet appareil impossible")
            if not share.relay:
                share.relay = tempfile.mkdtemp(prefix="xlink-relais-")
            return (tempfile.mkdtemp(dir=share.relay), peer, None)
        if access == "read" and not request:
            return (403, "Le partage est en lecture seule")
        rel = "" if access == "drop" or request else q.get("dir", "").strip("/")
        folder = share.resolve(rel) if rel else share.inbox
        if not folder or not os.path.isdir(folder):
            return (400, "Requête invalide")
        parts = []
        if share.sort_by_sender and not rel:
            parts.append(safe_name(share.display(token)))
        sub = [p for p in q.get("rel", "").split("/") if p]
        if len(sub) > 12:
            return (400, "Requête invalide")
        parts += [safe_name(p) for p in sub]
        base = folder
        for part in parts:                     # sous-dossiers d'un dossier envoyé
            folder = os.path.join(folder, part)
            if not share.within(base, os.path.realpath(folder)):
                return (400, "Requête invalide")
            os.makedirs(folder, exist_ok=True)
        return (folder, None, request)

    def upload(self, token, q, body):
        share = self.share
        try:
            uid, offset, total = q["id"], int(q["offset"]), int(q["total"])
            name = safe_name(q["name"])
        except (KeyError, ValueError):
            return self.error(400, "Requête invalide")
        if not re.fullmatch(r"[a-z0-9]{8,32}", uid):
            return self.error(400, "Requête invalide")
        if total < 0 or total > share.max_bytes:
            return self.error(413, "Fichier trop volumineux")
        ip = self.client_ip()
        key = (ip, uid)          # reste valable si la page est rechargée : l'envoi reprend
        fresh = q.get("fresh") == "1"
        with share.lock:
            if fresh:
                share.done.discard(key)
                share.cancelled.discard(key)
            if key in share.cancelled:
                return self.error(410, "Envoi annulé sur le PC")
            if key in share.done:                 # réponse perdue : déjà reçu
                return self.reply(200, {"done": True})
            share.drop_stale_uploads()
            up = share.uploads.get(key)
        if up is None:
            if offset != 0:
                return self.error(409, "Envoi à recommencer")
            if len(share.uploads) >= 20:
                return self.error(429, "Trop d'envois en cours")
            target = self.upload_target(token, q)
            if len(target) == 2:
                return self.error(*target)
            folder, peer, request = target
            if shutil.disk_usage(folder).free < total + 200 * 1024 * 1024:
                return self.error(507, "Espace disque insuffisant sur le PC")
            part = os.path.join(folder, f".xlink-{secrets.token_hex(8)}.part")
            open(part, "xb").close()
            up = {"part": part, "folder": folder, "name": name, "total": total, "size": 0,
                  "at": time.time(), "peer": peer, "request": request, "transfer": None}
            with share.lock:
                share.uploads[key] = up
        elif up["total"] != total or up["name"] != name:
            return self.error(409, "Envoi à recommencer")
        if up["transfer"] not in share.transfers:
            up["transfer"] = share.begin(ip, share.display(token), name, "in", total, up["size"])
            with share.lock:
                share.transfers[up["transfer"]]["upload"] = key
        with share.lock:
            if share.uploads.get(key) is not up:
                return self.error(410, "Envoi annulé sur le PC")
            up["at"] = time.time()
            if offset != up["size"] or offset + len(body) > up["total"]:
                return self.reply(409, {"error": "Reprise de l'envoi", "size": up["size"]})
            with open(up["part"], "ab") as f:
                f.write(body)
            up["size"] += len(body)
        share.progress(up["transfer"], len(body))
        share.count("recus", "octets_recus", len(body), 0)
        with share.lock:
            if share.uploads.get(key) is not up:
                return self.error(410, "Envoi annulé sur le PC")
            if up["size"] < up["total"]:
                return self.reply(200, {"done": False})
            # Terminé : jamais d'écrasement d'un fichier existant
            final = free_path(up["folder"], up["name"])
            os.rename(up["part"], final)
            del share.uploads[key]
            share.done.add(key)
        share.end_transfer(up["transfer"])
        share.count("recus", "octets_recus", 0)
        if up["peer"]:
            share.offer(up["peer"], share.display(token), final, sender_token=token)
            share.log(t("{ip} a envoyé {name} à {who}", ip=ip, name=os.path.basename(final),
                        who=share.display(up["peer"])))
        else:
            share.log(t("{ip} a envoyé {name}", ip=ip, name=os.path.basename(final)))
            if up["request"]:
                up["request"]["status"][token] = "reçu"
            if share.on_file:
                share.on_file(final)
        self.reply(200, {"done": True})
