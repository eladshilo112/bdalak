"""Local Microsoft OneCore voice. Synthesize in memory on the caller's thread."""
import re

import numpy as np
import pythoncom
from win32com.client import Dispatch

TOKEN = r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens\MSTTS_V110_heIL_Asaf"

def synthesize(text):
    pythoncom.CoInitialize()
    try:
        token = Dispatch("SAPI.SpObjectToken")
        token.SetId(TOKEN)
        voice = Dispatch("SAPI.SpVoice")
        voice.Voice = token
        stream = Dispatch("SAPI.SpMemoryStream")
        stream.Format.Type = 22  # SAFT22kHz16BitMono
        voice.AudioOutputStream = stream
        text = re.sub(r"(?<!\w)שתיי?ם[ ־-]+עשרה(?!\w)|(?<!\w)שתים[ ־-]+עשרה(?!\w)", "שְׁתֵּים עֶשְׂרֵה", text)
        text = re.sub(r"(?<!\w)ועוד(?!\w)", "וְעוֹד", text)
        voice.Speak(text, 16)  # SVSFIsNotXML: treat model output as plain speech
        return 22050, np.frombuffer(bytes(stream.GetData()), dtype="<i2").copy()
    finally:
        pythoncom.CoUninitialize()
