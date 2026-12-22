"""Install verified CPU assets and run a loopback-only llama.cpp server with Folio."""

import argparse
import hashlib
import os
import platform
import shutil
import socket
import subprocess
import tarfile
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen

import httpx
import uvicorn

from .models import MODELS, verify

MODEL = "Qwen2.5-1.5B-Instruct"
WEIGHTS = MODELS / "qwen.gguf"
URL = (
    "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/"
    "91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf"
)
DIGEST = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
RELEASE = "https://github.com/ggml-org/llama.cpp/releases/download/b13638/llama-b13638-bin-"
PACKAGES = {
    "Windows": (
        "win-cpu-x64.zip",
        "a95433848762a7c73f20f34df741c4b537e4b4b64b7807c09fd927f0ff731079",
    ),
    "Linux": (
        "ubuntu-x64.tar.gz",
        "62c807f09f4450e346cbd288115e13950ff49f4ff8ad6bf86650ed4eb7aa09e4",
    ),
}
BIN = MODELS / "runtime-b13638"


def checked(path, digest):
    if not path.is_file():
        return False
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest() == digest


def fetch(url, path, digest):
    if checked(path, digest):
        return
    print(f"Downloading {path.name} ...", flush=True)
    temp = path.with_suffix(".partial")
    with urlopen(url, timeout=120) as src, temp.open("wb") as dst:
        shutil.copyfileobj(src, dst)
    if not checked(temp, digest):
        raise ValueError(f"Invalid checksum for {path.name}")
    temp.replace(path)


def install():
    system = platform.system()
    if system not in PACKAGES or platform.machine().lower() not in ("amd64", "x86_64"):
        raise RuntimeError(
            "Bundled generation supports Windows or Linux x64. Use excerpt mode on other hosts."
        )
    verify(download=True)
    suffix, digest = PACKAGES[system]
    archive = MODELS / ("llama.zip" if system == "Windows" else "llama.tar.gz")
    fetch(RELEASE + suffix, archive, digest)
    fetch(URL, WEIGHTS, DIGEST)
    BIN.mkdir(exist_ok=True)
    if system == "Windows":
        with zipfile.ZipFile(archive) as bundle:
            for name in bundle.namelist():
                if name.endswith((".dll", "llama-server.exe")):
                    with bundle.open(name) as src, (BIN / Path(name).name).open("wb") as dst:
                        shutil.copyfileobj(src, dst)
    else:
        with tarfile.open(archive) as bundle:
            bundle.extractall(BIN, filter="data")
    print("Verified Qwen and llama.cpp. Start with python -m folio.local")


@contextmanager
def server():
    exe = next(BIN.rglob("llama-server.exe" if os.name == "nt" else "llama-server"), None)
    if not exe or not checked(WEIGHTS, DIGEST):
        raise RuntimeError("Run python -m folio.local --install first.")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    args = [
        str(exe),
        "-m",
        str(WEIGHTS),
        "--alias",
        MODEL,
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--parallel",
        "1",
        "-c",
        "4096",
        "-t",
        "4",
        "--no-webui",
        "--log-disable",
    ]
    process = subprocess.Popen(args)
    try:
        with httpx.Client(trust_env=False, timeout=2) as client:
            for _ in range(240):
                if process.poll() is not None:
                    raise RuntimeError(f"llama.cpp exited with code {process.returncode}")
                try:
                    if client.get(url + "/health").is_success:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.25)
            else:
                raise RuntimeError("Timed out starting llama.cpp")
        yield url
    finally:
        process.terminate()
        process.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1")
    options = parser.parse_args()
    if options.install:
        install()
    else:
        from .main import create_app

        with server() as url:
            uvicorn.run(
                create_app(model=MODEL, endpoint=url),
                host=options.host,
                port=options.port,
                access_log=False,
            )
