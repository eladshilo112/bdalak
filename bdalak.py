"""Start the original visual or gesture board and the Hebrew voice session together."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import runpy
import shutil
import sqlite3
import subprocess
import sys
import threading
import urllib.request
import webbrowser
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"backtalk"))

@contextlib.contextmanager
def panel(hands):
    repo = ROOT/("barehands" if hands else "ai-visualizer")
    server = runpy.run_path(str(repo/"server.py"))
    cfg = server["CONFIG" if hands else "CFG"]
    path = "stage.html" if hands else "faces/board/"
    port = int(cfg["port"])
    with ThreadingHTTPServer(("127.0.0.1",port),server["Handler"]) as http:
        worker = threading.Thread(target=http.serve_forever,daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{port}/{path}"
        finally:
            http.shutdown()
            worker.join()

def open_panel(url,hands):
    if hands:
        chrome = shutil.which("chrome") or next((str(p) for name in ("ProgramFiles","ProgramFiles(x86)","LOCALAPPDATA") if (p:=Path(os.environ.get(name,"."))/"Google/Chrome/Application/chrome.exe").is_file()),None)
        if chrome:
            subprocess.Popen([chrome,url])
            return
    webbrowser.open(url)

def run():
    parser=argparse.ArgumentParser()
    parser.add_argument("--hands",action="store_true")
    parser.add_argument("--check",action="store_true",help="Check the real panel over loopback without opening a browser")
    parser.add_argument("--no-browser",action="store_true")
    args=parser.parse_args()
    if not (args.hands or args.check or args.no_browser):
        subprocess.Popen([str(ROOT/"bdalak.exe")],cwd=ROOT)
        return
    if not args.check and (ROOT/"profile"/"sources.json").is_file():
        from backtalk.recall import Recall
        print("מעדכן את מקורות הזיכרון המקומיים…",flush=True)
        try:
            coverage=Recall(ROOT/"profile").sync()
            if coverage["unavailable"] or any(row[2] for row in coverage["sources"]):
                print("חלק מהמקורות לא נקראו. הפרטים בדוח המקורות.",flush=True)
        except (ValueError, OSError, KeyError, TypeError, sqlite3.Error) as exc:
            print(f"רענון הזיכרון נכשל ({type(exc).__name__}). השיחה זמינה.",flush=True)
    with panel(args.hands) as url:
        with urllib.request.urlopen(url,timeout=5) as response:
            html=response.read().lower()
            if response.status!=200 or b"<html" not in html:
                raise RuntimeError("Panel did not return its page")
        print(url,flush=True)
        if args.check:
            return
        if not args.no_browser:
            open_panel(url,args.hands)
        from backtalk.main import main
        main()

if __name__=="__main__":
    run()
