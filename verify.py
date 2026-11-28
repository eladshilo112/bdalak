"""Acceptance checks in a throwaway local profile with synthetic conversations."""
import asyncio
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import uuid
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"backtalk"))

async def check(profile):
    from backtalk.router import RoutedBrain
    from backtalk.recall import Recall
    from backtalk.journal import Journal
    from backtalk.windows_hebrew import synthesize
    import socket
    orig=socket.socket.connect
    def offline(*a,**k):raise RuntimeError("Network forbidden in local acceptance checks")
    socket.socket.connect=offline
    try:
        allow=False
        async def gate(*a):return SimpleNamespace(behavior="allow" if allow else "deny")
        brain=RoutedBrain(can_use_tool=gate)
        assert brain.root==profile
        idx=Recall(profile)
        assert not idx.search("פרויקט הדגמה") and not brain.journal.fact("מועד הסיור")
        uid=str(uuid.uuid4())
        source=profile/"chats";source.mkdir()
        chat=source/("rollout-"+uid+".jsonl")
        fixture=[]
        for day,text in [(1,"פרויקט הדגמה. יום הסיור הוא ראשון"),(2,"תיקון לפרויקט הדגמה. יום הסיור הוא שלישי")]:
            fixture.append({"timestamp":f"2026-01-0{day}T10:00:00Z","type":"response_item","payload":{"type":"message","role":"user","content":[{"type":"input_text","text":text}]}})
        chat.write_text("\n".join(json.dumps(e) for e in fixture),encoding="utf8")
        owners=profile/"owners"; rec=owners/uid/"handoff.md";rec.parent.mkdir(parents=True)
        rec.write_text("פרויקט הדגמה. האחראי הוא מנהל הסיור. המשימה הפתוחה היא אימות התאריך.",encoding="utf8")
        secret_value="local-fixture-sensitive-value"
        with rec.open("a",encoding="utf8") as f:f.write("\naccess_token="+secret_value)
        (source/"invalid.jsonl").write_text("null\n",encoding="utf8")
        (source/"broken.jsonl.zst").write_bytes(b"invalid zstd")
        config={"sources":[{"kind":"Codex","path":str(source)},{"kind":"handoff","path":str(owners)}]}
        (profile/"sources.json").write_text(json.dumps(config),encoding="utf8")
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            a,b=list(pool.map(lambda _:idx.sync(),range(2)))
        assert a["messages"]==b["messages"] and a["messages"][0]==4
        assert next(row[2] for row in a["sources"] if row[0]=="Codex")==2
        hits=idx.search("פרויקט הדגמה")
        assert any(x.get("source")==chat.as_uri()+"#L2" and "שלישי" in x["excerpt"] for x in hits)
        assert any(x.get("owner_handoff")==rec.as_uri() for x in hits)
        assert secret_value not in json.dumps(hits,ensure_ascii=False)
        query="עדכן משימה "+uid+" הסיור יתקיים ביום שלישי"
        raw=rec.read_bytes()
        await brain.route(query,{})
        assert rec.read_bytes()==raw
        allow=True
        await brain.route(query,{}); changed=rec.read_bytes();assert changed!=raw
        await brain.route(query,{});assert rec.read_bytes()==changed
        assert next((profile/"owner-backups"/uid).glob("*.md")).read_bytes()==raw
        await brain.route("זכור מועד הסיור הוא ראשון",{})
        await brain.route("תיקון לזיכרון מועד הסיור הוא שלישי",{})
        restarted=RoutedBrain(can_use_tool=gate)
        assert "שלישי" in await restarted.route("מה שמור על מועד הסיור",{})
        answer=await restarted.route("חפש בשיחות פרויקט הדגמה",{})
        assert "file:///" in answer
        config["sources"]=[config["sources"][1]]
        (profile/"sources.json").write_text(json.dumps(config),encoding="utf8")
        idx.sync();assert all(x.get("source","").split("#")[0]!=chat.as_uri() for x in idx.search("יום הסיור"))
        from backtalk.mouth import synth_stream
        assert sum(len(part) for _,part in synth_stream("אני לא מאשר לשלוח."))>1000
    finally:socket.socket.connect=orig

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        profile=Path(tmp)/"profile";(profile/"vault").mkdir(parents=True)
        cfg=Path(tmp)/"application.json"
        cfg.write_text(json.dumps({"agent_dir":str(profile),"signals_dir":tmp,"voice":"windows-asaf"}),encoding="utf8")
        os.environ["BACKTALK_CONFIG"]=str(cfg)
        asyncio.run(check(profile))
    print("PASS empty profile, source round-trip, newer correction, owner link, idempotent sync, scoped write and backup, restart, disconnected source, offline speech")

