"""Outils annexes : QR Wi-Fi, mises à jour, scrcpy (écran Android) et analyse antivirus."""
import glob, hashlib, json, os, re, shutil, subprocess, sys, urllib.request, zipfile

SCRCPY_API = "https://api.github.com/repos/Genymobile/scrcpy/releases/latest"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def wifi_payload(ssid, password):
    """Texte d'un QR code qui fait rejoindre le Wi-Fi."""
    def escape(value):
        return re.sub(r'([\\;,:"])', r"\\\1", value)
    if not password:
        return f"WIFI:T:nopass;S:{escape(ssid)};;"
    return f"WIFI:T:WPA;S:{escape(ssid)};P:{escape(password)};;"


def version_tuple(text):
    return tuple(int(n) for n in re.findall(r"\d+", text)[:3]) or (0,)


def get_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": "XLink", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=20) as answer:
        return json.load(answer)


def latest_release(repo):
    """Dépôt « nom/projet » -> (version, page de la version). Rien n'est installé automatiquement."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise ValueError(repo)
    data = get_json(f"https://api.github.com/repos/{repo}/releases/latest")
    return data["tag_name"], f"https://github.com/{repo}/releases/latest"


def newer(tag, current):
    a, b = version_tuple(tag), version_tuple(current)
    size = max(len(a), len(b))
    return a + (0,) * (size - len(a)) > b + (0,) * (size - len(b))


def find_scrcpy(app_dir):
    found = glob.glob(os.path.join(app_dir, "scrcpy", "**", "scrcpy.exe"), recursive=True)
    return found[0] if found else shutil.which("scrcpy")


def install_scrcpy(app_dir):
    """Télécharge la version officielle pour Windows et vérifie son empreinte avant de l'ouvrir."""
    assets = {a["name"]: a["browser_download_url"] for a in get_json(SCRCPY_API)["assets"]}
    name = next(n for n in assets if re.fullmatch(r"scrcpy-win64-v[\d.]+\.zip", n))
    os.makedirs(app_dir, exist_ok=True)
    archive = os.path.join(app_dir, name)
    urllib.request.urlretrieve(assets[name], archive)
    try:
        sums = os.path.join(app_dir, "SHA256SUMS.txt")
        urllib.request.urlretrieve(assets["SHA256SUMS.txt"], sums)
        with open(sums, encoding="utf-8") as f:
            expected = next(line.split()[0] for line in f if line.strip().endswith(name))
        with open(archive, "rb") as f:
            digest = hashlib.sha256()
            while block := f.read(1 << 20):
                digest.update(block)
        if digest.hexdigest() != expected.lower():
            raise ValueError("SHA-256")
        target = os.path.join(app_dir, "scrcpy")
        shutil.rmtree(target, ignore_errors=True)
        with zipfile.ZipFile(archive) as z:       # extractall neutralise les chemins « .. »
            z.extractall(target)
    finally:
        os.remove(archive)
    return find_scrcpy(app_dir)


def adb(scrcpy, *args):
    """Lance une commande adb livrée avec scrcpy -> texte de la réponse."""
    exe = os.path.join(os.path.dirname(scrcpy), "adb.exe" if sys.platform == "win32" else "adb")
    result = subprocess.run([exe if os.path.isfile(exe) else "adb", *args], capture_output=True,
                            text=True, errors="replace", timeout=30, creationflags=NO_WINDOW)
    return (result.stdout + result.stderr).strip()


def valid_address(text):
    return bool(re.fullmatch(r"(\d{1,3}\.){3}\d{1,3}:\d{2,5}", text))


def defender_scan(path):
    """Analyse un fichier avec Windows Defender. True : sain, False : signalé, None : impossible."""
    exe = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Windows Defender", "MpCmdRun.exe")
    if not os.path.isfile(exe):
        return None
    try:
        code = subprocess.run([exe, "-Scan", "-ScanType", "3", "-File", path, "-DisableRemediation"],
                              capture_output=True, timeout=600, creationflags=NO_WINDOW).returncode
    except (OSError, subprocess.TimeoutExpired):
        return None
    return True if code == 0 else False if code == 2 else None
