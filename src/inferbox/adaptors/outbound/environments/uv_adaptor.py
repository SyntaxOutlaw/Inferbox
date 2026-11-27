from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

from inferbox.domain.models.environment import (
    EnvironmentPlan,
    EnvironmentRecord,
    EnvironmentStatus,
    utc_now_iso,
)
from inferbox.ports.environments import EnvironmentManager, EnvironmentProvisionError

logger = logging.getLogger(__name__)

_DEFAULT_DATA_HOME = Path.home() / ".local" / "share" / "inferbox"


class UvEnvironmentManager(EnvironmentManager):
    """Provision environments with uv and persist metadata as JSON."""

    def __init__(self, data_home: Path | None = None) -> None:
        self._data_home = data_home or _DEFAULT_DATA_HOME
        self._envs_dir = self._data_home / "envs"
        self._state_path = self._data_home / "environments.json"
        self._data_home.mkdir(parents=True, exist_ok=True)
        self._envs_dir.mkdir(parents=True, exist_ok=True)

    def list(self) -> list[EnvironmentRecord]:
        return list(self._load_state().values())

    def get(self, application_id: str) -> EnvironmentRecord | None:
        return self._load_state().get(application_id)

    def create(self, plan: EnvironmentPlan) -> EnvironmentRecord:
        if self.get(plan.application_id) is not None:
            raise EnvironmentProvisionError(
                f"environment already exists: {plan.application_id}"
            )

        env_path = self._envs_dir / plan.application_id
        if env_path.exists():
            shutil.rmtree(env_path)

        now = utc_now_iso()
        record = EnvironmentRecord(
            application_id=plan.application_id,
            application_name=plan.application_name,
            backend=plan.backend,
            confidence=plan.confidence,
            python_version=plan.python_version,
            path=str(env_path),
            python_executable=str(env_path / "bin" / "python"),
            status=EnvironmentStatus.CREATING,
            required_env=dict(plan.required_env),
            packages_installed={},
            verified_configuration_id=plan.verified_configuration_id,
            default_args=list(plan.default_args),
            created_at=now,
            updated_at=now,
            notes=list(plan.notes),
        )
        self._save_record(record)

        try:
            self._ensure_uv()
            self._announce(
                f"Provisioning {plan.application_name} "
                f"({plan.backend}, Python {plan.python_version}) → {env_path}"
            )
            self._announce(f"Ensuring Python {plan.python_version} via uv")
            self._run_uv(["python", "install", plan.python_version])
            self._announce(f"Creating venv at {env_path}")
            self._run_uv(
                [
                    "venv",
                    "--python",
                    plan.python_version,
                    str(env_path),
                ]
            )
            python = env_path / "bin" / "python"
            if not python.is_file():
                raise EnvironmentProvisionError(
                    f"venv python missing after create: {python}"
                )

            self._install_packages(plan, python)
            self._provision_tools(plan, python, env_path)
            record = record.model_copy(
                update={
                    "status": EnvironmentStatus.READY,
                    "python_executable": str(python),
                    "packages_installed": dict(plan.packages),
                    "updated_at": utc_now_iso(),
                }
            )
            self._save_record(record)
            self._announce(f"Environment ready: {plan.application_id}")
            return record
        except Exception as err:
            broken = record.model_copy(
                update={
                    "status": EnvironmentStatus.BROKEN,
                    "updated_at": utc_now_iso(),
                    "notes": [*record.notes, f"provision failed: {err}"],
                }
            )
            self._save_record(broken)
            if isinstance(err, EnvironmentProvisionError):
                raise
            raise EnvironmentProvisionError(str(err)) from err

    def remove(self, application_id: str) -> None:
        state = self._load_state()
        record = state.pop(application_id, None)
        self._write_state(state)
        if record is not None:
            path = Path(record.path)
            if path.exists():
                shutil.rmtree(path)
            return
        leftover = self._envs_dir / application_id
        if leftover.exists():
            shutil.rmtree(leftover)

    def _install_packages(self, plan: EnvironmentPlan, python: Path) -> None:
        if not plan.packages:
            return

        # Install torch family first when an index is required, then the rest.
        torch_packages = {
            name: constraint
            for name, constraint in plan.packages.items()
            if name in {"torch", "torchvision", "torchaudio"}
        }
        other_packages = {
            name: constraint
            for name, constraint in plan.packages.items()
            if name not in torch_packages
        }

        if torch_packages:
            specs = [
                f"{name}{constraint}" for name, constraint in torch_packages.items()
            ]
            index_note = f" from {plan.torch_index_url}" if plan.torch_index_url else ""
            self._announce(f"Installing torch stack{index_note}: {', '.join(specs)}")
            command = ["pip", "install", "--python", str(python), *specs]
            if plan.torch_index_url:
                command.extend(["--index-url", plan.torch_index_url])
            self._run_uv(command)

        if other_packages:
            specs = [
                f"{name}{constraint}" for name, constraint in other_packages.items()
            ]
            self._announce(f"Installing packages: {', '.join(specs)}")
            self._run_uv(["pip", "install", "--python", str(python), *specs])

    def _provision_tools(
        self, plan: EnvironmentPlan, python: Path, env_path: Path
    ) -> None:
        if not plan.tools:
            return
        for tool in plan.tools:
            if tool.provision != "imageio-ffmpeg":
                raise EnvironmentProvisionError(
                    f"unsupported tool provision method: {tool.provision}"
                )
            spec = f"{tool.package}{tool.constraint}"
            self._announce(f"Provisioning tool {tool.id} via {spec}")
            self._run_uv(["pip", "install", "--python", str(python), spec])
            self._link_imageio_ffmpeg(python, env_path / "bin")

    def _link_imageio_ffmpeg(self, python: Path, bin_dir: Path) -> None:
        """Expose the vendored ffmpeg binary as env/bin/ffmpeg on PATH."""
        bin_dir.mkdir(parents=True, exist_ok=True)
        script = (
            "import os\n"
            "from pathlib import Path\n"
            "import imageio_ffmpeg\n"
            "src = Path(imageio_ffmpeg.get_ffmpeg_exe())\n"
            "dst = Path(os.environ['INFERBOX_ENV_BIN']) / 'ffmpeg'\n"
            "if dst.exists() or dst.is_symlink():\n"
            "    dst.unlink()\n"
            "dst.symlink_to(src)\n"
            "print(dst)\n"
        )
        env = os.environ.copy()
        env["INFERBOX_ENV_BIN"] = str(bin_dir)
        try:
            completed = subprocess.run(
                [str(python), "-c", script],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )
        except OSError as err:
            raise EnvironmentProvisionError(
                f"failed to link ffmpeg into env: {err}"
            ) from err
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            raise EnvironmentProvisionError(
                f"failed to link ffmpeg into env: {detail or completed.returncode}"
            )
        linked = (completed.stdout or "").strip() or str(bin_dir / "ffmpeg")
        self._announce(f"Linked ffmpeg -> {linked}")

    def _ensure_uv(self) -> None:
        if shutil.which("uv") is None:
            raise EnvironmentProvisionError(
                "uv is not on PATH; install uv to provision environments"
            )

    def _run_uv(self, args: list[str]) -> None:
        """Run uv with live stdout/stderr so CLI users see progress."""
        command = ["uv", *args]
        rendered = " ".join(command)
        logger.info("running: %s", rendered)
        print(f"$ {rendered}", flush=True)
        try:
            completed = subprocess.run(
                command,
                check=False,
                env=os.environ.copy(),
            )
        except OSError as err:
            raise EnvironmentProvisionError(f"failed to run uv: {err}") from err
        if completed.returncode != 0:
            raise EnvironmentProvisionError(
                f"uv {' '.join(args)} failed with exit code {completed.returncode}"
            )

    def _announce(self, message: str) -> None:
        print(f"==> {message}", file=sys.stderr, flush=True)

    def _load_state(self) -> dict[str, EnvironmentRecord]:
        if not self._state_path.is_file():
            return {}
        try:
            payload = json.loads(self._state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as err:
            logger.warning("environment state unreadable: %s", err)
            return {}
        records: dict[str, EnvironmentRecord] = {}
        for item in payload.get("environments", []):
            record = EnvironmentRecord.model_validate(item)
            records[record.application_id] = record
        return records

    def _save_record(self, record: EnvironmentRecord) -> None:
        state = self._load_state()
        state[record.application_id] = record
        self._write_state(state)

    def _write_state(self, state: dict[str, EnvironmentRecord]) -> None:
        payload = {
            "environments": [
                record.model_dump(mode="json")
                for record in sorted(
                    state.values(), key=lambda item: item.application_id
                )
            ]
        }
        self._state_path.write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
