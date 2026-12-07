import ctypes, getpass, hashlib, json, os, shutil, stat, subprocess, sys, tempfile, time, traceback, winreg
from datetime import datetime

APPS = ["Elvebredd", "Elvebredd Values"]   # both names the malware uses
EXES = [a.lower() + ".exe" for a in APPS]
MARKER = ("92392" "46643:").encode()   # split so this file never matches itself
APPDATA = os.environ.get("APPDATA", os.path.expanduser("~"))
WORKDIRS = [os.path.join(APPDATA, a) for a in APPS]
KEYS = [r"Software\Microsoft\Windows\CurrentVersion\Run",
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"]
HERE = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
LOG = os.path.join(HERE, f"remover_log_{datetime.now():%Y%m%d_%H%M%S}.txt")


def log(msg):
    global LOG
    line = f"{datetime.now():%H:%M:%S}  {msg}"
    print(line)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        LOG = os.path.join(tempfile.gettempdir(), os.path.basename(LOG))
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def run(*args):
    r = subprocess.run(args, capture_output=True)
    out = (r.stdout + r.stderr).decode("utf-8", "replace").strip()
    return r.returncode, out


def cmd(*args):
    """Run a command and log exactly what Windows answered."""
    code, out = run(*args)
    log(f"> {subprocess.list2cmdline(args)}  [exit {code}] {out}")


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
    code, out = run("powershell", "-NoProfile", "-Command",
                    "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process | "
                    "Select-Object ProcessId,Name,ExecutablePath,CommandLine | ConvertTo-Json -Compress")
    try:
        data = json.loads(out)
        return data if isinstance(data, list) else [data]
    except ValueError:
        log(f"WARNING: could not list processes: {out[:300]}")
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
            log("No malware process found.")
            return
        for p in hits:
            log(f"FOUND process PID {p['ProcessId']} path: {p.get('ExecutablePath') or '(hidden, needs admin)'}")
            log(f"      command line: {p.get('CommandLine')}")
            cmd("taskkill", "/f", "/t", "/pid", str(p["ProcessId"]))
        time.sleep(2)


def delete_folder(WORKDIR):
    if not os.path.isdir(WORKDIR):
        log(f"Folder not present: {WORKDIR}")
        return
    cmd("attrib", "-h", "-s", "-r", WORKDIR)
    for root, dirs, files in os.walk(WORKDIR, topdown=False):
        for name in files:
            path = os.path.join(root, name)
            try:
                os.chmod(path, stat.S_IWRITE)
                os.remove(path)
                log(f"DELETED file: {path}")
            except OSError as e:
                log(f"FAILED to delete {path}: {e}")
    shutil.rmtree(WORKDIR, ignore_errors=True)
    log(f"Folder {'STILL EXISTS' if os.path.exists(WORKDIR) else 'DELETED'}: {WORKDIR}")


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
        log(run("schtasks", "/query", "/tn", app, "/v", "/fo", "list")[1])
        cmd("schtasks", "/end", "/tn", app)
        cmd("schtasks", "/delete", "/tn", app, "/f")
    else:
        log(f"No scheduled task named {app}")
    for key in KEYS:
        value = reg_value(key, app)
        if value is None:
            log(f"No entry named {app} in HKCU\\{key}")
            continue
        log(f"FOUND HKCU\\{key} [{app}] -> {value!r}")
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, app)
            log("DELETED that registry value")
        except OSError as e:
            log(f"FAILED: {e}")


def main():
    admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
    log(f"Log file: {LOG}")
    log(f"User: {getpass.getuser()}   Administrator: {admin}")
    for d in WORKDIRS:
        log(f"Checking malware folder: {d}")
    if not admin:
        log("WARNING: not running as administrator, some steps may fail.")

    log("--- Before ---")
    for name, present in status().items():
        log(f"{name}: {'PRESENT' if present else 'not found'}")

    log("--- 1. Disable autostart ---")
    for app in APPS:
        disable_autostart(app)

    log("--- 2. Stop processes ---")
    kill_all()

    log("--- 3. Delete installed files ---")
    for d in WORKDIRS:
        delete_folder(d)

    log("--- 4. Check again after 35 seconds ---")
    time.sleep(35)
    result = status()
    for name, present in result.items():
        log(f"{name}: {'STILL THERE' if present else 'gone'}")
    if any(result.values()):
        log("NOT CLEAN. Send this log file for help.")
    else:
        log("Known parts removed. Restart and run this once more to confirm.")
    log("Your original download was NOT deleted. Do not open it.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log("ERROR:\n" + traceback.format_exc())
    print(f"\nLog saved to: {LOG}")
    input("Press Enter to close...")