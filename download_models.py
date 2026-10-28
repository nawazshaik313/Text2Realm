#!/usr/bin/env python3
"""Download the Kokoro-82M text-to-speech model (~340 MB) into ./models"""
import os
import sys
import urllib.request

BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {"kokoro-v1.0.onnx": 300_000_000, "voices-v1.0.bin": 25_000_000}


def fetch(name, dest):
    def hook(blocks, bs, total):
        done = blocks * bs
        if total > 0:
            sys.stdout.write(f"\r  {name}: {min(100, done * 100 / total):5.1f}%  ({done / 1e6:.0f}/{total / 1e6:.0f} MB)")
            sys.stdout.flush()
    urllib.request.urlretrieve(BASE + name, dest + ".part", hook)
    os.replace(dest + ".part", dest)
    print()


def main():
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
    os.makedirs(d, exist_ok=True)
    for name, min_size in FILES.items():
        dest = os.path.join(d, name)
        if os.path.exists(dest) and os.path.getsize(dest) > min_size:
            print(f"  {name}: already downloaded")
            continue
        print(f"Downloading {name} ...")
        fetch(name, dest)
    print("Kokoro voice model ready in", d)


if __name__ == "__main__":
    main()
