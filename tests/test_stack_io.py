#!/usr/bin/env python3
"""`plasma import` and `plasma export` (plasma/stack_io.py): a skill group and registry servers move between two stacks of the same shape.

Red, before the code (seen): `plasma import` and `plasma export` are no subcommands: argparse exits 2 on each ("invalid choice: 'import'").
Against a version of --update that copies the whole group, "an edited file survives --update" fails: the edited
skills/web/defuddle/SKILL.md was overwritten.
Negative controls: a second source of the same shape without the edit proves the edit check reads the file (the unedited file does move),
and a server with a `${VAR}` value is taken while one with a literal is refused.

In-process against a toy HOME; the sources are toy folders and one toy git repository (file:// URL). Nothing real is touched.
"""
import contextlib
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("stack-io-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import cli, lib, stack_io  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
lib.may_write = lambda: (True, "")  # the toy checkout is not the installed one; the refusal case below swaps it
failures, looked = [], [0]


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:900]))


# The token-shaped fixtures are built at run time, so no secret-shaped literal sits in this file (a scanner such as GitGuardian
# reads a literal as a leaked key); the same pattern as KEY in tests/test_plugins.py.
SK = "sk-" + "live-123"
GH = "ghp" + "_tok123"


def plasma(*argv):
    """(exit code, output) of `plasma ARGV` in-process."""
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(list(argv))
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 1
    return code, out.getvalue()


def put(root, rel, text):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read(root, rel):
    try:
        with open(os.path.join(root, *rel.split("/")), encoding="utf-8", newline="") as f:
            return f.read()
    except OSError:
        return None


def digest(root, top):
    """{path under root/top: sha256} of every file there."""
    found = {}
    for d, _, files in os.walk(os.path.join(root, top)):
        for n in files:
            p = os.path.join(d, n)
            with open(p, "rb") as f:
                found[os.path.relpath(p, root).replace(os.sep, "/")] = hashlib.sha256(f.read()).hexdigest()
    return found


def registry(servers):
    return json.dumps({"_doc": "toy", "servers": servers}, indent=2) + "\n"


EXA = {"type": "http", "url": "https://mcp.exa.example.com/mcp", "headers": {"x-api-key": "${EXA_API_KEY}"}}
ECHO = {"type": "stdio", "command": "toy-echo", "args": [], "env": {"NODE_ENV": "production"}}


def make_source(name, defuddle="defuddle v1\n"):
    src = os.path.join(TOY, name)
    put(src, "skills/web/defuddle/SKILL.md", defuddle)
    put(src, "skills/web/search/SKILL.md", "search v1\n")
    put(src, "skills/web/search/refs/notes.md", "notes\n")
    put(src, "skills/other/mine/SKILL.md", "other\n")
    put(src, "config/mcp-registry.json", registry({"exa": EXA, "toy-echo": ECHO}))
    put(src, "config/plasma.json", '{"integrations": {}}\n')
    # Red (seen): "profiles is named as left out" failed -- the paths here were config/profiles, config/hooks.json and
    # config/permissions.json, which plasma never writes; a source with its real config/profile-defs, config/projects and config/gateway.json imported with no "left out" line.
    put(src, "config/profile-defs/p.json", "{}\n")
    put(src, "config/projects/app.claude.json", "{}\n")
    put(src, "config/gateway.json", "{}\n")
    put(src, "config/guard/rules.json", "{}\n")
    put(src, "credentials/secrets.json", '{"EXA_API_KEY": "must-never-be-copied"}\n')
    return src


def fresh_stack(name):
    """Points lib at a new empty toy stack and returns its path."""
    stack = os.path.join(HOME, name)
    os.makedirs(os.path.join(stack, "config"))
    lib.STACK = stack
    lib.SETTINGS = os.path.join(stack, "config", "plasma.json")
    return stack


