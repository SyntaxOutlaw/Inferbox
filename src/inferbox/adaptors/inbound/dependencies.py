"""Where the CLI gets its adaptors. Each get_* returns the port."""

from __future__ import annotations

import sys

from inferbox.adaptors.outbound.applications.local_adaptor import (
    LocalApplicationManager,
)
from inferbox.adaptors.outbound.environments.uv_adaptor import UvEnvironmentManager
from inferbox.adaptors.outbound.hardware.linux_adaptor import LinuxHardwareInspector
from inferbox.adaptors.outbound.manifests.filesystem_adaptor import (
    FilesystemManifestCatalog,
)
from inferbox.domain.errors import UnsupportedPlatform
from inferbox.ports.applications import ApplicationManager
from inferbox.ports.environments import EnvironmentManager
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


def get_environment_manager() -> EnvironmentManager:
    if sys.platform.startswith("linux"):
        return UvEnvironmentManager()
    raise UnsupportedPlatform(
        f"Inferbox environments support Linux only for now (got {sys.platform})"
    )


def get_application_manager() -> ApplicationManager:
    if sys.platform.startswith("linux"):
        return LocalApplicationManager()
    raise UnsupportedPlatform(
        f"Inferbox applications support Linux only for now (got {sys.platform})"
    )
