"""Load original, standard-library-only policies without importing Ryu.

Private module names avoid shadowing callers' imports. The safety parser's one
absolute import is resolved while loading and then restored immediately.
"""
import importlib.util
import sys


from research.paths import BASELINES


def _load(name, relative_path):
    name = '_visual_original_' + name
    if name in sys.modules:
        return sys.modules[name]
    path = BASELINES / relative_path
    if not path.is_file():
        raise RuntimeError(f'Required original policy file is missing: {path}')
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses resolve their defining module here.
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(name, None)
        raise
    return module
