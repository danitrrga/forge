#!/usr/bin/env python3
"""Render the README images from their sources, the same way on any machine.

    python3 docs/assets/src/capture.py      # only when plasma's output changed: rewrites transcript.json
    python3 docs/assets/src/build.py --logo FILE    # every page in PAGES -> docs/assets/<name>.png, and <name>-dark.png for THEMED
    python3 docs/assets/src/build.py --preview DIR  # the pages, fonts and data in DIR, to look at live

The banner shows the logo, whose full-size original is not in this repository: FILE is a square PNG of it, and without --logo
the banner is left out and said. Each page is plain HTML and CSS at a fixed size. The fonts are the exact files pinned in fonts.json, fetched once into
~/.cache/plasma/readme-fonts and refused when a byte differs from the pin. The data every page draws (data.js) is made
here from transcript.json, which capture.py wrote from a real plasma run, so an image cannot show output plasma does not
print. The render is headless Chromium in a temporary directory; the PNG is reduced to a 256-colour palette.
A changed PNG needs its new sha256 in PUBLIC_ASSETS (plasma/publish.py) after someone has looked at it: build.py prints it."""
import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.realpath(__file__))
OUT = os.path.dirname(HERE)
CACHE = os.path.join(os.path.expanduser("~"), ".cache", "plasma", "readme-fonts")
CHROMIUM = os.environ.get("CHROMIUM", "/usr/bin/chromium")
# name: (width, height). The file is <name>.html beside this script and the image docs/assets/<name>.png.
PAGES = {"banner": (1280, 440), "fig-sync": (1280, 560), "fig-trim": (1280, 480), "fig-bench": (1280, 400)}
SHARED = ("plasma.css",)
# The figures also render on a dark theme as docs/assets/<name>-dark.png, for GitHub's dark mode (<picture> with
# prefers-color-scheme). The banner is one image on its own dark ground, right on both.
THEMED = ("fig-sync", "fig-trim", "fig-bench")


def pages(logo):
    """[(image name, html file, (w, h))]: every page (the banner only with a logo), then the dark copy of each themed one."""
    return [(n, n + ".html", wh) for n, wh in PAGES.items() if logo or n != "banner"] + [(n + "-dark", n + "-dark.html", PAGES[n]) for n in THEMED]


def fonts():
    """[(pin, path)] with every file present in the cache and matching its sha256."""
    pins = json.load(open(os.path.join(HERE, "fonts.json"), encoding="utf-8"))["fonts"]
    os.makedirs(CACHE, exist_ok=True)
    out = []
    for p in pins:
        path = os.path.join(CACHE, p["file"])
        if not os.path.exists(path):
            url = "https://cdn.jsdelivr.net/npm/%s@%s/files/%s" % (p["package"], p["version"], p["file"])
            with urllib.request.urlopen(url, timeout=60) as r:
                data = r.read()
            with open(path + ".part", "wb") as fh:
                fh.write(data)
            os.replace(path + ".part", path)
        with open(path, "rb") as fh:
            got = hashlib.sha256(fh.read()).hexdigest()
        if got != p["sha256"]:
            sys.exit("! %s: sha256 %s, the pin says %s -- refusing to render with a different font" % (p["file"], got, p["sha256"]))
        out.append((p, path))
    return out


