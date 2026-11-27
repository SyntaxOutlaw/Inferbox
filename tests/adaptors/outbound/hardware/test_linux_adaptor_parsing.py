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
        "[AMD/ATI] Navi 23 [Radeon RX 6600/6600 XT/6600M] (rev c1)"
    )
    assert linux._model_from_lspci_line(line) == "Radeon RX 6600/6600 XT/6600M"
    assert linux._vendor_from_lspci_line(line) == "amd"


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
