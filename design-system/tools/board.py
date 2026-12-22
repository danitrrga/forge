"""The design system on an Excalidraw board, drawn from shots/. Run: python tools/board.py OUT.excalidraw (after tools/shoot.mjs)
Everything drawn here has an id that starts with "ds-". Anything else on the board was put there by hand and is kept.
Needs Pillow and the excalidraw-diagram skill."""
import base64
import io
import json
import re
import sys
from pathlib import Path
from PIL import Image
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path.home() / ".claude/skills/excalidraw-diagram/references"))
import excal
ROOT = Path(__file__).parent.parent
INK, SOFT = "#1f2937", "#64748b"
S, files, n = excal.Scene(), {}, 0


def img(name, x, y, w):
    im = Image.open(ROOT/"shots"/f"{name}.png").convert("RGB")
    r = im.height/im.width; k = min(1, w*1.6/im.width)
    im = im.resize((int(im.width*k), int(im.height*k)), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, "JPEG", quality=90); id_ = "ds3-f-"+name
    files[id_] = {"mimeType": "image/jpeg", "id": id_, "created": 1700000000000, "lastRetrieved": 1700000000000,
                  "dataURL": "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()}
    S.add("image", "ds-i-"+name, x, y, w, w*r, strokeColor="transparent", fileId=id_, status="saved", scale=[1, 1], crop=None)
    return y + w*r


def text(x, y, s, fs, color=INK):
    global n; n += 1
    S.text(f"ds-t{n}", x, y, s.split("\n"), fs, color)


def part(name, x, y, title, src):
    text(x, y, title, 26); text(x, y+38, src, 18, SOFT)
    return img(name, x, y+76, 1550)


def head(y, s):
    global n; n += 1
    S.add("line", f"ds-l{n}", 0, y, 3160, 0, strokeColor="#cbd5e1", points=[[0, 0], [3160, 0]], lastCommittedPoint=None,
          startBinding=None, endBinding=None, startArrowhead=None, endArrowhead=None)
    text(0, y+44, s, 38); return y+120


text(0, 0, "Design system", 52)
text(0, 80, "The page is square. The app inside it is soft. The name and the logo come later: the name is one line to change.", 24, SOFT)
y = 170
for title, pairs in [
    ("", [("hero-product", "First screen, product", "Characters behind the words"), ("hero-flow", "First screen, workflow", "Dots behind the window")]),
    ("Cards", [("sheet", "Card grid", "One ruled sheet"), ("mods", "Module card", "Number, question, answer, small live picture")]),
    ("Panels", [("window", "App window", "Corners 10 outside, 6 inside"), ("jobs", "Job card", "Who, what, state, time")]),
    ("Drawings", [("g-fan", "One source", "The square moves along the line"), ("g-loop", "The workflow", "A review can send the work back")]),
    ("Backgrounds", [("fields", "Characters, dots, diamonds", "Quiet around the words, pink only at the peaks"), ("closing", "Closing and footer", "The loudest one, once")]),
    ("Page parts", [("steps", "Steps", "Four at most"), ("questions", "Questions", "Open and close")]),
    ("Base", [("type", "Type", "Geist and Geist Mono"), ("buttons", "Buttons and commands", "At rest, pointed at, focused, off")]),
    ("Small parts, and light", [("small", "Small parts", "States, tags, keys, field, switches, figure, meter"), ("light", "In light", "Only the colours change")]),
]:
    if title: y = head(y, title)
    y = max(part(name, k*1610, y, t, s) for k, (name, t, s) in enumerate(pairs)) + 90
y = head(y, "Colour")
css = (ROOT/"system.css").read_text(encoding="utf-8")
for k, (v, t) in enumerate([("ground", "ground"), ("raise-1", "card"), ("raise-2", "panel"), ("raise-3", "selected"), ("ink-3", "quiet"), ("ink-2", "second"), ("ink", "text"), ("live", "running"), ("good", "done"), ("wait", "needs you"), ("bad", "failed")]):
    c = re.search(rf"--{v}:(#[0-9a-f]+)", css).group(1)
    S.add("rectangle", f"ds-c{k}", k*288, y, 270, 110, strokeColor="#94a3b8", backgroundColor=c, fillStyle="solid")
    text(k*288, y+122, f"{t}\n{c}", 20, SOFT)

out = Path(sys.argv[1]); scene = S.finish("#ffffff"); scene["files"] = files; kept = 0
if out.exists():
    old = json.loads(out.read_text(encoding="utf-8"))
    for e in old["elements"]:
        if not e["id"].startswith("ds-") and not e.get("isDeleted"):
            scene["elements"].append(e); kept += 1
            if e.get("fileId") in old.get("files", {}): files[e["fileId"]] = old["files"][e["fileId"]]
for k, e in enumerate(scene["elements"]): e["index"] = excal.index_key(k)   # one layer order for all
out.write_text(json.dumps(scene), encoding="utf-8", newline="\n")
print(len(scene["elements"]), "on the board,", kept, "made by hand and kept,", out.stat().st_size//1024, "KB")
