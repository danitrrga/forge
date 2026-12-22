"""Writes index.html: every part of the design system once, with real content. Run: python build.py
The names are set here and nowhere else: change them and every page, command and drawing follows."""
from pathlib import Path
HERE = Path(__file__).parent
PRODUCT, FLOW = "forge", "fwx"          # the product, and the part of it that runs the work

P = {"arrow": "M3 8h10M9 4l4 4-4 4", "out": "M5 11l6-6M6 5h5v5", "copy": "M6 6h7v7H6zM10 6V3H3v7h3", "plus": "M8 3v10M3 8h10",
     "dl": "M8 3v7M5 7.5L8 10.5l3-3M3 13h10", "folder": "M2.5 4h4l1.5 2h5.5v6.5h-11z"}
i = lambda n: f'<svg class="i" viewBox="0 0 16 16" aria-hidden="true"><path d="{P[n]}"/></svg>'
ST = {"wait": ("", '<circle cx="8" cy="8" r="5.5" stroke-dasharray="2.2 2.1"/>', "Queued"), "run": ("run", '<path d="M8 2.5A5.5 5.5 0 112.5 8"/>', "Working"),
      "you": ("you", '<path d="M8 2l6 6-6 6-6-6zM8 5.6v3M8 10.3v.1"/>', "Needs you"), "ok": ("ok", '<path d="M3 8.4l3.2 3.2L13 4.8"/>', "Done"),
      "no": ("no", '<path d="M4 4l8 8M12 4l-8 8"/>', "Failed"), "rev": ("", '<circle cx="8" cy="8" r="5.5"/><circle cx="8" cy="8" r="1.6"/>', "In review")}


def st(k, t=""):
    """A state: its sign and its words. Without words, the sign says its name to a screen reader."""
    return f'<span class="st {ST[k][0]}"><svg viewBox="0 0 16 16" {"aria-hidden=true" if t else f"""role="img" aria-label="{ST[k][2]}" """}>{ST[k][1]}</svg>{t}</span>'


def ticks(n, f, l=0, label=""):
    return (f'<div class="ticks" role="img" aria-label="{label}">'
            + "".join(f'<i class="{"f" if k < f else "l" if k < f+l else ""}"></i>' for k in range(n)) + '</div>')


# ---- drawings: thin lines, small squares, and one square that is moving

def g_fan():
    src = ["skills", "MCP servers", "hooks", "permissions"]
    out = [("~/code/api", "playwright, review"), ("~/code/site", "docs, review, release"), ("~/stack", "review, release")]
    o = ""
    for k, t in enumerate(src):
        y = 60+k*70
        o += f'<rect class="w" x="0.5" y="{y-19.5}" width="170" height="39"/><text class="nm" x="18" y="{y+4}">{t}</text><path class="w" d="M171 {y}H260V165H352"/>'
    o += '<rect class="h" x="352.5" y="125.5" width="180" height="79"/><text class="nm" x="442" y="161" text-anchor="middle">[[product]] sync</text><text x="442" y="181" text-anchor="middle">one source</text>'
    for k, (t, d) in enumerate(out):
        y = 60+k*105
        o += (f'<path class="{"h" if k == 0 else "w"}" d="M533 165H640V{y}H748"/><rect class="d" x="745" y="{y-3}" width="6" height="6"/>'
              f'<rect class="w" x="748.5" y="{y-31.5}" width="280" height="63"/><text class="nm" style="text-transform:none" x="768" y="{y-4}">{t}</text>'
              f'<text style="text-transform:none" x="768" y="{y+16}">{d}</text>')
    move = "offset-path:path('M533 165H640V60H745')"
    return (f'<svg class="g" viewBox="0 0 1030 310" role="img" aria-label="Skills, MCP servers, hooks and permissions go into one source, which is written into each project">'
            f'{o}<rect class="lv go-along" style="{move}" x="-6" y="-6" width="12" height="12"/></svg>')


