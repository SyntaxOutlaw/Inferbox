import json

from typer.testing import CliRunner

from inferbox.adaptors.inbound.cli.app import app
from inferbox.adaptors.inbound.cli.doctor import execute_doctor
from inferbox.domain.models.hardware import DoctorReport, HardwareProfile
from inferbox.ports.hardware import HardwareInspector


class FakeHardwareInspector(HardwareInspector):
    def __init__(self, profile: HardwareProfile) -> None:
        self._profile = profile

    def inspect(self) -> HardwareProfile:
        return self._profile


def test_execute_doctor_json(capsys, sample_profile: HardwareProfile) -> None:
    execute_doctor(as_json=True, inspector=FakeHardwareInspector(sample_profile))
    captured = capsys.readouterr()
    report = DoctorReport.model_validate_json(captured.out)
    assert report.profile.gpus[0].architecture == "gfx1032"
    assert report.profile.cpu.model.startswith("AMD Ryzen")


def test_execute_doctor_human_readable(capsys, sample_profile: HardwareProfile) -> None:
    execute_doctor(as_json=False, inspector=FakeHardwareInspector(sample_profile))
    output = capsys.readouterr().out
    assert "Inferbox System Inspector" in output
    assert "gfx1032" in output
    assert "RX 6600 XT" in output


def test_cli_help() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "doctor" in result.stdout
    assert "version" in result.stdout
    assert "inferbox version: 0.0.1" in result.stdout


def test_doctor_help() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["doctor", "--help"])
    assert result.exit_code == 0
    assert "--json" in result.stdout


def test_version_command() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == "inferbox 0.0.1"


def test_version_flag() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == "inferbox 0.0.1"


def test_sample_profile_round_trips_json(sample_profile: HardwareProfile) -> None:
    payload = DoctorReport(profile=sample_profile).model_dump()
    assert json.loads(json.dumps(payload))["profile"]["gpus"][0]["architecture"] == (
        "gfx1032"
    )
