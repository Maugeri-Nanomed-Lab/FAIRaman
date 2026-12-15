"""
Test configuration.

The conversion modules import Tkinter at module level. On machines without
Tkinter (e.g. headless CI), a minimal stub is installed so that the
non-GUI logic can still be tested.
"""
import sys
import types

try:
    import tkinter  # noqa: F401
except ImportError:
    tk = types.ModuleType("tkinter")
    for name in ("ttk", "messagebox", "filedialog"):
        sub = types.ModuleType(f"tkinter.{name}")
        setattr(tk, name, sub)
        sys.modules[f"tkinter.{name}"] = sub
    tk.BooleanVar = tk.StringVar = tk.Tk = object
    tk.ttk.Progressbar = object
    sys.modules["tkinter"] = tk
