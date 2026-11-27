from inferbox.adaptors.outbound.hardware import linux_adaptor as linux
from inferbox.domain.models.hardware import GpuInfo, ProbeStatus


def test_read_os_release(tmp_path) -> None:
    path = tmp_path / "os-release"
    path.write_text(
        'NAME="Arch Linux"\nID=arch\nPRETTY_NAME="Arch Linux"\nBUILD_ID=rolling\n',
        encoding="utf-8",
    )
    fields = linux._read_os_release(path)
    assert fields["ID"] == "arch"
    assert fields["PRETTY_NAME"] == "Arch Linux"


def test_meminfo_kb() -> None:
    text = "MemTotal:       32782580 kB\nMemAvailable:   24123456 kB\n"
    assert linux._meminfo_kb(text, "MemTotal") == 32782580
    assert linux._meminfo_kb(text, "MemAvailable") == 24123456


def test_model_from_lspci_radeon_line() -> None:
    line = (
        "0a:00.0 VGA compatible controller: Advanced Micro Devices, Inc. "
        "[AMD/ATI] Navi 23 [Radeon RX 6600/6600 XT/6600M] [1002:73ff] (rev c1)"
    )
    assert linux._model_from_lspci_line(line) == "Radeon RX 6600/6600 XT/6600M"
    assert linux._vendor_from_lspci_line(line) == "amd"


def test_model_from_lspci_nvidia_line() -> None:
    line = (
        "01:00.0 VGA compatible controller [0300]: NVIDIA Corporation GP106 "
        "[GeForce GTX 1060 6GB] [10de:1c03] (rev a1)"
    )
    assert linux._model_from_lspci_line(line) == "GeForce GTX 1060 6GB"
    assert linux._vendor_from_lspci_line(line) == "nvidia"


def test_virtual_qemu_gpu_is_filtered() -> None:
    gpu = GpuInfo(
        status=ProbeStatus.OK,
        model="Device 1234:1111 (rev 02)",
        detail="detected via lspci",
    )
    assert linux._is_virtual_gpu(gpu) is True


def test_sm_architecture() -> None:
    assert linux._sm_architecture("6.1") == "sm_61"
    assert linux._sm_architecture(None) is None


def test_gpu_already_listed_matches_marketing_name() -> None:
    existing = [
        GpuInfo(
            status=ProbeStatus.OK,
            vendor="amd",
            model="AMD Radeon RX 6600 XT",
            architecture="gfx1032",
        )
    ]
    candidate = GpuInfo(
        status=ProbeStatus.OK,
        vendor="amd",
        model="Radeon RX 6600/6600 XT/6600M",
    )
    assert linux._gpu_already_listed(existing, candidate) is True


def test_normalise_gpu_vendor() -> None:
    assert linux._normalise_gpu_vendor("AMD") == "amd"
    assert linux._normalise_gpu_vendor("NVIDIA Corporation") == "nvidia"
