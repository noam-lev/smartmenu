"""Second sign-in step (authenticator app) for superadmins.

A superadmin who has set one up must have completed it in this session (the token's `aal` claim is
"aal2"). One who has not is let in as before, unless SUPERADMIN_REQUIRE_MFA=true."""

from __future__ import annotations

import base64
import json
import os
from typing import Any


def token_aal(token: str) -> str:
    """The assurance level of a token that Supabase has already accepted as genuine."""
    try:
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        return str(claims.get("aal") or "")
    except (IndexError, ValueError, AttributeError):
        return ""


def has_verified_factor(user: Any) -> bool:
    return any(
        getattr(factor, "status", None) == "verified"
        for factor in getattr(user, "factors", None) or []
    )


def mfa_satisfied(*, enrolled: bool, aal: str) -> bool:
    if aal == "aal2":
        return True
    required = os.getenv("SUPERADMIN_REQUIRE_MFA", "").strip().lower() in ("1", "true", "yes")
    return not (enrolled or required)