def links_world(src):
    """A group folder, or skills/, that is a link leading out of the source is refused and nothing is written: the files behind it
    would be copied into the stack and pushed. A linked subfolder or file inside a group is skipped.
    Red on 23b4453b: "FAIL a group folder that links outside the source is refused -- (0, 'added: skills/leak/id_rsa ...')" and
    "FAIL ... nothing from behind the link is in the stack -- ['skills/leak/id_rsa']"."""
    outside = os.path.join(TOY, "outside-secrets")
    put(outside, "id_rsa", "PRIVATE-KEY-BODY\n")
    put(outside, "web/SKILL.md", "from behind the skills link\n")
    bad = make_source("src-links")
    try:
        os.symlink(outside, os.path.join(bad, "skills", "leak"), target_is_directory=True)
        os.symlink(outside, os.path.join(bad, "skills", "web", "ext"), target_is_directory=True)
    except (OSError, NotImplementedError) as e:
        print("NOT RUN, NOT ARMED: links_world: this process may not make symbolic links (%s)" % e)
        return
    stack = fresh_stack("plasma-links")
    code, out = plasma("import", bad, "--group", "leak", "--apply")
    check("a group folder that links outside the source is refused", code == 1 and "link" in out, (code, out))
    check("nothing from behind the link is in the stack", digest(stack, "") == {} and "PRIVATE-KEY-BODY" not in json.dumps(digest(stack, "")),
          digest(stack, ""))
    code, out = plasma("import", bad, "--group", "web", "--apply")
    check("a group that holds a linked subfolder still imports (control: the link is the refusal's cause)", code == 0 and
          read(stack, "skills/web/defuddle/SKILL.md") == "defuddle v1\n", (code, out))
    check("a linked subfolder of a group is skipped", sorted(digest(stack, "skills/web")) ==
          ["skills/web/defuddle/SKILL.md", "skills/web/search/SKILL.md", "skills/web/search/refs/notes.md"], digest(stack, ""))
    whole = os.path.join(TOY, "src-skills-link")
    put(whole, "config/mcp-registry.json", registry({}))
    os.symlink(outside, os.path.join(whole, "skills"), target_is_directory=True)
    stack = fresh_stack("plasma-links2")
    code, out = plasma("import", whole, "--group", "web", "--apply")
    check("a skills/ that is a link is refused", code == 1 and "link" in out and digest(stack, "") == {}, (code, out, digest(stack, "")))
    stack = fresh_stack("plasma-links3")
    put(stack, "skills/web/own/SKILL.md", "mine\n")
    os.symlink(outside, os.path.join(stack, "skills", "linked"), target_is_directory=True)
    code, out = plasma("export", "--group", "linked", os.path.join(TOY, "out-links"))
    check("export refuses a group folder that is a link too", code == 1 and not os.path.exists(os.path.join(TOY, "out-links")), (code, out))


def make_dirlink(link, target):
    """A Windows junction on nt (no privilege needed), else a symbolic link; OSError when neither can be made."""
    if os.name == "nt":
        r = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, text=True)
        if r.returncode:
            raise OSError(r.stdout + r.stderr)
    else:
        os.symlink(target, link, target_is_directory=True)


def junction_world():
    """A folder inside a group that is a Windows junction (a symlink elsewhere) is not entered: os.walk and os.path.islink both
    treat a junction as a plain folder, so the files behind it would be copied into the stack and pushed.
    Red on 8bc97dbf: "FAIL a junction inside a group is not followed -- ['a/SKILL.md', 'ext/id_rsa']" (group_files).
    Control: the same group without the junction yields its own file, so the walk is what lists."""
    outside = os.path.join(TOY, "outside-junction")
    put(outside, "id_rsa", "PRIVATE-KEY-BODY\n")
    src = os.path.join(TOY, "src-junction")
    put(src, "skills/web/a/SKILL.md", "a\n")
    link = os.path.join(src, "skills", "web", "ext")
    try:
        make_dirlink(link, outside)
    except (OSError, NotImplementedError) as e:
        print("NOT RUN, NOT ARMED: junction_world: cannot make a junction or a symbolic link (%s)" % e)
        return
    found = sorted(stack_io.group_files(src, "web"))
    check("a junction inside a group is not followed", found == ["a/SKILL.md"], found)
    stack = fresh_stack("plasma-junction")
    code, out = plasma("import", src, "--group", "web", "--apply")
    check("an import of a group with a junction takes the real files only", code == 0 and sorted(digest(stack, "skills/web")) == ["skills/web/a/SKILL.md"] and
          "PRIVATE-KEY-BODY" not in json.dumps(digest(stack, "")), (code, out, digest(stack, "")))


def all_text(root):
    """Every file under root as one string, and every path under it relative to root."""
    out = []
    for d, _, files in os.walk(root):
        for n in files:
            out.append(os.path.relpath(os.path.join(d, n), root))
            with open(os.path.join(d, n), "rb") as f:
                out.append(f.read().decode("utf-8", "replace"))
    return "\n".join(out)


