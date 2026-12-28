"""Lance l'application entière, y compris le code réservé à Windows (registre simulé).

Ignoré s'il n'y a pas d'écran ou pas de CustomTkinter."""
import ctypes, os, subprocess, sys, tempfile, types, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def fake_winreg():
    """Registre en mémoire : le test ne touche jamais au vrai registre."""
    keys = {}

    class Key:
        def __init__(self, name):
            self.name = name

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

    def open_key(hive, name):
        if name not in keys:
            raise FileNotFoundError(name)
        return Key(name)

    def create_key(hive, name):
        keys.setdefault(name, {})
        return Key(name)

    module = types.SimpleNamespace(
        HKEY_CURRENT_USER=1, REG_SZ=1, keys=keys, OpenKey=open_key, CreateKey=create_key,
        CloseKey=lambda key: None, DeleteKey=lambda hive, name: keys.pop(name),
        SetValueEx=lambda key, name, r, kind, value: keys[key.name].__setitem__(name, value),
        SetValue=lambda hive, name, kind, value: keys.setdefault(name, {}).__setitem__("", value))
    return module


class WindowsApp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        try:
            import customtkinter as ctk
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": self.tmp.name}):
                sys.modules.pop("xlink", None)
                import xlink
            ctk.deactivate_automatic_dpi_awareness()    # pas de vrai DPI Windows ici
            self.root = ctk.CTk()
        except Exception as error:          # pas d'affichage ou dépendance absente
            self.skipTest(str(error))
        self.xlink = xlink
        self.errors = []
        self.root.report_callback_exception = lambda kind, value, trace: self.errors.append(value)
        self.registry = fake_winreg()
        windll = mock.MagicMock()
        for patch in (mock.patch.dict(sys.modules, {"winreg": self.registry}),
                      mock.patch.object(sys, "platform", "win32"),
                      mock.patch.object(sys, "frozen", True, create=True),
                      mock.patch.object(ctypes, "windll", windll, create=True),
                      mock.patch.object(os, "startfile", lambda path: None, create=True),
                      mock.patch.object(subprocess, "Popen", mock.MagicMock()),
                      mock.patch.object(xlink.messagebox, "askyesno", lambda *a: True)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_every_windows_feature(self):
        app = self.xlink.App(self.root)         # l'erreur « config » se produisait ici
        self.addCleanup(self.root.destroy)

        app.toggle_menu()                       # ajoute le menu clic droit
        self.assertEqual(len(self.registry.keys), 4)
        app.toggle_menu()                       # puis le retire
        self.assertEqual(self.registry.keys, {})

        share = os.path.join(self.tmp.name, "partage")
        os.mkdir(share)
        app.folder.set(share)
        app.port.set("8799")
        app.start()
        self.assertIsNotNone(app.share)
        app.open_folder()
        app.reveal(os.path.join(share, "x"))
        for language in ("en", "fr"):
            app.lang.set(language)
            app.change_language()
        for page, _ in self.xlink.PAGES:
            app.show(page)
            self.root.update()
        token = app.share.new_session("192.168.1.20", "Android Chrome")
        for action, value in (("block", token), ("unblock", "192.168.1.20")):
            app.act(action, value)
            app.refresh_devices()
            self.root.update()
            self.assertEqual("192.168.1.20" in app.share.blocked, action == "block")
        self.version_10(app, share, token)
        app.stop()
        app.save_settings()
        import ui                               # écran de bienvenue
        done = []
        ui.splash(self.root, app.logo, lambda: done.append(True), duration=0.1)
        for _ in range(100):
            self.root.update()
            if done:
                break
            self.root.after(20)
        self.assertEqual(done, [True])
        self.assertEqual(self.errors, [])

    def version_10(self, app, share, token):
        xlink = self.xlink
        app.refresh_devices()
        app.set_rights(token, "Voir")
        self.assertEqual(app.share.sessions[token]["rights"], "read")
        app.chat_text.set("bonjour")
        app.say()
        app.refresh_recipients()
        app.chat_to.set(next(iter(app.chat_targets)))
        app.chat_text.set("en privé")
        app.say()
        self.assertEqual(app.share.chat[-1]["to"], token)
        app.share.say("Awa", "coucou", token=token)
        app.refresh_chat()
        app.chat_to.set("Tous")
        app.reply_to(app.chat_lines[-1])
        self.assertEqual(app.chat_targets[app.chat_to.get()], token)
        app.chat_to.set("appareil disparu")
        app.chat_text.set("ne pas diffuser")
        app.say()
        self.assertNotEqual(app.share.chat[-1]["text"], "ne pas diffuser")
        key = app.share.begin("1.2.3.4", "Awa", "film.mp4", "out", 100, 0)
        app.refresh_transfers()
        app.refresh_chat()
        app.refresh_followup()
        self.assertIn(key, app.transfer_widgets)
        app.share.end_transfer(key)
        app.refresh_transfers()
        self.assertEqual(app.transfer_widgets, {})

        photo = os.path.join(share, "moi.png")
        from PIL import Image
        Image.new("RGB", (40, 40)).save(photo)
        import features
        with mock.patch.object(features.filedialog, "askopenfilenames", lambda **k: [photo]), \
                mock.patch.object(features.filedialog, "askopenfilename", lambda **k: photo):
            app.send_to(None)
            app.single_link()
            app.choose_photo()
        app.refresh_followup()
        app.guest_code()
        with mock.patch.object(app, "ask", lambda text: "Bureau"):
            app.save_profile()
        self.assertIn("Bureau", app.profiles)
        app.delete_profile()

        app.show_screen.set(True)
        app.toggle_screen()
        app.start_control(token, "Android")
        self.assertEqual(app.share.control, token)
        self.root.update()
        app.stop_control()
        self.assertIsNone(app.share.control)

        for theme in ("light", "dark"):
            app.theme.set(theme)
            app.set_theme()
            self.root.update()

        icon = mock.MagicMock()                # zone de notification simulée
        fake = types.SimpleNamespace(Icon=lambda *a: icon, Menu=mock.MagicMock(), MenuItem=mock.MagicMock())
        with mock.patch.dict(sys.modules, {"pystray": fake}):
            app.close()
            self.assertIsNotNone(app.share)      # le partage continue
            app.events.put(("tray", None, "open"))
            app.tick()
        self.assertIsNone(app.tray)

        app.stop()                             # partage d'une sélection de fichiers
        app.inbox_folder = lambda: os.path.join(self.tmp.name, "recus")
        app.dropped([photo, share])
        self.assertEqual(len(app.items), 2)
        app.start()
        self.assertEqual(len(app.share.items), 2)
        app.change_language()
        self.assertEqual(len(app.items), 2)      # la sélection survit au changement de langue


if __name__ == "__main__":
    unittest.main()
