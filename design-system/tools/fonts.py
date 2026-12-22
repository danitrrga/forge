"""Gets Geist and Geist Mono into fonts/. Run once after a clone: python tools/fonts.py
The repository keeps no binary files, so the fonts come from npm: one fixed version, each file checked against its sha256."""
import hashlib
import io
import tarfile
import urllib.request
from pathlib import Path
OUT = Path(__file__).parent.parent/"fonts"
VERSION = "5.3.1"
FILES = {"geist": ("geist-latin-wght-normal.woff2", "19f9c92546aa300c312235e3125af1b81394d8db9a4bc4a425cd5b641d2d54e1"),
         "geist-mono": ("geist-mono-latin-wght-normal.woff2", "684ad5b531f81d43c1e8c7038262d5db7cdc1f68006e04d6c7769efa8d33c8cc")}
for pack, (name, want) in FILES.items():
    f = OUT/name
    if f.exists() and hashlib.sha256(f.read_bytes()).hexdigest() == want:
        print("there already:", name); continue
    url = f"https://registry.npmjs.org/@fontsource-variable/{pack}/-/{pack}-{VERSION}.tgz"
    with urllib.request.urlopen(url, timeout=30) as r:
        data = tarfile.open(fileobj=io.BytesIO(r.read())).extractfile(f"package/files/{name}").read()
    if hashlib.sha256(data).hexdigest() != want:
        raise SystemExit(f"FAIL: {name} from {url} is not the expected file; nothing written")
    f.write_bytes(data); print("got", name)
