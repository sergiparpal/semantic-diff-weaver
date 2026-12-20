"""Stable public errors and safe exception conversion."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import ValidationError

from .textutil import shown_name


class ErrorCode(StrEnum):
    NOT_A_GIT_REPOSITORY = "not_a_git_repository"
    INVALID_REF = "invalid_ref"
    PATH_OUTSIDE_REPOSITORY = "path_outside_repository"
    UNSUPPORTED_LANGUAGE = "unsupported_language"
    DIFF_TOO_LARGE = "diff_too_large"
    PARSE_FAILURE = "parse_failure"
    LLM_UNAVAILABLE = "llm_unavailable"
    LLM_SCHEMA_FAILURE = "llm_schema_failure"
    COVERAGE_UNREADABLE = "coverage_unreadable"
    BASELINE_UNREADABLE = "baseline_unreadable"
    ANALYSIS_UNREADABLE = "analysis_unreadable"
    CONFIGURATION_ERROR = "configuration_error"
    INTERNAL_ERROR = "internal_error"


class WeaverError(Exception):
    """An expected, safe-to-report analysis failure."""

    def __init__(self, code: ErrorCode, message: str, remediation: str) -> None:
        super().__init__(message)
        self.code = code
        self.safe_message = message
        self.remediation = remediation

    def as_dict(self) -> dict[str, Any]:
        return {
            "success": False,
            "error": self.code.value,
            "message": self.safe_message,
            "remediation": self.remediation,
        }


def internal_error() -> WeaverError:
    """Return a deliberately opaque public error for unexpected failures."""
    return WeaverError(
        ErrorCode.INTERNAL_ERROR,
        "The semantic diff analysis failed unexpectedly.",
        # The package writes no logs and every transport withholds the exception, so the
        # remediation must not send anyone looking for details that exist nowhere.
        "Retry with a narrower diff, using closer refs or include patterns; details of "
        "unexpected failures are deliberately withheld.",
    )


def refused_location(exc: ValidationError, whole: str) -> str:
    """Where in what it was given a model refused a value, or `whole` where it refused all of it.

    It names the keys down to the value, and those of a configuration are the repository's.
    """
    location = ".".join(str(part) for part in exc.errors()[0].get("loc", ()))
    return shown_name(location) or whole


def as_public_error(exc: BaseException) -> dict[str, Any]:
    """Map any analysis failure onto the stable public error payload.

    Shared by every transport — the Hermes handler and the command line — so a caller sees
    the same code, message, and remediation regardless of how the analysis was started. An
    unrecognized exception is deliberately flattened to `internal_error`, which never echoes
    the original text.
    """
    if isinstance(exc, WeaverError):
        return exc.as_dict()
    if isinstance(exc, ValidationError):
        return WeaverError(
            ErrorCode.CONFIGURATION_ERROR,
            "The tool arguments or generated result failed schema validation.",
            "Check required fields, output_format, include/exclude patterns, and configuration values.",
        ).as_dict()
    return internal_error().as_dict()
