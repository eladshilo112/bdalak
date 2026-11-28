"""Local SQLite conversation journal. Markdown notes remain at their existing paths."""
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

def normalize(s):
    return " ".join(re.findall(r"[\w]+", re.sub(r"[\u0591-\u05bd\u05bf-\u05c2׳״'\"]", "", s.casefold())))

class Journal:
    def __init__(self, root):
        self.root = Path(root)
        self.db = self.root / "bdalak.sqlite3"
        with closing(self.connect()) as c, c:
            c.executescript("""
              PRAGMA journal_mode=WAL;
              CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY, ts TEXT DEFAULT CURRENT_TIMESTAMP, user TEXT, answer TEXT, route TEXT, usage TEXT);
              CREATE VIRTUAL TABLE IF NOT EXISTS speech USING fts5(user,answer);
              CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY, ts TEXT DEFAULT CURRENT_TIMESTAMP, topic TEXT, value TEXT);
              CREATE INDEX IF NOT EXISTS topics ON facts(topic,id);
              CREATE TABLE IF NOT EXISTS note_files(path TEXT PRIMARY KEY, stamp INTEGER, size INTEGER);
              CREATE VIRTUAL TABLE IF NOT EXISTS notes USING fts5(path UNINDEXED, body, normalized);
              CREATE TABLE IF NOT EXISTS imports(name TEXT PRIMARY KEY);
              CREATE TABLE IF NOT EXISTS lexicon(term TEXT PRIMARY KEY);
            """)

        self.import_legacy()

    def import_legacy(self):
        log=self.root.parent/"backtalk"/"logs"/"backtalk.log"
        if not log.is_file(): return
        with closing(self.connect()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT 1 FROM imports WHERE name='original-backtalk'").fetchone():return
            stamp=user=None
            answer=[]
            def flush():
                if user and answer:
                    text=" ".join(answer)
                    row=c.execute("INSERT INTO turns(ts,user,answer,route,usage) VALUES(?,?,?,?,?)",(stamp,user,text,"legacy","{}"))
                    c.execute("INSERT INTO speech(rowid,user,answer) VALUES(?,?,?)",(row.lastrowid,normalize(user),normalize(text)))
            with log.open(encoding="utf8",errors="replace") as f:
                for line in f:
                    if "[backtalk] up" in line and "model=gpt-" in line:break
                    m=re.match(r"^([\d-]+ [\d:]+) \[(you|bdalak|backtalk)\]\s*(.*)",line)
                    if not m:continue
                    ts,role,body=m.groups()
                    if role in ("you","backtalk"):
                        flush()
                        user=body if role=="you" else None
                        if normalize(user or "") in {"מאשר","כן","ביטול","לא מאשר","פרטים","סיים שיחה"}:user=None
                        stamp=ts
                        answer=[]
                    elif user: answer.append(re.sub(r"^\([\d.]+s to first\)\s*","",body))
                flush()
            c.execute("INSERT INTO imports VALUES('original-backtalk')")

    def connect(self):
        return sqlite3.connect(self.db, timeout=8)

    def remember(self, topic, value):
        topic = normalize(topic)
        if not topic or not value.strip():
            raise ValueError("חסר נושא או ערך לזיכרון")
        with closing(self.connect()) as c, c:
            c.execute("INSERT INTO facts(topic,value) VALUES(?,?)",(topic,value.strip()))

    def fact(self, topic):
        with closing(self.connect()) as c:
            return c.execute("SELECT value FROM facts WHERE topic=? ORDER BY id DESC LIMIT 1",(normalize(topic),)).fetchone()

    def add(self, user, answer, route, usage):
        with closing(self.connect()) as c, c:
            row = c.execute("INSERT INTO turns(user,answer,route,usage) VALUES(?,?,?,?)",(user,answer,route,json.dumps(usage)))
            c.execute("INSERT INTO speech(rowid,user,answer) VALUES(?,?,?)",(row.lastrowid,normalize(user),normalize(answer)))

    def context(self, question):
        terms = sorted(set(normalize(question).split()) - set("את של מה על אני לי הוא זה איך עם זה זוכר תזכור בבקשה".split()), key=len, reverse=True)[:10]
        with closing(self.connect()) as c:
            recent = c.execute("SELECT id,ts,user,answer FROM turns ORDER BY id DESC LIMIT 3").fetchall()[::-1]
            found = []
            if terms:
                found = c.execute("SELECT t.id,t.ts,t.user,t.answer FROM speech JOIN turns t ON t.id=speech.rowid WHERE speech MATCH ? ORDER BY rank LIMIT 5",(" OR ".join('"'+t+'"*' for t in terms),)).fetchall()
            facts = c.execute("SELECT id,ts,topic,value FROM facts WHERE id IN (SELECT MAX(id) FROM facts GROUP BY topic) ORDER BY id DESC").fetchall()
        def score(s): return sum(t in normalize(s) for t in terms)
        facts.sort(key=lambda x:score(x[2]+" "+x[3]),reverse=True)
        self.index_notes()
        notes=[]
        if terms:
            search=" OR ".join('"'+t+'"*' for t in terms)
            with closing(self.connect()) as c:
                found_notes=c.execute("SELECT path,body FROM notes WHERE notes MATCH ? ORDER BY rank LIMIT 4",(search,)).fetchall()
                notes=[(path,body[:700]) for path,body in found_notes]
        from backtalk.recall import Recall
        return {"current_facts":[[x[1],x[2],x[3][:600]] for x in facts[:6]],"notes":notes,"conversation":[[i,ts,u[:350],a[:600]] for i,ts,u,a in dict.fromkeys(found+recent)],"source_evidence":Recall(self.root).search(question)}


    def index_notes(self):
        vault=(self.root/"vault").resolve()
        with closing(self.connect()) as c, c:
            known={p:(ts,n) for p,ts,n in c.execute("SELECT path,stamp,size FROM note_files")}
            for path in vault.rglob("*.md"):
                if path.is_symlink() or not path.resolve().is_relative_to(vault): continue
                key=str(path.relative_to(self.root))
                try:
                    st=path.stat()
                    signature=(st.st_mtime_ns,st.st_size)
                    if known.pop(key,None)==signature: continue
                    with path.open(encoding="utf-8-sig") as f: body=f.read()
                except (OSError,UnicodeError): continue
                c.execute("DELETE FROM notes WHERE path=?",(key,))
                for i in range(0,len(body),600):
                    part=body[i:i+700]
                    c.execute("INSERT INTO notes VALUES(?,?,?)",(key,part,normalize(path.stem+" "+part)))
                c.execute("INSERT OR REPLACE INTO note_files VALUES(?,?,?)",(key,*signature))
            for key in known:
                c.execute("DELETE FROM notes WHERE path=?",(key,))
                c.execute("DELETE FROM note_files WHERE path=?",(key,))

    def usage(self):
        with closing(self.connect()) as c:
            rows=c.execute("SELECT usage FROM turns WHERE route!='legacy'").fetchall()
        totals={"codex":0,"claude":0,"local":0}
        for (raw,) in rows:
            d=json.loads(raw)
            totals["local"]+=int(d.get("route")=="local")
            totals["codex"]+=int("codex_usage" in d)+int("native_usage" in d)
            totals["claude"]+=int("claude_usage" in d)
        return totals

    def teach(self,term):
        with closing(self.connect()) as c, c:
            c.execute("INSERT OR IGNORE INTO lexicon VALUES(?)",(term,))

def speech_terms(root):
    db=Path(root)/"bdalak.sqlite3"
    if not db.is_file(): return []
    try:
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True,timeout=.3)) as c:
            return [a for (a,) in c.execute("SELECT term FROM lexicon ORDER BY rowid DESC LIMIT 32")]
    except sqlite3.OperationalError:
        return []
