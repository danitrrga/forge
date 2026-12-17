"""One loaded world: what the generators of a `forge sync` or `forge skills` run read from the configuration, read once.

Each generator used to start its own process and read config/forge.json, the project files and the registry again. A run now
holds one World and hands it to every step it runs in-process, so a project file is read, merged with its shared file and its
plugins once, and the lines a bad file prints come from that one read.

The reads are lazy, each on the first ask: what a read prints (a `! could not read` line, a missing secrets file) keeps the place in
the output it always had. The World belongs to one run: it is never cached across runs, since a test or a session changes the
files between them.
"""
import copy
import os

from forge import lib, mcp, skills


class World:
    def __init__(self):
        self._memo = {}

    def _once(self, key, read):
        if key not in self._memo:
            self._memo[key] = read()
        return self._memo[key]

    def settings(self):
        """config/forge.json (lib.settings: a copy for each caller)."""
        return lib.settings()

    def inputs(self, cfg):
        """mcp.load_inputs(cfg): (the registry's servers or None, the secrets); what it prints, it prints on the first ask."""
        return self._once(("inputs", cfg), lambda: mcp.load_inputs(cfg))

    def projects(self):
        """(lib.projects()'s {name: project}, the (file name, why) pairs it left out), a copy for each caller."""
        def read():
            skipped = []
            return lib.projects(skipped), skipped
        profs, skipped = self._once("projects", read)
        return copy.deepcopy(profs), list(skipped)

    def claude_projects(self, paths):
        """({path: project} in path order, {path: why its shared file was refused}) for the project files `paths`: each read with
        lib.read_json (a file that cannot be read prints its line here and is {}), merged with its shared file and its plugins when it
        passes project_error, and resolved (`~` and `<ROOT>` as this machine's paths). Never written back; a copy for each caller."""
        def read():
            docs, refused = {}, {}
            for pf in sorted(paths):
                prof = lib.read_json(pf)
                merged, why = lib.with_shared(skills.layered(prof, os.path.basename(pf))) if lib.project_error(prof) is None else (prof, None)
                if why:
                    refused[pf] = why
                elif lib.project_error(prof) is None and lib.project_error(merged) is None:
                    merged = lib._with_plugins(merged)
                docs[pf] = skills.expand_keep(lib.resolved(merged))
            return docs, refused
        docs, refused = self._once(("claude", tuple(sorted(paths))), read)
        return copy.deepcopy(docs), dict(refused)
