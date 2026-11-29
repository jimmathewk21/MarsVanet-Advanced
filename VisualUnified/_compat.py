"""Redirect pre-migration commands and imports to the canonical module."""
from importlib import import_module
from pathlib import Path
import sys


def redirect(old_name, module_name, command=None):
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    module = import_module(module_name)
    if old_name == "__main__":
        if command is None:
            raise SystemExit(f"Import {module_name} instead.")
        getattr(module, command)()
    else:
        sys.modules[old_name] = module
