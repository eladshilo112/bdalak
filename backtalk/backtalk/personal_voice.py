"""Offline Hebrew Chatterbox trial using pinned ONNX assets and a private WAV.
Inference follows the ONNX Community model card, MIT, revision in voice_model.py.
"""
import argparse
import json
from pathlib import Path
import time

def synth(model_dir, reference, text, trial=False):
    import numpy as np
    import onnxruntime as ort
    import soundfile as sf
    from tokenizers import Tokenizer
    root=Path(model_dir)
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=4
    opts.inter_op_num_threads=1
    opts.enable_cpu_mem_arena=False
    def session(name):
        return ort.InferenceSession(str(root/"onnx"/(name+".onnx")),sess_options=opts,providers=["CPUExecutionProvider"])
    wav,rate=sf.read(reference,dtype="float32",always_2d=True,frames=48000*12)
    mono=wav.mean(axis=1)[:rate*10]
    if len(mono)<rate: raise ValueError("Reference audio is too short")
    audio=np.interp(np.arange(0,len(mono),rate/24000),np.arange(len(mono)),mono).astype(np.float32)[None,:]
    enc=session("speech_encoder")
    cond,prompt,speaker,features=enc.run(None,{"audio_values":audio})
    del enc
    ids=np.array([Tokenizer.from_file(str(root/"tokenizer.json")).encode("[he]"+text).ids],dtype=np.int64)
    embed=session("embed_tokens")
    def embedding(tokens,positions):
        return embed.run(None,{"input_ids":tokens,"position_ids":positions,"exaggeration":np.array([0.5],dtype=np.float32)})[0]
    values=np.concatenate((cond,embedding(ids,np.where(ids>=6561,0,np.arange(ids.shape[1])[None,:]-1))),axis=1)
    lm=session("language_model_q4")
    cache={i.name:np.zeros((1,16,0,64),dtype=np.float32) for i in lm.get_inputs() if i.name.startswith("past_key_values.")}
    mask=np.ones(values.shape[:2],dtype=np.int64)
    generated=[6561]
    for step in range(256):
        logits,*present=lm.run(None,{"inputs_embeds":values,"attention_mask":mask,**cache})
        scores=logits[0,-1]
        prev=np.unique(generated)
        scores[prev]=np.where(scores[prev]<0,scores[prev]*1.2,scores[prev]/1.2)
        token=int(scores.argmax())
        if token==6562: break
        generated.append(token)
        values=embedding(np.array([[token]],dtype=np.int64),np.array([[step+1]],dtype=np.int64))
        mask=np.pad(mask,((0,0),(0,1)),constant_values=1)
        cache=dict(zip(cache,present,strict=True))
    else:
        if not trial: raise ValueError("Speech exceeded the generation limit")
        print("trial: generation limit reached", file=__import__("sys").stderr)
    del lm,embed,cache
    tokens=np.concatenate((prompt,np.array([generated[1:]],dtype=np.int64)),axis=1)
    samples=session("conditional_decoder").run(None,{"speech_tokens":tokens,"speaker_embeddings":speaker,"speaker_features":features})[0].reshape(-1)
    if not len(samples) or not np.isfinite(samples).all():raise ValueError("Invalid synthesis")
    return samples

if __name__=="__main__":
    import soundfile as sf
    import sys
    import socket
    def offline(*args,**kwargs):raise RuntimeError("Network disabled for speech synthesis")
    socket.socket.connect=offline
    parser=argparse.ArgumentParser()
    for key in ("model","reference","output"):parser.add_argument(key,type=Path)
    parser.add_argument("--trial",action="store_true")
    args=parser.parse_args()
    start=time.perf_counter()
    result=synth(args.model,args.reference,sys.stdin.buffer.read().decode("utf8").strip(),args.trial)
    sf.write(args.output,result,24000)
    print(json.dumps({"seconds":round(time.perf_counter()-start,2),"audio_seconds":round(len(result)/24000,2)}))

