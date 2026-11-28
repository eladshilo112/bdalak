"""Start the existing voice engine for the native desktop client."""
import os
from pathlib import Path
import sys
import sqlite3

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"backtalk"))
os.environ["BDALAK_DESKTOP"]="1"
# Reserve stdout for frames. Dependencies and the legacy console logger may
# write from other threads in the middle of a turn.
event_stream=sys.stdout
sys.stdout=sys.stderr
from backtalk.config import CFG
from backtalk import desktop_session
desktop_session.output=event_stream
from backtalk.desktop_session import event
from backtalk.main import main
from backtalk.recall import Recall

if __name__=="__main__":
    profile=Path(CFG["agent_dir"])
    if (profile/"sources.json").is_file():
        event("state","מעדכן זיכרון")
        try:Recall(profile).sync()
        except (ValueError,OSError,KeyError,TypeError,sqlite3.Error):
            event("error","רענון הזיכרון לא הושלם.")
    event("state","טוען תמלול עברי")
    main()
