"""Password storage.

Passwords are hashed with scrypt, a memory-hard key derivation function, so
that a stolen database cannot be brute-forced cheaply the way a plain SHA-256
table can. Every password gets a fresh random salt, so two users who pick the
same password still get different stored values.

The cost parameters are written into the stored string. That means they can be
raised later for new passwords while old ones still verify, with no migration.

Stored format::

    scrypt$<cost>$<block_size>$<parallelism>$<salt-base64>$<key-base64>
"""

import base64
import hashlib
import hmac
import secrets

from app.domain.errors import ValidationError

ALGORITHM = "scrypt"
COST = 16_384  # scrypt N: CPU and memory cost
BLOCK_SIZE = 8  # scrypt r
PARALLELISM = 1  # scrypt p
SALT_BYTES = 16
KEY_BYTES = 64
SEPARATOR = "$"
_EXPECTED_FIELDS = 6

# scrypt needs roughly 128 * N * r bytes of working memory; give it headroom.
_MAX_MEMORY = 128 * COST * BLOCK_SIZE * 2


def _derive(password: str, salt: bytes, cost: int, block_size: int, parallelism: int, key_length: int) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=cost,
        r=block_size,
        p=parallelism,
        dklen=key_length,
        maxmem=max(_MAX_MEMORY, 128 * cost * block_size * 2),
    )


def hash_password(plain_text: str) -> str:
    """Hash a plain text password for storage.

    Raises:
        ValidationError: if the password is not a non-empty string.
    """
    if not isinstance(plain_text, str) or plain_text == "":
        raise ValidationError("A password is required.", details={"field": "password"})

    salt = secrets.token_bytes(SALT_BYTES)
    key = _derive(plain_text, salt, COST, BLOCK_SIZE, PARALLELISM, KEY_BYTES)

    return SEPARATOR.join(
        [
            ALGORITHM,
            str(COST),
            str(BLOCK_SIZE),
            str(PARALLELISM),
            base64.b64encode(salt).decode("ascii"),
            base64.b64encode(key).decode("ascii"),
        ]
    )


def verify_password(plain_text: str, stored_hash: str) -> bool:
    """Check a plain text password against a stored hash.

    Returns ``False`` - rather than raising - for any stored value that cannot
    be parsed, so a single corrupt row degrades one login attempt instead of
    taking down the endpoint.

    The comparison uses :func:`hmac.compare_digest`, so the time taken does not
    reveal how many bytes matched.
    """
    if not isinstance(plain_text, str) or plain_text == "":
        return False
    if not isinstance(stored_hash, str) or stored_hash == "":
        return False

    parts = stored_hash.split(SEPARATOR)
    if len(parts) != _EXPECTED_FIELDS:
        return False

    algorithm, cost_text, block_size_text, parallelism_text, salt_text, key_text = parts

    if algorithm != ALGORITHM:
        return False

    try:
        cost = int(cost_text)
        block_size = int(block_size_text)
        parallelism = int(parallelism_text)
    except ValueError:
        return False

    # scrypt requires N to be a power of two greater than 1.
    if cost < 2 or cost & (cost - 1) != 0 or block_size < 1 or parallelism < 1:
        return False

    try:
        salt = base64.b64decode(salt_text, validate=True)
        expected_key = base64.b64decode(key_text, validate=True)
    except (ValueError, base64.binascii.Error):
        return False

    if not salt or not expected_key:
        return False

    try:
        actual_key = _derive(plain_text, salt, cost, block_size, parallelism, len(expected_key))
    except (ValueError, MemoryError):
        # Cost parameters outside what this machine will allocate.
        return False

    return hmac.compare_digest(actual_key, expected_key)