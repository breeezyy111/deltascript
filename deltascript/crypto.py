"""Password-based file encryption using only the Python standard library.

Format: MAGIC | salt (16) | nonce (16) | ciphertext | tag (32)

- Keys: PBKDF2-HMAC-SHA256 (600,000 rounds) turns the password + salt into
  a 32-byte encryption key and a 32-byte authentication key.
- Encryption: keyed BLAKE2b in counter mode as a stream cipher.
- Authentication: HMAC-SHA256 over everything before the tag, so a wrong
  password or a modified file is detected before anything is written.

This is a standard construction built from well-studied parts, but it has
not been independently audited. Don't rely on it for high-stakes secrets.
"""

import hashlib
import hmac
import secrets

MAGIC = b"DSENC1\n"
EXTENSION = ".dsenc"
ITERATIONS = 600_000
SALT_SIZE = 16
NONCE_SIZE = 16
TAG_SIZE = 32
BLOCK = 64


class DecryptionError(Exception):
    pass


def pbkdf2_sha256_pure(password, salt, iterations, dklen):
    """PBKDF2-HMAC-SHA256 (RFC 8018) for Pythons without hashlib.pbkdf2_hmac."""
    block = 64
    if len(password) > block:
        password = hashlib.sha256(password).digest()
    password = password.ljust(block, b"\0")
    inner = hashlib.sha256(bytes(b ^ 0x36 for b in password))
    outer = hashlib.sha256(bytes(b ^ 0x5C for b in password))

    def prf(data):
        i, o = inner.copy(), outer.copy()
        i.update(data)
        o.update(i.digest())
        return o.digest()

    out = b""
    counter = 1
    while len(out) < dklen:
        u = prf(salt + counter.to_bytes(4, "big"))
        acc = int.from_bytes(u, "big")
        for _ in range(iterations - 1):
            u = prf(u)
            acc ^= int.from_bytes(u, "big")
        out += acc.to_bytes(32, "big")
        counter += 1
    return out[:dklen]


def _pbkdf2_default(password, salt, iterations, dklen):
    if hasattr(hashlib, "pbkdf2_hmac"):
        return hashlib.pbkdf2_hmac("sha256", password, salt, iterations, dklen=dklen)
    return pbkdf2_sha256_pure(password, salt, iterations, dklen)


# Replaceable: the browser version swaps in the browser's built-in (much faster) PBKDF2.
pbkdf2 = _pbkdf2_default


def _derive_keys(password, salt):
    key = pbkdf2(password.encode("utf-8"), salt, ITERATIONS, 64)
    return key[:32], key[32:]


def _xor_stream(key, nonce, data):
    if not data:
        return b""
    blocks = (len(data) + BLOCK - 1) // BLOCK
    stream = b"".join(
        hashlib.blake2b(nonce + i.to_bytes(8, "big"), key=key, digest_size=BLOCK).digest()
        for i in range(blocks)
    )[:len(data)]
    mixed = int.from_bytes(data, "big") ^ int.from_bytes(stream, "big")
    return mixed.to_bytes(len(data), "big")


def is_encrypted(data):
    return data.startswith(MAGIC)


def encrypt(data, password):
    salt = secrets.token_bytes(SALT_SIZE)
    nonce = secrets.token_bytes(NONCE_SIZE)
    enc_key, mac_key = _derive_keys(password, salt)
    body = MAGIC + salt + nonce + _xor_stream(enc_key, nonce, data)
    return body + hmac.new(mac_key, body, hashlib.sha256).digest()


def decrypt(blob, password):
    if not is_encrypted(blob):
        raise DecryptionError("this is not a DeltaScript encrypted file")
    header = len(MAGIC) + SALT_SIZE + NONCE_SIZE
    if len(blob) < header + TAG_SIZE:
        raise DecryptionError("the encrypted file is damaged (too short)")
    salt = blob[len(MAGIC):len(MAGIC) + SALT_SIZE]
    nonce = blob[len(MAGIC) + SALT_SIZE:header]
    body, tag = blob[:-TAG_SIZE], blob[-TAG_SIZE:]
    enc_key, mac_key = _derive_keys(password, salt)
    if not hmac.compare_digest(tag, hmac.new(mac_key, body, hashlib.sha256).digest()):
        raise DecryptionError("wrong password, or the file has been changed")
    return _xor_stream(enc_key, nonce, body[header:])