def g_loop():
    b = lambda x, y, w, t, on=0: f'<rect class="{"h" if on else "w"}" x="{x}.5" y="{y}.5" width="{w}" height="47"/><text class="nm" x="{x+18}" y="{y+28}">{t}</text>'
    o = b(0, 116, 124, "discuss")+b(180, 116, 100, "plan")+"".join(b(392, 34+k*82, 170, t, k == 1) for k, t in enumerate(["worker 1", "worker 2", "worker 3"]))
    o += b(674, 116, 124, "review")+b(854, 116, 124, "merge")
    o += '<path class="w" d="M125 140H180M281 140H392M336 140V58H392M336 140V222H392M563 58H618V222H563M563 140H674M799 140H854"/>'
    o += '<path class="w" stroke-dasharray="3 4" d="M736 164V286H477V246"/><text x="606" y="278" text-anchor="middle">fix round</text>'
    o += '<rect class="d" x="333" y="137" width="6" height="6"/><rect class="d" x="615" y="137" width="6" height="6"/>'
    move = "offset-path:path('M125 140H854')"
    return (f'<svg class="g" viewBox="0 0 980 300" role="img" aria-label="Discuss, plan, three workers side by side, review, merge. A review can send the work back for a fix round">'
            f'{o}<rect class="lv go-along" style="{move};--at:59%" x="-6" y="-6" width="12" height="12"/></svg>')


# ---- parts

ROWS = [("ok", "Labels from the plan", "sonnet 5.6", "18m"), ("run", "Close an issue on merge", "opus 5.6", "4m"),
        ("run", "One issue for each finding", "sonnet 5.6", "2m"), ("wait", "Docs and the agent guide", "sonnet 5.6", "")]
tabs = lambda label, names, on: f'<div class="tabs" role="tablist" aria-label="{label}">'+"".join(f'<button role="tab" aria-selected="{str(n == on).lower()}" tabindex="{0 if n == on else -1}">{n}</button>' for n in names)+'</div>'
WINDOW = f'''<div class="panel win"><aside><div class="row" style="color:var(--ink)">[[flow]]</div>
<p class="dim3 grp">Milestone 2</p><div class="row">{st("ok")}05 Fixes from proof</div><div class="row on">{st("run")}20 GitHub issues</div><div class="row">{st("ok")}21 Design base</div><div class="row">{st("you")}22 Brand identity</div><div class="row">{st("wait")}07 Factory</div></aside>
<div class="work"><div class="phead"><span class="dim3">Phases</span><span class="dim3">/</span>20 GitHub issues<span style="margin-left:auto"></span>{st("run", "Wave 1 of 2")}</div>
<div style="padding:14px 18px 0">{tabs("Phase", ["Discuss", "Plan", "Waves", "Review"], "Waves")}</div>
<div class="rows">{"".join(f'<div class="wrow">{st(s)}<span>{t}</span><span class="t-code dim3">{m}</span><span class="num dim3">{d}</span></div>' for s, t, m, d in ROWS)}</div>
<div style="padding:18px;max-width:560px"><div class="t-ui dim split" style="margin-bottom:8px"><span>Checks on a clean tree</span><span class="num">31 of 48</span></div>{ticks(72, 43, 4, "31 of 48 checks have run")}</div></div>
<div class="panel up ask"><div class="phead">{st("you", "Needs you")}<span style="margin-left:auto" class="t-code dim3">pr 543</span></div><div style="padding:14px 16px 16px"><p style="font-size:15px;line-height:22px">This change touches the review gate, so only you can merge it.</p><p class="dim" style="margin:6px 0 16px">Two reviewers read all 6 files. Nothing is open.</p><div style="display:flex;gap:8px"><button class="pbtn solid">Merge</button><button class="pbtn">Read the diff</button></div></div></div></div>'''
JOBS = [("[[flow]]-28", "opus 5.6", "Close an issue when its pull request merges", st("run", "Working"), "4m"), ("[[flow]]-31", "sonnet 5.6", "Name the file a check never read", st("rev", "In review"), "12m"),
        ("[[product]]-534", "opus 5.6", "Pin the review gate to one commit", st("you", "Needs you"), "1h"), ("[[product]]-520", "sonnet 5.6", "Give every project the same 22 pieces", st("ok", "Merged"), "2h")]
