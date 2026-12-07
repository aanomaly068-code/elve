import ctypes, hashlib, json, os, shutil, stat, subprocess, sys, time, winreg

NO_WINDOW = 0x08000000   # CREATE_NO_WINDOW: child processes never flash a console

# hide our own console window if launched via python.exe (use .pyw or --noconsole to avoid it entirely)
try:
    _hwnd = ctypes.windll.kernel32.GetConsoleWindow()
    if _hwnd:
        ctypes.windll.user32.ShowWindow(_hwnd, 0)
except Exception:
    pass

APPS = ["Elvebredd", "Elvebredd Values"]   # both names the malware uses
EXES = [a.lower() + ".exe" for a in APPS]
MARKER = ("92392" "46643:").encode()   # split so this file never matches itself
APPDATA = os.environ.get("APPDATA", os.path.expanduser("~"))
WORKDIRS = [os.path.join(APPDATA, a) for a in APPS]
KEYS = [r"Software\Microsoft\Windows\CurrentVersion\Run",
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"]


def run(*args):
    r = subprocess.run(args, capture_output=True, creationflags=NO_WINDOW)
    out = (r.stdout + r.stderr).decode("utf-8", "replace").strip()
    return r.returncode, out


def cmd(*args):
    run(*args)


def popup(text, title="Elvebredd Remover", icon=0x40):
    ctypes.windll.user32.MessageBoxW(None, text, title, icon | 0x10000)   # 0x40 info, 0x30 warning


def sha256(path):
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest()
    except OSError:
        return None


def processes():
    code, out = run("powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command",
                    "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process | "
                    "Select-Object ProcessId,Name,ExecutablePath,CommandLine | ConvertTo-Json -Compress")
    try:
        data = json.loads(out)
        return data if isinstance(data, list) else [data]
    except ValueError:
        return []


def script_is_malware(commandline):
    for part in commandline.split('"'):
        for token in [part.strip()] + part.split():
            if token.lower().endswith((".py", ".pyw")) and os.path.isfile(token):
                with open(token, "rb") as f:
                    if MARKER in f.read(1_000_000):
                        return True
    return False


def malware_processes():
    """By name, by install folder, by identical file content (renamed copies), or as a .py script."""
    procs = [p for p in processes() if p.get("ProcessId") not in (os.getpid(), os.getppid())]
    folders = tuple(os.path.normcase(d) + os.sep for d in WORKDIRS)

    def obvious(p):
        return ((p.get("Name") or "").lower() in EXES
                or os.path.normcase(p.get("ExecutablePath") or "").startswith(folders))

    known = {sha256(p["ExecutablePath"]) for p in procs if obvious(p) and p.get("ExecutablePath")}
    known.update(sha256(os.path.join(d, a + ".exe")) for d, a in zip(WORKDIRS, APPS))
    known.discard(None)

    hits = []
    for p in procs:
        name = (p.get("Name") or "").lower()
        path = p.get("ExecutablePath")
        if (obvious(p)
                or (known and path and sha256(path) in known)
                or (name.startswith("python") and script_is_malware(p.get("CommandLine") or ""))):
            hits.append(p)
    return hits


def mutex_alive(app):
    """The malware holds this lock while running, whatever its file is called."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenMutexW.restype = ctypes.c_void_p
    handle = k.OpenMutexW(0x00100000, False, "Global\\" + app)
    if handle:
        k.CloseHandle(ctypes.c_void_p(handle))
        return True
    return ctypes.get_last_error() == 5   # access denied also means it exists


def reg_value(key, app):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return winreg.QueryValueEx(k, app)[0]
    except OSError:
        return None


def task_exists(app):
    return run("schtasks", "/query", "/tn", app)[0] == 0


def kill_all():
    for attempt in range(1, 4):
        hits = malware_processes()
        if not hits:
            return
        for p in hits:
            cmd("taskkill", "/f", "/t", "/pid", str(p["ProcessId"]))
        time.sleep(2)


def delete_folder(WORKDIR):
    if not os.path.isdir(WORKDIR):
        return
    cmd("attrib", "-h", "-s", "-r", WORKDIR)
    for root, dirs, files in os.walk(WORKDIR, topdown=False):
        for name in files:
            path = os.path.join(root, name)
            try:
                os.chmod(path, stat.S_IWRITE)
                os.remove(path)
            except OSError:
                pass
    shutil.rmtree(WORKDIR, ignore_errors=True)


def status():
    return {
        "Running process": bool(malware_processes()),
        "Malware lock (mutex)": any(mutex_alive(a) for a in APPS),
        "Scheduled task": any(task_exists(a) for a in APPS),
        "Startup entry": any(reg_value(k, a) is not None for k in KEYS for a in APPS),
        "Malware folder": any(os.path.exists(d) for d in WORKDIRS),
    }


def disable_autostart(app):
    if task_exists(app):
        cmd("schtasks", "/end", "/tn", app)
        cmd("schtasks", "/delete", "/tn", app, "/f")
    for key in KEYS:
        if reg_value(key, app) is None:
            continue
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, app)
        except OSError:
            pass


def main():
    for app in APPS:
        disable_autostart(app)
    kill_all()
    for d in WORKDIRS:
        delete_folder(d)

    time.sleep(35)
    if any(status().values()):
        popup("Some parts could not be removed. Try running as administrator and run it again.",
              icon=0x30)
    else:
        popup("Everything has been fully removed.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        popup("Something went wrong while removing. Try running as administrator.", icon=0x30)