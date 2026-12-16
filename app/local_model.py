"""Opt-in GGUF download for the native CPU generator. No API key needed."""

import os
import tempfile
import urllib.request
from pathlib import Path

from .config import Settings
from .models import digest, ensure

URL = "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf"
SHA256 = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"


def main():
    cfg = Settings()
    ensure(cfg.models, nli=True)
    target = cfg.models / "qwen15.gguf"
    if not target.exists() or digest(target) != SHA256:
        print("Fetching Qwen2.5 1.5B Instruct Q4_K_M (about 1.1 GB)…", flush=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as out:
            temp = Path(out.name)
        try:
            with urllib.request.urlopen(URL, timeout=180) as src, temp.open("wb") as dst:
                while block := src.read(1024 * 1024):
                    dst.write(block)
            if digest(temp) != SHA256:
                raise ValueError("Unexpected SHA-256. Check the upstream GGUF revision.")
            os.replace(temp, target)
        finally:
            temp.unlink(missing_ok=True)
    print(f"Verified. Set RAG_GGUF={target} to activate.")


if __name__ == "__main__":
    main()
