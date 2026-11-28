"""Read selected business sources without modifying their owning applications."""
import contextlib
import datetime
import json
import re
import sqlite3
from pathlib import Path

def whatsapp(path):
    pattern=re.compile(r"^\[?(\d{1,2}[./-]\d{1,2}[./-]\d{2,4}),?\s+(\d{1,2}:\d{2}(?::\d{2})?)\]?\s*(?:[-–]\s*)?(.+)$")
    first=None
    with path.open(encoding="utf-8-sig") as f:
        for i,raw in enumerate(f,1):
            line=raw.replace("\u200e","").replace("\u200f","").rstrip()
            m=pattern.match(line)
            if m:
                if first:yield first,ts,"participant","\n".join(parts),path.as_uri()+f"#L{first}"
                first=None
                if ": " not in m[3]:continue
                first=i
                day,month,year=re.split(r"[./-]",m[1])
                ts=f"{int(year)+(2000 if len(year)==2 else 0):04}-{int(month):02}-{int(day):02}T{m[2]}"
                parts=[m[3]]
            elif first:parts.append(line)
    if first:yield first,ts,"participant","\n".join(parts),path.as_uri()+f"#L{first}"

def meetings(path,domains):
    with contextlib.closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        query="""SELECT i.id,i.source_id,i.locator,i.kind,i.payload,s.url,s.event_at FROM items i JOIN source_versions s USING(source_id,revision)
                 WHERE NOT EXISTS (SELECT 1 FROM source_versions x WHERE x.source_id=s.source_id AND
                      (x.retrieved_at,x.revision)>(s.retrieved_at,s.revision)) AND lower(i.domain) IN ("""+",".join("?" for _ in domains)+")"
        for r in db.execute(query,[x.lower() for x in domains]):
            v=json.loads(r["payload"])
            fields=[str(v[k]) for k in ("project","owner","statement","evidence","deadline","verification") if v.get(k)]
            if fields and r["url"].startswith("https://"):
                yield r["id"],r["event_at"],r["kind"]," | ".join(fields+[r["locator"]]),r["url"],r["source_id"]

def outlook(path):
    with contextlib.closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
        for mid,subject,body,ts,thread in db.execute("SELECT id,subject,body,ts,thread FROM mail"):
            yield mid,ts,"participant",subject+"\n"+body,"outlook:"+mid,thread

def gmail(path):
    with contextlib.closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
        for mid,subject,body,ts,uri,thread in db.execute("SELECT id,subject,body,ts,uri,thread FROM mail"):
            yield mid,ts,"participant",subject+"\n"+body,uri,thread


