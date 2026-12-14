"""Versioned load models: which one serves learners, which one runs in shadow.

Layout of the artifacts directory (settings.ml_artifacts_dir), written by
ml/train.py:

    manifest.json                 {"production": v | null, "shadow": v | null,
                                   "versions": {v: metadata, ...}}
    models/<v>/model.joblib
    models/<v>/feature_names.json
    models/<v>/evaluation_report.json

A new version starts in **shadow**: it predicts alongside the production
model on every live estimate, its predictions are logged and never shown,
and ``GET /admin/models`` compares the two before an admin promotes it.
Synthetic-data models can't be promoted through the API: they are for smoke
tests only (``ml/train.py --promote`` can still install one in development).

The manifest is re-read when its modification time changes, so a promotion
or a finished training job takes effect in every worker without a restart.
An older single-file artifact (load_model.joblib + feature_names.json, no
manifest) is served as version ``legacy``.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .settings import settings

logger = logging.getLogger(__name__)

MANIFEST = "manifest.json"
LEGACY = "legacy"


class RegistryError(ValueError):
    pass


@dataclass
class LoadedModel:
    version: str
    model: Any
    feature_names: list[str]


def artifacts_dir() -> Path:
    return Path(settings.ml_artifacts_dir)


def read_manifest(root: Path | None = None) -> dict:
    root = root or artifacts_dir()
    path = root / MANIFEST
    if path.exists():
        m = json.loads(path.read_text())
        m.setdefault("versions", {})
        return m
    if (root / "load_model.joblib").exists():
        return {"production": LEGACY, "shadow": None,
                "versions": {LEGACY: {"data_source": "unknown", "note": "single-file artifact without a manifest"}}}
    return {"production": None, "shadow": None, "versions": {}}


def write_manifest(manifest: dict, root: Path | None = None) -> None:
    """Atomic: readers see the old or the new manifest, never half of one."""
    root = root or artifacts_dir()
    root.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=root, prefix=".manifest-", suffix=".json")
    with os.fdopen(fd, "w") as f:
        json.dump(manifest, f, indent=2)
    os.replace(tmp, root / MANIFEST)


def _files(version: str, root: Path) -> tuple[Path, Path]:
    if version == LEGACY:
        return root / "load_model.joblib", root / "feature_names.json"
    d = root / "models" / version
    return d / "model.joblib", d / "feature_names.json"


class Registry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stamp: tuple[str, float | None] | None = None
        self._manifest: dict = {"production": None, "shadow": None, "versions": {}}
        self._loaded: dict[str, LoadedModel | None] = {}

    def _manifest_stamp(self) -> tuple[str, float | None]:
        root = artifacts_dir()
        for name in (MANIFEST, "load_model.joblib"):
            p = root / name
            if p.exists():
                return str(p), p.stat().st_mtime
        return str(root), None

    def manifest(self) -> dict:
        stamp = self._manifest_stamp()
        if stamp != self._stamp:
            with self._lock:
                try:
                    self._manifest = read_manifest()
                except (OSError, ValueError):
                    logger.exception("Could not read the model manifest; keeping the previous one")
                self._stamp = stamp
        return self._manifest

    def _load(self, version: str | None) -> LoadedModel | None:
        if not version:
            return None
        if version not in self._loaded:
            model_path, names_path = _files(version, artifacts_dir())
            loaded = None
            try:
                import joblib
                loaded = LoadedModel(version, joblib.load(model_path), json.loads(names_path.read_text()))
            except Exception:
                logger.exception("Could not load model version %s", version)
            with self._lock:
                self._loaded[version] = loaded
        return self._loaded[version]

    def production(self) -> LoadedModel | None:
        return self._load(self.manifest().get("production"))

    def shadow(self) -> LoadedModel | None:
        m = self.manifest()
        shadow = m.get("shadow")
        return None if shadow == m.get("production") else self._load(shadow)

    def clear(self) -> None:
        with self._lock:
            self._stamp, self._loaded = None, {}


registry = Registry()


def promote(version: str) -> dict:
    """Make ``version`` the production model; it stops being the shadow."""
    m = read_manifest()
    meta = m["versions"].get(version)
    if meta is None:
        raise RegistryError(f"Unknown model version {version}")
    if meta.get("data_source") == "synthetic":
        raise RegistryError("Models trained on synthetic data are for smoke tests and can't be promoted")
    if version == LEGACY:
        raise RegistryError("The legacy artifact can't be promoted; retrain to get a versioned model")
    m["previous_production"] = m.get("production")
    m["production"] = version
    if m.get("shadow") == version:
        m["shadow"] = None
    write_manifest(m)
    return m


def set_shadow(version: str | None) -> dict:
    m = read_manifest()
    if version is not None and version not in m["versions"]:
        raise RegistryError(f"Unknown model version {version}")
    m["shadow"] = version
    write_manifest(m)
    return m