job = lambda j: f'<article class="job"><div class="top"><span class="t-code">{j[0]}</span><span>{j[1]}</span></div><p class="name">{j[2]}</p><div class="bot">{j[3]}<span class="num">{j[4]}</span></div></article>'
bar = lambda n, other: f'<header class="bar"><a class="word" href="#">{n}</a><nav aria-label="Main"><a href="#">{other}</a><a href="#">How it works</a><a href="#">Docs</a><a href="#">GitHub</a></nav><button class="btn solid sm">Install</button></header>'
cmd = lambda c: f'<div class="cmd"><span aria-hidden="true">$</span><span data-command>{c}</span><button aria-label="Copy the command">{i("copy")}</button><span class="hear" role="status"></span></div>'
two = lambda c="", off="": f'<button class="btn solid {c}" {off}>Install [[product]] {i("arrow")}</button><button class="btn line {c}" {off}>Read the docs</button>'
sw = lambda t, on: f'<div class="split t-ui dim"><span id="s{int(on)}">{t}</span><button class="sw" role="switch" aria-checked="{str(on).lower()}" aria-labelledby="s{int(on)}"></button></div>'
faq = lambda q, a, open_=False: f'<div class="faq"><h3><button aria-expanded="{str(open_).lower()}">{q}{i("plus")}</button></h3><div class="ans"><p>{a}</p></div></div>'

C = {}
C["hero-product"] = f'''<div class="screen" data-field-area><canvas data-field="text" data-quiet=".words h1,.words p,.words .acts,.words .cmd" aria-hidden="true"></canvas>{bar("[[product]]", "[[flow]]")}
<div class="words"><h1 class="t-display">One setup for every coding agent</h1><p class="t-lead" style="max-width:440px;margin:24px 0 36px">Skills, MCP servers, hooks and permissions live in one place. [[product]] writes them into every project.</p><div class="acts">{two()}</div><div style="max-width:420px;margin-top:40px">{cmd("[[product]] sync --apply --all")}</div></div></div>'''
C["hero-flow"] = f'''<div class="screen" data-field-area><canvas data-field="dot" data-quiet=".calm" data-strength=".7" aria-hidden="true"></canvas>{bar("[[flow]]", "[[product]]")}<div class="screen-top"><h1 class="t-display calm" style="max-width:760px">From a conversation to a reviewed merge</h1><div class="lead2"><p class="t-lead calm" style="max-width:500px">You decide what to build. Agents plan it, build it side by side and check each other. You merge.</p><div class="acts calm"><button class="btn solid">Install [[flow]] {i("arrow")}</button><button class="btn line">See a run</button></div></div>{WINDOW}</div></div>'''
C["buttons"] = f'''<div class="grid4"><div>{two()}</div><div>{two("is-hover")}</div><div>{two("is-focus")}</div><div>{two("", "disabled")}</div></div><div class="sizes"><button class="btn solid">Large 48</button><button class="btn solid md">Medium 40</button><button class="btn solid sm">Small 32</button><button class="btn line icon" aria-label="Download">{i("dl")}</button><a class="link" href="#">Read how it works {i("arrow")}</a><div style="flex:1;min-width:260px">{cmd("[[product]] doctor")}</div></div>'''
C["type"] = '''<div style="display:grid;gap:34px"><p class="t-display">From a conversation to a merge</p><p class="t-title">Every project gets the same tools.<br><span class="dim">Each one keeps only what it needs.</span></p><div class="pair" style="gap:48px"><div><p class="t-head" style="margin-bottom:10px">Does every project have what it needs?</p><p class="t-body">[[product]] doctor names what is broken and the command that fixes it, one line for each check.</p></div><div><p class="t-code" style="margin-bottom:10px">$ [[product]] sync --apply --all<br><span class="dim">2 changes applied</span></p><p class="t-label">Only inside drawings</p></div></div></div>'''
art1 = '<div class="panel" style="padding:8px">'+"".join(f'<div class="row {"on" if k == 0 else ""}">{i("folder")}<span class="t-code">{t}</span><span class="end">{e}</span></div>' for k, (t, e) in enumerate([("~/code/api", "2 changes"), ("~/code/site", "in step"), ("~/stack", "in step"), ("~/code/docs", "in step"), ("~/code/app", "in step"), ("~/code/web", "in step")]))+'</div>'
art2 = '<div class="panel t-code" style="padding:16px 18px;line-height:26px"><p>$ [[product]] sync</p><p class="dim3">~/code/api</p><p style="color:var(--good)">+ playwright</p><p style="color:var(--bad)">- release</p><p class="dim">2 changes, nothing written</p><p class="dim3">add --apply to write</p><p>&nbsp;</p></div>'
art3 = '<div class="panel" style="padding:8px">'+"".join(f'<div class="row">{st(s)}<span>{t}</span><span class="end">{e}</span></div>' for s, t, e in [("ok", "Hooks run", ""), ("ok", "Servers answer", ""), ("no", "Secret missing", "how to fix"), ("ok", "Skills linked", ""), ("ok", "Rules in place", ""), ("ok", "Guard on", "")])+'</div>'
C["sheet"] = '<div class="sheet c3">'+"".join(f'<a class="cell" href="#"><div class="art">{a}</div><div class="say"><span><b>{b}</b> {t}</span><span class="go {"is-hover" if k == 1 else ""}">{i("arrow")}</span></div></a>' for k, (a, b, t) in enumerate([(art1, "One source.", "Change it once, every project follows."), (art2, "Look first.", "A dry run lists every change before it is written."), (art3, "Then check.", "What is broken, and the command that fixes it.")]))+'</div>'
m1 = '<table class="m"><tr><th scope="col">Project</th><th scope="col">Server</th><th scope="col">review</th><th scope="col">release</th></tr>'+"".join(f'<tr><td>{a}</td><td>{b}</td><td>{st("ok") if c else "<span class=dim3>off</span>"}</td><td>{st("ok") if d else "<span class=dim3>off</span>"}</td></tr>' for a, b, c, d in [("~/code/api", "playwright", 1, 0), ("~/code/site", "docs", 1, 1), ("~/stack", "none", 1, 1)])+'</table>'
m2 = "".join(f'<div class="step">{st(s)}<span>{t}</span><span class="dim3">{e}</span></div>' for s, t, e in [("ok", "Test seen to fail first", "executor"), ("ok", "Every changed file read", "2 reviewers"), ("run", "Findings checked again", "verifier"), ("wait", "Merge", "you")])
MODS = [("[[product]]", "Does every project have what it needs?", "Each project lists its servers, skills and hooks in one small file. Anything not listed stays off.", m1, "See a project file"),
        ("[[flow]]", "Did anyone really check this?", "The agent that writes the code never approves it. Others read every file before you see it.", m2, "See a review")]
