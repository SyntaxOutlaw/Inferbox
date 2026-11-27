"""Where the CLI gets its adaptors. Each get_* returns the port."""

from __future__ import annotations

import sys

from inferbox.adaptors.outbound.hardware.linux_adaptor import LinuxHardwareInspector
from inferbox.adaptors.outbound.manifests.filesystem_adaptor import (
    FilesystemManifestCatalog,
)
from inferbox.domain.errors import UnsupportedPlatform
from inferbox.ports.hardware import HardwareInspector
from inferbox.ports.manifests import ManifestCatalog


def get_hardware_inspector() -> HardwareInspector:
    if sys.platform.startswith("linux"):
        return LinuxHardwareInspector()
    raise UnsupportedPlatform(
        f"Inferbox hardware discovery supports Linux only for now (got {sys.platform})"
    )


def get_manifest_catalog() -> ManifestCatalog:
    return FilesystemManifestCatalog()
