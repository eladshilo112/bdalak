"""Local OpenVoice V2 timbre conversion of Hebrew Windows speech."""
from functools import lru_cache
from pathlib import Path
import re

import numpy as np
import onnxruntime as ort
import soundfile as sf

from backtalk.windows_hebrew import _system_voice


def spectrum(pcm):
    audio = np.pad(pcm, 384, mode="reflect")
    frames = np.lib.stride_tricks.sliding_window_view(audio, 1024)[::256]
    fourier = np.fft.rfft(frames * np.hanning(1025)[:-1])
    return np.sqrt(np.abs(fourier) ** 2 + 1e-6).astype("float32")[None, :, :]


@lru_cache(maxsize=1)
def prepare(models, references):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.inter_op_num_threads = 1
    def load(name):
        return ort.InferenceSession(str(Path(models) / name), options, providers=["CPUExecutionProvider"])
    encoder = load("tone_encoder.onnx")
    def embed(pcm):
        return encoder.run(None, {encoder.get_inputs()[0].name: spectrum(pcm)})[0]
    target = []
    for path in references:
        audio, rate = sf.read(path, dtype="float32")
        if rate != 22050 or audio.ndim != 1:
            raise ValueError("The private reference must be mono at 22050 Hz")
        target.append(embed(audio))
    _, neutral = _system_voice("אני כאן. מה נשאר פתוח בפגישה? אפשר להתחיל לעבוד.")
    source = embed(neutral.astype("float32") / 32768)
    return load("tone_converter.onnx"), source, np.mean(target, axis=0)


def speak(text, config):
    folder = Path(config["recorded_name_dir"])
    # A verbatim performance for the greeting and exact name.
    exact = re.sub(r"[^\w ]","",text).strip().casefold()
    if exact in {"שלום כאן בדלאק","שלום כאן bdalak","בדלאק","bdalak"}:
        from backtalk.windows_hebrew import synthesize
        return synthesize(text)
    converter, source, target = prepare(config["tone_models"], (str(folder/"voice-studio-speaker.wav"),str(folder/"hello-bdalak.wav")))
    rate, original = _system_voice(text)
    spec = np.ascontiguousarray(spectrum(original.astype("float32")/32768).transpose(0,2,1))
    wave = converter.run(None, {"spec":spec, "lengths":np.array([spec.shape[-1]],dtype="int64"),
                                "source":source, "target":target, "tau":np.array([0.25],dtype="float32")})[0].reshape(-1)
    if not wave.size or not np.isfinite(wave).all():
        raise ValueError("No valid audio returned")
    return rate, np.round(np.clip(wave,-1,1)*32767).astype("int16")
