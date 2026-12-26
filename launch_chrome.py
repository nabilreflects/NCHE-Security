"""Launch the local NCHE Security website in Chrome."""
import argparse
import http.client
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
BASE = "http://127.0.0.1:8765/"


def chrome_path() -> str:
    for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(key)
        if base:
            candidate = Path(base) / "Google/Chrome/Application/chrome.exe"
            if candidate.is_file():
                return str(candidate)
    mac = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if mac.is_file():
        return str(mac)
    for name in ("google-chrome", "google-chrome-stable"):
        if path := shutil.which(name):
            return path
    raise SystemExit("Google Chrome was not found. No other browser was opened.")


def ready() -> bool:
    con = http.client.HTTPConnection("127.0.0.1", 8765, timeout=1)
    try:
        con.request("GET", "/")
        reply = con.getresponse()
        return reply.status == 200 and b"<title>NCHE Security</title>" in reply.read(4096)
    except (OSError, http.client.HTTPException):
        return False
    finally:
        con.close()


def launch(shop: bool = False) -> None:
    chrome = chrome_path()
    server = None
    try:
        if not ready():
            server = subprocess.Popen([sys.executable, str(ROOT / "local_demo.py")], cwd=ROOT)
            deadline = time.monotonic() + 45
            while not ready():
                if server.poll() is not None or time.monotonic() > deadline:
                    raise SystemExit("NCHE could not start. Check dependencies and port 8765.")
                time.sleep(.2)
        subprocess.Popen([chrome, "--new-tab", BASE + ("practice/demo.html" if shop else "")])
        if server is not None:
            print("Keep this window open. Press Ctrl+C to stop the local server.")
            server.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if server is not None and server.poll() is None:
            server.terminate()
            server.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--shop", action="store_true", help="Open the practice store")
    launch(parser.parse_args().shop)
