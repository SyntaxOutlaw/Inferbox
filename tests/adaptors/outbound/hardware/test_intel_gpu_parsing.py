from inferbox.adaptors.outbound.hardware import linux_adaptor as linux
from inferbox.domain.models.hardware import GpuInfo, ProbeStatus

CLINFO_ARC_A770 = """
Number of platforms                               1
  Platform Name                                   Intel(R) OpenCL Graphics
  Platform Vendor                                 Intel(R) Corporation
Number of devices                                 1
  Device Name                                     Intel(R) Arc(TM) A770 Graphics
  Device Vendor                                   Intel(R) Corporation
  Device Vendor ID                                0x8086
  Device Version                                  OpenCL 3.0 NEO
  Driver Version                                  26.05.37020.3
  Device Type                                     GPU
  Global memory size                              16225243136 (15.11GiB)
"""

CLINFO_OPAQUE_DEVICE_ID = """
  Device Name                                     Intel(R) Graphics [0x56a0]
  Device Vendor                                   Intel(R) Corporation
  Device Vendor ID                                0x8086
  Driver Version                                  22.30.23789
  Device Type                                     GPU
  Global memory size                              16225243136 (15.11GiB)
"""

CLINFO_BATTLEMAG = """
  Device Name                                     Intel(R) Graphics [0xe20b]
  Device Vendor                                   Intel(R) Corporation
  Device Vendor ID                                0x8086
  Driver Version                                  24.39.31294
  Device Type                                     GPU
  Global memory size                              12168933376 (11.33GiB)
"""

CLINFO_CPU_SKIP = """
  Device Name                                     Intel(R) Core(TM) Ultra 7
  Device Vendor                                   Intel(R) Corporation
  Device Vendor ID                                0x8086
  Device Type                                     CPU
  Global memory size                              0
"""


def test_parse_clinfo_arc_a770() -> None:
    gpus = linux._parse_clinfo_gpus(CLINFO_ARC_A770)
    assert len(gpus) == 1
    gpu = gpus[0]
    assert gpu.vendor == "intel"
    assert gpu.model == "Intel(R) Arc(TM) A770 Graphics"
    assert gpu.driver == "26.05.37020.3"
    assert gpu.vram_bytes == 16225243136
    assert gpu.detail == "detected via clinfo"
    assert linux._intel_architecture_from_model(gpu.model) == "xe-hpg (dg2)"


def test_parse_clinfo_maps_device_id_to_architecture() -> None:
    gpus = linux._parse_clinfo_gpus(CLINFO_OPAQUE_DEVICE_ID)
    assert gpus[0].architecture == "xe-hpg (dg2)"
    assert linux._intel_device_id_from_gpu(gpus[0]) == "56a0"


def test_parse_clinfo_battlemage_device_id() -> None:
    gpus = linux._parse_clinfo_gpus(CLINFO_BATTLEMAG)
    assert gpus[0].architecture == "xe2-hpg (bmgl)"
    assert gpus[0].vram_bytes == 12168933376


def test_parse_clinfo_skips_cpu_devices() -> None:
    assert linux._parse_clinfo_gpus(CLINFO_CPU_SKIP) == []


def test_lspci_intel_arc_line() -> None:
    line = (
        "03:00.0 VGA compatible controller [0300]: Intel Corporation DG2 "
        "[Arc A770] [8086:56a0] (rev 08)"
    )
    assert linux._model_from_lspci_line(line) == "Arc A770"
    assert linux._vendor_from_lspci_line(line) == "intel"
    assert linux._pci_ids_from_lspci_line(line) == ("8086", "56a0")
    assert linux._intel_architecture_from_device_id("56a0") == "xe-hpg (dg2)"


def test_clinfo_and_lspci_dedupe_same_arc_card() -> None:
    existing = [
        GpuInfo(
            status=ProbeStatus.OK,
            vendor="intel",
            model="Intel(R) Arc(TM) A770 Graphics",
            vram_bytes=16225243136,
            detail="detected via clinfo",
        )
    ]
    candidate = GpuInfo(
        status=ProbeStatus.OK,
        vendor="intel",
        model="Arc A770",
        architecture="xe-hpg (dg2)",
        detail="detected via lspci (8086:56a0)",
    )
    assert linux._gpu_already_listed(existing, candidate) is True


def test_intel_architecture_unknown_id_returns_none() -> None:
    assert linux._intel_architecture_from_device_id("dead") is None
