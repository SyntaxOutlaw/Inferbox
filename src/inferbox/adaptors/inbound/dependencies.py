"""Where the CLI gets its adaptors. Each get_* returns the port."""

from __future__ import annotations

import sys

from inferbox.adaptors.outbound.hardware.linux_adaptor import LinuxHardwareInspector
from inferbox.domain.errors import UnsupportedPlatform
from inferbox.ports.hardware import HardwareInspector


def get_hardware_inspector() -> HardwareInspector:
    if sys.platform.startswith("linux"):
        return LinuxHardwareInspector()
    raise UnsupportedPlatform(
        f"Inferbox hardware discovery supports Linux only for now (got {sys.platform})"
    )
