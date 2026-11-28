"""Set up a Hebrew Windows installation. Preserve existing user configuration."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
ROOT=Path(__file__).resolve().parent
REV="72ad623a37947395efcc3933132353790e5a12f5"
MODEL_FILES=["config.json","model.bin","preprocessor_config.json","tokenizer.json","vocabulary.json"]
def new_json(path,value):
    if not path.exists():
        with path.open("x",encoding="ascii") as f: json.dump(value,f,ensure_ascii=True,indent=2)

def install(existing_model=None):
    compiler=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    if not compiler.exists():
        compiler=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework/v4.0.30319/csc.exe"
    subprocess.run([str(compiler),"/nologo","/target:winexe","/optimize+","/codepage:65001","/reference:System.Windows.Forms.dll","/reference:System.Drawing.dll","/out:"+str(ROOT/"bdalak.exe"),str(ROOT/"desktop/Bdalak.cs")],check=True)
    profile=ROOT/"profile"
    for p in [profile/"vault",ROOT/"signals",ROOT/"barehands/state"] :p.mkdir(parents=True,exist_ok=True)
    for file in ("voice-policy.txt","voice-schema.json","CLAUDE.md"):
        if not (profile/file).exists():shutil.copyfile(ROOT/"defaults"/file,profile/file)
    model=Path(existing_model).resolve() if existing_model else ROOT/"models/ivrit-turbo"
    if not existing_model:
        from huggingface_hub import snapshot_download
        snapshot_download("ivrit-ai/whisper-large-v3-turbo-ct2",revision=REV,allow_patterns=MODEL_FILES,local_dir=str(model))
    if not all((model/x).is_file() for x in MODEL_FILES):raise ValueError("Hebrew ASR weights missing")
    new_json(ROOT/"backtalk/backtalk.json",{"name":"bdalak","agent_dir":str(profile),"model":"sonnet","deep_model":"opus","permission_mode":"ask","visible_skills":[],"mic_mode":"ptt","stt_model":str(model),"stt_device":"cpu","stt_compute":"int8","stt_language":"he","voice":"windows-asaf","signals_dir":str(ROOT/"signals"),"barehands_state_dir":str(ROOT/"barehands/state"),"greeting":"שלום, כאן בדלאק.","signoff":"להתראות.","quit_phrases":["סיים שיחה","סיום שיחה","להתראות בדלאק","להתראות bdalak"],"hebrew_terms":["בדלאק","bdalak","קודקס","קלוד"],"discipline_append":"Speak natural Israeli Hebrew. Keep action confirmations enabled. Identify as בדלאק in Hebrew and bdalak in English."})
    new_json(ROOT/"ai-visualizer/ai-visualizer.json",{"name":"bdalak","face":"board","port":8790,"bus_dir":str(ROOT/"signals")})
    new_json(ROOT/"barehands/barehands.json",{"name":"bdalak","port":8794,"orbs":[{"title":"פתקים","path":str(profile/"vault"),"kind":"notes"},{"title":"מדיה","path":str(ROOT/"barehands/media"),"kind":"media"}]})
    sys.path.insert(0,str(ROOT/"backtalk"))
    from backtalk.journal import Journal
    from backtalk.windows_hebrew import synthesize
    Journal(profile)
    try:synthesize("שלום")
    except Exception as e:raise RuntimeError("Install Hebrew speech in Windows Settings > Time & language > Speech > Manage voices (Microsoft Asaf).") from e
    if shutil.which("codex") is None:print("Install Codex CLI and sign in before starting Talk.cmd.")
    print("מוכן. פתחו את bdalak.exe ולחצו פעם אחת על Ctrl+Home כדי לדבר.")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--existing-model",type=Path,help="Reuse a trusted local ivrit.ai model directory")
    install(p.parse_args().existing_model)

