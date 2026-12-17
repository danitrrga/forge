"""The Linear client: the factory's and the sessions' only way to read and write issues.

copied-from: marshal-factory lib/linear.ts @999ad20, adapted (comment_id, the retry loop, the way a Linear error
answer becomes `conflict` or `not_found`, and "a replayed create converges"; the methods and the rules are fwx's own)

A Client is fixed to one Linear project and to the label names of one configuration. It sends one GraphQL POST
per call with the key as the bare `authorization` header, three attempts with backoff and jitter on a network
error, a 5xx or a 429, 15 s each. Every write converges when replayed (a reset can arrive after Linear applied it):
Linear stores a create under the id we pass, so the retry gets `conflict`, and `conflict` means "already there",
never an error and never an edit.

What it will do, and what it refuses (LinearError with a code):
  - touch only issues of its own project (`forbidden`), reading included; a project that has no issue is `not_found`;
  - add only the labels of data/linear/labels.tsv, `factory` included, the tags of the catalogue it was given (`tags`) and
    one severity (`sev:low` .. `sev:critical`), and remove only those labels.tsv marks removable: never `factory`, `review`,
    a catalogue tag, a severity or a label that is not ours, because the owner, a rule of the owner or a merged PR set those;
  - keep one severity per issue, and only raise it: a higher `sev:` replaces the lower one in one update (Linear refuses a
    second label of the Severity group; seen live, 12.3 T1), a lower or equal one is kept out, never put in its place;
  - only create comments, never edit or delete one; create an issue only with a non-empty Context and Expected;
  - add one phase label per issue (`phase:v2-14`, a child of the Phase group, or `phase:to-place`): a new one replaces the old in
    the same update, in any direction; the name must be a phase folder of the project (`phases`, which the command reads from
    .fwx/milestones), `to-place` always passes; a phase label Linear lacks is made on demand, with its group;
  - create a label only in sync_labels (the Severity and Phase groups, then plain tags, then the `sev:` and `phase:` children,
    in the project's team), never edit or delete one; anywhere else (a phase label aside) a missing label is
    `missing_label`, naming it;
  - send the key only to api.linear.app, or to 127.0.0.1 (a fake server in a test), and never follow a redirect.
Label names in and out are the neutral ones of this repository; `cfg` (config.load) maps them to the user's Linear
through config.label_to_linear and label_from_linear.

A list that does not fit the one page asked for is said on `warn` (stderr by default), never returned as if whole.
Imports only the standard library.
"""
import hashlib
import http.client
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from fwx import config
from fwx.core import tags as catalogue

ENDPOINT = "https://api.linear.app/graphql"
TIMEOUT = 15
ATTEMPTS = 3
BACKOFF = 0.25  # seconds; doubled each attempt and multiplied by 0.5..1.5
PAGE = 100
MARK = "<!-- fwx:"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
DATA = os.path.join(ROOT, "data", "linear")
WAITING = ("needs-owner", "factory-review", "factory-failed")
GROUP = "Severity"  # the one Linear label group: its children are the `sev:` labels
SEV = "sev:"
PHASE_GROUP = "Phase"  # the second label group: its children are the `phase:<milestone>-<NN>` labels
TO_PLACE = "phase:to-place"
FIELDS = ("context", "reproduce", "expected", "out_of_scope", "evidence", "origin")
REQUIRED = ("context", "expected")
IDENT = re.compile(r"[A-Za-z][A-Za-z0-9]*-[0-9]+\Z")
KIND = re.compile(r"[a-z][a-z0-9-]*\Z")
NAME = re.compile(r"[a-z][a-z0-9-]*\Z")
# Linear words a deleted entity, or one the key can no longer see, only in the message.
NOT_FOUND = re.compile(r"(Could not find referenced|Entity not found)")

ISSUE_FIELDS = ("identifier title description updatedAt state { name type } labels { nodes { name } } "
                "project { name } assignee { name email } url")
Q_PROJECT = ("query($name: String!) { projects(filter: { name: { eq: $name } }) "
             "{ nodes { id name teams { nodes { id key } } } } }")
