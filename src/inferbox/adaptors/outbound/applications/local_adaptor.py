from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

from inferbox.domain.models.application import (
    ApplicationRecord,
    LaunchRequest,
    LaunchResult,
)
from inferbox.ports.applications import ApplicationLaunchError, ApplicationManager

logger = logging.getLogger(__name__)

_DEFAULT_DATA_HOME = Path.home() / ".local" / "share" / "inferbox"


class LocalApplicationManager(ApplicationManager):
    """Persist installed apps as JSON and launch local processes."""

    def __init__(self, data_home: Path | None = None) -> None:
        self._data_home = data_home or _DEFAULT_DATA_HOME
        self._state_path = self._data_home / "applications.json"
        self._data_home.mkdir(parents=True, exist_ok=True)

    def list(self) -> list[ApplicationRecord]:
        return list(self._load_state().values())

    def get(self, application_id: str) -> ApplicationRecord | None:
        return self._load_state().get(application_id)

    def save(self, record: ApplicationRecord) -> ApplicationRecord:
        state = self._load_state()
        state[record.application_id] = record
        self._write_state(state)
        return record

    def remove(self, application_id: str) -> None:
        state = self._load_state()
        state.pop(application_id, None)
        self._write_state(state)

    def launch(self, request: LaunchRequest) -> LaunchResult:
        executable = Path(request.executable)
        if not executable.is_file():
            raise ApplicationLaunchError(
                f"launch executable missing: {request.executable}"
            )

        command = [str(executable), *request.args]
        rendered = " ".join(command)
        print(f"$ {rendered}", flush=True)
        if request.extra_env:
            shown = " ".join(
                f"{key}={value}" for key, value in request.extra_env.items()
            )
            print(f"==> env {shown}", file=sys.stderr, flush=True)

        env = os.environ.copy()
        env.update(request.extra_env)
        if request.path_prepend:
            current = env.get("PATH", "")
            prefix = os.pathsep.join(request.path_prepend)
            env["PATH"] = f"{prefix}{os.pathsep}{current}" if current else prefix
            print(
                f"==> PATH+ {' '.join(request.path_prepend)}",
                file=sys.stderr,
                flush=True,
            )
        try:
            completed = subprocess.run(
                command,
                check=False,
                env=env,
                cwd=request.cwd,
            )
        except OSError as err:
            raise ApplicationLaunchError(f"failed to launch: {err}") from err

        return LaunchResult(
            application_id=request.application_id,
            exit_code=completed.returncode,
        )

    def _load_state(self) -> dict[str, ApplicationRecord]:
        if not self._state_path.is_file():
            return {}
        try:
            payload = json.loads(self._state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as err:
            logger.warning("application state unreadable: %s", err)
            return {}
        records: dict[str, ApplicationRecord] = {}
        for item in payload.get("applications", []):
            record = ApplicationRecord.model_validate(item)
            records[record.application_id] = record
        return records

    def _write_state(self, state: dict[str, ApplicationRecord]) -> None:
        payload = {
            "applications": [
                record.model_dump(mode="json")
                for record in sorted(
                    state.values(), key=lambda item: item.application_id
                )
            ]
        }
        self._state_path.write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
