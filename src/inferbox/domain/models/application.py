from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from inferbox.domain.models.compatibility import Confidence
from inferbox.domain.models.environment import utc_now_iso


class ApplicationStatus(StrEnum):
    INSTALLED = "installed"
    BROKEN = "broken"


class ApplicationRecord(BaseModel):
    """Persisted record of an installed application."""

    application_id: str
    application_name: str
    backend: Literal["cuda", "rocm", "cpu"]
    confidence: Confidence
    status: ApplicationStatus
    environment_path: str
    python_executable: str
    required_env: dict[str, str] = Field(default_factory=dict)
    verified_configuration_id: str | None = None
    installed_at: str
    updated_at: str


class LaunchRequest(BaseModel):
    """Instructions for launching an application process."""

    application_id: str
    executable: str
    args: list[str] = Field(default_factory=list)
    extra_env: dict[str, str] = Field(default_factory=dict)
    # Directories prepended to PATH so env-local tools (e.g. ffmpeg) resolve.
    path_prepend: list[str] = Field(default_factory=list)
    cwd: str | None = None


class LaunchResult(BaseModel):
    application_id: str
    exit_code: int


def new_timestamps() -> tuple[str, str]:
    stamp = utc_now_iso()
    return stamp, stamp
