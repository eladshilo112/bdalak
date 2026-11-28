"""Refresh approved business queries via the authenticated read-only Gmail connector."""
import base64
from datetime import datetime,timezone
from html.parser import HTMLParser
import json
import sqlite3

from .codex_work import execute
class Plain(HTMLParser):
    def __init__(self):super().__init__();self.parts=[];self.hidden=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style"):self.hidden+=1
    def handle_endtag(self,tag):
        if tag in ("script","style"):self.hidden=max(self.hidden-1,0)
    def handle_data(self,data):
        if not self.hidden:self.parts.append(data)

def parts(p):
    if p.get("filename"):return []
    if p.get("parts"):return [item for child in p["parts"] for item in parts(child)]
    return [p] if p.get("mime_type") in ("text/plain","text/html") else []

async def refresh(root,gate):
    spec=json.loads((root/"gmail-sources.json").read_text(encoding="utf-8-sig"))
    folder=root/"business-import";folder.mkdir(exist_ok=True)
    db=sqlite3.connect(folder/"gmail.sqlite3")
    try:
        db.execute("CREATE TABLE IF NOT EXISTS mail(id TEXT PRIMARY KEY,thread TEXT,subject TEXT,body TEXT,ts TEXT,uri TEXT)")
        db.execute("CREATE TEMP TABLE staged AS SELECT * FROM mail LIMIT 0")
        for account in spec["accounts"]:
            link=account["link_id"]
            terms=account["project_subjects"]
            if not terms or any(len(t.strip())<4 or '"' in t or '\n' in t for t in terms):raise ValueError("Use exact business project titles")
            query="-in:spam -in:trash {"+" ".join('subject:"'+t+'"' for t in terms)+"}"
            cursor=None; ids=set(); visited=set()
            while True:
                args={"link_id":link,"query":query,"max_results":100}
                if cursor:args["next_page_token"]=cursor
                page=await execute("Gmail",root,gate,{},gmail_read=("gmail.search_emails",args))
                ids.update(r["thread_id"] for r in page["emails"])
                cursor=page.get("next_page_token")
                if not cursor:break
                if cursor in visited:raise ValueError("Repeated Gmail cursor")
                visited.add(cursor)
            ordered=sorted(ids)
            for start in range(0,len(ordered),15):
                batch=ordered[start:start+15]
                page=await execute("Gmail",root,gate,{},gmail_read=("gmail.batch_read_email_threads",{"link_id":link,"thread_ids":batch,"max_messages":100}))
                if {r["id"] for r in page["responses"]}!=set(batch):raise ValueError("Incomplete Gmail response")
                for thread in page["responses"]:
                    if len(thread["messages"])>=100:raise ValueError("Long Gmail thread requires a complete export")
                    for m in thread["messages"]:
                        choices=parts(m["payload"])
                        if not choices:continue
                        part=next((p for p in choices if p["mime_type"]=="text/plain"),choices[0])
                        b=part["body"]
                        text=b.get("content") or base64.urlsafe_b64decode((b.get("base64_url_content") or "")+"===").decode("utf8",errors="replace")
                        if part["mime_type"]=="text/html":
                            parser=Plain();parser.feed(text);text=" ".join(parser.parts)
                        subj=next((h["value"] for h in m["payload"].get("headers",[]) if h["name"].lower()=="subject"),"")
                        ts=datetime.fromtimestamp(int(m["internal_date"])/1000,timezone.utc).isoformat()
                        uri=m.get("display_url")
                        if not uri or not uri.startswith("https://mail.google.com/"):raise ValueError("Missing original Gmail link")
                        db.execute("INSERT INTO staged VALUES(?,?,?,?,?,?)",(link+"/"+m["id"],thread["id"],subj,text,ts,uri))
        with db:
            db.execute("DELETE FROM mail")
            db.execute("INSERT INTO mail SELECT DISTINCT * FROM staged")
        return db.execute("SELECT count(*),count(distinct thread) FROM mail").fetchone()
    finally:db.close()

