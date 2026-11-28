"""Conversation sources are configured separately in each local bdalak profile."""
import argparse
import json
import os
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"backtalk"))
from backtalk.recall import Recall

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--profile",type=Path,default=ROOT/"profile")
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("sync")
    sub.add_parser("coverage")
    sub.add_parser("search").add_argument("query")
    read=sub.add_parser("source")
    read.add_argument("uri")
    opt=sub.add_parser("connect-local-ai")
    opt.add_argument("--registries",type=Path)
    opt.add_argument("--handoffs",type=Path)
    args=parser.parse_args()
    args.profile.mkdir(parents=True,exist_ok=True)
    idx=Recall(args.profile)
    if args.command=="connect-local-ai":
        cfg=idx.config(); sources=cfg.setdefault("sources",[])
        pairs=[("Codex",Path.home()/".codex"/d) for d in ("sessions","archived_sessions")]+[("Claude",Path.home()/".claude/projects")]
        if args.handoffs: pairs.append(("handoff",args.handoffs))
        for kind,path in pairs:
            entry={"kind":kind,"path":str(path.resolve())}
            if path.is_dir() and entry not in sources:sources.append(entry)
        if args.registries:cfg["registries"]=[str(p.resolve()) for p in args.registries.glob("conversations-*.json")]
        out=idx.root/"sources.json"
        if out.exists():
            import shutil,uuid
            shutil.copyfile(out,out.with_suffix("."+uuid.uuid4().hex+".bak"))
        tmp=out.with_suffix(".new")
        tmp.write_text(json.dumps(cfg,indent=2,ensure_ascii=False),encoding="utf8")
        os.replace(tmp,out)
        result={"configured":len(sources)}
    elif args.command=="source":
        import contextlib
        with contextlib.closing(idx.connect()) as c:
            row=c.execute("SELECT role,ts,body,source.path,source.kind,position FROM message JOIN source ON source.path=message.path WHERE uri=? AND source.error IS NULL LIMIT 1",(args.uri,)).fetchone()
        result={}
        if row:
            role,ts,body,path,kind,pos=row
            if kind in ("Codex","Claude"):
                from backtalk.recall import chat_rows
                live=next((r for r in chat_rows(Path(path),kind) if str(r[0])==str(pos)),None)
                if not live or live[3]!=body:raise SystemExit("המקור השתנה. יש לרענן את האינדקס ולחפש שוב.")
            result={"role":role,"timestamp":ts,"text":body,"source":args.uri,"read_from":kind}
    elif args.command=="search":result=idx.search(args.query)
    elif args.command=="sync":result=idx.sync()
    else:result=idx.coverage()
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=="__main__":main()

