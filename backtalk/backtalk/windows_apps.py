"""Launch Start menu entries by their registered identity and verify visible windows."""
from pathlib import Path
import functools
import json
import subprocess
import time
import unicodedata
import win32gui

def clean(value):
    return "".join(ch for ch in value.casefold() if unicodedata.category(ch)!="Cf").strip()

ALIASES={"אקסל":"Excel","וורד":"Word","פאוור פוינט":"PowerPoint","אאוטלוק":"Outlook","מחשבון":"מחשבון","פנקס רשימות":"Notepad","כרום":"Google Chrome","קודקס":"Codex"}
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
    names={clean(label),clean(ALIASES.get(label,label))}
    if label=="מחשבון": names.add("calculator")
    matches=[a for a in registered() if clean(a["Name"]) in names]
    return matches[0] if len(matches)==1 else None

def launch(app):
    names={clean(app["Name"])}
    if app["AppID"].startswith("Microsoft.WindowsCalculator"): names.update({"מחשבון","calculator"})
    subprocess.Popen(["explorer.exe","shell:AppsFolder\\"+app["AppID"]])
    for _ in range(50):
        for hwnd,title in windows():
            if any(name in clean(title) for name in names):
                return f"החלון {title} פתוח."
        time.sleep(.2)
    return f"שלחתי לווינדוס בקשת פתיחה עבור {app['Name']}. עדיין אין חלון מזוהה."
   
def focus(fragment):
    matches=[(h,t) for h,t in windows() if clean(fragment) in clean(t)]
    if len(matches)!=1: return "יש לציין שם חלון שמזהה חלון אחד בלבד."
    hwnd,title=matches[0]
    if win32gui.IsIconic(hwnd): win32gui.ShowWindow(hwnd,9)
    try: win32gui.SetForegroundWindow(hwnd)
    except Exception: pass
    return f"החלון הפעיל הוא {title}." if win32gui.GetForegroundWindow()==hwnd else "ווינדוס לא העביר את המיקוד לחלון."


def target(fragment):
    found=[(h,t) for h,t in windows() if clean(fragment)==clean(t)]
    if len(found)!=1:
        raise ValueError("צריך שם מדויק של חלון יחיד")
    return found[0]

def controls(window,button=None,display=None):
    hwnd,title=window
    req={"hwnd":hwnd,"title":title,"op":"list"}
    if button is not None: req.update(op="invoke",name=button["name"],id=button["id"])
    if display: req.update(op="display",id=display)
    command=["powershell.exe","-NoProfile","-NonInteractive","-File",str(Path(__file__).with_name("window_controls.ps1"))]
    p=subprocess.run(command,input=json.dumps(req,ensure_ascii=False),encoding="utf8",capture_output=True,timeout=12,creationflags=subprocess.CREATE_NO_WINDOW)
    if p.returncode: raise RuntimeError("ממשק הנגישות של ווינדוס לא אישר את הפעולה")
    return json.loads(p.stdout)
