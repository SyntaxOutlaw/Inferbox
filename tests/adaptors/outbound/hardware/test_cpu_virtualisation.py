from inferbox.adaptors.outbound.hardware import linux_adaptor as linux

QEMU_CPUINFO = """
processor	: 0
vendor_id	: GenuineIntel
cpu family	: 6
model		: 13
model name	: QEMU Virtual CPU version 2.5+
stepping	: 3
cpu MHz		: 2199.998
processor	: 1
vendor_id	: GenuineIntel
model name	: QEMU Virtual CPU version 2.5+
cpu MHz		: 2199.998
"""

PASSTHROUGH_CPUINFO = """
processor	: 0
vendor_id	: GenuineIntel
model name	: Intel(R) Xeon(R) CPU E5-2680 v4 @ 2.40GHz
cpu MHz		: 2399.998
physical id	: 0
core id		: 0
processor	: 1
vendor_id	: GenuineIntel
model name	: Intel(R) Xeon(R) CPU E5-2680 v4 @ 2.40GHz
cpu MHz		: 2399.998
physical id	: 0
core id		: 1
"""

BARE_METAL_CPUINFO = """
processor	: 0
vendor_id	: AuthenticAMD
model name	: AMD Ryzen 5 3600XT 6-Core Processor
cpu MHz		: 4200.000
physical id	: 0
core id		: 0
"""


def test_qemu_generic_cpu_marks_host_not_exposed() -> None:
    cpu = linux._cpu_info_from_cpuinfo(
        QEMU_CPUINFO,
        logical_cores=8,
        architecture="x86_64",
        hypervisor="kvm",
        frequency_mhz=2199.998,
    )
    assert cpu.virtualised is True
    assert cpu.hypervisor == "kvm"
    assert cpu.host_model is None
    assert cpu.cores_logical == 8
    assert cpu.frequency_mhz == 2199.998
    assert "not exposed" in (cpu.detail or "")


def test_host_passthrough_exposes_xeon_model() -> None:
    cpu = linux._cpu_info_from_cpuinfo(
        PASSTHROUGH_CPUINFO,
        logical_cores=2,
        architecture="x86_64",
        hypervisor="kvm",
        frequency_mhz=2399.998,
    )
    assert cpu.virtualised is True
    assert cpu.host_model == "Intel(R) Xeon(R) CPU E5-2680 v4 @ 2.40GHz"
    assert "exposed" in (cpu.detail or "")


def test_bare_metal_not_virtualised() -> None:
    cpu = linux._cpu_info_from_cpuinfo(
        BARE_METAL_CPUINFO,
        logical_cores=12,
        architecture="x86_64",
        hypervisor=None,
        frequency_mhz=4200.0,
    )
    assert cpu.virtualised is False
    assert cpu.host_model is None
    assert cpu.model == "AMD Ryzen 5 3600XT 6-Core Processor"


def test_generic_virtual_cpu_detection() -> None:
    assert linux._is_generic_virtual_cpu_model("QEMU Virtual CPU version 2.5+")
    assert linux._is_generic_virtual_cpu_model("Common KVM processor")
    assert not linux._is_generic_virtual_cpu_model(
        "Intel(R) Xeon(R) CPU E5-2680 v4 @ 2.40GHz"
    )
