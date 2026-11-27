from pathlib import Path

import pytest

from inferbox.adaptors.outbound.environments.uv_adaptor import UvEnvironmentManager
from inferbox.domain.models.compatibility import Confidence
from inferbox.domain.models.environment import EnvironmentPlan, EnvironmentStatus
from inferbox.ports.environments import EnvironmentProvisionError


class StubUvEnvironmentManager(UvEnvironmentManager):
    """Creates a local venv tree without calling real uv."""

    def __init__(self, data_home: Path) -> None:
        super().__init__(data_home=data_home)
        self.commands: list[list[str]] = []

    def _ensure_uv(self) -> None:
        return

    def _run_uv(self, args: list[str]) -> None:
        self.commands.append(list(args))
        if args[:1] == ["venv"]:
            env_path = Path(args[-1])
            bin_dir = env_path / "bin"
            bin_dir.mkdir(parents=True, exist_ok=True)
            (bin_dir / "python").write_text("#!/bin/sh\n", encoding="utf-8")


def _plan(**overrides) -> EnvironmentPlan:
    payload = {
        "application_id": "whisperx",
        "application_name": "WhisperX",
        "backend": "cuda",
        "confidence": Confidence.SUPPORTED,
        "python_version": "3.12",
        "packages": {"torch": "~=2.8.0", "whisperx": ">=3.3.0"},
        "torch_index_url": "https://download.pytorch.org/whl/cu126",
        "notes": ["test"],
    }
    payload.update(overrides)
    return EnvironmentPlan.model_validate(payload)


def test_create_persists_ready_record(tmp_path: Path) -> None:
    manager = StubUvEnvironmentManager(tmp_path)
    record = manager.create(_plan())
    assert record.status is EnvironmentStatus.READY
    assert record.packages_installed["whisperx"] == ">=3.3.0"
    assert (tmp_path / "envs" / "whisperx" / "bin" / "python").is_file()
    assert manager.get("whisperx") is not None
    assert any(cmd[:2] == ["pip", "install"] for cmd in manager.commands)
    torch_cmd = next(cmd for cmd in manager.commands if "torch~=2.8.0" in cmd)
    assert "--index-url" in torch_cmd
    assert "https://download.pytorch.org/whl/cu126" in torch_cmd


def test_create_rejects_duplicate(tmp_path: Path) -> None:
    manager = StubUvEnvironmentManager(tmp_path)
    manager.create(_plan())
    with pytest.raises(EnvironmentProvisionError, match="already exists"):
        manager.create(_plan())


def test_create_marks_broken_on_failure(tmp_path: Path) -> None:
    class FailingManager(StubUvEnvironmentManager):
        def _run_uv(self, args: list[str]) -> None:
            raise EnvironmentProvisionError("boom")

    manager = FailingManager(tmp_path)
    with pytest.raises(EnvironmentProvisionError, match="boom"):
        manager.create(_plan())
    broken = manager.get("whisperx")
    assert broken is not None
    assert broken.status is EnvironmentStatus.BROKEN


def test_list_and_remove(tmp_path: Path) -> None:
    manager = StubUvEnvironmentManager(tmp_path)
    manager.create(_plan())
    manager.create(_plan(application_id="fooocus", application_name="Fooocus"))
    assert {item.application_id for item in manager.list()} == {"whisperx", "fooocus"}
    manager.remove("whisperx")
    assert manager.get("whisperx") is None
    assert not (tmp_path / "envs" / "whisperx").exists()
    assert manager.get("fooocus") is not None


def test_missing_uv_raises(tmp_path: Path) -> None:
    class NoUvManager(UvEnvironmentManager):
        def _ensure_uv(self) -> None:
            raise EnvironmentProvisionError("uv is not on PATH")

    manager = NoUvManager(data_home=tmp_path)
    with pytest.raises(EnvironmentProvisionError, match="uv is not on PATH"):
        manager.create(_plan())


def test_announce_prints_progress(tmp_path: Path, capsys) -> None:
    manager = UvEnvironmentManager(data_home=tmp_path)
    manager._announce("Installing Python 3.12")
    assert "==> Installing Python 3.12" in capsys.readouterr().err


def test_provision_tools_links_ffmpeg(tmp_path: Path) -> None:
    class ToolManager(StubUvEnvironmentManager):
        def _link_imageio_ffmpeg(self, python: Path, bin_dir: Path) -> None:
            bin_dir.mkdir(parents=True, exist_ok=True)
            target = bin_dir / "ffmpeg-real"
            target.write_text("#!/bin/sh\n", encoding="utf-8")
            link = bin_dir / "ffmpeg"
            link.symlink_to(target)

    manager = ToolManager(tmp_path)
    plan = _plan(
        tools=[
            {
                "id": "ffmpeg",
                "provision": "imageio-ffmpeg",
                "package": "imageio-ffmpeg",
                "constraint": ">=0.5.0",
            }
        ]
    )
    manager.create(plan)
    ffmpeg = tmp_path / "envs" / "whisperx" / "bin" / "ffmpeg"
    assert ffmpeg.is_symlink() or ffmpeg.is_file()
    assert any(
        cmd[:2] == ["pip", "install"] and any("imageio-ffmpeg" in part for part in cmd)
        for cmd in manager.commands
    )
