#!/usr/bin/env python3
"""UserPromptSubmit: routes the third-party corpus in `ref/` towards the work.

THE PROBLEM IT SOLVES — measured
===============================================
An ERP project has 1,140 files and ~32 MB of third-party material
in `ref/` and had ZERO automatic points of contact: neither CLAUDE.md, nor a hook,
nor a skill told anyone to read it. It was read by hand twice in two phases; Phase 3
did not touch it. A line in CLAUDE.md asking for it please does not fix it: Segner
(Anthropic, "Steering Claude Code") is explicit that an "every time
X, always Y" belongs in a hook, not in the memory file, because a stated rule
fails exactly when there is pressure.

WHAT IT DOES
============
It crosses the ERP module names that appear in the work IN PROGRESS (the user's request
and the documents of the open phase) against `infra/ref/ref-index.tsv`,
and emits the corpus paths that talk about those modules. Nothing more: paths and
counts, never third-party content — citing is by file and line (O-15).

WHY IT IS NOT EXPENSIVE
=======================
- Inert outside this project: without `infra/ref/ref-index.tsv` it exits silently.
- Inert when there is no match: most requests do not name
  modules and it emits nothing.
- It does not repeat itself: it remembers per session which modules it already routed and only talks about the
  new ones. Chroma ("Context Rot") measures that a single distractor degrades
  performance; repeating the same block every turn IS the distractor.
- Hard ceiling of MAX_MODULOS lines.

OUTPUT
  stdout -> injected as additional context. Silence = there was nothing to say.
  It never exits with anything but 0: a context router does not block the work.
"""
import json
import os
import re
import sys
from pathlib import Path

MAX_MODULOS = 8          # hard ceiling of corpus lines per turn
MAX_RUTAS = 3            # paths per module; the rest is summarised in a counter
MIN_APARICIONES = 4      # a barely mentioned module does not deserve to divert attention


def salir_callado():
    sys.exit(0)


def raiz_proyecto(cwd: str) -> Path | None:
    p = Path(cwd or ".").resolve()
    for cand in [p, *p.parents]:
        if (cand / "infra" / "ref" / "ref-index.tsv").is_file():
            return cand
    return None


def cargar_indice(raiz: Path) -> dict:
    indice = {}
    for linea in (raiz / "infra" / "ref" / "ref-index.tsv").read_text(
            encoding="utf-8", errors="replace").splitlines():
        if not linea or linea.startswith("#"):
            continue
        partes = linea.split("\t")
        if len(partes) != 3:
            continue
        modulo, total, rutas = partes
        try:
            total = int(total)
        except ValueError:
            continue
        indice[modulo] = (total, rutas.split(","))
    return indice


_FASE = re.compile(r"^(\d+)[-_]")


def fase_abierta(raiz: Path) -> Path | None:
    """The phase folder with the HIGHEST NUMBER: the work in progress.

    It is chosen by number and not by mtime on purpose — opening a file of a closed
    phase to consult it must not turn it into "the phase in progress".

    ⛔ And the name is required to START WITH A NUMBER. Sorting by string seems
    equivalent and is not: `sync-fernando-apps.sh` created
    `.planning/phases/ICT-integracion-vertical-ict/` to leave its divergence
    report there, "ICT" sorts after "03", and this router started looking at
    an empty folder and going quiet. It went quiet silently and successfully: exit 0, no
    output, indistinguishable from "there were no matches". A folder that does not start
    with a number is not a phase.
    """
    fases = raiz / ".planning" / "phases"
    if not fases.is_dir():
        return None
    cands = [(int(m.group(1)), d) for d in fases.iterdir() if d.is_dir()
             for m in [_FASE.match(d.name)] if m]
    return max(cands)[1] if cands else None


def tokens_del_trabajo(raiz: Path, prompt: str, patron: re.Pattern) -> set:
    tokens = set(patron.findall(prompt))
    fase = fase_abierta(raiz)
    if fase:
        # Only the phase's header documents: context, plan and
        # research. The SUMMARY files are the record of what is ALREADY done.
        for f in sorted(fase.glob("*.md")):
            n = f.name.upper()
            if not any(k in n for k in ("CONTEXT", "CONTEXTO", "PLAN", "INVESTIGACION", "RESEARCH")):
                continue
            try:
                tokens |= set(patron.findall(f.read_text(encoding="utf-8", errors="replace")))
            except OSError:
                continue
    return tokens


def ya_encaminados(session_id: str) -> tuple[Path, set]:
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "ref-corpus-router"
    base.mkdir(parents=True, exist_ok=True)
    f = base / f"{re.sub(r'[^A-Za-z0-9_-]', '_', session_id or 'sin-sesion')}.txt"
    vistos = set(f.read_text(encoding="utf-8").split()) if f.is_file() else set()
    return f, vistos


def main() -> int:
    try:
        entrada = json.load(sys.stdin)
    except Exception:
        salir_callado()

    raiz = raiz_proyecto(entrada.get("cwd", ""))
    if raiz is None:
        salir_callado()

    indice = cargar_indice(raiz)
    if not indice:
        salir_callado()

    # The pattern is derived from the index itself: no list of prefixes duplicated here
    # that could drift out of sync with the generator's.
    patron = re.compile(r"\b(?:" + "|".join(re.escape(m) for m in sorted(indice, key=len, reverse=True)) + r")\b")

    tokens = tokens_del_trabajo(raiz, entrada.get("prompt", "") or "", patron)
    if not tokens:
        salir_callado()

    fichero_vistos, vistos = ya_encaminados(entrada.get("session_id", ""))
    nuevos = [m for m in tokens if m not in vistos and indice[m][0] >= MIN_APARICIONES]
    if not nuevos:
        salir_callado()

    nuevos.sort(key=lambda m: (-indice[m][0], m))
    nuevos = nuevos[:MAX_MODULOS]

    lineas = [
        "Corpus de terceros en `ref/` que habla de los modulos de este trabajo "
        "(material de Fernando, SOLO LECTURA — citar por fichero y linea, nunca pegar):",
    ]
    for m in nuevos:
        total, rutas = indice[m]
        muestra = rutas[:MAX_RUTAS]
        resto = len(rutas) - len(muestra)
        cola = f" (+{resto} mas)" if resto > 0 else ""
        lineas.append(f"- `{m}` ({total} menciones): " + " · ".join(muestra) + cola)
    lineas.append("Indice completo: `infra/ref/ref-index.tsv` · mapa del curso: "
                  "`ref/fernando-openteach/INDICE-GLOBAL.md`")

    print("\n".join(lineas))
    fichero_vistos.write_text("\n".join(sorted(vistos | set(nuevos))), encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        # A context router that blows up must not take the turn down with it.
        sys.exit(0)
