"""Opt-in desktop updater; only official, platform-matching release assets."""
import hashlib
import json
import os
import platform
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from desktop_version import VERSION

REPO = "FernSchoenberg/piwos-public"
API = "https://api.github.com/repos/" + REPO + "/releases"
DOWNLOAD = "https://github.com/" + REPO + "/releases/download/"
CHECK_SECONDS = 1800
MAX_ASSET = 1024 * 1024 * 1024


def platform_asset():
    if sys.platform == "win32" and platform.machine().lower() in ("amd64", "x86_64"):
        return "windows", "PIWOS-Windows-x64.exe"
    if sys.platform == "darwin" and platform.machine() in ("arm64", "x86_64"):
        return "macos", "PIWOS-macOS-" + platform.machine() + ".dmg"
    raise ValueError("No desktop updater is available for this platform.")


def version_tuple(value):
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", value)
    if not match:
        raise ValueError("Invalid version")
    return tuple(map(int, match.groups()))


def select_release(releases, family, filename, installed):
    candidates = []
    for release in releases:
        tag = release.get("tag_name", "")
        match = re.fullmatch(r"(?:desktop|" + re.escape(family) + r")-v(\d+\.\d+\.\d+)(?:-beta)?", tag)
        if release.get("draft") or not match:
            continue
        version = match[1]
        if version_tuple(version) <= version_tuple(installed):
            continue
        assets = {a.get("name"): a for a in release.get("assets", [])}
        if not all(n in assets for n in (filename, "SHA256SUMS.txt")):
            continue
        # Never follow an asset URL supplied by untrusted release notes.
        candidates.append(dict(version=version, tag=tag, asset=filename,
                               notes=str(release.get("body") or ""), size=assets[filename].get("size")))
    return max(candidates, key=lambda c: (version_tuple(c["version"]), c["tag"].startswith("desktop-")), default=None)


def request(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "PIWOS-desktop-updater/" + VERSION,
                                              "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as response:
        data = response.read(limit+1)
    if len(data) > limit:
        raise ValueError("Update response exceeds size limit")
    return data


def check():
    family, filename = platform_asset()
    releases = json.loads(request(API+"?per_page=100", 8*1024*1024))
    if not isinstance(releases, list):
        raise ValueError("GitHub release listing unavailable")
    return select_release(releases, family, filename, VERSION)


def checksum_for(text, filename):
    matches = []
    for line in text.splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64}) [ *](.+)", line.strip())
        if match and match[2] == filename:
            matches.append(match[1].lower())
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous SHA-256 checksum.")
    return matches[0]


def download_verified(release, directory):
    family, name = platform_asset()
    if release["asset"] != name or not re.fullmatch(r"(?:desktop|" + re.escape(family) + r")-v\d+\.\d+\.\d+(?:-beta)?", release["tag"]):
        raise ValueError("Unexpected release asset.")
    prefix = DOWNLOAD + release["tag"] + "/"
    expected = checksum_for(request(prefix+"SHA256SUMS.txt", 65536).decode("utf-8"), name)
    path = directory / name
    digest = hashlib.sha256()
    count = 0
    req = urllib.request.Request(prefix+name, headers={"User-Agent": "PIWOS-desktop-updater/"+VERSION})
    with urllib.request.urlopen(req, timeout=45) as response, path.open("xb") as out:
        while chunk := response.read(1024*1024):
            count += len(chunk)
            if count > MAX_ASSET:
                raise ValueError("Update exceeds size limit.")
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != expected or (release.get("size") and count != release["size"]):
        raise ValueError("Update failed SHA-256 or file-size verification.")
    return path


def installed_path():
    if not getattr(sys, "frozen", False):
        raise ValueError("Automatic installation is only supported in packaged PIWOS builds.")
    exe = Path(sys.executable).resolve()
    if sys.platform == "win32":
        return exe
    if sys.platform == "darwin" and exe.parent.name == "MacOS" and exe.parent.parent.name == "Contents":
        app = exe.parent.parent.parent
        if app.suffix == ".app" and not str(app).startswith("/Volumes/") and "AppTranslocation" not in str(app):
            return app
    raise ValueError("Install PIWOS in a writable Applications folder before updating.")


def executable(path):
    return path if sys.platform == "win32" else path / "Contents" / "MacOS" / "PIWOS"


def child_env():
    env = os.environ.copy()
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    env.pop("PIWOS_CONFIG", None)
    return env


def run_checked(args, timeout=180):
    result = subprocess.run([str(a) for a in args], capture_output=True, timeout=timeout,
                            env=child_env(), check=False)
    if result.returncode:
        raise RuntimeError("Update preparation failed: "+result.stderr.decode(errors="replace")[-600:])
    return result.stdout


def stage(release):
    target = installed_path()
    # Same filesystem as the installed app: rename/rollback are atomic.
    directory = Path(tempfile.mkdtemp(prefix=".piwos-update-", dir=target.parent))
    try:
        download = download_verified(release, directory)
        if sys.platform == "darwin":
            mount = directory / "mounted"
            mount.mkdir()
            run_checked(["/usr/bin/hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", mount, download])
            try:
                candidate = directory / "replacement.app"
                run_checked(["/usr/bin/ditto", mount/"PIWOS.app", candidate])
            finally:
                run_checked(["/usr/bin/hdiutil", "detach", mount])
            run_checked(["/usr/bin/codesign", "--verify", "--deep", "--strict", candidate])
            arches = run_checked(["/usr/bin/lipo", "-archs", executable(candidate)]).decode().split()
            if platform.machine() not in arches:
                raise ValueError("Wrong architecture in replacement application.")
        else:
            candidate = download
        # Exercise the replacement's bundled decoder and Tk smoke tests before
        # asking the current UI to quit.
        marker = directory / "candidate-ok.txt"
        run_checked([executable(candidate), "--self-check", marker], timeout=240)
        if marker.read_text(encoding="utf-8") != "OK":
            raise ValueError("Replacement failed its startup checks.")
        if sys.platform == "win32":
            helper = directory / "update-helper.exe"
            shutil.copy2(target, helper)
        else:
            helper = directory / "update-helper.app"
            run_checked(["/usr/bin/ditto", target, helper])
        return dict(target=str(target), candidate=str(candidate), helper=str(helper),
                    directory=str(directory), pid=os.getpid(), version=release["version"])
    except BaseException:
        shutil.rmtree(directory, ignore_errors=True)
        raise


