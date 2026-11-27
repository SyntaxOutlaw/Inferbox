from __future__ import annotations

import json
from pathlib import Path

from inferbox.domain.models.manifest import ApplicationManifest, VerifiedConfiguration
from inferbox.ports.manifests import ManifestCatalog, ManifestNotFound

# Bundled with the package so `uv tool install` / wheel installs still work.
# .../inferbox/adaptors/outbound/manifests/this.py -> parents[3] == inferbox/
_PACKAGE_MANIFEST_ROOT = (
    Path(__file__).resolve().parents[3] / "manifests" / "applications"
)


class FilesystemManifestCatalog(ManifestCatalog):
    """Load application manifests from disk.

    Supported layouts per application id:

    - Directory (preferred):
        applications/<id>/manifest.json
        applications/<id>/verified_configs/*.json
    - Flat file (simple apps):
        applications/<id>.json
    """

    def __init__(self, roots: list[Path] | None = None) -> None:
        self._roots = roots or default_manifest_roots()

    def get(self, application_id: str) -> ApplicationManifest:
        location = self._find(application_id)
        if location is None:
            raise ManifestNotFound(application_id)

        if location.is_dir():
            manifest_path = location / "manifest.json"
            if not manifest_path.is_file():
                raise ManifestNotFound(application_id)
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest = ApplicationManifest.model_validate(payload)
            verified = _load_verified_configs(location / "verified_configs")
            if verified:
                return manifest.model_copy(update={"verified_configurations": verified})
            return manifest

        payload = json.loads(location.read_text(encoding="utf-8"))
        return ApplicationManifest.model_validate(payload)

    def list_ids(self) -> list[str]:
        ids: set[str] = set()
        for root in self._roots:
            if not root.is_dir():
                continue
            for path in root.glob("*.json"):
                ids.add(path.stem)
            for path in root.iterdir():
                if path.is_dir() and (path / "manifest.json").is_file():
                    ids.add(path.name)
        return sorted(ids)

    def _find(self, application_id: str) -> Path | None:
        for root in self._roots:
            directory = root / application_id
            if (directory / "manifest.json").is_file():
                return directory
            flat = root / f"{application_id}.json"
            if flat.is_file():
                return flat
        return None


def _load_verified_configs(directory: Path) -> list[VerifiedConfiguration]:
    if not directory.is_dir():
        return []
    configs: list[VerifiedConfiguration] = []
    for path in sorted(directory.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        configs.append(VerifiedConfiguration.model_validate(payload))
    return configs


def default_manifest_roots() -> list[Path]:
    roots = [_PACKAGE_MANIFEST_ROOT]
    # Repo checkout convenience: allow top-level manifests/ during development.
    repo_root = Path(__file__).resolve().parents[5]
    checkout = repo_root / "manifests" / "applications"
    if checkout.is_dir() and checkout not in roots:
        roots.insert(0, checkout)
    return roots