def stage(dst, logo):
    """The pages, the shared CSS, the fonts, fonts.css, data.js and the logo in dst."""
    if logo:
        from PIL import Image
        with Image.open(logo) as im:
            im.convert("RGBA").resize((400, 400), Image.Resampling.LANCZOS, reducing_gap=3).save(os.path.join(dst, "logo.png"))
    os.makedirs(os.path.join(dst, "fonts"), exist_ok=True)
    css = []
    for p, path in fonts():
        shutil.copy(path, os.path.join(dst, "fonts", p["file"]))
        stretch = ";font-stretch:%s" % p["stretch"] if "stretch" in p else ""
        css.append('@font-face{font-family:"%s";src:url("fonts/%s") format("woff2");font-weight:%s;font-style:normal;font-display:block%s}'
                   % (p["family"], p["file"], p["weight"], stretch))
    with open(os.path.join(dst, "fonts.css"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(css) + "\n")
    t = json.load(open(os.path.join(HERE, "transcript.json"), encoding="utf-8"))
    with open(os.path.join(dst, "data.js"), "w", encoding="utf-8") as fh:
        fh.write("window.PLASMA = " + json.dumps(data(t), indent=1) + ";\n")
    for name in PAGES:
        shutil.copy(os.path.join(HERE, name + ".html"), dst)
    for name in THEMED:
        html = open(os.path.join(HERE, name + ".html"), encoding="utf-8").read()
        if html.count('<html lang="en">') != 1:
            sys.exit("! %s.html: no single <html lang=\"en\"> to mark dark" % name)
        with open(os.path.join(dst, name + "-dark.html"), "w", encoding="utf-8") as fh:
            fh.write(html.replace('<html lang="en">', '<html lang="en" data-theme="dark">'))
    for s in SHARED:
        shutil.copy(os.path.join(HERE, s), dst)


def data(t):
    """What the pages draw, read off the transcript: the files plasma wrote, and which project got which server and skill."""
    files = t["files"]
    api = json.loads(files["config/projects/api.claude.json"])
    site = json.loads(files["config/projects/site.claude.json"])
    claude = json.loads(files["~/.claude.json"])["projects"]
    overrides = json.loads(files["~/code/api/.claude/settings.local.json"]).get("skillOverrides", {})
    skills = ["review", "release"]
    servers = ["playwright", "docs"]
    rows = []
    for name in ("~/code/api", "~/code/site", "~/stack"):
        have = set(claude[name]["mcpServers"])
        off = overrides if name == "~/code/api" else {}
        rows.append([name, [int(s in have) for s in servers] + [int(off.get(k) != "off") for k in skills]])
    return {"files": files, "api": api, "site": site, "doctor": t["doctor"]["lines"], "sync": t["sync"]["lines"],
            "add": t["add-api"]["lines"],
            "matrix": {"cols": servers + skills, "kinds": ["server"] * len(servers) + ["skill"] * len(skills), "rows": rows}}


def render(dst, logo, out):
    from PIL import Image
    for name, page, (w, h) in pages(logo):
        png = os.path.join(dst, name + ".raw.png")
        r = subprocess.run([CHROMIUM, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                            "--window-size=%d,%d" % (w, h), "--virtual-time-budget=4000", "--screenshot=" + png,
                            pathlib.Path(dst, page).resolve().as_uri()], capture_output=True, text=True)
        if r.returncode or not os.path.exists(png):
            sys.exit("! chromium could not render %s: %s" % (name, r.stderr.strip()[-300:]))
        im = Image.open(png).convert("RGB")
        if im.size != (w, h):
            sys.exit("! %s rendered at %s, want %dx%d" % (name, im.size, w, h))
        target = os.path.join(out, name + ".png")
        im.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(target, optimize=True)
        with open(target, "rb") as fh:
            b = fh.read()
        print("%-16s %4dx%-4d %6.1f KB  sha256 %s" % (name, w, h, len(b) / 1024, hashlib.sha256(b).hexdigest()))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--preview", metavar="DIR", help="assemble the pages, fonts and data in DIR instead of rendering")
    ap.add_argument("--logo", metavar="FILE", help="a square PNG of the logo, for the banner")
    ap.add_argument("--out", metavar="DIR", default=OUT, help="where the images go (docs/assets)")
    a = ap.parse_args()
    if not a.logo:
        print("the banner is left out: no --logo")
    if a.preview:
        stage(a.preview, a.logo)
        print("staged %d page(s) in %s" % (len(pages(a.logo)), a.preview))
        return
    with tempfile.TemporaryDirectory(prefix="plasma-assets-") as d:
        stage(d, a.logo)
        render(d, a.logo, a.out)


if __name__ == "__main__":
    main()