def source_world():
    """imports.json is tracked and pushed, so what it records as the source holds no token and no absolute home path.
    Red on 8bc97dbf: "FAIL a URL with a secret in it is refused (example.test/r?private_token=tok)" (the query token was cloned from and recorded).
    Red on 23b4453b: "FAIL a URL with userinfo is refused -- (1, \\"! plasma import: git clone https://u:tok@example.test/r failed: ...\\")"
    (the token was printed), and "FAIL a local source under HOME is recorded relative to ~ -- ... '<home>/src-home' ...".
    Control: a URL with no userinfo and an scp-like git@host:path pass the check, asked of has_userinfo directly: importing them would run
    a real git clone (DNS, ssh) from the suite.
    Red on 211608a7 (controls still imported): \"FAIL no case of this world ran git clone (no network, no ssh) -- [['git', 'clone', '-q', '--depth', '1', '--', 'https://example.test/r', ...\" (the three controls)."""
    stack = fresh_stack("plasma-source")
    clones, real_run = [], subprocess.run

    def counting_run(cmd, *a, **k):
        if "clone" in cmd:
            clones.append(cmd)
        return real_run(cmd, *a, **k)
    stack_io.subprocess.run = counting_run
    try:
        for url in ("https://u:tok@example.test/r", "https://tok@example.test/r", "ssh://git:tok@example.test/r",
                    "https://example.test/r?private_token=tok", "https://example.test/r?x=1#tok"):
            code, out = plasma("import", url, "--group", "web", "--apply")
            check("a URL with a secret in it is refused (%s)" % url.split("//")[1].split("@")[0], code == 1 and "credential helper" in out and "tok@" not in out and ":tok" not in out and "=tok" not in out and "#tok" not in out,
                  (code, out))
            check("nothing is written after it", all_text(stack).count("tok@") == 0 and not os.path.exists(os.path.join(stack, "config", "imports.json")), all_text(stack))
        for url in ("https://example.test/r", "git@example.test:o/r.git", "ssh://git@example.test/r"):
            check("a URL without a secret is not refused for userinfo (%s)" % url, stack_io.URL.match(url) and not stack_io.has_userinfo(url), url)
        check("no case of this world ran git clone (no network, no ssh)", not clones, clones)
    finally:  # DTC-383 U6: a failed check or a raise must not leave subprocess.run patched for the cases after
        stack_io.subprocess.run = real_run

    home_src = os.path.join(HOME, "src-home")
    put(home_src, "skills/web/a/SKILL.md", "a\n")
    code, out = plasma("import", home_src, "--group", "web", "--apply")
    text = read(stack, "config/imports.json") or ""
    check("a local source under HOME is recorded relative to ~", code == 0 and '"~/src-home"' in text, (code, out, text))
    check("no absolute home path is in any file of the stack", HOME not in all_text(stack) and HOME.replace("\\", "/") not in all_text(stack), HOME)
    code, out = plasma("import", home_src, "--group", "web", "--apply")
    check("the relative record is what a second import finds (it asks for --update)", code == 1 and "--update" in out, (code, out))

    far = os.path.join(TOY, "src-far")
    put(far, "skills/web/b/SKILL.md", "b\n")
    stack = fresh_stack("plasma-source2")
    code, out = plasma("import", far, "--group", "web", "--apply")
    text = read(stack, "config/imports.json") or ""
    check("a local source outside HOME is recorded by name and a short hash, no path", code == 0 and re.search(r'"src-far@[0-9a-f]{8}"', text) and TOY not in text.replace("\\\\", "\\"), (code, text))
    # Red on ef2914d6: "FAIL two local sources of the same folder name keep two records -- 1 ..." (imports.json keyed both by "src-far").
    for parent in ("one", "two"):
        put(TOY, parent + "/same/skills/web/x/SKILL.md", parent + "\n")
    stack = fresh_stack("plasma-source3")
    codes = [plasma("import", os.path.join(TOY, parent, "same"), "--group", "web", "--apply")[0] for parent in ("one", "two")]
    records = json.loads(read(stack, "config/imports.json") or "{}").get("imports", {})
    check("two local sources of the same folder name keep two records", codes == [0, 0] and len(records) == 2, (codes, sorted(records)))
    # DTC-383 U4: a link to a folder and the folder are one source (lib.portable already names the real path).
    # Red on 87ba498a: "FAIL a link to a source and the source get one label -- ('src-real@<hash>', 'src-link@<hash>')" (hash of abspath).
    real = os.path.join(TOY, "src-real")
    put(real, "skills/web/x/SKILL.md", "x\n")
    link = os.path.join(TOY, "src-link")
    try:
        make_dirlink(link, real)
    except (OSError, NotImplementedError) as e:
        print("NOT RUN, NOT ARMED: source_world: a link to a source: cannot make a junction or a symbolic link (%s)" % e)
        return
    labels = (stack_io.local_label(real), stack_io.local_label(link))
    check("a link to a source and the source get one label", labels[0] == labels[1] and re.fullmatch(r"src-real@[0-9a-f]{8}", labels[0]), labels)
    check("control: two different folders get two labels", stack_io.local_label(real) != stack_io.local_label(far), (real, far))


