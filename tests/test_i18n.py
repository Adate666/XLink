"""Vérifie qu'aucun texte n'a été oublié dans les traductions."""
import ast, os, re, string, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from i18n import EN, WEB_EN, set_language, t


def source(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class Translations(unittest.TestCase):
    def test_every_t_call_has_english(self):
        for name in ("xlink.py", "ui.py", "server.py"):
            for node in ast.walk(ast.parse(source(name))):
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "t" and node.args:
                    for c in ast.walk(node.args[0]):
                        if isinstance(c, ast.Constant) and isinstance(c.value, str) and len(c.value) > 2 \
                                and c.value not in ("Internet",):
                            self.assertIn(c.value, EN, f"{name}:{c.lineno}")

    def test_placeholders_match(self):
        names = lambda s: sorted(f for _, f, _, _ in string.Formatter().parse(s) if f)
        for french, english in EN.items():
            self.assertEqual(names(french), names(english), french)

    def test_web_and_server_errors(self):
        for key in re.findall(r"\bT\('((?:[^'\\]|\\.)*)'", source("web.py")):
            self.assertIn(key.replace("\\'", "'"), WEB_EN, key)
        for key in re.findall(r'(?:error\(\d+, |"error": )"([^"]+)"', source("server.py")):
            self.assertIn(key, WEB_EN, key)

    def test_t_never_shadowed(self):
        """Une variable locale « t » masquerait la fonction de traduction."""
        for name in ("xlink.py", "ui.py", "server.py"):
            for node in ast.walk(ast.parse(source(name))):
                if isinstance(node, ast.Name) and node.id == "t":
                    self.assertNotIsInstance(node.ctx, ast.Store, f"{name}:{node.lineno}")

    def test_switch(self):
        set_language("en")
        try:
            self.assertEqual(t("Accueil"), "Home")
        finally:
            set_language("fr")


if __name__ == "__main__":
    unittest.main()
