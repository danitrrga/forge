import os
import sys

if os.name == "nt":  # as bin/plasma
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"

from plasma.cli import main  # noqa: E402

sys.exit(main())
