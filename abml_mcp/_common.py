"""Shared helpers: locate the FHWA ABML repositories, run them headless, JSON-friendly numbers."""
from __future__ import annotations

import importlib
import os
import sys
import types
from pathlib import Path

import numpy as np

# NumPy 2.4 removed np.trapz (renamed np.trapezoid in NumPy 2.0). AutoFTIR still calls np.trapz, so
# restore the alias when it is missing. Same function, so results are unchanged.
if not hasattr(np, "trapz") and hasattr(np, "trapezoid"):
    np.trapz = np.trapezoid


def find_repo(name: str, marker: str) -> Path:
    """Find a local clone of an FHWA TFHRC-ABML repository.

    Looks in: $<NAME>_PATH (e.g. AUTOHWTT_PATH), $ABML_REPOS/<name>, then ./<name> and ../<name>.
    """
    env_specific = os.environ.get(f"{name.upper()}_PATH", "")
    env_parent = os.environ.get("ABML_REPOS", "")
    here = Path(__file__).resolve().parents[1]
    candidates = [env_specific,
                  str(Path(env_parent) / name) if env_parent else "",
                  str(here / name), str(here.parent / name), str(Path.cwd() / name)]
    for c in candidates:
        if c and (Path(c) / marker).exists():
            return Path(c).resolve()
    raise RuntimeError(
        f"{name} not found. Clone https://github.com/TFHRC-ABML/{name} and set {name.upper()}_PATH "
        f"(or ABML_REPOS to the folder holding all the clones)."
    )


def stub_pyqt5_if_missing() -> None:
    """The ABML tools import PyQt5 at module level, even in files whose analysis functions never use it.
    When Qt is not installed, provide inert placeholders so the analysis code can be imported headless."""
    try:
        import PyQt5.QtWidgets  # noqa: F401
        return
    except Exception:
        pass

    class _Dummy:
        def __init__(self, *a, **k):
            pass

        def __getattr__(self, n):
            return _Dummy()

        def __call__(self, *a, **k):
            return _Dummy()

    def _module(name):
        m = types.ModuleType(name)
        m.__getattr__ = lambda n: type(n, (_Dummy,), {})
        return m

    root = _module("PyQt5")
    sys.modules.setdefault("PyQt5", root)
    for sub in ["QtWidgets", "QtCore", "QtGui"]:
        mod = _module(f"PyQt5.{sub}")
        sys.modules.setdefault(f"PyQt5.{sub}", mod)
        setattr(root, sub, mod)
    sys.modules["PyQt5.QtCore"].Qt = type("Qt", (_Dummy,), {})
    sys.modules["PyQt5.QtCore"].pyqtSignal = lambda *a, **k: None


def import_from_repo(repo_root: Path, module: str, alias: str):
    """Import `module` (dotted, relative to repo_root) under a unique alias, so that different ABML repositories
    that all use a top-level package named `scripts` do not collide."""
    saved = {k: v for k, v in sys.modules.items() if k == "scripts" or k.startswith("scripts.")}
    for k in saved:
        del sys.modules[k]
    sys.path.insert(0, str(repo_root))
    try:
        mod = importlib.import_module(module)
        # keep the repo's own `scripts.*` modules registered under the alias
        for k in [k for k in list(sys.modules) if k == "scripts" or k.startswith("scripts.")]:
            sys.modules[f"{alias}.{k}"] = sys.modules.pop(k)
        return mod
    finally:
        sys.path.remove(str(repo_root))
        sys.modules.update(saved)


def num(v):
    """JSON-friendly, readable numbers."""
    if v is None:
        return None
    if isinstance(v, (list, tuple, np.ndarray)):
        return [num(x) for x in np.asarray(v).ravel().tolist()]
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    if np.isnan(f) or np.isinf(f):
        return None
    if f.is_integer() and abs(f) < 1e12:
        return int(f)
    return round(f, 6) if abs(f) < 1e6 else round(f, 1)


def stats(values):
    v = np.array([x for x in values if x is not None and np.isfinite(x)], dtype=float)
    if not len(v):
        return None
    mean = v.mean()
    std = v.std(ddof=1) if len(v) > 1 else 0.0
    return {"n": len(v), "mean": num(mean), "std": num(std), "cov_pct": num(100 * std / abs(mean)) if mean else None}
