"""A fake PATH directory that works on Windows too (10.4 T8): no symbolic link, which Windows makes only with Developer Mode,
and no shebang, which Windows ignores.

  path_with(bin_dir, tools)      PATH for a suite whose only PATH entry is `bin_dir` (standing order 10). POSIX: each tool linked
                                 into bin_dir, and bin_dir alone is the PATH. Windows: a tool cannot be linked or copied (git.exe
                                 needs the files beside it), so the PATH is bin_dir then the folder of each tool that is not the
                                 interpreter (the fakes run through sys.executable by absolute path, and the Windows `python3` is an
                                 alias stub that runs nothing).
  script(bin_dir, name, source)  a runnable command `name` in bin_dir. `source` is a Python program, with or without a shebang
                                 line. POSIX: the file `name`, mode 755. Windows: `name.py` and `name.cmd` running it, which
                                 shutil.which and subprocess find by the bare name.
"""
import os
import shutil
import sys

WINDOWS = os.name == "nt"


def path_with(bin_dir, tools=("python3", "git")):
    os.makedirs(bin_dir, exist_ok=True)
    if not WINDOWS:
        for tool in tools:
            link = os.path.join(bin_dir, tool)
            if not os.path.lexists(link):
                os.symlink(shutil.which(tool), link)
        return bin_dir
    dirs = [bin_dir]
    for tool in tools:
        found = None if tool == "python3" else shutil.which(tool)
        if found and os.path.dirname(found) not in dirs:
            dirs.append(os.path.dirname(found))
    return os.pathsep.join(dirs)


def script(bin_dir, name, source):
    os.makedirs(bin_dir, exist_ok=True)
    if not source.startswith("#!"):
        source = "#!%s\n%s" % (sys.executable, source)
    if not WINDOWS:
        p = os.path.join(bin_dir, name)
        with open(p, "w") as f:
            f.write(source)
        os.chmod(p, 0o755)
        return p
    with open(os.path.join(bin_dir, name + ".py"), "w", newline="\n") as f:
        f.write(source)
    p = os.path.join(bin_dir, name + ".cmd")
    with open(p, "w", newline="\r\n") as f:
        f.write('@"%s" "%%~dp0%s.py" %%*\n' % (sys.executable, name))
    return p


def remove(bin_dir, name):
    """Take the command `name` that script() made out of bin_dir."""
    for ext in ("",) if not WINDOWS else (".py", ".cmd"):
        os.remove(os.path.join(bin_dir, name + ext))