def secrets_world():
    """A literal secret in a server's args (after a secret-looking flag, or as key=value) or in its url query is refused, with its field,
    on import and on export; `${VAR}` values and harmless args and parameters pass.
    Red on 23b4453b: "FAIL args after a secret flag is refused -- (0, 'added: servers.leaky')" (each of the four refused cases).
    Red on 8bc97dbf: "FAIL header word is refused on import, naming servers.leaky.args[1] -- (0, 'added: servers.leaky ...')" (the header
    forms and a user on a web url: a token is often the user).
    Red on baefb931: "FAIL a no- flag is taken (control) -- (1, '! plasma import: servers.fine.args[1] holds a literal secret ...')" (a flag
    that looks secret followed by a word that is a path, a number, or a flag meant to switch it off).
    DTC-383, red on 0048b572 (19 cases, each also red on export and on "writes nothing"; 59 FAIL lines in all):
    "FAIL args userinfo url is refused on import, naming servers.leaky.args[1] -- (0, 'added: servers.leaky')", the same for "--url form",
    "--url word", "args wss user", "args sig query", "args fragment", "url fragment" (servers.leaky.url#access_token), "url ws user",
    "url sig", "url X-Amz-Signature", "Cookie word", "Set-Cookie=", "Cookie header", "numeric password" (--password 123456), "numeric password=",
    "path-like password" (--password /s3cret), "numeric pin", "numeric secret", "a -port flag with a word" (--token-port abcdef).
    Controls that pass before and after: a plain url in args, a ${VAR} url, --design x, --assign x, a design/assign query, --port 8080,
    --token-port 8080. One control is red before on purpose: "FAIL a url after a secret-looking flag is taken (control) -- (1, '! plasma import:
    servers.fine.args[1] holds a literal secret ...')" (--auth-url https://...: a URL's own secrets are the url check's)."""
    stdio = lambda args: {"type": "stdio", "command": "x", "args": args}
    LEAKS = (SK, "123456", "/s3cret", "abcdef", GH, "pw123", "ab://cd", "x://y")  # no refusal message may print any of them
    bad = {"flag": (stdio(["--api-key", SK]), "servers.leaky.args[1]"),
           "flag=": (stdio([f"--api-key={SK}"]), "servers.leaky.args[0]"),
           "key=": (stdio(["-y", "pkg", f"apiKey={SK}"]), "servers.leaky.args[2]"),
           "url query": ({"type": "http", "url": f"https://h.example.test/mcp?page=2&apiKey={SK}"}, "servers.leaky.url?apiKey"),
           "url password": ({"type": "http", "url": f"https://user:{SK}@h.example.test/mcp"}, "servers.leaky.url"),
           "header word": (stdio(["--header", f"Authorization: Bearer {SK}"]), "servers.leaky.args[1]"),
           "header=": (stdio([f"--header=Authorization:Bearer {SK}"]), "servers.leaky.args[0]"),
           "-H word": (stdio(["-H", f"X-Api-Key: {SK}"]), "servers.leaky.args[1]"),
           "url user": ({"type": "http", "url": f"https://{SK}@h.example.test/mcp"}, "servers.leaky.url"),
           # DTC-383: the url checks run on every args word that is, or holds after `=`, a URL; the url also reads a fragment, a user on ws/wss, sig
           "args userinfo url": (stdio(["mcp-remote", f"https://user:{SK}@h.example.test/sse"]), "servers.leaky.args[1]"),
           "--url form": (stdio([f"--url=https://user:{SK}@h.example.test/sse"]), "servers.leaky.args[0]"),
           "--url word": (stdio(["--url", f"https://user:{SK}@h.example.test/sse"]), "servers.leaky.args[1]"),
           "args wss user": (stdio([f"wss://{SK}@h.example.test/ws"]), "servers.leaky.args[0]"),
           "args sig query": (stdio([f"https://h.example.test/sse?sig={SK}"]), "servers.leaky.args[0]"),
           "args fragment": (stdio([f"--url=https://h.example.test/sse#access_token={SK}"]), "servers.leaky.args[0]"),
           "url fragment": ({"type": "http", "url": f"https://h.example.test/mcp#access_token={SK}"}, "servers.leaky.url#access_token"),
           "url ws user": ({"type": "http", "url": f"ws://{SK}@h.example.test/ws"}, "servers.leaky.url"),
           "url sig": ({"type": "http", "url": f"https://h.example.test/mcp?sig={SK}"}, "servers.leaky.url?sig"),
           "url X-Amz-Signature": ({"type": "http", "url": f"https://h.example.test/mcp?X-Amz-Signature={SK}"}, "servers.leaky.url?X-Amz-Signature"),
           "Cookie word": (stdio(["--header", f"Cookie: session={SK}"]), "servers.leaky.args[1]"),
           "Set-Cookie=": (stdio([f"--header=Set-Cookie: session={SK}"]), "servers.leaky.args[0]"),
           "Cookie header": ({"type": "http", "url": "https://h.example.test/mcp", "headers": {"Cookie": f"session={SK}"}}, "servers.leaky.headers.Cookie"),
           # DTC-383: the number and path exemptions are for flags that are not a password, a secret or a pin; -port is exempt for a digit value only
           "numeric password": (stdio(["--password", "123456"]), "servers.leaky.args[1]"),
           "numeric password=": (stdio(["--password=123456"]), "servers.leaky.args[0]"),
           "path-like password": (stdio(["--password", "/s3cret"]), "servers.leaky.args[1]"),
           "numeric pin": (stdio(["--pin", "123456"]), "servers.leaky.args[1]"),
           "numeric secret": (stdio(["--client-secret", "123456"]), "servers.leaky.args[1]"),
           "a -port flag with a word": (stdio(["--token-port", "abcdef"]), "servers.leaky.args[1]"),
           # review round 1, S1: a user on git+https:// is a token like one on https://
           "git+https user": (stdio(["--from", f"git+https://{GH}@h.example.test/o/r", "srv"]), "servers.leaky.args[1]"),
           # review round 1, S2: an env or header value is read as a URL whatever its key is called
           "env url password": ({"type": "stdio", "command": "x", "env": {"DATABASE_URL": "postgresql://u:pw123@h.example.test/db"}}, "servers.leaky.env.DATABASE_URL"),
           "header url query": ({"type": "http", "url": "https://h.example.test/mcp", "headers": {"X-Callback": f"https://h.example.test/cb?token={SK}"}}, "servers.leaky.headers.X-Callback"),
           # review round 1, S3: a URL somewhere in a word does not excuse the rest of the word; a password flag's value is a value even when it looks like a URL
           "key= then a url": (stdio([f"token={SK},https://h.example.test"]), "servers.leaky.args[0]"),
           "flag= json with a url": (stdio(['--api-key={"key":"%s","base":"https://h.example.test"}' % SK]), "servers.leaky.args[0]"),
           "password= url-like": (stdio(["--password=ab://cd"]), "servers.leaky.args[0]"),
           "password url-like word": (stdio(["--password", "x://y"]), "servers.leaky.args[1]"),
           # a reference beside a value written out does not excuse it. Red before, the same for each of the six: "FAIL Cookie header beside a ref
           # is refused on import, naming servers.leaky.headers.Cookie -- (0, 'added: servers.leaky ...')"
           "Cookie header beside a ref": ({"type": "http", "url": "https://h.example.test/mcp", "headers": {"Cookie": "session=%s; csrf=${CSRF}" % SK}}, "servers.leaky.headers.Cookie"),
           "Bearer beside a ref": ({"type": "http", "url": "https://h.example.test/mcp", "headers": {"Authorization": "Bearer %s${T}" % SK}}, "servers.leaky.headers.Authorization"),
           "env beside a ref": ({"type": "stdio", "command": "x", "env": {"API_KEYS": "${A},%s" % SK}}, "servers.leaky.env.API_KEYS"),
           "header word beside a ref": (stdio(["-H", "Cookie: csrf=${CSRF}; session=%s" % SK]), "servers.leaky.args[1]"),
           "flag beside a ref": (stdio(["--api-key", "%s${T}" % SK]), "servers.leaky.args[1]"),
           # Red before, on import: "(0, 'added: servers.leaky ...')" for each of the three
           "env passphrase": ({"type": "stdio", "command": "x", "env": {"SSH_PASSPHRASE": SK}}, "servers.leaky.env.SSH_PASSPHRASE"),
           "env pat": ({"type": "stdio", "command": "x", "env": {"TOY_PAT": SK}}, "servers.leaky.env.TOY_PAT"),
           "env pwd": ({"type": "stdio", "command": "x", "env": {"DB_PWD": SK}}, "servers.leaky.env.DB_PWD"),
           "url query beside a ref": ({"type": "http", "url": "https://h.example.test/mcp?apiKey=%s${T}" % SK}, "servers.leaky.url?apiKey")}
    good = {"${VAR} after a flag": stdio(["--api-key", "${EXA_API_KEY}"]), "${VAR} in key=": stdio(["token=${T}"]),
            "plain args": stdio(["-y", "@scope/pkg", "--port", "3000"]), "${VAR} in the query": {"type": "http", "url": "https://h.example.test/mcp?apiKey=${EXA_API_KEY}"},
            "plain query": {"type": "http", "url": "https://h.example.test/mcp?page=2"},
            "${VAR} in a header word": stdio(["--header", "Authorization: Bearer ${EXA_API_KEY}"]),
            "${VAR} in header=": stdio(["--header=Authorization:Bearer ${EXA_API_KEY}"]),
            "${VAR} as the url user": {"type": "http", "url": "https://${EXA_API_KEY}@h.example.test/mcp"},
            "a non-secret header": stdio(["--header", "Content-Type: application/json"]),
            "a no- flag": stdio(["--no-auth", "serve"]), "a -file flag": stdio(["--key-file", "/etc/x.pem"]),
            "a -file flag=": stdio(["--key-file=./k.pem"]), "a -port flag": stdio(["--oauth-port", "3334"]),
            "a path value": stdio(["--token-cache", "~/cache"]), "a number value": stdio(["--auth-timeout", "30"]),
            # DTC-383 controls: the wider url reading must not refuse these
            "a plain url in args": stdio(["mcp-remote", "https://h.example.test/sse"]),
            "a plain --url form": stdio(["--url=https://h.example.test/sse"]),
            "a ${VAR} url in args": stdio(["mcp-remote", "https://${U}:${T}@h.example.test/sse"]),
            "a ${VAR} --url query": stdio(["--url=https://h.example.test/sse?apiKey=${K}"]),
            "an ssh user in args": stdio(["ssh://git@h.example.test/r"]),
            "a ${VAR} ws user": {"type": "http", "url": "wss://${T}@h.example.test/ws"},
            "a fragment anchor": {"type": "http", "url": "https://h.example.test/mcp#section"},
            "a ${VAR} in the fragment": {"type": "http", "url": "https://h.example.test/mcp#access_token=${T}"},
            "a design and assign query": {"type": "http", "url": "https://h.example.test/mcp?design=1&assign=2"},
            "--design x": stdio(["--design", "x"]), "--assign x": stdio(["--assign", "x"]),
            "--port 8080": stdio(["--port", "8080"]), "--token-port 8080": stdio(["--token-port", "8080"]),
            "a ${VAR} password": stdio(["--password", "${P}"]), "a password file": stdio(["--password-file", "/etc/p"]),
            "a url after a secret-looking flag": stdio(["--auth-url", "https://h.example.test/auth"]),
            "a git+ssh user": stdio(["--from", "git+ssh://git@h.example.test/o/r", "srv"]),
            "an env plain url": {"type": "stdio", "command": "x", "env": {"API_BASE": "https://h.example.test/v1"}},
            "an env ${VAR} url": {"type": "stdio", "command": "x", "env": {"DATABASE_URL": "postgresql://u:${DB_PW}@h.example.test/db"}},
            "a url with key in its path": stdio(["https://h.example.test/key/x?a=b"]),
            "a url after a secret-looking flag=": stdio(["--auth-url=https://h.example.test/auth"]),
            # review round 1, S4: refused by the first DTC-383 commit, accepted at 0048b572
            "a -dir flag": stdio(["--secrets-dir", "/run/secrets"]), "a pin-version flag": stdio(["--pin-version", "3"]),
            "a pin-memory flag": stdio(["--pin-memory", "true"]), "a -domain flag": stdio(["--cookie-domain", "example.test"]),
            "a -jar flag": stdio(["--cookie-jar", "cookies.txt"]), "a -id flag": stdio(["--secret-id", "123"]),
            "a Referer header word": stdio(["--header", "Referer: https://h.example.test/"]),
            # nothing written out but the names, the scheme and the marks around the references
            "headers of refs": {"type": "http", "url": "https://h.example.test/mcp", "headers": {
                "Cookie": "session=${A}; csrf=${B}", "Authorization": "Bearer ${T}", "X-Auth": 'Token token="${T}"', "X-Auth-Basic": "basic ${U}:${P}"}},
            # Red before: "FAIL other schemes of refs is taken (control) -- (1, '! plasma import: servers.fine.headers.Authorization holds a literal secret"
            "other schemes of refs": {"type": "http", "url": "https://h.example.test/mcp", "headers": {
                "Authorization": "ApiKey ${T}", "X-Auth": "Key ${T}", "X-Auth-Two": "Api-Key ${T}", "X-Auth-Bot": "Bot ${T}"}},
            "a word that holds pat": {"type": "stdio", "command": "x", "env": {"PATH_PATTERN": "src"}},
            "a header word of refs": stdio(["-H", "Cookie: session=${A}; csrf=${B}"]),
            "a path from a ref": stdio(["--token-cache", "${HOME}/cache"])}
    for label, (definition, field) in bad.items():
        src = os.path.join(TOY, "src-secret-" + label.replace(" ", "").replace("=", "eq"))
        put(src, "config/mcp-registry.json", registry({"leaky": definition}))
        stack = fresh_stack("plasma-secret-" + label.replace(" ", "").replace("=", "eq"))
        code, out = plasma("import", src, "--server", "leaky", "--apply")
        check("%s is refused on import, naming %s" % (label, field), code == 1 and field in out and "literal secret" in out and not any(v in out for v in LEAKS), (code, out))
        check("%s: the refused import writes nothing" % label, digest(stack, "") == {}, digest(stack, ""))
        put(stack, "config/mcp-registry.json", registry({"leaky": definition}))
        code, out = plasma("export", "--server", "leaky", os.path.join(TOY, "out-secret-" + label.replace(" ", "").replace("=", "eq")))
        check("%s is refused on export, naming %s" % (label, field), code == 1 and field in out and not any(v in out for v in LEAKS), (code, out))
    for label, definition in good.items():
        src = os.path.join(TOY, "src-ok-" + label.replace(" ", "").replace("=", "eq").replace("$", "").replace("{", "").replace("}", ""))
        put(src, "config/mcp-registry.json", registry({"fine": definition}))
        stack = fresh_stack("plasma-secret-ok-" + os.path.basename(src))
        code, out = plasma("import", src, "--server", "fine", "--apply")
        check("%s is taken (control)" % label, code == 0 and json.loads(read(stack, "config/mcp-registry.json") or "{}").get("servers", {}).get("fine") == definition, (code, out))


