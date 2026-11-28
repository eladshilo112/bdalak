"""Local desktop event transport. No network listener."""
import asyncio
import base64
import os
import sys
import threading
import time

output=sys.stdout
output_lock=threading.Lock()

def event(kind,value):
    if os.environ.get("BDALAK_DESKTOP")=="1":
        data=base64.b64encode(str(value).encode("utf8")).decode("ascii")
        with output_lock:
            output.write("@bdalak\t"+kind+"\t"+data+"\n")
            output.flush()

async def run(typed_q,ears,mouth,handle,interrupt):
    loop=asyncio.get_running_loop()
    capture=None
    finish=threading.Event()
    abort=threading.Event()
    cmd=loop.run_in_executor(None,typed_q.get)
    started=0
    event("ready","מוכן")
    try:
        while True:
            done,_=await asyncio.wait([cmd]+([capture] if capture else []),return_when=asyncio.FIRST_COMPLETED)
            if cmd in done:
                line=cmd.result()
                if line=="desktop:quit":return
                cmd=loop.run_in_executor(None,typed_q.get)
                if line=="desktop:listen":
                    if capture:
                        finish.set()
                    else:
                        interrupt()
                        mouth.shut_up()
                        finish.clear();abort.clear();started=time.monotonic()
                        event("state","מקשיב")
                        capture=loop.run_in_executor(None,lambda:ears.listen_once(timeout_s=8,abort=abort.is_set,
                            finish=finish.is_set,on_transcribing=lambda:event("state","מתמלל")))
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
                if abort.is_set():continue
                if heard:
                    if not await handle(heard,spoke_from=started):return
                else:event("state","לא נקלט דיבור. אפשר לנסות שוב.")
    finally:
        abort.set()
        typed_q.put("desktop:quit")
