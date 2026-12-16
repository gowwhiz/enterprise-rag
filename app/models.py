"""Small CPU-only ONNX models. Download once, verify before loading."""

import hashlib
import os
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from .config import Settings

ASSETS = {
    "embed": (
        "sentence-transformers/all-MiniLM-L6-v2",
        "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
        "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
    ),
    "nli": (
        "cross-encoder/nli-deberta-v3-xsmall",
        "5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964",
        "21b14751a95520953bfcc607ceeb617de7cbeaeb6d60f4c8966716c743985337",
    ),
    "rank": (
        "cross-encoder/ms-marco-MiniLM-L-6-v2",
        "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
        "c80a8b34256ea453093d612e3ac48d3d965a0c0a48c7906709af8b8e28461bf9",
    ),
}
MODEL = "onnx/model_quint8_avx2.onnx"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def ensure(directory: Path, nli=False):
    directory.mkdir(parents=True, exist_ok=True)

    def fetch(item):
        role, repo, file, expected = item
        path = directory / f"{role}-{Path(file).name}"
        if path.exists() and digest(path) == expected:
            return
        print(f"Downloading {repo}/{file}", flush=True)
        url = f"https://huggingface.co/{repo}/resolve/main/{file}"
        with tempfile.NamedTemporaryFile(delete=False, dir=directory) as out:
            tmp = Path(out.name)
        try:
            with urllib.request.urlopen(url, timeout=100) as source, tmp.open("wb") as out:
                while block := source.read(1024 * 128):
                    out.write(block)
            if digest(tmp) != expected:
                raise RuntimeError(
                    f"SHA-256 mismatch for {url}. Check upstream versions before updating."
                )
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)

    tasks = [
        (role, repo, file, sha)
        for role, (repo, tok, weights) in ASSETS.items()
        if role != "nli" or nli
        for file, sha in [("tokenizer.json", tok), (MODEL, weights)]
    ]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, tasks))


class Models:
    def __init__(self, cfg: Settings):
        nli = bool(cfg.gguf or cfg.llm_url)
        ensure(cfg.models, nli)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = cfg.threads
        opts.inter_op_num_threads = 1
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.sessions, self.tokens = {}, {}
        for role in ASSETS:
            if role == "nli" and not nli:
                continue
            tokenizer = Tokenizer.from_file(str(cfg.models / f"{role}-tokenizer.json"))
            tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
            tokenizer.enable_truncation(max_length=256 if role == "embed" else 512)
            self.tokens[role] = tokenizer
            self.sessions[role] = ort.InferenceSession(
                str(cfg.models / f"{role}-{Path(MODEL).name}"),
                opts,
                providers=["CPUExecutionProvider"],
            )

    def _infer(self, role, texts):
        tokens = self.tokens[role].encode_batch(texts)
        batch = {
            field: np.array([getattr(t, attr) for t in tokens], dtype=np.int64)
            for field, attr in [
                ("input_ids", "ids"),
                ("attention_mask", "attention_mask"),
                ("token_type_ids", "type_ids"),
            ]
        }
        if role == "nli":
            batch.pop("token_type_ids")
        return self.sessions[role].run(None, batch)[0], batch["attention_mask"]

    def encode(self, texts):
        vectors = []
        # Individual sequences avoid padding effects with dynamic quantization.
        for text in texts:
            features, mask = self._infer("embed", [text])
            pooled = (features * mask[..., None]).sum(axis=1)
            vectors.append(pooled[0] / max(float(np.linalg.norm(pooled)), 1e-12))
        return np.asarray(vectors, dtype=np.float32)

    def entailment(self, evidence, claim):
        """The model's label map is contradiction, entailment, neutral."""
        logits, _ = self._infer("nli", [(evidence, claim)])
        p = np.exp(logits[0] - np.max(logits[0]))
        return float(p[1] / p.sum())

    def rank(self, question, passages):
        logits = []
        for i in range(0, len(passages), 8):
            values, _ = self._infer("rank", [(question, p) for p in passages[i : i + 8]])
            logits.extend(values[:, 0].tolist())
        return logits


if __name__ == "__main__":
    import sys

    ensure(Settings().models, "--nli" in sys.argv)
    print("All model files verified.")
