"""Load patterns/<id>/compare.py as a module of an isolated copy of its package, from any repo root."""
import hashlib
import importlib.util
import sys
from pathlib import Path

ATTRIBUTES = ("WITHOUT", "WITH", "CASES", "without", "with_pattern", "correct")


def _load(name, path, package_dir=None):
    """Execute the file at `path` as module `name`; `package_dir` makes it a package."""
    folders = [str(package_dir)] if package_dir else None
    spec = importlib.util.spec_from_file_location(name, path, submodule_search_locations=folders)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


def load_compare(root, pattern_id):
    """The compare module of one pattern. Relative imports (`.example`) resolve inside the same folder, and
    two roots never share modules, so a test fixture cannot be confused with the real repo."""
    folder = Path(root).resolve() / "patterns" / pattern_id
    tag = hashlib.sha256(str(folder).encode()).hexdigest()[:10]
    package = f"_ae_{tag}_{pattern_id}"
    if package + ".compare" in sys.modules:
        return sys.modules[package + ".compare"]
    if package not in sys.modules:
        _load(package, folder / "__init__.py", folder)
    return _load(package + ".compare", folder / "compare.py")
