"""Explicit, pinned installation and loopback startup for the local life experiment."""

import argparse
import hashlib
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from living_world.infrastructure.inference import LARGE, SMALL, STANDARD, WEIGHTS
from living_world.infrastructure.paths import model_cache

CANDIDATES = {
    "1.5": (
        SMALL,
        8697,
        "Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9",
    ),
    "4": (
        STANDARD,
        8698,
        "unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9",
    ),
    "8": (LARGE, 8699, "Qwen/Qwen3-8B-GGUF/resolve/7c41481f57cb95916b40956ab2f0b139b296d974"),
}
BASE = "Qwen/Qwen2.5-1.5B-Instruct/resolve/989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
TRAINING = {
    "config.json": "98d2ff8cc47488d08a2b0b3acf4eb99ef210779b42bd48605f6b8e36acdbf670",
    "generation_config.json": "e558847a8b4402616f1273797b015104dc266fe4b520056fca88823ba8f8ebe6",
    "merges.txt": "599bab54075088774b1733fde865d5bd747cbcc7a547c5bc12610e874e26f5e3",
    "model.safetensors": "dd924a11b4c220f385b51ffa522daea7c9f3d850e31b162bb5661df483c6d3ee",
    "tokenizer.json": "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
    "tokenizer_config.json": "5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583",
    "vocab.json": "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910",
}
ARCHIVE = "llama-b13642-bin-ubuntu-cuda-12.8-x64"
PACKAGES = {
    ARCHIVE: "2ade6d789400b144faccb10ebfdaf339ca1cc4c6a0e1366244377680ee0c3ec2",
    "cudart-" + ARCHIVE: "54fdc5128cff21c46949e8ce32947241d6024af218bf612b7c17e48149657f8c",
}


def verify(path: Path, expected: str) -> None:
    with path.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"{path}: wrong checksum")


def prepare(path: Path, url: str, expected: str, install: bool) -> None:
    if install and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        part = path.with_suffix(path.suffix + ".partial")
        subprocess.run(
            [
                "curl",
                "-q",
                "--proto",
                "=https",
                "--fail",
                "--location",
                "--retry",
                "3",
                "--max-filesize",
                str(6 * 1024**3),
                "--output",
                str(part),
                url,
            ],
            check=True,
        )
        verify(part, expected)
        part.rename(path)
    else:
        verify(path, expected)


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "verify", "serve"])
    parser.add_argument("--cache", type=Path, default=model_cache())
    parser.add_argument("--size", choices=list(CANDIDATES), default="4")
    parser.add_argument("--cpu", action="store_true")
    parser.add_argument("--training", action="store_true", help="also fetch or verify the BF16 base")
    args = parser.parse_args(argv)
    install = args.action == "install"
    cache: Path = args.cache.resolve()
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    name, port, repo = CANDIDATES[args.size]
    prepare(cache / name, f"https://huggingface.co/{repo}/{name}", WEIGHTS[name], install)
    if args.training:
        for file, checksum in TRAINING.items():
            prepare(
                cache / "instruct15" / file, f"https://huggingface.co/{BASE}/{file}", checksum, install
            )
    for package, checksum in PACKAGES.items():
        archive = cache / (package + ".tar.gz")
        prepare(
            archive,
            "https://github.com/ggml-org/llama.cpp/releases/download/b13642/" + archive.name,
            checksum,
            install,
        )
        destination = cache / ("llama-b13642" if package == ARCHIVE else package)
        if install and not destination.exists():
            with tempfile.TemporaryDirectory(dir=cache) as tmp:
                with tarfile.open(archive, "r:gz") as tar:
                    tar.extractall(tmp, filter="data")
                (Path(tmp) / destination.name).rename(destination)
        if not destination.is_dir():
            raise FileNotFoundError(f"Run install first to unpack {archive.name}")
    verify(
        cache / "llama-b13642/llama-server",
        "570081aff5642d1f9f6512ab81ce0e7a0921febd0e11171e910f396987e0d101",
    )
    if args.action == "serve":
        lib = cache / "llama-b13642"
        env = os.environ.copy()
        env["LD_LIBRARY_PATH"] = str(lib) + os.pathsep + str(cache / ("cudart-" + ARCHIVE))
        cpu = args.cpu or args.size != "4"
        if cpu:
            env["CUDA_VISIBLE_DEVICES"] = ""
        exe = str(lib / "llama-server")
        os.execve(
            exe,
            [
                exe,
                "--offline",
                "--no-webui",
                "--model",
                str(cache / name),
                "--alias",
                name,
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "-ngl",
                "0" if cpu else "all",
                "-t",
                "12",
                "-np",
                "4",
                "-c",
                "16384",
                "--cache-ram",
                "0",
                "--reasoning",
                "off",
            ],
            env,
        )
    print(f"Verified {name} and pinned runtime archives")


if __name__ == "__main__":
    main(sys.argv[1:])
