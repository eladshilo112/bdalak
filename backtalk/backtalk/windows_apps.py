"""Launch Start menu entries by their registered identity and verify visible windows."""
from pathlib import Path
import functools
import ctypes
import json
import re
import subprocess
import time
import unicodedata
import win32gui

def clean(value):
    return "".join(ch for ch in value.casefold() if unicodedata.category(ch)!="Cf").strip()

APP_NAMES = [
    ("Excel","אקסל","אכסל"), ("Word","וורד","וורד של מיקרוסופט"),
    ("PowerPoint","פאוור פוינט","פאוורפוינט"), ("Outlook","אאוטלוק"),
    ("Calculator","מחשבון","המחשבון"), ("Notepad","פנקס רשימות","פנקס הרשימות","נוטפד"),
    ("Google Chrome","כרום","גוגל כרום","Chrome"), ("Codex","קודקס"),
    ("VoiceStudio","Voice Studio","וויס סטודיו","ווייס סטודיו","וייס סטודיו"),
    ("Spotify","ספוטיפיי","ספוטיפי"), ("WhatsApp","ווטסאפ","וואטסאפ","וואטסאפ דסקטופ"),
    ("Paint","צייר","הצייר"), ("Claude","קלוד","קלאוד")
]

def app_key(value):
    return re.sub(r"[\s׳״'’\-]+","",clean(value))

def aliases(value):
    key = app_key(value)
    for group in APP_NAMES:
        keys = {app_key(n) for n in group}
        if key in keys: return keys
    return {key}

def process_name(hwnd):
    from ctypes import wintypes as wt
    pid=wt.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
    kernel=ctypes.windll.kernel32
    kernel.OpenProcess.restype=wt.HANDLE
    handle=kernel.OpenProcess(0x1000,False,pid.value)
    if not handle:return ""
    try:
        length=wt.DWORD(2048)
        path=ctypes.create_unicode_buffer(length.value)
        if kernel.QueryFullProcessImageNameW(wt.HANDLE(handle),0,path,ctypes.byref(length)):
            return app_key(Path(path.value).stem)
        return ""
    finally:kernel.CloseHandle(wt.HANDLE(handle))
def windows():
    found=[]
    def visit(hwnd,_):
        if win32gui.IsWindowVisible(hwnd):
            title=win32gui.GetWindowText(hwnd)
            if title and title!="Program Manager": found.append((hwnd,title))
    win32gui.EnumWindows(visit,None)
    return found

@functools.lru_cache(maxsize=1)
def registered():
    ps="[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"
    res=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",ps],capture_output=True,encoding="utf8",timeout=15,creationflags=subprocess.CREATE_NO_WINDOW,check=True)
    return json.loads(res.stdout)

def lookup(label):
    names=aliases(label)
    matches=[a for a in registered() if app_key(a["Name"]) in names]
    return matches[0] if len(matches)==1 else None

def launch(app):
    names=aliases(app["Name"])
    images=set(names)
    for key,image in {"word":"winword","calculator":"calculatorapp","powerpoint":"powerpnt","paint":"mspaint","googlechrome":"chrome"}.items():
        if key in names:images.add(image)
    def open_windows():
        for hwnd,title in windows():
            image=process_name(hwnd)
            if image in images or (app_key(title) in names and (names=={app_key(app['Name'])} or image=="applicationframehost")):
                yield hwnd
    message="המחשבון פתוח." if app["AppID"].startswith("Microsoft.WindowsCalculator") else f"{app['Name']} פתוח."
    existing=list(open_windows())
    if existing:
        if len(existing)==1 and win32gui.IsIconic(existing[0]):
            win32gui.ShowWindow(existing[0],9)
        return message
    subprocess.Popen(["explorer.exe","shell:AppsFolder\\"+app["AppID"]])
    for _ in range(50):
        if next(open_windows(),None):
            return message
        time.sleep(.2)
    return f"שלחתי לווינדוס בקשת פתיחה עבור {app['Name']}. עדיין אין חלון מזוהה."
   
def focus(fragment):
    try:
        hwnd,title=target(fragment)
    except ValueError as error:
        return str(error)
    if win32gui.IsIconic(hwnd): win32gui.ShowWindow(hwnd,9)
    try: win32gui.SetForegroundWindow(hwnd)
    except Exception: pass
    return f"החלון הפעיל הוא {title}." if win32gui.GetForegroundWindow()==hwnd else "ווינדוס לא העביר את המיקוד לחלון."


def target(fragment):
    current = windows()
    # The app's own window is titled BDALAK; users say the name in Hebrew.
    fragment = re.sub(r"א?בדלאק|בדאלק", "BDALAK", fragment)
    key = clean(fragment)
    number = re.fullmatch(r"(?:חלון )?מספר ([0-9]+)", key)
    if number:
        for window in current:
            if window[0] == int(number[1]):
                return window
        raise ValueError("החלון שמספרו צוין כבר אינו פתוח.")
    exact = [window for window in current if clean(window[1]) == key]
    if len(exact) == 1:
        return exact[0]
    images = aliases(fragment)
    for name, image in {"word": "winword", "calculator": "calculatorapp",
                        "powerpoint": "powerpnt", "paint": "mspaint", "googlechrome": "chrome"}.items():
        if name in images:
            images.add(image)
    found = exact or [w for w in current if key in clean(w[1]) or process_name(w[0]) in images]
    if len(found) != 1:
        raise ValueError("יש כמה חלונות מתאימים. אפשר לבחור לפי מספר: " + ", ".join(f"{t} מספר {h}" for h,t in found[:5]) if found
                         else "לא מצאתי חלון פתוח בשם הזה.")
    return found[0]

def controls(window,button=None,display=None,operation=None,**fields):
    hwnd,title=window
    req={"hwnd":hwnd,"title":title,"op":"list"}
    if button is not None: req.update(op="invoke",name=button["name"],id=button["id"])
    if display: req.update(op="display",id=display)
    if operation:
        req.update(op=operation,**fields)
    command=["powershell.exe","-NoProfile","-NonInteractive","-File",str(Path(__file__).with_name("window_controls.ps1"))]
    p=subprocess.run(command,input=json.dumps(req,ensure_ascii=False),encoding="utf8",capture_output=True,timeout=12,creationflags=subprocess.CREATE_NO_WINDOW)
    if p.returncode: raise RuntimeError("ממשק הנגישות של ווינדוס לא אישר את הפעולה")
    result=json.loads(p.stdout)
    if isinstance(result,dict) and "error" in result:
        raise ValueError(result["error"])
    return result
