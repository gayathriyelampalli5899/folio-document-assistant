"""Fetch only the files required for inference. No model-supplied Python."""

from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / ".models"
REV = "751bff37182d3f1213fa05d7196b954e230abad9"
BASE = f"https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/{REV}/"
RANKER = "https://huggingface.co/Xenova/ms-marco-MiniLM-L-6-v2/resolve/a09144355adeed5f58c8ed011d209bf8ee5a1fec/"
FILES = {
    "ranker.onnx": (
        RANKER + "onnx/model_quantized.onnx",
        "e9d8ebf845c413e981c175bfe49a3bfa9b3dcce2a3ba54875ee5df5a58639fbe",
    ),
    "tokenizer.json": (
        "tokenizer.json",
        "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0",
    ),
    "model.onnx": (
        "onnx/model_quantized.onnx",
        "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1",
    ),
}


def verify(download=False):
    for name, (remote, digest) in FILES.items():
        path = MODELS / name
        if path.exists() and sha256(path.read_bytes()).hexdigest() == digest:
            continue
        if not download:
            raise RuntimeError(f"Missing or damaged {name}. Run python -m folio.models")
        MODELS.mkdir(exist_ok=True)
        with urlopen(
            remote if remote.startswith("https:") else BASE + remote, timeout=90
        ) as response:
            data = response.read(30_000_000)
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {name}")
        path.write_bytes(data)


if __name__ == "__main__":
    verify(download=True)
    print("Verified MiniLM, reranker and tokenizer.")
