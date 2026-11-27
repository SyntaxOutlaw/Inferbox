from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from inferbox.domain.models.compatibility import Confidence
from inferbox.domain.models.manifest import BundledTool


def utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


class EnvironmentStatus(StrEnum):
    READY = "ready"
    BROKEN = "broken"
    CREATING = "creating"


class EnvironmentPlan(BaseModel):
    """Resolved instructions for provisioning an application environment."""

    application_id: str
    application_name: str
    backend: Literal["cuda", "rocm", "cpu"]
    confidence: Confidence
    python_version: str
    packages: dict[str, str] = Field(default_factory=dict)
    required_env: dict[str, str] = Field(default_factory=dict)
    verified_configuration_id: str | None = None
    torch_index_url: str | None = None
    default_args: list[str] = Field(default_factory=list)
    tools: list[BundledTool] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class EnvironmentRecord(BaseModel):
    """Persisted record of a provisioned application environment."""

    application_id: str
    application_name: str
    backend: Literal["cuda", "rocm", "cpu"]
    confidence: Confidence
    python_version: str
    path: str
    python_executable: str
    status: EnvironmentStatus
    required_env: dict[str, str] = Field(default_factory=dict)
    packages_installed: dict[str, str] = Field(default_factory=dict)
    verified_configuration_id: str | None = None
    default_args: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str
    notes: list[str] = Field(default_factory=list)
