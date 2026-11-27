from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Confidence(StrEnum):
    """How sure we are that a configuration works."""

    VERIFIED = "verified"  # Inferbox has tested this combination
    SUPPORTED = "supported"  # Upstream documents this as supported
    COMMUNITY = "community"  # Known workarounds; not verified by Inferbox
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class OverallStatus(StrEnum):
    READY = "ready"  # Verified or strongly supported path available
    POSSIBLE = "possible"  # Community / incomplete path available
    FALLBACK = "fallback"  # Only CPU or degraded path
    BLOCKED = "blocked"  # Nothing workable on this machine


class FindingSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class Finding(BaseModel):
    code: str
    severity: FindingSeverity
    message: str


class BackendPlan(BaseModel):
    backend: Literal["cuda", "rocm", "cpu"]
    confidence: Confidence
    selectable: bool
    reason: str
    notes: list[str] = Field(default_factory=list)
    verified_configuration_id: str | None = None
    required_env: dict[str, str] = Field(default_factory=dict)
    torch_index_url: str | None = None
    default_args: list[str] = Field(default_factory=list)


class CompatibilityReport(BaseModel):
    application_id: str
    application_name: str
    overall_status: OverallStatus
    recommended: BackendPlan | None = None
    alternatives: list[BackendPlan] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    python_versions_required: list[str] = Field(default_factory=list)
    python_versions_detected: list[str] = Field(default_factory=list)
    packages: dict[str, str] = Field(default_factory=dict)
    sources: dict[str, str] = Field(default_factory=dict)
    matched_verified_configuration_id: str | None = None