C["mods"] = '<div class="pair" style="gap:20px">'+"".join(f'<article class="mod {"is-hover" if k else ""}"><header><span>{l}</span><span class="t-code">0{k+1}</span></header><h3 class="t-head">{h}</h3><p class="t-body" style="font-size:15px;line-height:24px">{t}</p><div class="inset">{a}</div><a class="foot" href="#">{f}{i("out")}</a></article>' for k, (l, h, t, a, f) in enumerate(MODS))+'</div>'
C["window"] = WINDOW
C["jobs"] = '<div class="jobs">'+"".join(map(job, JOBS))+'</div>'
C["small"] = f'''<div class="three"><div class="stack" style="gap:18px"><div class="states">{"".join(st(k, v[2]) for k, v in ST.items())}</div><div style="display:flex;gap:8px"><span class="tag">playwright</span><span class="tag">6 hooks</span><span class="tag live">new</span></div><div style="display:flex;gap:6px;align-items:center" class="t-ui dim"><kbd>J</kbd><kbd>K</kbd> move <kbd style="margin-left:10px">Enter</kbd> open</div></div><div class="stack" style="gap:16px"><label class="field">Project folder<input placeholder="~/code/api"></label>{sw("Write without asking", False)}{sw("Check on every session", True)}</div><div class="stack" style="gap:22px"><div class="stat"><b class="num">9<span class="dim3"> of 9</span></b><span class="t-ui dim">checks pass in [[product]] doctor</span></div><div><div class="t-ui dim split" style="margin-bottom:8px"><span>Tests</span><span class="num">46 of 64</span></div>{ticks(64, 43, 3, "46 of 64 tests have run")}</div></div></div>'''
C["steps"] = '<ol class="flow">'+"".join(f'<li><span class="t-code">0{k+1}</span><h3 class="t-head">{h}</h3><p class="t-body">{t}</p></li>' for k, (h, t) in enumerate([("Talk it through", "You and one agent settle what to build. Every decision is written down in your own words."), ("Agents build it", "Each works in its own copy of the project, side by side, with a test written first."), ("Others check it", "Reviewers read every changed file. What they find is fixed and read again."), ("You merge", "You see what changed and what was checked. The last word is yours.")]))+'</ol>'
C["questions"] = f'''<div class="pair" style="gap:48px"><h2 class="t-title">Questions<br><span class="dim">before you install</span></h2><div>{faq("Does [[product]] write without asking?", "No. Without --apply it only lists what would change. With it, every file written is named.", True)}{faq("Can I use [[flow]] without [[product]]?", "Yes. It installs as a plugin of its own. [[product]] only sets it up for you.")}{faq("What happens when I switch something off?", "[[product]] takes out the entries it wrote itself, and leaves yours alone.")}</div></div>'''
C["closing"] = f'''<div class="screen" data-field-area><canvas data-field="diamond" data-quiet=".calm" aria-hidden="true"></canvas><div class="close"><div class="calm"><h2 class="t-display">Set it up once</h2><p class="t-lead" style="margin:20px 0 32px">Every project follows.</p><div class="acts" style="justify-content:center">{two()}</div></div></div></div><footer class="site-end"><a class="word" href="#">[[product]]</a>{"".join(f'<nav aria-label="{h}"><h3>{h}</h3>'+"".join(f'<a href="#">{l}</a>' for l in ls)+'</nav>' for h, ls in [("Product", ["How it works", "[[flow]]", "Changelog"]), ("Learn", ["Get started", "Agent guide", "Commands"]), ("Project", ["GitHub", "Licence", "Security"])])}</footer>'''
C["g-fan"], C["g-loop"] = f'<div class="wide">{g_fan()}</div>', f'<div class="wide">{g_loop()}</div>'
C["fields"] = '<div class="three" style="gap:20px">'+"".join(f'<figure data-field-area><canvas data-field="{k}" aria-hidden="true"></canvas><figcaption class="t-ui dim">{t}</figcaption></figure>' for k, t in [("text", "Text: the words of the product"), ("dot", "Dots: the quietest"), ("diamond", "Diamonds: the loudest")])+'</div>'
C["light"] = C["mods"].replace('id="', 'id="l')

