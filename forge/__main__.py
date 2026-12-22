import os
import sys

if os.name == "nt":  # as bin/forge
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"

from forge.cli import main  # noqa: E402

sys.exit(main())
