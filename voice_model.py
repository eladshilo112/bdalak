"""Download the pinned public ONNX weights. This command takes no private inputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.request import urlopen

MODEL = "onnx-community/chatterbox-multilingual-ONNX"
REV = "452d3f434aa592098f1eedac9099f33642ab2da5"
PARTS = ("speech_encoder", "embed_tokens", "language_model_q4", "conditional_decoder")

def download(root):
    for folder, names in [("", ["tokenizer.json"]), ("onnx", [n + ext for n in PARTS for ext in (".onnx", ".onnx_data")])]:
        listing = json.load(urlopen(f"https://huggingface.co/api/models/{MODEL}/tree/{REV}/{folder}", timeout=30))
        for item in listing:
            name = item["path"]
            if Path(name).name not in names:
                continue
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            digest = item.get("lfs", {}).get("oid")
            if target.exists() and target.stat().st_size == item["size"]:
                with target.open("rb") as f:
                    if not digest or hashlib.file_digest(f, "sha256").hexdigest() == digest:
                        continue
            part = target.with_suffix(target.suffix + ".part")
            with urlopen(f"https://huggingface.co/{MODEL}/resolve/{REV}/{name}", timeout=90) as source, part.open("wb") as out:
                sha = hashlib.sha256()
                while block := source.read(1024 * 1024):
                    sha.update(block)
                    out.write(block)
            if part.stat().st_size != item["size"] or (digest and sha.hexdigest() != digest):
                raise ValueError(f"Invalid model asset {name}")
            os.replace(part, target)
            print(name, flush=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    download(parser.parse_args().directory)