Q_TEAM = "query($key: String!) { teams(filter: { key: { eq: $key } }) { nodes { id key } } }"
M_PROJECT = ("mutation($input: ProjectCreateInput!) { projectCreate(input: $input) { success project { id name } } }")
Q_REF = "query($id: String!) { issue(id: $id) { id identifier project { name } labels { nodes { name } } } }"
Q_LIST = ("query($project: String!, $labels: [String!]) { issues(first: %d, filter: { "
          "project: { name: { eq: $project } }, labels: { some: { name: { in: $labels } } } }) { "
          "nodes { %s } pageInfo { hasNextPage } } }" % (PAGE, ISSUE_FIELDS))
CLOSED = ("completed", "canceled", "duplicate")  # the state types of an issue that is no longer open
Q_OPEN = ("query($project: String!, $closed: [String!]) { issues(first: %d, filter: { "
          "project: { name: { eq: $project } }, state: { type: { nin: $closed } } }) { "
          "nodes { %s } pageInfo { hasNextPage } } }" % (PAGE, ISSUE_FIELDS))
Q_ISSUE = ("query($id: String!) { issue(id: $id) { %s comments(first: %d) { nodes { body createdAt user { name } } "
           "pageInfo { hasNextPage } } } }" % (ISSUE_FIELDS, PAGE))
Q_LABEL = ("query($name: String!, $team: ID!) { issueLabels(first: 50, filter: { name: { eqIgnoreCase: $name }, "
           "or: [{ team: { id: { eq: $team } } }, { team: { null: true } }] }) "
           "{ nodes { id name isGroup parent { id } team { id } } pageInfo { hasNextPage } } }")
Q_BY_ID = "query($id: String!) { issue(id: $id) { identifier url } }"
M_COMMENT = "mutation($input: CommentCreateInput!) { commentCreate(input: $input) { success } }"
M_UPDATE = "mutation($id: String!, $input: IssueUpdateInput!) { issueUpdate(id: $id, input: $input) { success } }"
M_CREATE = "mutation($input: IssueCreateInput!) { issueCreate(input: $input) { issue { id identifier url } } }"
M_LABEL = "mutation($input: IssueLabelCreateInput!) { issueLabelCreate(input: $input) { issueLabel { id } } }"
Q_CLOSE = "query($id: String!) { issue(id: $id) { id identifier project { name } state { name type } team { id } } }"
Q_STATES = ("query($team: ID!, $type: String!) { workflowStates(first: 50, filter: { team: { id: { eq: $team } }, "
            "type: { eq: $type } }) { nodes { id name type position } } }")
M_RELATE = "mutation($input: IssueRelationCreateInput!) { issueRelationCreate(input: $input) { success } }"


class LinearError(Exception):
    """Linear refused, could not be reached, or the client refused to ask. `code`: conflict, not_found, network,
    forbidden, missing_label, no_template, usage, shape, unauthorized, or the code Linear sent (None when it sent none)."""

    def __init__(self, message, code=None):
        Exception.__init__(self, message)
        self.code = code


def comment_id(*parts):
    """A UUID v4 derived from a hash of `parts`: Linear stores a create under the id we pass, so a replay conflicts
    instead of duplicating."""
    hex_ = hashlib.sha256(("fwx\n" + "\n".join(parts)).encode("utf-8")).hexdigest()
    variant = "%x" % ((int(hex_[16], 16) & 0x3) | 0x8)
    return "%s-%s-4%s-%s%s-%s" % (hex_[:8], hex_[8:12], hex_[13:16], variant, hex_[17:20], hex_[20:32])


def label_table():
    """{name: {set_by, meaning, removable}} from data/linear/labels.tsv, the labels this client may add and, when
    `removable`, remove."""
    path = os.path.join(DATA, "labels.tsv")
    with open(path, encoding="utf-8") as f:
        rows = [l.rstrip("\n").split("\t") for l in f if l.strip()][1:]
    table = {}
    for r in rows:
        if len(r) != 4 or r[3] not in ("yes", "no"):
            raise LinearError("%s: bad row %r (want name, set_by, meaning, yes|no)" % (path, r), "usage")
        table[r[0]] = {"set_by": r[1], "meaning": r[2], "removable": r[3] == "yes"}
    if not table:
        raise LinearError("%s has no labels" % path, "usage")
    return table


def severity(name):
    """The rank of a `sev:` label (0 low .. 3 critical), or None for any other name."""
    low = name.lower()  # Linear and GitHub fold the case of a label's name
    if low.startswith(SEV) and low[len(SEV):] in catalogue.SEVERITIES:
        return catalogue.rank(low[len(SEV):])
    return None


