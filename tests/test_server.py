"""Tests du serveur XLink : python -m unittest discover -s tests -v"""
import http.client, io, json, os, sys, tempfile, unittest, zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image
from server import Share, safe_name

X = {"X-XLink": "1"}


class Base(unittest.TestCase):
    options = {}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "partage")
        os.mkdir(self.root)
        self.write("../secret.txt", b"secret")
        self.write("note.txt", b"0123456789")
        self.share = Share(self.root, "motdepasse", log=lambda m: None, **self.options)
        self.port = self.share.start(0)

    def tearDown(self):
        self.share.stop()
        self.tmp.cleanup()

    def write(self, name, data):
        with open(os.path.join(self.root, name), "wb") as f:
            f.write(data)

    def req(self, method, url, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, url, body, headers or {})
            r = conn.getresponse()
            return r.status, r.read(), r.headers
        finally:
            conn.close()

    def login(self):
        status, _, headers = self.req("POST", "/api/login", "motdepasse", X)
        self.assertEqual(status, 200)
        return {**X, "Cookie": headers["Set-Cookie"].split(";")[0]}

    def upload(self, auth, name, data, offset=0, total=None, uid="abcdefgh12"):
        total = len(data) if total is None else total
        return self.req("POST", f"/api/upload?name={name}&id={uid}&offset={offset}&total={total}", data, auth)


class Security(Base):
    def test_logo_served_without_login(self):
        status, body, headers = self.req("GET", "/logo.png")
        self.assertEqual((status, headers["Content-Type"], body[:4]), (200, "image/png", b"\x89PNG"))

    def test_login_required_and_lockout(self):
        self.assertEqual(self.req("GET", "/api/list")[0], 401)
        for _ in range(5):
            self.assertEqual(self.req("POST", "/api/login", "faux", X)[0], 401)
        self.assertEqual(self.req("POST", "/api/login", "motdepasse", X)[0], 429)

    def test_no_escape_from_folder(self):
        auth = self.login()
        for path in ("../secret.txt", "%2e%2e/secret.txt", "..%5csecret.txt", "C:/Windows"):
            self.assertEqual(self.req("GET", f"/download?path={path}", headers=auth)[0], 404, path)

    def test_foreign_host_and_missing_header(self):
        auth = self.login()
        self.assertEqual(self.req("GET", "/api/list", headers={**auth, "Host": "evil.example"})[0], 403)
        self.assertEqual(self.req("POST", "/api/note", "x", {"Cookie": auth["Cookie"]})[0], 403)

    def test_names(self):
        self.assertEqual(safe_name("../../a.txt"), "a.txt")
        self.assertEqual(safe_name("CON.txt"), "_CON.txt")
        self.assertEqual(safe_name('a<b>:"c.txt'), "a_b___c.txt")

    def test_active_content_not_previewed(self):
        self.write("page.html", b"<script></script>")
        self.assertEqual(self.req("GET", "/view?path=page.html", headers=self.login())[0], 404)


class Files(Base):
    def test_download_resume_and_zip(self):
        auth = self.login()
        status, body, _ = self.req("GET", "/download?path=note.txt", headers={**auth, "Range": "bytes=2-4"})
        self.assertEqual((status, body), (206, b"234"))
        archive = zipfile.ZipFile(io.BytesIO(self.req("GET", "/zip", headers=auth)[1]))
        self.assertIsNone(archive.testzip())
        self.assertEqual(archive.namelist(), ["note.txt"])

    def test_upload_never_overwrites_and_resumes(self):
        auth = self.login()
        self.assertEqual(self.upload(auth, "note.txt", b"abc", total=6)[0], 200)
        status, body, _ = self.upload(auth, "note.txt", b"abc", total=6)
        self.assertEqual((status, json.loads(body)["size"]), (409, 3))
        self.assertEqual(self.upload(auth, "note.txt", b"def", 3, 6)[0], 200)
        with open(os.path.join(self.root, "note (1).txt"), "rb") as f:
            self.assertEqual(f.read(), b"abcdef")
        self.assertEqual(self.share.stats["octets_recus"], 6)
        self.assertEqual(self.share.stats["recus"], 1)

    def test_thumbnail(self):
        Image.new("RGB", (400, 300), "red").save(os.path.join(self.root, "p.jpg"))
        status, body, _ = self.req("GET", "/thumb?path=p.jpg", headers=self.login())
        self.assertEqual((status, Image.open(io.BytesIO(body)).size), (200, (96, 72)))


class Permissions(Base):
    def test_read_only(self):
        self.share.access = "read"
        auth = self.login()
        self.assertEqual(self.upload(auth, "a", b"x")[0], 403)

    def test_drop_box(self):
        self.share.access = "drop"
        auth = self.login()
        for url in ("/api/list", "/download?path=note.txt", "/zip", "/view?path=note.txt", "/api/note"):
            self.assertEqual(self.req("GET", url, headers=auth)[0], 403, url)
        self.assertEqual(self.upload(auth, "depot.txt", b"ok")[0], 200)


class Approval(Base):
    options = {"approval": True}

    def test_approve_then_block(self):
        auth = self.login()
        self.assertEqual(self.req("GET", "/api/list", headers=auth)[0], 401)
        token = self.share.devices()[0][0]
        self.share.approve(token)
        self.assertEqual(self.req("GET", "/api/list", headers=auth)[0], 200)
        self.share.block(token)
        self.assertEqual(self.req("GET", "/api/list", headers=auth)[0], 403)
        self.assertEqual(self.share.devices(), [])
        self.assertEqual(list(self.share.blocked), ["127.0.0.1"])
        self.share.unblock("127.0.0.1")                 # sans redémarrer ni se reconnecter
        self.assertEqual(self.req("GET", "/api/list", headers=auth)[0], 200)
        self.assertEqual(len(self.share.devices()), 1)

    def test_waiting_list_limited_per_address(self):
        for _ in range(3):
            self.login()
        self.assertEqual(self.req("POST", "/api/login", "motdepasse", X)[0], 429)


class Ports(Base):
    def test_busy_port_uses_next_one(self):
        other = Share(self.root, log=lambda m: None)
        try:
            self.assertNotEqual(other.start(self.port), self.port)
        finally:
            other.stop()


if __name__ == "__main__":
    unittest.main()
