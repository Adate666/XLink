"""Écran du PC : capture en JPEG et, sous Windows, souris et clavier à distance."""
import io, sys, threading, time

from PIL import ImageGrab

MAX_WIDTH = 1280
KEYS = {"enter": 0x0D, "backspace": 0x08, "tab": 0x09, "escape": 0x1B,
        "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28}
_lock, _cache = threading.Lock(), [0.0, None]


def capture():
    """Image de l'écran principal ; la même est réutilisée pendant 0,25 s pour ménager le PC."""
    with _lock:
        if time.time() - _cache[0] > 0.25 or _cache[1] is None:
            try:
                image = ImageGrab.grab().convert("RGB")
            except Exception:              # session verrouillée, écran indisponible
                return None
            if image.width > MAX_WIDTH:
                image = image.resize((MAX_WIDTH, image.height * MAX_WIDTH // image.width))
            out = io.BytesIO()
            image.save(out, "JPEG", quality=60)
            _cache[:] = [time.time(), out.getvalue()]
        return _cache[1]


def clamp(value):
    return min(1.0, max(0.0, float(value)))


def events(data):
    """Demande du téléphone -> liste d'actions sûres. Toute valeur inattendue est ignorée."""
    try:
        kind = data.get("type")
        if kind in ("click", "right", "drag"):
            out = [("move", clamp(data["x"]), clamp(data["y"]))]
            if kind == "drag":
                return out + [("down", "left"), ("move", clamp(data["x2"]), clamp(data["y2"])), ("up", "left")]
            button = "right" if kind == "right" else "left"
            return out + [("down", button), ("up", button)]
        if kind == "text":
            return [("char", c) for c in str(data["text"])[:500] if c.isprintable()]
        if kind == "key":
            if data["key"] in ("wheelup", "wheeldown"):
                return [("wheel", 360 if data["key"] == "wheelup" else -360)]
            return [("key", KEYS[data["key"]])]
    except (KeyError, TypeError, ValueError):
        pass
    return []


def apply(data):
    """Exécute la demande avec l'API de Windows."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes
    user = ctypes.windll.user32

    class KeyInput(ctypes.Structure):
        _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

    class MouseInput(ctypes.Structure):        # donne à l'union la taille attendue par Windows
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD),
                    ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

    class Union(ctypes.Union):
        _fields_ = [("ki", KeyInput), ("mi", MouseInput)]

    class Input(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", Union)]

    for event in events(data):
        kind = event[0]
        if kind == "move":
            user.SetCursorPos(int(event[1] * (user.GetSystemMetrics(0) - 1)),
                              int(event[2] * (user.GetSystemMetrics(1) - 1)))
        elif kind in ("down", "up"):
            flags = {("down", "left"): 2, ("up", "left"): 4, ("down", "right"): 8, ("up", "right"): 16}
            user.mouse_event(flags[event], 0, 0, 0, 0)
        elif kind == "wheel":
            user.mouse_event(0x0800, 0, 0, ctypes.c_long(event[1]), 0)
        elif kind == "key":
            user.keybd_event(event[1], 0, 0, 0)
            user.keybd_event(event[1], 0, 2, 0)
        elif kind == "char":                    # Unicode : accents et emojis compris
            units = event[1].encode("utf-16-le")
            for i in range(0, len(units), 2):
                code = int.from_bytes(units[i:i + 2], "little")
                for flags in (4, 6):
                    item = Input(1, Union(ki=KeyInput(0, code, flags, 0, 0)))
                    user.SendInput(1, ctypes.byref(item), ctypes.sizeof(item))