def phase_label(text):
    """The neutral phase label of `v2/14`, `phase:v2-14` or `to-place`; LinearError (usage) for anything else. The name
    is only well formed here: whether the project has that phase is the Client's check."""
    if isinstance(text, str):
        name = text if text.startswith("phase:") else (TO_PLACE if text == "to-place" else "phase:" + text.replace("/", "-", 1))
        if catalogue.is_phase(name):
            if name != TO_PLACE:  # folders are NN-slug: `v1/8` and `v1/08` both name folder 08
                head, _, number = name.partition("-")
                first, dot, rest = number.partition(".")
                name = "%s-%s%s%s" % (head, first.zfill(2), dot, rest)
            return name
    raise LinearError("phase %r: write it as v2/14 (milestone and phase number) or to-place" % (text,), "usage")


def _group_of(name):
    """The label group a neutral name lives in (`Severity`, `Phase`), or None for a plain label."""
    return GROUP if severity(name) is not None else PHASE_GROUP if catalogue.is_phase(name) else None


def _template(name):
    if not isinstance(name, str) or not NAME.match(name):
        raise LinearError("template %r: a template is a name such as 'general'" % (name,), "no_template")
    path = os.path.join(DATA, "templates", name + ".md")
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        raise LinearError("no template %r (the templates are the files of data/linear/templates/)" % name, "no_template")
    found = set(re.findall(r"\{\{(\w+)\}\}", text))
    if not found <= set(FIELDS) or not set(REQUIRED) <= found:
        raise LinearError("template %r: its placeholders must be among %s and include %s"
                          % (name, ", ".join(FIELDS), ", ".join(REQUIRED)), "no_template")
    return text


def _dig(obj, *path):
    for p in path:
        if not isinstance(obj, dict) or p not in obj:
            raise LinearError("Linear's answer has no %s" % ".".join(path), "shape")
        obj = obj[p]
    return obj


def _check_ident(ident):
    if not isinstance(ident, str) or not IDENT.match(ident):
        raise LinearError("%r is not an issue identifier (such as ABC-12)" % (ident,), "usage")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # the key is not sent anywhere the endpoint check did not allow
        return None


def _stderr_warn(msg):
    sys.stderr.write("fwx: warning: %s\n" % msg)


