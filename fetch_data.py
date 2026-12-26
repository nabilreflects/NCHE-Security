"""Fetch only the pinned public synthetic corpus. No arbitrary URL input."""
import subprocess
import sys
import tempfile
from pathlib import Path
import urllib.request

url="https://huggingface.co/datasets/Ridham115/indian-scam-sms-synthetic-audited/resolve/main/data/synthetic_audited.csv"
with tempfile.TemporaryDirectory() as folder:
    path=Path(folder)/"public.csv"
    with urllib.request.urlopen(url,timeout=60) as r:
        path.write_bytes(r.read(1000000))
    subprocess.run([sys.executable,"build_data.py",str(path)],check=True)
