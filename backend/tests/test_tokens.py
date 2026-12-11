"""Specs for JWT access tokens.

Token verification is the single gate in front of every protected endpoint,
so these specs are written around the ways it can be attacked rather than
just the happy path.
"""

import base64
import json

import pytest

from app.domain.errors import UnauthorizedError
from app.security.tokens import sign_token, verify_token

SECRET = "test-secret-value-which-is-long-enough"


def b64url(payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


class TestSignToken:
    def test_produces_a_three_part_compact_token(self):
        token = sign_token(subject=1, role="USER", secret=SECRET, ttl_seconds=3600)

        assert len(token.split(".")) == 3

    def test_refuses_to_sign_without_a_secret(self):
        with pytest.raises(ValueError):
            sign_token(subject=1, role="USER", secret="", ttl_seconds=3600)


class TestVerifyToken:
    def test_round_trips_the_claims_it_was_given(self):
        token = sign_token(subject=42, role="ADMIN", secret=SECRET, ttl_seconds=3600)

        claims = verify_token(token, SECRET)

        assert claims.subject == 42
        assert claims.role == "ADMIN"

    def test_stamps_issued_at_and_expiry(self):
        claims = verify_token(
            sign_token(subject=1, role="USER", secret=SECRET, ttl_seconds=3600), SECRET
        )

        assert claims.expires_at == claims.issued_at + 3600

    def test_rejects_a_token_signed_with_a_different_secret(self):
        token = sign_token(subject=1, role="USER", secret=SECRET, ttl_seconds=3600)

        with pytest.raises(UnauthorizedError):
            verify_token(token, "some-other-secret")

    def test_rejects_a_token_whose_payload_was_edited(self):
        # The classic privilege escalation attempt: swap the payload for one
        # claiming ADMIN and reattach the original signature.
        token = sign_token(subject=1, role="USER", secret=SECRET, ttl_seconds=3600)
        header, _, signature = token.split(".")
        escalated = f"{header}.{b64url({'sub': 1, 'role': 'ADMIN', 'iat': 1, 'exp': 9999999999})}.{signature}"

        with pytest.raises(UnauthorizedError):
            verify_token(escalated, SECRET)

    def test_rejects_an_expired_token(self):
        token = sign_token(subject=1, role="USER", secret=SECRET, ttl_seconds=-10)

        with pytest.raises(UnauthorizedError):
            verify_token(token, SECRET)

    def test_rejects_the_alg_none_downgrade(self):
        header = b64url({"alg": "none", "typ": "JWT"})
        payload = b64url({"sub": 1, "role": "ADMIN", "iat": 1, "exp": 9999999999})

        with pytest.raises(UnauthorizedError):
            verify_token(f"{header}.{payload}.", SECRET)

    def test_rejects_an_algorithm_we_do_not_use(self):
        header = b64url({"alg": "HS512", "typ": "JWT"})
        payload = b64url({"sub": 1, "role": "ADMIN", "iat": 1, "exp": 9999999999})

        with pytest.raises(UnauthorizedError):
            verify_token(f"{header}.{payload}.c2ln", SECRET)

    @pytest.mark.parametrize(
        "bad", ["", "abc", "a.b", "a.b.c.d", "..", "not base64!.x.y", None, 12345]
    )
    def test_rejects_structurally_malformed_tokens(self, bad):
        # Every failure must be UnauthorizedError, never a TypeError that
        # would surface to the client as a 500.
        with pytest.raises(UnauthorizedError):
            verify_token(bad, SECRET)

    def test_rejects_a_correctly_signed_token_with_no_subject(self):
        # Signed by us, but unusable: there is no user to act as.
        import hashlib
        import hmac

        header = b64url({"alg": "HS256", "typ": "JWT"})
        payload = b64url({"iat": 1, "exp": 9999999999})
        signing_input = f"{header}.{payload}".encode("ascii")
        digest = hmac.new(SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()
        signature = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")

        with pytest.raises(UnauthorizedError):
            verify_token(f"{header}.{payload}.{signature}", SECRET)
