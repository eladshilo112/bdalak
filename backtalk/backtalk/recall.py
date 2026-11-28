"""Host-local, source-linked index. A registry row records metadata only."""
import contextlib
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlparse
import uuid

STOP = set("מה על של עם איזה מי נשאר פתוח בפרויקט פרויקט לגבי את יש לי היה בשיחות עבור לעשות".split())
SECRET = re.compile(r"(?i)\b(?:sk-(?:proj-)?[\w-]{18,}|gh[pousr]_[\w]{24,}|Bearer\s+[\w./+=-]{12,}|(?:password|api[_-]?key|access[_-]?token)\s*[:=]\s*\S+)")
SKIP = ("<environment_context", "# AGENTS.md instructions", "<user_instructions", "<system-reminder", "<permissions instructions", "<turn_aborted", "<subagent_", "<INSTRUCTIONS>", "<goal_context", "You are Codex,", "<skill>", "<user_shell_command")
def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

def prose(value):
    if isinstance(value, list):
        value = "\n".join(x.get("text", "") for x in value if isinstance(x, dict) and x.get("type") in ("text","input_text","output_text"))
    if not isinstance(value,str) or not value.strip() or value.lstrip().startswith(SKIP):
        return ""
    return SECRET.sub("[•••]",value.strip())

def chat_rows(path, provider):
    stream = path.open("rb")
    with contextlib.ExitStack() as stack:
        stack.enter_context(stream)
        if path.name.endswith(".zst"):
            import zstandard
            import io
            stream = stack.enter_context(io.BufferedReader(zstandard.ZstdDecompressor().stream_reader(stream)))
        for line_no, raw in enumerate(stream,1):
            if not raw.strip(): continue
            try: row = json.loads(raw)
            except ValueError:
                if not raw.endswith(b"\n"): break
                raise
            if not isinstance(row,dict): raise ValueError("Invalid conversation record")
            ts = row.get("timestamp") or ""
            if provider=="Codex":
                payload=row.get("payload") or {}
                if row.get("type")!="response_item" or payload.get("type")!="message": continue
                role=payload.get("role")
                if role=="assistant" and payload.get("phase")=="commentary": continue
                content=payload.get("content")
            else:
                role=row.get("type")
                msg=row.get("message") or {}
                content=msg.get("content")
                if row.get("isMeta") or row.get("isSidechain"): continue
            if role not in ("user","assistant"): continue
            body=prose(content)
            if body: yield line_no, str(ts), role, body, path.as_uri()+f"#L{line_no}"

def business_rows(path, cfg):
    # Only exact business thread IDs explicitly selected in this profile.
    for i,line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(),1):
        r=json.loads(line)
        if r["thread"] != cfg["thread"] or r["service"] != cfg["service"]: continue
        source=r["source"]
        if urlparse(source).scheme not in ("https","file","outlook","whatsapp"): raise ValueError("Unsupported evidence link")
        body=prose(r["text"])
        if body: yield str(r["id"]),r["timestamp"],r.get("role","participant"),body,source