class Client:
    """One Linear project, one configuration. `sleep` and `warn` are injectable for tests; `endpoint` other than
    Linear's must be on 127.0.0.1."""

    def __init__(self, api_key, project, cfg=None, endpoint=ENDPOINT, timeout=TIMEOUT, sleep=time.sleep, warn=None, tags=(), phases=None):
        if not api_key or not project:
            raise LinearError("a Linear client needs an API key and a project name", "usage")
        u = urllib.parse.urlparse(endpoint)
        loopback = u.scheme in ("http", "https") and u.hostname == "127.0.0.1"
        if endpoint != ENDPOINT and not loopback:
            raise LinearError("endpoint %s refused: the key goes only to %s or to a loopback address (127.0.0.1)"
                              % (endpoint, ENDPOINT), "forbidden")
        self.api_key, self.project_name, self.cfg = api_key, project, cfg or {}
        self.endpoint, self.timeout, self.sleep = endpoint, timeout, sleep
        self.warn = warn or _stderr_warn
        proxy = urllib.request.ProxyHandler({}) if loopback else urllib.request.ProxyHandler()
        self._opener = urllib.request.build_opener(proxy, _NoRedirect)
        self._project = None
        self._labels = {}
        self.tags = frozenset(tags)
        self.phases = None if phases is None else frozenset(phases)  # the `phase:` labels of the project's phase folders

    # -- transport
    def _post(self, body):
        """(status, raw) after at most ATTEMPTS tries: a network error, a 5xx and a 429 are tried again."""
        for attempt in range(1, ATTEMPTS + 1):
            req = urllib.request.Request(self.endpoint, body, method="POST",
                                         headers={"authorization": self.api_key, "content-type": "application/json"})
            try:
                with self._opener.open(req, timeout=self.timeout) as r:
                    status, raw = r.status, r.read()
            except urllib.error.HTTPError as e:
                try:
                    status, raw = e.code, e.read()
                except (OSError, http.client.HTTPException):
                    status, raw = e.code, b""
            except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                if attempt == ATTEMPTS:
                    raise LinearError("cannot reach Linear after %d attempts: %s" % (ATTEMPTS, getattr(e, "reason", e)),
                                      "network")
                status = None
            if status is not None and (attempt == ATTEMPTS or (status < 500 and status != 429)):
                return status, raw
            self.sleep(BACKOFF * 2 ** (attempt - 1) * (0.5 + random.random()))

    def _gql(self, query, variables):
        status, raw = self._post(json.dumps({"query": query, "variables": variables}).encode("utf-8"))
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            raise LinearError("Linear answered %d" % status, "unauthorized" if status in (401, 403) else None)
        errors = payload.get("errors")
        if errors:
            first = errors[0] if isinstance(errors[0], dict) else {"message": str(errors[0])}
            ext = first.get("extensions") or {}
            msgs = [m for m in (first.get("message"), ext.get("userPresentableMessage")) if isinstance(m, str)]
            if (first.get("message") or "").startswith("conflict on insert"):
                code = "conflict"
            elif any(NOT_FOUND.match(m) for m in msgs):
                code = "not_found"
            else:
                code = ext.get("code")
            raise LinearError((ext.get("userPresentableMessage") or first.get("message") or "Linear error"), code)
        if status >= 400 or not isinstance(payload.get("data"), dict):
            raise LinearError("Linear answered %d without data" % status)
        return payload["data"]

    # -- the project, its issues, its labels
    def project(self):
        """{id, name, team: {id, key}} of this client's project; `not_found` when Linear has none by that name."""
        if self._project is None:
            nodes = _dig(self._gql(Q_PROJECT, {"name": self.project_name}), "projects", "nodes")
            if not nodes:
                raise LinearError("Linear has no project named %r" % self.project_name, "not_found")
            if len(nodes) > 1:
                raise LinearError("Linear has %d projects named %r" % (len(nodes), self.project_name), "usage")
            teams = _dig(nodes[0], "teams", "nodes")
            if not teams:
                raise LinearError("the Linear project %r belongs to no team" % self.project_name, "not_found")
            self._project = {"id": nodes[0]["id"], "name": nodes[0]["name"],
                             "team": {"id": teams[0]["id"], "key": teams[0]["key"]}}
        return self._project

    def ensure_project(self, team_key):
        """({name, created}) of this client's project: made in the team `team_key` when Linear has none by that name, left alone when
        it has (a replay converges: the id is derived from the team and the name, so a project made between the look and the create is
        `conflict`, which is "already there"). `not_found` when the team does not exist."""
        try:
            self.project()
            return {"name": self.project_name, "created": False}
        except LinearError as e:
            if e.code != "not_found" or "no project named" not in str(e):
                raise
        teams = _dig(self._gql(Q_TEAM, {"key": team_key}), "teams", "nodes")
        if not teams:
            raise LinearError("Linear has no team with the key %r" % team_key, "not_found")
        try:
            self._gql(M_PROJECT, {"input": {"id": comment_id("project", teams[0]["id"], self.project_name), "name": self.project_name,
                                            "teamIds": [teams[0]["id"]]}})
        except LinearError as e:
            if e.code != "conflict":
                raise
            return {"name": self.project_name, "created": False}
        return {"name": self.project_name, "created": True}

    def _mine(self, node):
        name = (node.get("project") or {}).get("name")
        if name != self.project_name:
            raise LinearError("%s belongs to %s, and this client is fixed to the project %s"
                              % (node.get("identifier"), "the project %s" % name if name else "no project", self.project_name),
                              "forbidden")

    def _ref(self, ident):
        """{id, identifier} of an issue of this project; the other projects' issues are never touched."""
        _check_ident(ident)
        node = _dig(self._gql(Q_REF, {"id": ident}), "issue")
        if node is None:
            raise LinearError("no issue %s" % ident, "not_found")
        self._mine(node)
        return node

    def _find_label(self, linear_name):
        """The label node of that Linear name in this project's team, else the workspace's; None when there is none."""
        team = self.project()["team"]["id"]
        page = _dig(self._gql(Q_LABEL, {"name": linear_name, "team": team}), "issueLabels")
        if (page.get("pageInfo") or {}).get("hasNextPage"):
            self.warn("Linear has more than one page of labels named %r; only the first is looked at" % linear_name)
        nodes = _dig(page, "nodes")
        mine = [n for n in nodes if (n.get("team") or {}).get("id") == team] or [n for n in nodes if not n.get("team")]
        return mine[0] if mine else None

    def _label_id(self, name):
        if name not in self._labels:
            linear_name = config.label_to_linear(self.cfg, name)
            node = self._find_label(linear_name)
            if node is None and catalogue.is_phase(name):
                self.sync_labels([name], apply=True)  # a phase is made when first used, with its group
                node = self._find_label(linear_name)
            if node is None:
                raise LinearError("Linear has no label %r%s in this team; `fwx tags sync --apply` creates a catalogue tag or "
                                  "a severity, the owner the others (the labels this client may use: data/linear/labels.tsv, "
                                  "the catalogue's tags and the severities)"
                                  % (linear_name, "" if linear_name == name else " (the neutral name %r)" % name),
                                  "missing_label")
            self._labels[name] = node["id"]
        return self._labels[name]

    def _ours(self, name, table):
        return name in table or name in self.tags or severity(name) is not None or catalogue.is_phase(name)

    def phase_known(self, name):
        """`name` (a phase label) is `phase:to-place` or a phase folder of this project, else LinearError (forbidden)."""
        if name != TO_PLACE and name not in (self.phases or ()):
            raise LinearError("%r is not a phase of this project (known: %s; phase:to-place always works): not added"
                              % (name, ", ".join(sorted(self.phases or ())) or "none found in .fwx/milestones"), "forbidden")

    # -- reading
    def _shape(self, node):
        return {"identifier": _dig(node, "identifier"), "title": _dig(node, "title"),
                "description": _dig(node, "description"),
                "state": {"name": _dig(node, "state", "name"), "type": _dig(node, "state", "type")},
                "labels": [config.label_from_linear(self.cfg, l["name"]) for l in _dig(node, "labels", "nodes")],
                "project": (node.get("project") or {}).get("name"), "updatedAt": _dig(node, "updatedAt"),
                "assignee": self._assignee(_dig(node, "assignee")), "url": _dig(node, "url")}

    @staticmethod
    def _assignee(node):
        """{name, email} of whoever the issue is assigned to, or None: the classifier never touches work that is
        assigned to the owner."""
        return None if node is None else {"name": node.get("name"), "email": node.get("email")}

    def _list(self, names, what):
        data = self._gql(Q_LIST, {"project": self.project_name,
                                  "labels": [config.label_to_linear(self.cfg, n) for n in names]})
        if (_dig(data, "issues", "pageInfo") or {}).get("hasNextPage"):
            self.warn("Linear has more than %d issues %s in %s; only the first %d are listed"
                      % (PAGE, what, self.project_name, PAGE))
        return [self._shape(n) for n in _dig(data, "issues", "nodes")]

    def issues(self, label):
        """The issues of this project that carry the neutral `label`, one request, without comments."""
        return self._list([label], "with the label %r" % label)

    def waiting(self):
        """The issues waiting for the owner (the labels of WAITING), with `updatedAt` to group them by age."""
        return self._list(WAITING, "waiting for the owner (%s)" % ", ".join(WAITING))

    def open(self):
        """The issues of this project whose state is not completed, canceled or duplicate, labelled or not."""
        data = self._gql(Q_OPEN, {"project": self.project_name, "closed": list(CLOSED)})
        if (_dig(data, "issues", "pageInfo") or {}).get("hasNextPage"):
            self.warn("Linear has more than %d open issues in %s; only the first %d are listed"
                      % (PAGE, self.project_name, PAGE))
        return [self._shape(n) for n in _dig(data, "issues", "nodes")]

    def issue(self, ident):
        """One issue of this project with its comments; a comment is `own` when it starts with the fwx mark."""
        _check_ident(ident)
        node = _dig(self._gql(Q_ISSUE, {"id": ident}), "issue")
        if node is None:
            raise LinearError("no issue %s" % ident, "not_found")
        self._mine(node)
        out = self._shape(node)
        page = _dig(node, "comments")
        if (page.get("pageInfo") or {}).get("hasNextPage"):
            self.warn("%s has more than %d comments; only the first %d are listed" % (out["identifier"], PAGE, PAGE))
        out["comments"] = [{"author": (c.get("user") or {}).get("name"), "body": c["body"],
                            "created_at": c["createdAt"], "own": c["body"].lstrip().startswith(MARK)}
                           for c in _dig(page, "nodes")]
        return out

    # -- writing
    def comment(self, ident, kind, body):
        """Create the comment `<!-- fwx:KIND -->` + body on an issue of this project. `created` is False when Linear
        already had it (the same issue, kind and text): that is a conflict, not an error and not an edit."""
        if not isinstance(kind, str) or not KIND.match(kind):
            raise LinearError("comment kind %r: lower-case words joined by hyphens" % (kind,), "usage")
        if not isinstance(body, str) or not body.strip():
            raise LinearError("a comment needs a non-empty body", "usage")
        ref = self._ref(ident)
        cid = comment_id(ref["identifier"], kind, hashlib.sha256(body.encode("utf-8")).hexdigest())
        try:
            self._gql(M_COMMENT, {"input": {"id": cid, "issueId": ref["id"], "body": "%s%s -->\n%s" % (MARK, kind, body)}})
        except LinearError as e:
            if e.code != "conflict":
                raise
            return {"id": cid, "created": False}
        return {"id": cid, "created": True}

    def label(self, ident, add, remove):
        """Add and remove neutral labels on an issue of this project. Adds the labels of the table (`factory` included),
        the catalogue's tags, one severity and one phase; removes only those the table marks removable; the rest is refused before
        any request. A severity at or below the issue's is kept out (`kept` names the one the issue keeps); a higher one
        takes the lower one's place in the same update; a phase takes any other phase's place in the same update."""
        table = label_table()
        add = [phase_label(n) if catalogue.is_phase(n) else n for n in add]  # phase:v1-8 is folder 08's label
        for n in add:
            if not self._ours(n, table):
                raise LinearError("label %r is not one of ours (data/linear/labels.tsv, the catalogue's tags, sev:low.."
                                  "sev:critical, phase:<milestone>-<NN>): not added" % n, "forbidden")
        for n in remove:
            if n not in table:
                why = "a severity only goes up" if severity(n) is not None else (
                    "a phase is replaced by another, never removed" if catalogue.is_phase(n) else
                    "a catalogue tag stays on its issue" if n in self.tags else "it is not one of ours (data/linear/labels.tsv)")
                raise LinearError("label %r: %s; not removed" % (n, why), "forbidden")
            if not table[n]["removable"]:
                raise LinearError("label %r is set by the owner or a rule of the owner; this client never removes it" % n,
                                  "forbidden")
        sevs = [n for n in add if severity(n) is not None]
        if len(sevs) > 1:
            raise LinearError("one severity per issue, not %s" % sevs, "usage")
        phs = [n for n in add if catalogue.is_phase(n)]
        if len(phs) > 1:
            raise LinearError("one phase per issue, not %s" % phs, "usage")
        for n in phs:
            self.phase_known(n)
        if set(add) & set(remove):
            raise LinearError("label(s) %s both added and removed" % sorted(set(add) & set(remove)), "usage")
        if not add and not remove:
            return {"added": [], "removed": [], "kept": []}
        ref = self._ref(ident)
        add, remove, kept = list(add), list(remove), []
        if sevs:
            have = [n for n in (config.label_from_linear(self.cfg, l["name"]) for l in _dig(ref, "labels", "nodes"))
                    if severity(n) is not None]
            if any(severity(h) >= severity(sevs[0]) for h in have):
                add.remove(sevs[0])
                kept = [max(have, key=severity)]
            else:
                remove += have
        if phs:
            have = [n for n in (config.label_from_linear(self.cfg, l["name"]) for l in _dig(ref, "labels", "nodes"))
                    if catalogue.is_phase(n)]
            if phs[0] in have:
                add.remove(phs[0])
            remove += [h for h in have if h != phs[0]]
        if not add and not remove:
            return {"added": [], "removed": [], "kept": kept}
        change = {}
        if add:
            change["addedLabelIds"] = [self._label_id(n) for n in add]
        if remove:
            change["removedLabelIds"] = [self._label_id(n) for n in remove]
        self._gql(M_UPDATE, {"id": ref["id"], "input": change})
        return {"added": add, "removed": remove, "kept": kept}

    def close(self, ident, canceled=False, duplicate_of=None):
        """Move an issue of this project to its team's `completed` state ("Done" first, else the lowest position), or with
        `canceled` to a `canceled` one ("Canceled" first). With `duplicate_of` (another issue of this project) it sends only
        an `issueRelationCreate` of type `duplicate`, under an id derived from the pair so a replay converges: Linear
        documents that this closes the source as a duplicate of the target, into the team's `duplicate` state, which is system
        managed, so no state update is sent and the state is read back (a source still open afterwards is an error). That
        relation replaces any other relation between the pair (Linear's documented behaviour). An issue already completed,
        canceled or duplicate is left alone, no relation made either (`changed` False). Never deletes or archives.
        Returns {identifier, state, changed, duplicate_of}, `duplicate_of` the identifier of the original when one was asked."""
        _check_ident(ident)
        if duplicate_of is not None:
            _check_ident(duplicate_of)
        node = _dig(self._gql(Q_CLOSE, {"id": ident}), "issue")
        if node is None:
            raise LinearError("no issue %s" % ident, "not_found")
        self._mine(node)
        if duplicate_of is not None:
            if duplicate_of.upper() == node["identifier"].upper():
                raise LinearError("%s cannot be a duplicate of itself" % node["identifier"], "usage")
            other = self._ref(duplicate_of)
        state = node.get("state") or {}
        out = {"identifier": node["identifier"], "state": state.get("name"), "changed": False,
               "duplicate_of": other["identifier"] if duplicate_of is not None else None}
        if state.get("type") in CLOSED:
            return out
        if duplicate_of is not None:
            rid = comment_id("duplicate", node["identifier"], other["identifier"])
            try:
                self._gql(M_RELATE, {"input": {"id": rid, "issueId": node["id"], "relatedIssueId": other["id"],
                                               "type": "duplicate"}})
            except LinearError as e:
                if e.code != "conflict":
                    raise
            after = (_dig(self._gql(Q_CLOSE, {"id": ident}), "issue") or {}).get("state") or {}
            if after.get("type") not in CLOSED:
                raise LinearError("%s is marked a duplicate of %s but is still in the state %s" % (
                    node["identifier"], other["identifier"], after.get("name")), "shape")
            out.update(state=after.get("name"), changed=True)
            return out
        kind = "canceled" if canceled else "completed"
        team = (node.get("team") or {}).get("id")
        if not team:
            raise LinearError("%s has no team" % node["identifier"], "not_found")
        states = _dig(self._gql(Q_STATES, {"team": team, "type": kind}), "workflowStates", "nodes")
        first = "Done" if kind == "completed" else "Canceled"
        states = sorted(states, key=lambda n: (n.get("name") != first, n.get("position") or 0))
        if not states:
            raise LinearError("the team of %s has no workflow state of type %s" % (node["identifier"], kind), "not_found")
        self._gql(M_UPDATE, {"id": node["id"], "input": {"stateId": states[0]["id"]}})
        out.update(state=states[0]["name"], changed=True)
        return out

    def sync_labels(self, names, apply=False):
        """Which of the neutral `names` (catalogue tags, `sev:` and `phase:` labels) Linear lacks in this project's team or the
        workspace, and with `apply` create them: the Severity and Phase groups first when a label of theirs is asked for, the
        plain labels of the team, then the children under their group. Never edits or deletes one; a replay converges (a create
        carries an id derived from team and name). {looked, missing, created}, a group listed by its name."""
        for n in names:
            if _group_of(n) is None and not catalogue.NAME.match(n):
                raise LinearError("%r is neither a catalogue tag (area:.., surface:..), a severity (sev:low..sev:critical) nor a "
                                  "phase (phase:v2-14, phase:to-place)" % (n,), "usage")
        team = self.project()["team"]["id"]
        groups = [g for g in (GROUP, PHASE_GROUP) if any(_group_of(n) == g for n in names)]
        sevs = sorted((n for n in names if _group_of(n) == GROUP), key=severity)
        want = groups + [n for n in names if _group_of(n) is None] + sevs + [n for n in names if _group_of(n) == PHASE_GROUP]
        found = {n: self._find_label(n if n in groups else config.label_to_linear(self.cfg, n)) for n in want}
        wrong = []
        for g in groups:
            node = found[g]
            if node and not (node.get("isGroup") and (node.get("team") or {}).get("id") == team):
                wrong.append("%s is a %s label, not a label group of this team" % (g, "plain" if not node.get("isGroup") else
                                                                                     "workspace"))
            for n in want:
                if _group_of(n) == g and n != g and found[n] and (not node or (found[n].get("parent") or {}).get("id") != node["id"]):
                    wrong.append("%s is not in the team's %s group" % (n, g))
        if wrong:
            raise LinearError("Linear's labels are not as fwx needs them: %s; fix them in Linear (fwx never edits a label)"
                              % "; ".join(wrong), "usage")
        missing = [n for n in want if found[n] is None]
        created = []
        for n in missing if apply else ():
            linear_name = n if n in groups else config.label_to_linear(self.cfg, n)
            data = {"id": comment_id("label", team, linear_name), "name": linear_name, "teamId": team}
            if n in groups:
                data["isGroup"] = True
            elif _group_of(n) is not None:
                data["parentId"] = found[_group_of(n)]["id"]
            try:
                found[n] = _dig(self._gql(M_LABEL, {"input": data}), "issueLabelCreate", "issueLabel")
            except LinearError as e:
                if e.code != "conflict":
                    raise LinearError("%s (created before this: %s)" % (e, ", ".join(created) or "none"), e.code)
                found[n] = {"id": data["id"]}
            created.append(n)
        return {"looked": len(want), "missing": missing, "created": created}

    def _render(self, tpl, item, phase=None):
        if not isinstance(item, dict):
            raise LinearError("an issue is a table of title, labels and the sections %s" % ", ".join(FIELDS), "usage")
        extra = set(item) - set(FIELDS) - {"title", "labels", "phase"}
        if extra:
            raise LinearError("unknown issue field(s) %s (known: title, labels, phase, %s)" % (sorted(extra), ", ".join(FIELDS)),
                              "usage")
        title = item.get("title")
        if not isinstance(title, str) or not title.strip():
            raise LinearError("an issue needs a title", "usage")
        for key in FIELDS:
            if not isinstance(item.get(key, ""), str):
                raise LinearError("issue %r: %s is not text" % (title, key), "usage")
        for key in REQUIRED:
            if not item.get(key, "").strip():
                raise LinearError("issue %r needs a non-empty %s: every issue explains itself" % (title, key), "usage")
        labels = list(item.get("labels") or [])
        table = label_table()
        for n in labels:
            if n not in table:
                raise LinearError("label %r is not one of ours (data/linear/labels.tsv): not added" % n, "forbidden")
        phase = item.get("phase", phase)
        if phase is not None:
            name = phase_label(phase)
            self.phase_known(name)
            labels.append(name)
        body = re.sub(r"\{\{(\w+)\}\}", lambda m: item.get(m.group(1), "").strip() or "Not given.", tpl)
        return title.strip(), body, labels

    def create(self, template, issues, phase=None):
        """Create one issue (a dict) or several (a list) from the template of that name, in this project. Everything
        is checked and every label looked up before the first is created. The id is (project, title, hash of the
        body), so a replay gets the issue the first create made (`created` False). A phase label Linear lacks is made while the
        labels are looked up, before the first issue. `phase` (`v2/14`, `to-place`) is the phase of
        every issue that has no `phase` field of its own. One dict per issue:
        {identifier, url, created}."""
        tpl = _template(template)
        items = [issues] if isinstance(issues, dict) else list(issues)
        if not items:
            raise LinearError("no issues to create", "usage")
        rendered = [self._render(tpl, i, phase) for i in items]
        info = self.project()
        ids = [[self._label_id(n) for n in labels] for _, _, labels in rendered]
        out = []
        for (title, body, _), label_ids in zip(rendered, ids):
            iid = comment_id(self.project_name, title, hashlib.sha256(body.encode("utf-8")).hexdigest())
            try:
                try:
                    node = _dig(self._gql(M_CREATE, {"input": {"id": iid, "teamId": info["team"]["id"],
                                                               "projectId": info["id"], "title": title,
                                                               "description": body, "labelIds": label_ids}}),
                                "issueCreate", "issue")
                    created = True
                except LinearError as e:
                    if e.code != "conflict":
                        raise
                    node, created = _dig(self._gql(Q_BY_ID, {"id": iid}), "issue"), False
            except LinearError as e:
                done = ", ".join(o["identifier"] for o in out) or "none"
                err = LinearError("%s (created before this: %s)" % (e, done), e.code)
                err.created = out
                raise err
            out.append({"identifier": node["identifier"], "url": node["url"], "created": created})
        return out
