"""Shared, local file identity and checked subprocess invocation."""
import hashlib
import subprocess


def run(cmd, timeout=1800):
    proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
    if proc.returncode:
        raise ValueError(f"{cmd[0]} failed: {proc.stderr.decode('utf-8','replace')[-1600:]}")
    return proc


def file_id(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
