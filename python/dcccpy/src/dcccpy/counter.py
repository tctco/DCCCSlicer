"""Optional, privacy-preserving remote usage reporting for dcccpy."""

from __future__ import annotations

import json
import os
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

_USAGE_ENDPOINT = "https://counter.brain.pet/usage"
_USAGE_TIMEOUT_SECONDS = 2.0
_USAGE_ENV_VAR = "DCCCPY_USAGE_REPORTING"
_ENDPOINT_ENV_VAR = "DCCCPY_USAGE_ENDPOINT"

_ALLOWED_API_NAMES = frozenset(
    {
        "run",
        "centiloid",
        "centaur",
        "centaurz",
        "abetaindex",
        "abetaload",
        "fillstates",
        "suvr",
        "adad",
        "normalize",
        "adni_pet_core",
        "rigid",
        "pet_motion_correct",
    }
)


def report_usage(api_name: str) -> None:
    """Send one minimal usage event when reporting is explicitly enabled."""
    if not isinstance(api_name, str) or api_name not in _ALLOWED_API_NAMES:
        return

    enabled = os.environ.get(_USAGE_ENV_VAR, "").strip().lower()
    if enabled not in {"1", "true", "yes", "on"}:
        return

    endpoint = os.environ.get(_ENDPOINT_ENV_VAR, _USAGE_ENDPOINT).strip()
    if not endpoint:
        return

    try:
        parsed_endpoint = urlsplit(endpoint)
        if (
            parsed_endpoint.scheme.lower() != "https"
            or not parsed_endpoint.hostname
            or parsed_endpoint.username is not None
            or parsed_endpoint.password is not None
        ):
            return
    except ValueError:
        return

    try:
        payload = json.dumps(
            {"api_name": api_name},
            separators=(",", ":"),
        ).encode("utf-8")
        request = Request(
            endpoint,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=_USAGE_TIMEOUT_SECONDS):
            pass
    except Exception:
        # Usage reporting must never affect the primary analysis workflow.
        return


__all__ = ["report_usage"]
