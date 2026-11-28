"""Read business mail from Outlook folders in an explicitly selected account."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
from datetime import timezone
import win32com.client

def refresh(profile):
    with (profile/"outlook-sources.json").open(encoding="utf-8-sig") as f: cfg=json.load(f)
    terms=cfg["project_subjects"]
    if not terms or any(len(t.strip())<4 for t in terms):raise ValueError("Provide specific project names")
    outlook=win32com.client.Dispatch("Outlook.Application").Session
    import win32timezone  # register Outlook's COM time converter
    stores=[a.DeliveryStore for a in outlook.Accounts if a.SmtpAddress.casefold()==cfg["account"].casefold()]
    if len(stores)!=1: raise ValueError("Configured Outlook account unavailable")
    store=stores[0]
    path=profile/"business-import"/"outlook.sqlite3"
    path.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(path)
    try:
        c.execute("CREATE TABLE IF NOT EXISTS mail(id TEXT PRIMARY KEY,thread TEXT,subject TEXT,body TEXT,ts TEXT,stamp TEXT)")
        c.execute("BEGIN IMMEDIATE")
        c.execute("CREATE TEMP TABLE found(id TEXT PRIMARY KEY)")
        missing=0
        for folder_id in (6,5):
            folder=store.GetDefaultFolder(folder_id)
            table=folder.GetTable()
            for col in ("LastModificationTime",):
                if col not in [v.Name for v in table.Columns]:table.Columns.Add(col)
            while not table.EndOfTable:
                r=table.GetNextRow()
                subject=str(r.Item("Subject") or "")
                if not any(t.casefold() in subject.casefold() for t in terms):continue
                eid=r.Item("EntryID")
                stamp=str(r.Item("LastModificationTime"))
                c.execute("INSERT OR IGNORE INTO found VALUES(?)",(eid,))
                if c.execute("SELECT 1 FROM mail WHERE id=? AND stamp=?",(eid,stamp)).fetchone():continue
                obj=outlook.GetItemFromID(eid,store.StoreID)
                if obj.Class!=43:continue
                t=obj.ReceivedTime if folder_id==6 else obj.SentOn
                body=obj.Body or ""
                if not body:missing+=1
                c.execute("INSERT OR REPLACE INTO mail VALUES(?,?,?,?,?,?)",(eid,obj.ConversationID,subject,body,t.isoformat(),stamp))
        c.execute("DELETE FROM mail WHERE id NOT IN (SELECT id FROM found)")
        c.commit()
        print(json.dumps({"messages":c.execute("SELECT count(*) FROM mail").fetchone()[0],"threads":c.execute("SELECT count(DISTINCT thread) FROM mail").fetchone()[0],"empty":missing}))
    finally:c.close()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--profile",type=Path,default=Path(__file__).resolve().parent/"profile")
    refresh(parser.parse_args().profile)

