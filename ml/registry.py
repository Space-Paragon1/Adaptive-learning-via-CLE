"""Write side of the model registry (read side: backend/app/model_registry.py).

    <artifacts>/manifest.json         {"production", "shadow", "versions": {v: metadata}}
    <artifacts>/models/<v>/...        model.joblib, feature_names.json, evaluation_report.json, plots/
"""

from __future__ import annotations

import json
import os
import tempfile
import time

MANIFEST = "manifest.json"


def new_version(root: str) -> str:
    base = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    version, k = base, 2
    while os.path.exists(os.path.join(root, "models", version)):
        version, k = f"{base}-{k}", k + 1
    return version


def read_manifest(root: str) -> dict:
    path = os.path.join(root, MANIFEST)
    if not os.path.exists(path):
        return {"production": None, "shadow": None, "versions": {}}
    with open(path) as f:
        m = json.load(f)
    m.setdefault("versions", {})
    return m


def register(root: str, version: str, meta: dict, promote: bool = False) -> dict:
    """Add ``version``; it becomes the shadow model, or production with ``promote``."""
    m = read_manifest(root)
    m["versions"][version] = meta
    if promote:
        m["previous_production"] = m.get("production")
        m["production"] = version
    else:
        m["shadow"] = version
    fd, tmp = tempfile.mkstemp(dir=root, prefix=".manifest-", suffix=".json")
    with os.fdopen(fd, "w") as f:
        json.dump(m, f, indent=2)
    os.replace(tmp, os.path.join(root, MANIFEST))
    return m