TITLES = {"hero-product": "First screen, product", "hero-flow": "First screen, workflow", "type": "Type", "buttons": "Buttons and commands", "sheet": "Card grid", "mods": "Module card", "window": "App window", "jobs": "Job card",
          "small": "Small parts", "steps": "Steps", "questions": "Questions", "g-fan": "Drawing: one source", "g-loop": "Drawing: the workflow", "fields": "Backgrounds", "closing": "Closing and footer", "light": "In light"}
FULL = {"hero-product", "hero-flow", "closing"}
body = "".join(f'<section data-part="{k}" aria-label="{t}" class="{"light" if k == "light" else ""} {"flush" if k in FULL else ""}">{C[k]}</section>' for k, t in TITLES.items())
html = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>[[product]]: design system</title>
<link rel="stylesheet" href="system.css"><style>body{{background:#050606;padding:48px clamp(0px,3vw,48px);display:grid;gap:56px;justify-content:center;grid-template-columns:minmax(0,1280px)}}
section{{background:var(--ground);color:var(--ink);padding:32px;min-width:0}} section.flush{{padding:0;border:1px solid var(--line)}} [data-part=window]{{padding-bottom:64px}}</style>
<body>{body}<script src="field.js"></script><script src="parts.js"></script></body></html>'''
(HERE/"index.html").write_text(html.replace("[[product]]", PRODUCT).replace("[[flow]]", FLOW), encoding="utf-8", newline="\n")
print(len(TITLES), "parts")
