"""PyInstaller runtime hook providing a lightweight stub for unused PyAV."""

import sys
import types

sys.modules.setdefault("av", types.ModuleType("av"))
