"""Local, read-only discovery. Provider data stays with its original owner."""
from contextlib import closing
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import threading
import time
import tomllib

HOME=Path.home()
CODEX=HOME/".codex"
_lock=threading.Lock()
_cache=None
_last=0.0


def row(lane,kind,uid,title,state,attention=False,project=""):
    name=" ".join(str(title or uid).split())[:150]
    code=hashlib.sha256((lane+"|"+kind+"|"+str(uid)).encode()).hexdigest()[:10]
    return dict(key=code,lane=lane,kind=kind,title=name,status=state,attention=attention,
                aination=bool(re.search(r"aination|אייניישן",name+" "+str(project),re.I)))


def query(file,sql,args=()):
    if not file.is_file():
        return []
    with closing(sqlite3.connect(file.as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
        return db.execute(sql,args).fetchall()


def turn_state(path):
    p=Path(path)
    if not p.is_file():return "חלון משויך"
    with p.open("rb") as file:
        file.seek(max(0,p.stat().st_size-220000))
        lines=file.read().splitlines()
    for line in reversed(lines):
        try:event=json.loads(line)
        except (ValueError,UnicodeError):continue
        if event.get("type")!="event_msg":continue
        phase=(event.get("payload") or {}).get("type")
        if phase in {"task_complete","turn_aborted","task_aborted"}:return "בין משימות"
        if phase=="task_started":
            return "תור בעבודה" if time.time()-p.stat().st_mtime<180 else "התחיל, דרוש אימות"
    return "חלון משויך"


def codex(rows):
    roots=sorted(CODEX.glob("state_*.sqlite"),key=lambda p:int(re.search(r"(\d+)\.sqlite",p.name)[1]),reverse=True)
    db=roots[0] if roots else CODEX/"state_5.sqlite"
    for lock in (CODEX/"thread-writer-locks").glob("*.lock"):
        if not re.fullmatch(r"[0-9a-f-]{36}",lock.stem):continue
        try:
            with lock.open("rb") as file:file.read(1)
            continue
        except PermissionError as exc:
            if getattr(exc,"winerror",None) not in (None,32,33):continue
        except OSError:continue
        for title,path,cwd in query(db,"SELECT title,rollout_path,cwd FROM threads WHERE id=? AND archived=0",(lock.stem,)):
            try:state=turn_state(path)
            except OSError:state="חלון משויך"
            rec=row("Codex","שיחה",lock.stem,title,state,project=cwd)
            rec["thread"]=lock.stem
            rows.append(rec)
    for uid,status in query(CODEX/"goals_1.sqlite","SELECT thread_id,status FROM thread_goals WHERE status IN ('active','blocked','paused')"):
        titles=query(db,"SELECT title,cwd FROM threads WHERE id=? AND archived=0",(uid,))
        if titles:rows.append(row("Codex","יעד",uid,titles[0][0],{"active":"יעד פעיל","blocked":"חסום","paused":"מושהה"}[status],status=="blocked",titles[0][1]))
    for item,uid in query(CODEX/"queue_1.sqlite","SELECT id,thread_id FROM queued_items ORDER BY queue_order"):
        titles=query(db,"SELECT title,cwd FROM threads WHERE id=?",(uid,))
        if titles:rows.append(row("Codex","בקשה בתור",item,titles[0][0],"בתור",project=titles[0][1]))


def claude(rows):
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.OpenProcess.restype=wintypes.HANDLE
    for f in (HOME/".claude/sessions").glob("*.json"):
        try:
            d=json.loads(f.read_bytes());handle=kernel.OpenProcess(0x1000,False,int(d["pid"]))
            if not handle:continue
            try:
                vals=[ctypes.c_ulonglong() for i in range(4)]
                if not kernel.GetProcessTimes(wintypes.HANDLE(handle),*[ctypes.byref(x) for x in vals]):continue
                if str(vals[0].value)!=str(d["procStart"]):continue
            finally:kernel.CloseHandle(wintypes.HANDLE(handle))
            status=str(d.get("status") or "unknown")
            title=d.get("name") or Path(d.get("cwd") or "").name or "Claude Code"
            rows.append(row("Claude Code","שיחה",d["sessionId"],title,{"idle":"ממתין למשימה","working":"בעבודה","running":"בעבודה","waiting":"ממתין לקלט","busy":"בעבודה"}.get(status,status),status in ("waiting","needs_input"),d.get("cwd")))
        except (ValueError,KeyError,OSError):continue
    binary=shutil.which("claude")
    if not binary:return
    raw=subprocess.run([binary,"agents","--json"],capture_output=True,encoding="utf8",
                       timeout=12,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    for d in json.loads(raw.stdout):
        if d.get("kind")!="background":continue
        uid=d.get("sessionId") or d.get("id")
        if not uid:continue
        state=d.get("state","unknown")
        rec=row("Claude Code","סוכן רקע",uid,d.get("name") or uid,
                {"blocked":"חסום","waiting":"ממתין לקלט","running":"בעבודה","idle":"ממתין למשימה"}.get(state,str(state)),
                state in ("blocked","waiting"),d.get("cwd") or "")
        if re.fullmatch("[A-Za-z0-9-]+",str(d.get("id") or "")):rec["backgroundId"]=d["id"]
        rows[:]=[r for r in rows if r["key"]!=row("Claude Code","שיחה",uid,"","")["key"]]
        rows.append(rec)


def automations(rows):
    for f in (CODEX/"automations").glob("*/automation.toml"):
        try:d=tomllib.loads(f.read_text(encoding="utf-8-sig"))
        except (ValueError,OSError):continue
        status=str(d.get("status","unknown"))
        rows.append(row("Codex","אוטומציה",d.get("id",f.parent.name),d.get("name",f.parent.name),
                        {"ACTIVE":"מתוזמנת","PAUSED":"מושהית"}.get(status,status),project=f.parent.name+" "+str(d.get("cwds",[]))))
    for db in (CODEX/"sqlite/codex.db",CODEX/"sqlite/codex-dev.db"):
        for uid,aid,status,title in query(db,"SELECT thread_id,automation_id,status,coalesce(inbox_title,thread_title,automation_id) FROM automation_runs WHERE status IN ('RUNNING','IN_PROGRESS','IN_REVIEW','PENDING_REVIEW','QUEUED','FAILED')"):
            state={"RUNNING":"בעבודה","IN_PROGRESS":"בעבודה","IN_REVIEW":"לבדיקה","PENDING_REVIEW":"מחכה לבדיקה","QUEUED":"בתור","FAILED":"נכשלה"}[status]
            rows.append(row("Codex","הרצת אוטומציה",uid,title,state,status in {"PENDING_REVIEW","IN_REVIEW","FAILED"},aid))


def windows(rows):
    # Collect only AINATION-owned task/service names, never command bodies.
    script=r"""[Console]::OutputEncoding=[Text.UTF8Encoding]::new();$ErrorActionPreference='Stop'
$result=@(Get-ScheduledTask | Where-Object {$_.TaskName -match 'aination' -or ($_.Actions.Arguments -join ' ') -match 'aination'} | ForEach-Object {@{id=$_.TaskPath+$_.TaskName;title=$_.TaskName;kind='task';state=$_.State.ToString()}})
$result+=@(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='node.exe' OR Name='pythonw.exe'" | ForEach-Object {
 if($_.CommandLine -notmatch '(?:^|\s)(?:-c|-e|--eval)(?:\s|$)' -and $_.CommandLine -match '(?i)([\w.-]*aination[\w.-]*)[\\/][\w.\\/-]*?(?:\.py|\.js|\.mjs)(?=[\s"\x27]|$)'){@{id=[string]$_.ProcessId;title=$Matches[1];kind='service';state='Running'}}
});ConvertTo-Json -Compress -InputObject @($result)"""
    cmd=subprocess.run(["powershell","-NoProfile","-NonInteractive","-Command",script],capture_output=True,encoding="utf8",timeout=12,creationflags=subprocess.CREATE_NO_WINDOW,check=True)
    for d in json.loads(cmd.stdout):
        rec=row("AINATION","משימת Windows" if d["kind"]=="task" else "תהליך שירות",d["id"],d["title"],
                {"Running":"רץ","Ready":"מוכן להפעלה","Disabled":"מושבת"}.get(d["state"],d["state"]),project="AINATION")
        if d["kind"]=="service":rec["title"]+=" · PID "+d["id"]
        rows.append(rec)


def snapshot(refresh=False):
    global _cache,_last
    with _lock:
        if _cache is not None and not refresh and time.monotonic()-_last<15:return _cache
        rows=[];errors=[]
        for collect in (codex,claude,automations,windows):
            try:collect(rows)
            except (OSError,ValueError,sqlite3.Error,subprocess.SubprocessError):errors.append(collect.__name__)
        unique={v["key"]:v for v in rows}
        rows=sorted(unique.values(),key=lambda r:(not r["attention"],r["status"] not in ("בעבודה","תור בעבודה","רץ"),r["title"]))
        changes=[]
        try:
            from backtalk.config import CFG
            changes=record_changes(Path(CFG["agent_dir"])/"work-supervisor.sqlite3",rows,not errors)
        except (OSError,sqlite3.Error):errors.append("יומן שינויי מצב")
        _cache=dict(rows=rows,errors=errors,time=time.strftime("%H:%M:%S"),changes=changes)
        _last=time.monotonic()
        return _cache


def record_changes(path,rows,complete):
    """Keep handoffs across restarts; a partial observation cannot close an item."""
    stamp=int(time.time())
    with closing(sqlite3.connect(path,timeout=2)) as db,db:
        db.execute("CREATE TABLE IF NOT EXISTS seen (id TEXT PRIMARY KEY,title TEXT,state TEXT,present INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY,at INTEGER,title TEXT,state TEXT)")
        db.execute("BEGIN IMMEDIATE")
        before={k:(st,on) for k,st,on in db.execute("SELECT id,state,present FROM seen")}
        keys=set()
        for r in rows:
            key=r["key"];keys.add(key);old=before.get(key)
            if old==(r["status"],1):continue
            db.execute("INSERT OR REPLACE INTO seen VALUES(?,?,?,1)",(key,r["title"],r["status"]))
            if old or r["attention"]:
                db.execute("INSERT INTO events(at,title,state) VALUES(?,?,?)",(stamp,r["title"],r["status"]))
        if complete:
            for key,(state,present) in before.items():
                if present and key not in keys:
                    db.execute("UPDATE seen SET present=0 WHERE id=?",(key,))
                    db.execute("INSERT INTO events(at,title,state) SELECT ?,title,'יצא מהרשימה' FROM seen WHERE id=?",(stamp,key))
        return [dict(at=ts,title=title,state=state) for ts,title,state in db.execute("SELECT at,title,state FROM events ORDER BY seq DESC LIMIT 10")]


def summary(data):
    rows=data["rows"]
    parts=[f'{sum(r["lane"]=="Codex" and r["kind"]=="שיחה" for r in rows)} שיחות בקודקס',
           f'{sum(r["lane"]=="Claude Code" and r["kind"]=="שיחה" for r in rows)} שיחות קלוד קוד',
           f'{sum(r["kind"]=="סוכן רקע" for r in rows)} סוכני רקע של קלוד']
    parts.extend([f'{sum(r["aination"] for r in rows)} פריטים הקשורים ל־AINATION',f'{sum(r["attention"] for r in rows)} פריטים דורשים טיפול'])
    if data["errors"]:parts.append("חלק מהמקורות לא זמינים")
    return ". ".join(parts)+"."


def open_owner(rec):
    thread=rec.get("thread","")
    if rec["lane"]=="Codex" and re.fullmatch(r"[0-9a-f-]{36}",thread):
        os.startfile("codex://threads/"+thread)
        return "העברתי לקודקס את הבקשה לפתוח את השיחה המקורית."
    agent=rec.get("backgroundId","")
    if rec["lane"]=="Claude Code" and re.fullmatch("[A-Za-z0-9-]+",agent):
        subprocess.Popen([shutil.which("claude") or "claude","attach",agent],creationflags=subprocess.CREATE_NEW_CONSOLE)
        return "פתחתי מסוף לחיבור לסוכן הרקע הקיים של קלוד."
    return "לפריט הזה אין קישור לחלון המקור."