class Recall:
    def __init__(self,root):
        self.root=Path(root)
        self.db=self.root/"sources.sqlite3"
    def connect(self):
        c=sqlite3.connect(self.db,timeout=45)
        c.execute("PRAGMA busy_timeout=45000")
        return c
    def schema(self,c):
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS source(path TEXT PRIMARY KEY, kind TEXT, thread TEXT, stamp TEXT, checked TEXT, error TEXT);
        CREATE TABLE IF NOT EXISTS registry(host TEXT,tool TEXT,thread TEXT,title TEXT,updated TEXT,owners TEXT,PRIMARY KEY(host,tool,thread));
        CREATE TABLE IF NOT EXISTS gaps(path TEXT PRIMARY KEY);
        CREATE VIRTUAL TABLE IF NOT EXISTS message USING fts5(body,path UNINDEXED,thread UNINDEXED,position UNINDEXED,ts UNINDEXED,role UNINDEXED,uri UNINDEXED);
        """)
    def config(self):
        p=self.root/"sources.json"
        return json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else {}
    def sync(self):
        # Serialize refreshes across processes without blocking searches on the actual index.
        with contextlib.closing(sqlite3.connect(self.root/"refresh-lock.sqlite3",timeout=300)) as lock:
            lock.execute("BEGIN IMMEDIATE")
            return self._sync()

    def _sync(self):
        cfg=self.config()
        with contextlib.closing(self.connect()) as c:
            self.schema(c)
            seen=set()
            missing=[]
            valid_hosts=[]
            for entry in cfg.get("registries",[]):
                f=Path(entry)
                try:
                    data=json.loads(f.read_text(encoding="utf-8-sig"))
                    with c:
                        c.execute("DELETE FROM registry WHERE host=?",(data["host"],))
                        c.executemany("INSERT OR REPLACE INTO registry VALUES(?,?,?,?,?,?)",(
                          (data["host"],r["tool"],r["id"],SECRET.sub("[•••]",r["title"] or ""),str(r.get("updated","")),json.dumps(r.get("owner_handoffs") or [])) for r in data["conversations"]))
                    valid_hosts.append(data["host"])
                except (OSError,ValueError,KeyError,TypeError,AttributeError,sqlite3.Error):
                    missing.append(str(f));continue
            for spec in cfg.get("sources",[]):
                kind=spec["kind"]; base=Path(spec["path"]).expanduser().resolve()
                if not base.exists(): missing.append(str(base));continue
                if kind in ("Codex","Claude"): files=(p for p in base.rglob("*.jsonl*") if p.name.endswith((".jsonl",".jsonl.zst")) and "subagents" not in p.parts)
                elif kind=="handoff": files=base.glob("*/handoff.md")
                elif kind in ("business","WhatsApp","meeting-ledger","process-registry","Outlook","Gmail"): files=[base]
                else: raise ValueError("Unknown source kind")
                for p in files:
                    if kind=="handoff":
                        if p.is_symlink(): continue
                    else:
                        p=p.resolve()
                        if not p.is_relative_to(base): continue
                    match=re.search(r"([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})",p.name)
                    thread=spec.get("thread") or (p.parent.name if kind=="handoff" else match[1] if match else p.stem)
                    key=str(p)+(("#"+spec["service"]+":"+thread) if kind=="business" else "")
                    seen.add(key)
                    try:
                        st=p.stat(); stamp=f"{st.st_size}:{st.st_mtime_ns}"
                        if kind in ("Outlook","Gmail","meeting-ledger","business"):
                            policy=json.dumps(spec,sort_keys=True).encode("utf8")
                            wal=Path(str(p)+"-wal")
                            stamp+=":"+hashlib.sha256(policy).hexdigest()+":"+str(wal.stat().st_mtime_ns if wal.exists() else 0)
                        old=c.execute("SELECT stamp,error FROM source WHERE path=?",(key,)).fetchone()
                        if old==(stamp,None): continue
                        with c:
                            if old: c.execute("DELETE FROM message WHERE path=?",(key,))
                            if kind in ("handoff","process-registry"):
                                rows=((i,"","owner",line,p.as_uri()+f"#L{i}") for i,line in enumerate(p.read_text(encoding="utf-8-sig").splitlines(),1) if len(line.strip())>3)
                            elif kind=="business": rows=business_rows(p,spec)
                            elif kind=="WhatsApp":
                                from .business_sources import whatsapp
                                rows=whatsapp(p)
                            elif kind=="meeting-ledger":
                                from .business_sources import meetings
                                rows=meetings(p,spec["domains"])
                            elif kind=="Outlook":
                                from .business_sources import outlook
                                rows=outlook(p)
                            elif kind=="Gmail":
                                from .business_sources import gmail
                                rows=gmail(p)
                            else: rows=chat_rows(p,kind)
                            c.executemany("INSERT INTO message VALUES(?,?,?,?,?,?,?)",((SECRET.sub("[•••]",body),key,tid[0] if tid else thread,pos,ts,role,uri) for pos,ts,role,body,uri,*tid in rows))
                            c.execute("INSERT OR REPLACE INTO source VALUES(?,?,?,?,?,NULL)",(key,kind,thread,stamp,utc()))
                    except Exception as e:
                        # A malformed source or corrupt compressed archive is isolated to its owner.
                        with c:
                            c.execute("INSERT OR REPLACE INTO source VALUES(?,?,?,?,?,?)",(key,kind,thread,"",utc(),type(e).__name__))
            # A missing or deselected source must not keep answering from cached text.
            with c:
                c.execute("DELETE FROM gaps")
                c.executemany("INSERT OR IGNORE INTO gaps VALUES(?)",((p,) for p in missing))
                for (key,) in c.execute("SELECT path FROM source").fetchall():
                    if key not in seen:
                        c.execute("DELETE FROM message WHERE path=?",(key,))
                        c.execute("DELETE FROM source WHERE path=?",(key,))
                for (host,) in c.execute("SELECT DISTINCT host FROM registry").fetchall():
                    if host not in valid_hosts: c.execute("DELETE FROM registry WHERE host=?",(host,))
        return self.coverage() | {"unavailable":missing}
    def coverage(self):
        if not self.db.exists(): return {"sources":[],"registry":[]}
        with contextlib.closing(self.connect()) as c:
            return {"sources":c.execute("SELECT kind,count(*),sum(error IS NOT NULL),max(checked) FROM source GROUP BY kind").fetchall(),
                    "messages":c.execute("SELECT count(*),min(nullif(ts,'')),max(nullif(ts,'')) FROM message").fetchone(),
                    "registry":c.execute("SELECT host,count(*) FROM registry GROUP BY host").fetchall(),
                    "by_source":c.execute("""SELECT kind,count(*),min(nullif(ts,'')),max(nullif(ts,'')) FROM message JOIN source ON source.path=message.path WHERE source.error IS NULL GROUP BY kind""").fetchall(),
                    "unavailable":[r[0] for r in c.execute("SELECT path FROM gaps")]}
    def search(self,query,limit=6):
        words=list(dict.fromkeys(x for x in re.findall(r"[^\W_]+",query.casefold()) if x not in STOP and len(x)>1))[:8]
        if not words or not self.db.exists():return []
        terms=['"'+w+'"' for w in words]
        with contextlib.closing(self.connect()) as c:
            result=[]
            for op in (" AND "," OR "):
                hits=c.execute("""SELECT snippet(message,0,'','',' … ',40),message.thread,role,ts,uri,
                    (SELECT group_concat(title,' / ') FROM registry WHERE thread=message.thread)
                    FROM message JOIN source ON source.path=message.path
                    WHERE message MATCH ? AND source.error IS NULL ORDER BY rank LIMIT ?""",(op.join(terms),limit)).fetchall()
                if hits:
                    result=[dict(zip(("excerpt","thread","role","timestamp","source","title"),h)) for h in hits]
                    break
            # Include the most recent matching user evidence as well as the best lexical match.
            recent=c.execute("""SELECT snippet(message,0,'','',' … ',40),message.thread,role,ts,uri
               FROM message JOIN source ON source.path=message.path WHERE message MATCH ? AND source.error IS NULL AND role='user'
               ORDER BY ts DESC LIMIT 2""",(" AND ".join(terms),)).fetchall()
            for row in recent:
                if not any(h["source"]==row[4] for h in result):
                    result.append(dict(zip(("excerpt","thread","role","timestamp","source"),row)))
            unique={}
            for h in result:
                key=(h["role"],h["excerpt"])
                if key not in unique or h["timestamp"]>unique[key]["timestamp"]:unique[key]=h
            result=list(unique.values())
            revisions=sorted((h for h in result if h["role"]=="user" and re.search(r"(?:^|\s)(?:תיקון|מעדכן|תיקנתי|החלטתי|במקום|מעתה)(?:\s|:)",h["excerpt"])),key=lambda h:h["timestamp"],reverse=True)
            result=revisions+[h for h in result if h not in revisions]
            threads=list(dict.fromkeys(h["thread"] for h in result))
            for host,t,title in c.execute("SELECT host,thread,title FROM registry WHERE "+" AND ".join("title LIKE ?" for _ in words)+" ORDER BY updated DESC LIMIT 3",tuple("%"+w+"%" for w in words)):
                if t not in threads:
                    result.append({"metadata_only":title,"host":host,"thread":t})
                    threads.append(t)
            owners=set()
            for thread in threads:
                for (raw,) in c.execute("SELECT owners FROM registry WHERE thread=?",(thread,)):
                    owners.update(json.loads(raw))
                owners.add(thread)
            for owner in sorted(owners)[:10]:
                hand=c.execute("SELECT path FROM source WHERE kind='handoff' AND thread=? AND error IS NULL",(owner,)).fetchone()
                if hand and Path(hand[0]).is_file():
                    excerpt=self.owner_excerpt(Path(hand[0]))
                    result.append({"owner_handoff":Path(hand[0]).as_uri(),"thread":owner,"owner_record":excerpt})
            return result

    @staticmethod
    def owner_excerpt(path):
        with path.open("rb") as f:
            head=f.readline(600).decode("utf-8-sig",errors="replace").strip()
            f.seek(max(f.tell(),path.stat().st_size-5000))
            tail=f.read().decode("utf8",errors="ignore")
        return SECRET.sub("[•••]",head+"\n"+tail[-2000:].strip())

    def recent_owners(self, limit=3):
        """Show only indexed task-owner files that are still readable on this host."""
        if not self.db.is_file():return []
        records=[]
        with contextlib.closing(self.connect()) as c:
            for path,thread in c.execute("SELECT path,thread FROM source WHERE kind='handoff' AND error IS NULL"):
                p=Path(path)
                try:
                    records.append((p.stat().st_mtime,p,thread))
                except (OSError,UnicodeError):continue
        recent=[]
        for stamp,path,thread in sorted(records,key=lambda item:item[0],reverse=True):
            if len(recent)>=limit:break
            try:
                with path.open(encoding="utf-8-sig") as f:lines=f.read(4096).splitlines()
            except (OSError,UnicodeError):continue
            heading=next((s for s in lines if re.match(r"^#{1,3}\s+\S",s.strip())),None)
            if not heading:
                heading=next((s for s in lines if s.strip() and not s.lstrip().startswith(("<","---"))),path.stem)
            title=SECRET.sub("[•••]",re.sub(r"<[^>]+>","",heading).strip("# \t"))
            recent.append(dict(title=title or path.stem,modified=stamp,thread=thread,source=path.as_uri()))
        return recent

    def owners(self,query):
        words=[s for s in re.findall(r"[^\W_]+",query.casefold()) if s not in STOP]
        if not words or not self.db.is_file(): return []
        matches=[]
        with contextlib.closing(self.connect()) as c:
            for path,thread in c.execute("SELECT path,thread FROM source WHERE kind='handoff' AND error IS NULL ORDER BY path"):
                p=Path(path)
                if not p.is_file():continue
                with p.open(encoding="utf-8-sig") as f:title=SECRET.sub("[•••]",f.readline(500).strip("# \t\r\n"))
                if all(w in title.casefold() for w in words) or thread==query:
                    matches.append({"title":title,"thread":thread,"source":p.as_uri()})
            if len(matches)==1:
                p=next(p for p,t in c.execute("SELECT path,thread FROM source WHERE kind='handoff'") if t==matches[0]["thread"])
                matches[0]["owner_record"]=self.owner_excerpt(Path(p))
        return matches

