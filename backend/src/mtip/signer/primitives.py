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


def evm_public_key(secret: bytes) -> bytes:
    private_key = ec.derive_private_key(int.from_bytes(_evm_secret(secret), "big"), ec.SECP256K1())
    return private_key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def _ed25519_seed(secret: bytes) -> bytes:
    if len(secret) == 32:
        return secret
    if len(secret) == 64:
        return secret[:32]
    raise ValueError("Solana secret must be 32 or 64 bytes")


def _evm_secret(secret: bytes) -> bytes:
    if len(secret) != 32:
        raise ValueError("EVM secret must be 32 bytes")
    value = int.from_bytes(secret, "big")
    if value <= 0 or value >= SECP256K1_ORDER:
        raise ValueError("EVM secret is outside the secp256k1 range")
    return secret
