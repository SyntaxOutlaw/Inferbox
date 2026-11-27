from pathlib import Path

from inferbox.adaptors.outbound.applications.local_adaptor import (
    LocalApplicationManager,
)
from inferbox.domain.models.application import (
    ApplicationRecord,
    ApplicationStatus,
    LaunchRequest,
)
from inferbox.domain.models.compatibility import Confidence
from inferbox.domain.models.environment import utc_now_iso


def _record() -> ApplicationRecord:
    now = utc_now_iso()
    return ApplicationRecord(
        application_id="whisperx",
        application_name="WhisperX",
        backend="rocm",
        confidence=Confidence.VERIFIED,
        status=ApplicationStatus.INSTALLED,
        environment_path="/tmp/whisperx",
        python_executable="/tmp/whisperx/bin/python",
        required_env={"HSA_OVERRIDE_GFX_VERSION": "10.3.0"},
        installed_at=now,
        updated_at=now,
    )


def test_save_list_remove(tmp_path: Path) -> None:
    manager = LocalApplicationManager(data_home=tmp_path)
    manager.save(_record())
    assert manager.get("whisperx") is not None
    assert len(manager.list()) == 1
    manager.remove("whisperx")
    assert manager.get("whisperx") is None


def test_launch_runs_executable(tmp_path: Path) -> None:
    script = tmp_path / "bin" / "whisperx"
    script.parent.mkdir(parents=True)
    script.write_text("#!/bin/sh\nexit 7\n", encoding="utf-8")
    script.chmod(0o755)

    manager = LocalApplicationManager(data_home=tmp_path)
    result = manager.launch(
        LaunchRequest(
            application_id="whisperx",
            executable=str(script),
            args=["--help"],
            extra_env={"HSA_OVERRIDE_GFX_VERSION": "10.3.0"},
            path_prepend=[str(tmp_path / "bin")],
            cwd=str(tmp_path),
        )
    )
    assert result.exit_code == 7


def test_launch_prepends_path_for_env_tools(tmp_path: Path) -> None:
    bin_dir = tmp_path / "env" / "bin"
    bin_dir.mkdir(parents=True)
    marker = tmp_path / "path.txt"
    script = bin_dir / "whisperx"
    script.write_text(
        '#!/bin/sh\nprintf \'%s\' "$PATH" > "$1"\nexit 0\n',
        encoding="utf-8",
    )
    script.chmod(0o755)

    manager = LocalApplicationManager(data_home=tmp_path)
    result = manager.launch(
        LaunchRequest(
            application_id="whisperx",
            executable=str(script),
            args=[str(marker)],
            path_prepend=[str(bin_dir)],
        )
    )
    assert result.exit_code == 0
    assert marker.read_text(encoding="utf-8").startswith(f"{bin_dir}:")
