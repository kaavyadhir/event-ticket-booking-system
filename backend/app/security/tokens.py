"""JSON Web Tokens (HS256 only).

Only one algorithm is supported, deliberately. The well-known JWT
vulnerabilities come from libraries that trust the ``alg`` field in the
attacker-supplied header - either honouring ``none``, or being talked into
verifying an RS256 token as HS256 with the public key as the HMAC secret.

Here the algorithm is fixed by this module. The header is only ever *checked*
against it, never allowed to select it.
"""

import base64
import binascii
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import timezone

from app.domain.clock import now_utc
from app.domain.errors import UnauthorizedError

ALGORITHM = "HS256"
TOKEN_TYPE = "JWT"


@dataclass(frozen=True)
class TokenClaims:
    """The verified contents of an access token."""

    subject: int
    """The user's id."""

    role: str
    """The user's role at the time the token was issued."""

    issued_at: int
    """Seconds since the Unix epoch."""

    expires_at: int
    """Seconds since the Unix epoch."""


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def _encode_segment(value: dict) -> str:
    # Compact separators keep the token short and the encoding deterministic.
    return _b64url_encode(json.dumps(value, separators=(",", ":")).encode("utf-8"))


def _signature(signing_input: str, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256).digest()
    return _b64url_encode(digest)


def sign_token(*, subject: int, role: str, secret: str, ttl_seconds: int) -> str:
    """Issue a signed access token.

    Args:
        subject: the user's id.
        role: the user's role, embedded so the API can authorise without a
            database round trip on every request.
        secret: HMAC signing secret.
        ttl_seconds: lifetime measured from now.

    Raises:
        ValueError: if no secret is supplied. This is a programming or
            configuration error, not a client error, so it is not an
            ``AppError``.
    """
    if not isinstance(secret, str) or secret == "":
        raise ValueError("A JWT signing secret is required.")

    issued_at = int(now_utc().timestamp())
    header = {"alg": ALGORITHM, "typ": TOKEN_TYPE}
    payload = {
        "sub": subject,
        "role": role,
        "iat": issued_at,
        "exp": issued_at + int(ttl_seconds),
    }

    signing_input = f"{_encode_segment(header)}.{_encode_segment(payload)}"

    return f"{signing_input}.{_signature(signing_input, secret)}"


def verify_token(token: str, secret: str) -> TokenClaims:
    """Verify a token's algorithm, signature, expiry and required claims.

    Raises:
        UnauthorizedError: for every failure mode, so a bad token can never
            reach the client as a 500.
        ValueError: if no secret is configured.
    """
    if not isinstance(secret, str) or secret == "":
        raise ValueError("A JWT signing secret is required.")

    if not isinstance(token, str) or token == "":
        raise UnauthorizedError("Malformed token.", code="INVALID_TOKEN")

    segments = token.split(".")
    if len(segments) != 3 or not all(segments):
        raise UnauthorizedError("Malformed token.", code="INVALID_TOKEN")

    header_segment, payload_segment, signature_segment = segments

    try:
        header = json.loads(_b64url_decode(header_segment))
        payload = json.loads(_b64url_decode(payload_segment))
    except (ValueError, binascii.Error) as exc:
        raise UnauthorizedError("Malformed token.", code="INVALID_TOKEN") from exc

    # Check the algorithm before doing any crypto, and never let the token
    # choose which algorithm is used.
    if not isinstance(header, dict) or header.get("alg") != ALGORITHM:
        raise UnauthorizedError("Unsupported token algorithm.", code="INVALID_TOKEN")

    expected = _signature(f"{header_segment}.{payload_segment}", secret)
    if not hmac.compare_digest(signature_segment, expected):
        raise UnauthorizedError("Invalid token signature.", code="INVALID_TOKEN")

    if not isinstance(payload, dict):
        raise UnauthorizedError("Malformed token.", code="INVALID_TOKEN")

    subject = payload.get("sub")
    role = payload.get("role")
    issued_at = payload.get("iat")
    expires_at = payload.get("exp")

    if not isinstance(subject, int) or isinstance(subject, bool):
        raise UnauthorizedError("Token is missing a subject.", code="INVALID_TOKEN")
    if not isinstance(role, str) or role == "":
        raise UnauthorizedError("Token is missing a role.", code="INVALID_TOKEN")
    if not isinstance(issued_at, int) or not isinstance(expires_at, int):
        raise UnauthorizedError("Token is missing its timestamps.", code="INVALID_TOKEN")

    if expires_at <= int(now_utc().replace(tzinfo=timezone.utc).timestamp()):
        raise UnauthorizedError("Token has expired.", code="TOKEN_EXPIRED")

    return TokenClaims(
        subject=subject, role=role, issued_at=issued_at, expires_at=expires_at
    )
