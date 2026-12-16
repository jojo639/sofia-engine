"""SHA-256 helpers. Declaration hashing follows kit rule 14."""
import hashlib
from pathlib import Path


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def declaration_hash(yaml_text: str) -> str:
    """Kit rule 14: SHA-256 of every line above the `hash:` line, UTF-8, LF, final LF."""
    lines = yaml_text.replace("\r\n", "\n").split("\n")
    body = []
    for line in lines:
        if line.startswith("hash:"):
            break
        body.append(line)
    text = "\n".join(body).rstrip("\n") + "\n"
    return sha256_text(text)
