"""Local Microsoft OneCore voice. Synthesize in memory on the caller's thread."""
import html
import re

import numpy as np
import pythoncom
from win32com.client import Dispatch

TOKEN = r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens\MSTTS_V110_heIL_Asaf"

def synthesize(text):
    from pathlib import Path
    from backtalk.config import CFG
    import soundfile as sf
    folder=CFG.get("recorded_name_dir")
    if not folder:
        return _system_voice(text)
    greeting=re.fullmatch(r"\s*שלום[,،]?\s+כאן\s+(?:בדלאק|bdalak)[.!?]?\s*",text,re.I)
    name=re.compile(r"(?<!\w)(בדלאק|bdalak)(?!\w)",re.I)
    if not greeting and not name.search(text):
        return _system_voice(text)
    try:
        clip,rate=sf.read(Path(folder)/("hello-bdalak.wav" if greeting else "bdalak-name.wav"),dtype="int16")
        if rate!=22050 or clip.ndim!=1 or not 0<len(clip)<rate*8:raise ValueError("invalid voice clip")
    except (OSError,ValueError,RuntimeError):
        return _system_voice(text)
    if greeting:return rate,clip
    parts=[]
    for i,segment in enumerate(name.split(text)):
        if i%2:parts.append(clip)
        elif re.search(r"\w",segment):parts.append(_system_voice(segment)[1])
    return rate,np.concatenate(parts)

def _system_voice(text):
    pythoncom.CoInitialize()
    try:
        token = Dispatch("SAPI.SpObjectToken")
        token.SetId(TOKEN)
        voice = Dispatch("SAPI.SpVoice")
        voice.Voice = token
        stream = Dispatch("SAPI.SpMemoryStream")
        stream.Format.Type = 22  # SAFT22kHz16BitMono
        voice.AudioOutputStream = stream
        voice.Rate = 2  # brisker than the default pace, which sounded tired
        text = re.sub(r"(?i)bdalak", "בדלאק", text)  # shown as BDALAK, spoken in Hebrew
        text = re.sub(r"(?<!\w)שתיי?ם[ ־-]+עשרה(?!\w)|(?<!\w)שתים[ ־-]+עשרה(?!\w)", "שְׁתֵּים עֶשְׂרֵה", text)
        text = re.sub(r"(?<!\w)ועוד(?!\w)", "וְעוֹד", text)
        # Livelier delivery: raised pitch on top of the brisker pace. The model text is escaped, so it stays plain speech.
        voice.Speak('<pitch absmiddle="4">' + html.escape(text, quote=False) + '</pitch>', 8)  # SVSFIsXML
        return 22050, np.frombuffer(bytes(stream.GetData()), dtype="<i2").copy()
    finally:
        pythoncom.CoUninitialize()
