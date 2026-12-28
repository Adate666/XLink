"""Fonctions de la version 10 : droits, invités, sélection, envois ciblés, liens, écran."""
import http.client, io, json, os, sys, tempfile, unittest, zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import screen, tools
from server import Share


class Client:
    def __init__(self, port):
        self.port, self.cookie = port, ""

    def call(self, method, url, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Cookie": self.cookie}
        if method == "POST":
            headers["X-XLink"] = "1"
        conn.request(method, url, body, headers)
        answer = conn.getresponse()
        data = answer.read()
        if answer.getheader("Set-Cookie"):
            self.cookie = answer.getheader("Set-Cookie").split(";")[0]
        conn.close()
        return answer.status, data

    def login(self, password="secret"):
        return self.call("POST", "/api/login", password.encode())[0]

    def poll(self):
        return json.loads(self.call("GET", "/api/poll")[1])

    def upload(self, name, data, uid="a" * 16, **extra):
        q = "".join(f"&{k}={v}" for k, v in extra.items())
        return self.call("POST", f"/api/upload?name={name}&id={uid}&offset=0&total={len(data)}&fresh=1{q}", data)[0]


class Version10(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "partage")
        os.mkdir(self.root)
        self.write("a.txt", b"bonjour")
        with open(os.path.join(self.tmp.name, "secret.txt"), "wb") as f:
            f.write(b"interdit")

    def write(self, name, data):
        with open(os.path.join(self.root, name), "wb") as f:
            f.write(data)
        return os.path.join(self.root, name)

    def serve(self, **kw):
        kw.setdefault("password", "secret")
        root = kw.pop("root", self.root)
        self.share = Share(root, log=lambda m: None, **kw)
        port = self.share.start(0)
        self.addCleanup(self.share.stop)
        return port

    def client(self, port, password="secret"):
        c = Client(port)
        self.assertEqual(c.login(password), 200)
        return c

    def token(self, client):
        return client.cookie.split("=", 1)[1]

    def test_rights_per_device(self):
        port = self.serve(access="read")
        one, two = self.client(port), self.client(port)
        self.assertEqual(one.upload("x.txt", b"1"), 403)
        self.share.set_rights(self.token(one), "write")
        self.assertEqual(one.upload("x.txt", b"1"), 200)
        self.assertEqual(two.upload("y.txt", b"1"), 403)
        self.share.set_rights(self.token(two), "drop")
        self.assertEqual(two.call("GET", "/api/list")[0], 403)

    def test_guest_code_is_read_only_and_expires(self):
        port = self.serve()
        code = self.share.add_guest(5)
        guest = self.client(port, code)
        self.assertEqual(guest.call("GET", "/api/list")[0], 200)
        self.assertEqual(guest.upload("x.txt", b"1"), 403)
        self.assertEqual(guest.call("POST", "/api/chat", b'{"text":"x"}')[0], 403)
        self.share.sessions[self.token(guest)]["until"] = 1
        self.assertEqual(guest.call("GET", "/api/list")[0], 401)
        self.share.guests[code]["until"] = 1
        self.assertEqual(Client(port).login(code), 401)

    def test_selected_files_without_folder(self):
        inbox = os.path.join(self.tmp.name, "recus")
        os.mkdir(inbox)
        folder = os.path.join(self.tmp.name, "album")
        os.mkdir(folder)
        with open(os.path.join(folder, "p.txt"), "wb") as f:
            f.write(b"photo")
        port = self.serve(root=None, items=[os.path.join(self.root, "a.txt"), folder], inbox=inbox)
        c = self.client(port)
        names = [i["name"] for i in json.loads(c.call("GET", "/api/list")[1])["items"]]
        self.assertEqual(names, ["album", "a.txt"])
        self.assertEqual(c.call("GET", "/download?path=a.txt"), (200, b"bonjour"))
        self.assertEqual(c.call("GET", "/download?path=album/p.txt"), (200, b"photo"))
        self.assertEqual(c.call("GET", "/download?path=album/../secret.txt")[0], 404)
        self.assertEqual(c.call("GET", "/download?path=secret.txt")[0], 404)
        archive = zipfile.ZipFile(io.BytesIO(c.call("GET", "/zip?path=")[1]))
        self.assertEqual(sorted(archive.namelist()), ["a.txt", "album/p.txt"])
        self.assertEqual(c.upload("neuf.txt", b"1"), 200)
        self.assertTrue(os.path.isfile(os.path.join(inbox, "neuf.txt")))

    def test_folder_upload_and_sorting(self):
        port = self.serve()
        c = self.client(port)
        self.assertEqual(c.upload("p.txt", b"1", rel="photos/2026"), 200)
        self.assertTrue(os.path.isfile(os.path.join(self.root, "photos", "2026", "p.txt")))
        self.assertEqual(c.upload("q.txt", b"1", uid="b" * 16, rel="../../dehors"), 200)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "dehors")))
        self.share.sort_by_sender = True
        c.call("POST", "/api/profile", b'{"pseudo":"../Awa","avatar":"x"}')
        self.assertEqual(c.upload("r.txt", b"1", uid="c" * 16), 200)
        sorted_in = [d for d in os.listdir(self.root) if "Awa" in d]
        self.assertEqual(len(sorted_in), 1)
        self.assertTrue(os.path.isfile(os.path.join(self.root, sorted_in[0], "r.txt")))

    def test_upload_resumes_after_reload_and_can_be_cancelled(self):
        port = self.serve()
        c = self.client(port)
        url = "/api/upload?name=g.bin&id=%s&total=6" % ("d" * 16)
        self.assertEqual(c.call("POST", url + "&offset=0&fresh=1", b"abc")[0], 200)
        again = self.client(port)                      # page rechargée, nouvelle session
        status, body = again.call("POST", url + "&offset=0&fresh=1", b"abc")
        self.assertEqual((status, json.loads(body)["size"]), (409, 3))
        key = self.share.transfer_list()[0][0]
        self.share.cancel_transfer(key)
        self.assertEqual(again.call("POST", url + "&offset=3", b"def")[0], 410)
        self.assertEqual(os.listdir(self.root), ["a.txt"])

    def test_send_between_devices_and_from_pc(self):
        port = self.serve()
        awa, ben, eve = (self.client(port) for _ in range(3))
        awa.call("POST", "/api/profile", '{"pseudo":"Awa","avatar":"🦊"}'.encode())
        peers = awa.poll()["peers"]
        self.assertEqual(len(peers), 2)
        ben_id = self.share.sessions[self.token(ben)]["peer"]
        self.assertEqual(awa.upload("cadeau.txt", b"pour ben", to=ben_id), 200)
        self.assertNotIn("cadeau.txt", os.listdir(self.root))
        offer = ben.poll()["inbox"][0]
        self.assertEqual((offer["sender"], offer["name"]), ("Awa", "cadeau.txt"))
        self.assertEqual(ben.call("GET", "/inbox/get?id=" + offer["id"]), (200, b"pour ben"))
        self.assertEqual(eve.poll()["inbox"], [])
        self.assertEqual(eve.call("GET", "/inbox/get?id=" + offer["id"])[0], 404)
        item = self.share.offer(self.token(eve), "PC", os.path.join(self.tmp.name, "secret.txt"))
        self.assertEqual(eve.call("GET", "/inbox/get?id=" + item["id"]), (200, b"interdit"))
        self.assertEqual(ben.call("GET", "/inbox/get?id=" + item["id"])[0], 404)
        self.assertEqual(item["status"][self.token(eve)], "téléchargé")
        relay = self.share.relay
        self.share.stop()
        self.assertFalse(os.path.exists(relay))

    def test_request_allows_one_upload_in_read_only(self):
        port = self.serve(access="read")
        c = self.client(port)
        item = self.share.offer(self.token(c), "PC", text="ta photo")
        self.assertEqual(c.upload("x.txt", b"1", uid="e" * 16), 403)
        self.assertEqual(c.upload("photo.txt", b"1", req=item["id"]), 200)
        self.assertEqual(item["status"][self.token(c)], "reçu")

    def test_chat_single_link_and_counter(self):
        port = self.serve()
        c = self.client(port)
        c.call("POST", "/api/chat", b'{"text":"salut"}')
        self.share.say("PC", "bienvenue")
        self.assertEqual([m["text"] for m in c.poll()["chat"]], ["salut", "bienvenue"])
        key = self.share.add_link(os.path.join(self.root, "a.txt"), max_count=1)
        stranger = Client(port)
        self.assertEqual(stranger.call("GET", "/f/" + key), (200, b"bonjour"))
        self.assertEqual(stranger.call("GET", "/f/" + key)[0], 404)
        self.assertEqual(stranger.call("GET", "/api/list")[0], 401)
        self.assertEqual(self.share.downloads, {"a.txt": 1})

    def test_screen_and_control_need_permission(self):
        port = self.serve()
        c, other = self.client(port), self.client(port)
        self.assertEqual(c.call("GET", "/screen.jpg")[0], 403)
        self.share.screen = lambda: b"image"
        self.assertEqual(c.call("GET", "/screen.jpg"), (200, b"image"))
        got = []
        self.share.on_input = got.append
        click = b'{"type":"click","x":0.5,"y":0.5}'
        self.assertEqual(c.call("POST", "/api/input", click)[0], 403)
        self.share.control, self.share.control_until = self.token(c), 9e12
        self.assertEqual(c.call("POST", "/api/input", click)[0], 200)
        self.assertEqual(other.call("POST", "/api/input", click)[0], 403)
        self.share.control_until = 1
        self.assertEqual(c.call("POST", "/api/input", click)[0], 403)
        self.assertEqual(len(got), 1)
        self.share.internet = True
        self.assertEqual(c.call("GET", "/screen.jpg")[0], 403)
        self.share.internet = False

    def test_slow_download_is_not_cut(self):
        self.serve()
        key = self.share.begin("ip", "Awa", "gros.bin", "out", 10)
        self.share.transfers[key]["at"] -= 100
        self.assertEqual(len(self.share.transfer_list()), 1)
        self.assertTrue(self.share.progress(key, 1))

    def test_private_messages(self):
        port = self.serve(access="read")
        awa, ben, eve = (self.client(port) for _ in range(3))
        heard = []
        self.share.on_chat = lambda who, text, token: heard.append(text)
        ids = {k: self.share.sessions[self.token(c)]["peer"] for k, c in (("ben", ben), ("awa", awa))}
        self.assertEqual(len(awa.poll()["contacts"]), 2)      # même en lecture seule

        def send(client, text, to):
            return client.call("POST", "/api/chat", json.dumps({"text": text, "to": to}).encode())[0]

        def seen(client):
            return [m["text"] for m in client.poll()["chat"]]

        self.assertEqual(send(awa, "entre nous", ids["ben"]), 200)
        self.assertEqual(send(eve, "pour le PC", "pc"), 200)
        self.share.say("PC", "à Awa seulement", to=self.token(awa))
        self.assertEqual(seen(awa), ["entre nous", "à Awa seulement"])
        self.assertEqual(seen(ben), ["entre nous"])
        self.assertEqual(seen(eve), ["pour le PC"])
        self.assertEqual([m["text"] for m in self.share.pc_chat()], ["pour le PC", "à Awa seulement"])
        self.assertEqual(heard, ["pour le PC"])
        del self.share.sessions[self.token(ben)]              # Ben n'est plus là
        self.assertEqual(send(awa, "secret", ids["ben"]), 404)    # jamais rabattu sur « tous »
        self.assertNotIn("secret", [m["text"] for m in self.share.chat])

    def test_helpers(self):
        self.assertEqual(tools.wifi_payload('a;b', 'p"w'), 'WIFI:T:WPA;S:a\\;b;P:p\\"w;;')
        self.assertTrue(tools.newer("v10.1", "10.0"))
        self.assertFalse(tools.newer("v10", "10.0"))
        self.assertTrue(tools.valid_address("192.168.1.4:37000"))
        self.assertFalse(tools.valid_address("x; calc"))
        self.assertEqual(screen.events({"type": "key", "key": "win"}), [])
        self.assertEqual(screen.events({"type": "click", "x": 5, "y": -1})[0], ("move", 1.0, 0.0))
        with self.assertRaises(ValueError):
            tools.latest_release("pas un depot")


if __name__ == "__main__":
    unittest.main()
