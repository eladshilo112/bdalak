"""Append one confirmed update to the existing owner record, with exact backup."""
import hashlib
from pathlib import Path
import re
import uuid
import msvcrt
from datetime import datetime,timezone
from .recall import Recall

def owner_path(root,identifier):
    if not re.fullmatch(r"[a-fA-F0-9-]{36}",identifier):raise ValueError("מזהה משימה לא תקין")
    uid=str(uuid.UUID(identifier))
    roots=[Path(e["path"]) for e in Recall(root).config().get("sources",[]) if e["kind"]=="handoff"]
    candidates=[p for base in roots if (p:=base/uid/"handoff.md").is_file() and not p.is_symlink()]
    if len(candidates)!=1: raise ValueError("לא נמצא תיק משימה יחיד במרשם")
    return candidates[0]

def append(root,identifier,text):
    path=owner_path(root,identifier)
    line=" ".join(text.split())
    if not 1<=len(line)<=2000:raise ValueError("אורך עדכון לא תקין")
    marker="<!-- bdalak:"+hashlib.sha256((identifier+line).encode()).hexdigest()+" -->"
    with path.open("r+b") as f:
        msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,0x7fffffff)
        try:
            previous=f.read()
            if marker.encode() in previous:return "העדכון כבר מופיע בתיק המשימה."
            previous.decode("utf-8-sig")
            backups=Path(root)/"owner-backups"/identifier;backups.mkdir(parents=True,exist_ok=True)
            backup=backups/(hashlib.sha256(previous).hexdigest()+".md")
            if not backup.exists():backup.write_bytes(previous)
            entry=f"\n\n{marker}\n{datetime.now(timezone.utc).isoformat(timespec='seconds')} · עדכון מאת BDALAK שאושר בידי המשתמש\n\n{line}\n"
            try:
                f.write(entry.encode());f.flush()
                import os
                os.fsync(f.fileno())
            except OSError:
                f.truncate(len(previous));raise
        finally:
            f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,0x7fffffff)
    return "העדכון נשמר בתיק המשימה. "+path.as_uri()

