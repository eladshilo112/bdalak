"""Local desktop event transport. No network listener."""
import asyncio
import base64
import json
import os
import re
import sys
import threading
import time

output=sys.stdout
output_lock=threading.Lock()

def event(kind,value):
    if os.environ.get("BDALAK_DESKTOP")=="1":
        # The name is always shown as BDALAK. Speech keeps its own Hebrew form.
        if kind not in ("workloads","tasks"): value=re.sub(r"א?בדלאק|בדאלק","BDALAK",str(value))
        data=base64.b64encode(str(value).encode("utf8")).decode("ascii")
        with output_lock:
            output.write("@bdalak\t"+kind+"\t"+data+"\n")
            output.flush()

async def run(typed_q,ears,mouth,handle,interrupt,busy):
    loop=asyncio.get_running_loop()
    capture=None
    finish=threading.Event()
    abort=threading.Event()
    cmd=loop.run_in_executor(None,typed_q.get)
    started=0
    continuous=False
    owner_lookup=None
    async def supervise():
        from backtalk.work_supervisor import snapshot
        while True:
            snapshot_data=await asyncio.to_thread(snapshot)
            event("workloads",json.dumps(snapshot_data,ensure_ascii=False))
            await asyncio.sleep(30)
    supervisor=asyncio.create_task(supervise())
    async def read_owners():
        from backtalk.config import CFG
        from backtalk.recall import Recall
        from pathlib import Path
        import sqlite3
        try:
            records=await asyncio.to_thread(Recall(Path(CFG["agent_dir"])).recent_owners,5)
            event("tasks",json.dumps([{"title":r["title"],"modified":r["modified"]} for r in records],ensure_ascii=False))
        except (OSError,ValueError,sqlite3.Error):
            event("tasks","null")
    quiet_since=None
    def begin():
        nonlocal started
        finish.clear()
        abort.clear()
        started=time.monotonic()
        event("state","פותח מיקרופון")
        return loop.run_in_executor(None,lambda:ears.listen_once(timeout_s=8,abort=abort.is_set,
            finish=finish.is_set,on_transcribing=lambda:event("state","מתמלל"),on_ready=lambda:event("state","מקשיב")))
    event("ready","מוכן")
    try:
        while True:
            done,_=await asyncio.wait([cmd]+([capture] if capture else []),timeout=.15 if continuous and not capture else None,return_when=asyncio.FIRST_COMPLETED)
            if not done and continuous and not capture:
                if busy():quiet_since=None
                elif quiet_since is None:quiet_since=time.monotonic()
                elif time.monotonic()-quiet_since>.5:
                    capture=begin()
                    quiet_since=None
                continue
            if cmd in done:
                line=cmd.result()
                if line=="desktop:quit":return
                cmd=loop.run_in_executor(None,typed_q.get)
                if line=="desktop:monitor-tasks":
                    if owner_lookup is None or owner_lookup.done():
                        owner_lookup=asyncio.create_task(read_owners())
                elif line=="desktop:continuous":
                    continuous=not continuous
                    event("continuous","on" if continuous else "off")
                    quiet_since=None
                    if not continuous and capture:abort.set()
                elif line=="desktop:listen":
                    if capture:
                        finish.set()
                    else:
                        interrupt()
                        mouth.shut_up()
                        capture=begin()
                elif line.startswith("desktop:text:"):
                    value=base64.b64decode(line[13:],validate=True).decode("utf8").strip()
                    if value:
                        if capture:abort.set()
                        if not await handle(value):return
            if capture and capture in done:
                try:heard=capture.result()
                except Exception as exc:
                    event("error","לא הצלחתי לקלוט קול מהמיקרופון. "+str(exc)[:180])
                    heard=None
                capture=None
                if abort.is_set():
                    event("state","מוכן")
                    continue
                if heard:
                    if continuous and heard.strip(" .,!?") in {"עצור האזנה","הפסק להקשיב","עצור את ההאזנה"}:
                        continuous=False
                        event("continuous","off")
                        event("state","מוכן")
                        continue
                    if not await handle(heard,spoke_from=started):return
                    quiet_since=None
                else:
                    continuous=False
                    event("continuous","off")
                    event("state","לא נקלט דיבור. אפשר לנסות שוב.")
    finally:
        supervisor.cancel()
        abort.set()
        typed_q.put("desktop:quit")