def start_helper(plan):
    directory = Path(plan["directory"])
    path = directory / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    subprocess.Popen([str(executable(Path(plan["helper"]))), "--apply-desktop-update", str(path)],
                     env=child_env(), cwd=directory,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform=="win32" else 0,
                     start_new_session=sys.platform!="win32",
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_for_exit(pid):
    if sys.platform == "win32":
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel.OpenProcess(0x00100000, False, pid)
        if not handle:
            if ctypes.get_last_error() == 87:  # PID no longer exists
                return
            raise OSError("Unable to wait for PIWOS to exit.")
        try:
            if kernel.WaitForSingleObject(handle, 60000) != 0:
                raise TimeoutError("PIWOS did not exit.")
        finally:
            kernel.CloseHandle(handle)
    else:
        deadline = time.monotonic()+60
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(.25)
        raise TimeoutError("PIWOS did not exit.")


def launch(path):
    if sys.platform == "darwin":
        run_checked(["/usr/bin/open", "-n", path], timeout=30)
    else:
        subprocess.Popen([str(path)], env=child_env(), cwd=path.parent)


def rename_retry(source, target):
    deadline = time.monotonic()+30
    while True:
        try:
            os.replace(source, target)
            return
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(.5)


def apply_update(plan_path):
    """Runs from an independent copy, after the main app has exited."""
    from tkinter import Tk, messagebox
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    directory = Path(plan["directory"]).resolve()
    target, candidate = Path(plan["target"]), Path(plan["candidate"])
    backup = directory / ("previous.exe" if sys.platform=="win32" else "previous.app")
    # Restrict installation to the app from which the helper was copied.
    if (directory.parent != target.parent or not directory.name.startswith(".piwos-update-")
            or candidate.parent != directory or Path(plan_path).resolve().parent != directory
            or Path(sys.executable).resolve() != executable(Path(plan["helper"])).resolve()
            or Path(plan["helper"]).parent != directory or backup.exists()):
        raise ValueError("Invalid update installation plan.")
    try:
        wait_for_exit(int(plan["pid"]))
        rename_retry(target, backup)
        try:
            rename_retry(candidate, target)
            launch(target)
        except BaseException:
            if target.exists():
                rename_retry(target, directory / ("failed.exe" if sys.platform=="win32" else "failed.app"))
            rename_retry(backup, target)
            launch(target)
            raise
        # Retain previous installation until a later successful update. Do not
        # attempt to remove this helper while it is executing.
        (directory/"installed.json").write_text(json.dumps({"version":plan["version"],"target":str(target)}), encoding="utf-8")
    except Exception as exc:
        (directory/"update-error.txt").write_text(str(exc), encoding="utf-8")
        root = Tk()
        root.withdraw()
        messagebox.showerror("PIWOS update", "Update could not complete: "+str(exc)+"\nOriginal or backup: "+str(backup if backup.exists() else target), parent=root)
        root.destroy()


class UpdateController:
    """Network and staging work happens off the Tk main thread."""
    def __init__(self, root, changed, quit_app):
        self.root, self.changed, self.quit_app = root, changed, quit_app
        self.events = queue.Queue()
        self.busy = False
        self.available = None
        self.next_check = 0
        self.manual = False
        self.closed = False

    def _work(self, action, fn):
        self.busy = True
        self.changed("Downloading update…" if action=="stage" else "Checking for updates…")
        def worker():
            try:
                self.events.put((action, fn(), None))
            except Exception as exc:
                self.events.put((action, None, str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def manual_check(self):
        if self.busy:
            return
        if self.available:
            self._offer()
        else:
            self.manual = True
            self._work("check", check)

    def _offer(self):
        from tkinter import messagebox
        release = self.available
        if release and messagebox.askyesno("Update PIWOS",
                "Version "+release["version"]+" is available (installed "+VERSION+").\n\n"+
                release["notes"][:1800]+"\n\nDownload, verify and install this update?", parent=self.root):
            self._work("stage", lambda: stage(release))

    def tick(self):
        from tkinter import messagebox
        if self.closed:
            return
        try:
            action, result, error = self.events.get_nowait()
        except queue.Empty:
            if not self.busy and time.monotonic() >= self.next_check:
                self.manual = False
                self._work("check", check)
            return
        self.busy = False
        self.next_check = time.monotonic()+CHECK_SECONDS
        if error:
            self.changed("Update PIWOS")
            if self.manual or action=="stage":
                messagebox.showerror("PIWOS update", error+"\nYour current installation is unchanged.", parent=self.root)
        elif action=="check":
            self.available = result
            self.changed("Update available: "+result["version"] if result else "Update PIWOS")
            if self.manual:
                if result:
                    self._offer()
                else:
                    messagebox.showinfo("PIWOS", "You are running the latest compatible version ("+VERSION+").", parent=self.root)
        elif action=="stage":
            try:
                start_helper(result)
            except Exception as exc:
                self.changed("Update PIWOS")
                messagebox.showerror("PIWOS update", str(exc), parent=self.root)
            else:
                self.closed = True
                self.quit_app()
