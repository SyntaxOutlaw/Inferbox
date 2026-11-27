from __future__ import annotations

import json
from pathlib import Path

from inferbox.domain.models.manifest import ApplicationManifest
from inferbox.ports.manifests import ManifestCatalog, ManifestNotFound

# Bundled with the package so `uv tool install` / wheel installs still work.
# .../inferbox/adaptors/outbound/manifests/this.py -> parents[3] == inferbox/
_PACKAGE_MANIFEST_ROOT = (
    Path(__file__).resolve().parents[3] / "manifests" / "applications"
)


class FilesystemManifestCatalog(ManifestCatalog):
    def __init__(self, roots: list[Path] | None = None) -> None:
        self._roots = roots or default_manifest_roots()

    def get(self, application_id: str) -> ApplicationManifest:
        path = self._find(application_id)
        if path is None:
            raise ManifestNotFound(application_id)
        payload = json.loads(path.read_text(encoding="utf-8"))
        return ApplicationManifest.model_validate(payload)

    def list_ids(self) -> list[str]:
        ids: set[str] = set()
        for root in self._roots:
            if not root.is_dir():
                continue
            for path in root.glob("*.json"):
                ids.add(path.stem)
        return sorted(ids)

    def _find(self, application_id: str) -> Path | None:
        filename = f"{application_id}.json"
        for root in self._roots:
            candidate = root / filename
            if candidate.is_file():
                return candidate
        return None


def default_manifest_roots() -> list[Path]:
    roots = [_PACKAGE_MANIFEST_ROOT]
    # Repo checkout convenience: allow top-level manifests/ during development.
    repo_root = Path(__file__).resolve().parents[5]
    checkout = repo_root / "manifests" / "applications"
    if checkout.is_dir() and checkout not in roots:
        roots.insert(0, checkout)
    return roots
