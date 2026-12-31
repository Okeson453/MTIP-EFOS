"""Real Solana Ed25519 and EVM secp256k1 signing primitives."""

from __future__ import annotations

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.asymmetric.utils import (
    Prehashed,
    decode_dss_signature,
    encode_dss_signature,
)
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from mtip.signer.keccak import keccak256

SECP256K1_ORDER = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141


def sign_solana(message: bytes, secret: bytes) -> bytes:
    key = Ed25519PrivateKey.from_private_bytes(_ed25519_seed(secret))
    return key.sign(message)


def verify_solana(message: bytes, signature: bytes, public_key: bytes) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, message)
    except (InvalidSignature, ValueError):
        return False
    return True


def solana_public_key(secret: bytes) -> bytes:
    key = Ed25519PrivateKey.from_private_bytes(_ed25519_seed(secret))
    return key.public_key().public_bytes_raw()


def sign_evm_digest(digest: bytes, secret: bytes) -> bytes:
    if len(digest) != 32:
        raise ValueError("EVM digest must be 32 bytes")
    private_key = ec.derive_private_key(int.from_bytes(_evm_secret(secret), "big"), ec.SECP256K1())
    der = private_key.sign(digest, ec.ECDSA(Prehashed(SHA256()), deterministic_signing=True))
    r_value, s_value = decode_dss_signature(der)
    if s_value > SECP256K1_ORDER // 2:
        s_value = SECP256K1_ORDER - s_value
    return encode_dss_signature(r_value, s_value)


def sign_evm_message(message: bytes, secret: bytes) -> bytes:
    return sign_evm_digest(keccak256(message), secret)


def sign_evm_raw(digest: bytes, secret: bytes) -> bytes:
    """Return r||s||yParity for an EIP-1559 digest. The private key never leaves this process."""
    der = sign_evm_digest(digest, secret)
    r_value, s_value = decode_dss_signature(der)
    public_key = evm_public_key(secret)
    for recovery_id in (0, 1):
        recovered = recover_evm_public_key(digest, r_value, s_value, recovery_id)
        if recovered == public_key:
            return r_value.to_bytes(32, "big") + s_value.to_bytes(32, "big") + bytes([recovery_id])
    raise ValueError("EVM signature recovery id could not be determined")


def recover_evm_public_key(digest: bytes, r_value: int, s_value: int, recovery_id: int) -> bytes:
    if recovery_id not in {0, 1, 2, 3}:
        raise ValueError("recovery id must be 0-3")
    x_coord = r_value + (recovery_id // 2) * SECP256K1_ORDER
    if x_coord >= _SECP256K1_P:
        raise ValueError("recovery x-coordinate is outside the field")
    y_sq = (pow(x_coord, 3, _SECP256K1_P) + 7) % _SECP256K1_P
    y_coord = pow(y_sq, (_SECP256K1_P + 1) // 4, _SECP256K1_P)
    if y_coord % 2 != recovery_id % 2:
        y_coord = _SECP256K1_P - y_coord
    point_r = (x_coord, y_coord)
    r_inv = pow(r_value, -1, SECP256K1_ORDER)
    z_value = int.from_bytes(digest, "big")
    s_r = _point_mul(s_value, point_r)
    z_g = _point_mul(z_value, (_SECP256K1_GX, _SECP256K1_GY))
    if z_g is None:
        raise ValueError("digest point multiplication failed")
    neg_z_g = (z_g[0], (-z_g[1]) % _SECP256K1_P)
    recovered = _point_mul(r_inv, _point_add(s_r, neg_z_g))
    if recovered is None:
        raise ValueError("public key recovery failed")
    return b"\x04" + recovered[0].to_bytes(32, "big") + recovered[1].to_bytes(32, "big")


_SECP256K1_P = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
_SECP256K1_GX = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
_SECP256K1_GY = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8

_Point = tuple[int, int] | None


def _point_add(left: _Point, right: _Point) -> _Point:
    if left is None:
        return right
    if right is None:
        return left
    x1, y1 = left
    x2, y2 = right
    if x1 == x2 and (y1 + y2) % _SECP256K1_P == 0:
        return None
    if left == right:
        slope = (3 * x1 * x1) * pow(2 * y1, -1, _SECP256K1_P) % _SECP256K1_P
    else:
        slope = (y2 - y1) * pow(x2 - x1, -1, _SECP256K1_P) % _SECP256K1_P
    x3 = (slope * slope - x1 - x2) % _SECP256K1_P
    y3 = (slope * (x1 - x3) - y1) % _SECP256K1_P
    return x3, y3


def _point_mul(scalar: int, point: _Point) -> _Point:
    result: _Point = None
    addend = point
    value = scalar % SECP256K1_ORDER
    while value:
        if value & 1:
            result = _point_add(result, addend)
        addend = _point_add(addend, addend)
        value >>= 1
    return result


def evm_public_key(secret: bytes) -> bytes:
    private_key = ec.derive_private_key(int.from_bytes(_evm_secret(secret), "big"), ec.SECP256K1())
    return private_key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def _ed25519_seed(secret: bytes) -> bytes:
    if len(secret) == 32:
        return secret
    if len(secret) == 64:
        seed = secret[:32]
        derived = Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes_raw()
        if derived != secret[32:]:
            raise ValueError("Solana 64-byte secret public key does not match the seed")
        return seed
    raise ValueError("Solana secret must be 32 or 64 bytes")


def _evm_secret(secret: bytes) -> bytes:
    if len(secret) != 32:
        raise ValueError("EVM secret must be 32 bytes")
    value = int.from_bytes(secret, "big")
    if value <= 0 or value >= SECP256K1_ORDER:
        raise ValueError("EVM secret is outside the secp256k1 range")
    return secret