def no_literal_world():
    """No token-shaped literal sits in this file: SK and GH are built at run time (see their comment).
    Red on d3602fc7 (29 literals in the file, 27 of one token form and 2 of the other): "FAIL no secret-shaped literal sits in this file --
    [... 29 matches]". Negative control: the same scan on a line that holds one of each finds both."""
    scan = lambda text: re.findall(r"sk-" + r"live-|ghp" + r"_", text)
    check("the scan finds a literal (control)", len(scan('x = "sk-' + 'live-1"; y = "ghp' + '_t"')) == 2, scan('x = "sk-' + 'live-1"; y = "ghp' + '_t"'))
    found = scan(read(os.path.dirname(os.path.realpath(__file__)), os.path.basename(__file__)))
    check("no secret-shaped literal sits in this file", not found, found)


def main():
    src = make_source("src-a")
    stack = fresh_stack("main")
    put(stack, "config/mcp-registry.json", registry({"mine": ECHO}))
    put(stack, "skills/mine/own/SKILL.md", "mine\n")

    # 1. the import: group and server in, the rest left out, the record kept
    code, out = plasma("import", src, "--group", "web", "--server", "exa", "--apply")
    check("import exits 0", code == 0, (code, out))
    check("group copied byte for byte", digest(src, "skills/web") == digest(stack, "skills/web"), (digest(src, "skills/web"), digest(stack, "skills/web")))
    check("the other group is not taken", not os.path.exists(os.path.join(stack, "skills", "other")), out)
    reg = json.loads(read(stack, "config/mcp-registry.json") or "{}").get("servers", {})
    check("server exa taken with its ${VAR} intact", reg.get("exa") == EXA, reg)
    check("the person's own server stays and an unasked one is not taken", "mine" in reg and "toy-echo" not in reg, sorted(reg))
    for left in ("profiles", "projects", "hooks", "credentials"):
        check("%s is named as left out" % left, left in out and "left out" in out, out)
    check("profiles, hooks, permissions, secrets are not copied",
          not any(os.path.exists(os.path.join(stack, p)) for p in ("config/profile-defs", "config/projects", "config/gateway.json", "config/guard", "credentials")) and
          "must-never-be-copied" not in json.dumps(digest(stack, "")), digest(stack, ""))
    check("config/plasma.json of the source is not copied", read(stack, "config/plasma.json") is None)
    rec = json.loads(read(stack, "config/imports.json") or "null")
    text = json.dumps(rec)
    check("imports.json records the source by name and short hash (it lies outside HOME)", ('"%s@' % os.path.basename(src)) in text and TOY.replace("\\", "\\\\") not in text, text)
    sha = hashlib.sha256(b"defuddle v1\n").hexdigest()
    check("imports.json records a sha256 per file", sha in text and hashlib.sha256(b"notes\n").hexdigest() in text, text)
    check("imports.json records the commit field", "commit" in text, text)
    again_code, again = plasma("import", src, "--group", "web", "--apply")
    check("a second plain import of the same group points at --update", again_code != 0 and "--update" in again, (again_code, again))

    # 1b. without --apply nothing is written and the plan is printed
    # Red (seen): "a dry-run import writes nothing" failed, the stack held skills/web and config/imports.json after `plasma import SRC --group web`.
    dry = fresh_stack("plasma-dry")
    keep = os.path.join(HOME, "main")
    code, out = plasma("import", src, "--group", "web", "--server", "exa")
    check("a dry-run import writes nothing and names the plan", code == 0 and "would added: skills/web/defuddle/SKILL.md" in out and "--apply" in out and
          not os.path.exists(os.path.join(dry, "skills")) and not os.path.exists(os.path.join(dry, "config", "imports.json")) and
          not os.path.exists(os.path.join(dry, "config", "mcp-registry.json")), (code, out, digest(dry, "")))
    lib.STACK, lib.SETTINGS = keep, os.path.join(keep, "config", "plasma.json")  # back to the stack of the cases below

    # 2. --update: upstream changes move, a file the person edited stays and is named
    put(stack, "skills/web/defuddle/SKILL.md", "defuddle edited by me\n")
    put(src, "skills/web/defuddle/SKILL.md", "defuddle v2\n")
    put(src, "skills/web/search/SKILL.md", "search v2\n")
    code, out = plasma("import", src, "--group", "web", "--update", "--apply")
    check("update exits 0", code == 0, (code, out))
    check("an edited file survives --update", read(stack, "skills/web/defuddle/SKILL.md") == "defuddle edited by me\n",
          "the edited skills/web/defuddle/SKILL.md was overwritten: %r" % read(stack, "skills/web/defuddle/SKILL.md"))
    check("the kept file is named", "skills/web/defuddle/SKILL.md" in out and "kept" in out, out)
    check("an unedited file takes the upstream change", read(stack, "skills/web/search/SKILL.md") == "search v2\n",
          read(stack, "skills/web/search/SKILL.md"))
    check("the record follows the taken file only",
          hashlib.sha256(b"search v2\n").hexdigest() in (read(stack, "config/imports.json") or "") and
          hashlib.sha256(b"defuddle v2\n").hexdigest() not in (read(stack, "config/imports.json") or ""))
    put(src, "config/mcp-registry.json", registry({"exa": dict(EXA, url="https://mcp.exa.example.com/v2"), "toy-echo": ECHO}))
    code, out = plasma("import", src, "--server", "exa", "--update", "--apply")
    check("an unedited server moves on --update", json.loads(read(stack, "config/mcp-registry.json"))["servers"].get("exa", {}).get("url", "").endswith("/v2"), out)

    # 3. a literal secret is refused with its field, and nothing is written
    bad = make_source("src-bad")
    put(bad, "config/mcp-registry.json", registry({"leaky": {"type": "stdio", "command": "x", "env": {"LEAK_API_KEY": SK}}}))
    stack2 = fresh_stack("plasma2")
    code, out = plasma("import", bad, "--group", "web", "--server", "leaky", "--apply")
    check("a literal secret is refused", code != 0 and "servers.leaky.env.LEAK_API_KEY" in out, (code, out))
    check("a refused import writes nothing", not os.path.exists(os.path.join(stack2, "skills")) and
          not os.path.exists(os.path.join(stack2, "config", "imports.json")), digest(stack2, ""))
    put(stack2, "config/mcp-registry.json", read(bad, "config/mcp-registry.json"))
    code, out = plasma("export", "--server", "leaky", os.path.join(TOY, "out-bad"))
    check("export refuses a literal secret with its field", code != 0 and "servers.leaky.env.LEAK_API_KEY" in out and
          not os.path.exists(os.path.join(TOY, "out-bad")), (code, out))

    # 4. export then import takes back identically
    stack3 = fresh_stack("plasma3")
    put(stack3, "config/mcp-registry.json", registry({"exa": EXA, "toy-echo": ECHO}))
    for rel in digest(src, "skills/web"):
        put(stack3, rel, read(src, rel))
    out_dir = os.path.join(TOY, "exported")
    code, out = plasma("export", "--group", "web", "--server", "exa", out_dir)
    check("export exits 0", code == 0, (code, out))
    check("export holds the group and only the asked server", digest(out_dir, "skills/web") == digest(stack3, "skills/web") and
          list(json.loads(read(out_dir, "config/mcp-registry.json") or "{}").get("servers", {})) == ["exa"], (digest(out_dir, ""), out))
    stack4 = fresh_stack("plasma4")
    code, out = plasma("import", out_dir, "--group", "web", "--server", "exa", "--apply")
    check("the export imports back", code == 0, (code, out))
    check("round trip is identical", digest(stack4, "skills/web") == digest(stack3, "skills/web") and
          json.loads(read(stack4, "config/mcp-registry.json"))["servers"].get("exa") == EXA, digest(stack4, ""))
    code, out = plasma("export", "--group", "web", out_dir)
    check("export into a folder that holds files is refused", code != 0, (code, out))

    # 5. a git URL source records its commit
    repo = make_source("src-git")
    sandbox.git(repo, "init", "-q")
    sandbox.git(repo, "add", "-A")
    sandbox.git(repo, "commit", "-q", "-m", "toy")
    head = sandbox.git(repo, "rev-parse", "HEAD").strip()
    stack5 = fresh_stack("plasma5")
    url = "file://" + repo.replace(os.sep, "/") if not repo.startswith("/") else "file://" + repo
    clones, saved = os.path.join(TOY, "clones"), tempfile.tempdir
    os.makedirs(clones)
    tempfile.tempdir = clones
    try:
        code, out = plasma("import", url, "--group", "web", "--apply")
    finally:
        tempfile.tempdir = saved
    # Red on Windows, where git's read-only objects kept it: "FAIL the clone is removed from the temp folder -- ['plasma-import-...']".
    check("the clone is removed from the temp folder", os.listdir(clones) == [], os.listdir(clones))
    check("a git URL imports", code == 0 and read(stack5, "skills/web/search/SKILL.md") == "search v1\n", (code, out))
    check("the commit is recorded", head in (read(stack5, "config/imports.json") or ""), read(stack5, "config/imports.json"))

    # 5b. a checkout lib.may_write refuses (a linked worktree, a copy) writes nothing: the stack is the person's real <stack>
    # Red (seen): "a refused checkout imports nothing" failed with exit 0 and "added: skills/web/defuddle/SKILL.md" printed.
    stack6 = fresh_stack("plasma6")
    lib.may_write = lambda: (False, "plasma: toy is a linked worktree -- nothing written")
    try:
        code, out = plasma("import", src, "--group", "web", "--server", "exa", "--apply")
    finally:
        lib.may_write = lambda: (True, "")
    check("a refused checkout imports nothing", code != 0 and "nothing written" in out and
          not os.path.exists(os.path.join(stack6, "skills")) and not os.path.exists(os.path.join(stack6, "config", "imports.json")),
          (code, out, digest(stack6, "")))

    # 6. wrong asks fail and name what was asked
    code, out = plasma("import", src, "--group", "nope")
    check("an unknown group is refused by name", code != 0 and "nope" in out, (code, out))
    code, out = plasma("import", src, "--group", "../escape")
    check("a group that climbs out is refused", code != 0, (code, out))
    code, out = plasma("import", src)
    check("import with neither group nor server asks for one", code != 0, (code, out))

    links_world(src)
    junction_world()
    source_world()
    secrets_world()
    no_literal_world()

    sandbox.cleanup(failed=bool(failures))


if __name__ == "__main__":
    main()
    for f in failures:
        print("FAIL", f)
    print("%s: %d checks, %d failures" % ("FAIL" if failures else "ok", looked[0], len(failures)))
    sys.exit(1 if failures else 0)
