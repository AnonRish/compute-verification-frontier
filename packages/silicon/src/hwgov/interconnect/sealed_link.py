"""Sealed chip-to-chip link: the reference that ``ascon_frame`` and ``sealed_link`` must reproduce.

An inference-only design split over several chips sends attention operands and results between them. In the
clear, those wires are a matrix-multiplication unit for whoever holds the board. *The Feasibility of a
Hardwired Pause* §4.3 asks for one sealed package, or for encrypted and authenticated traffic with the keys on
each chip. This is the second option (docs/SEALED_LINK.md).

Every frame is Ascon-AEAD128 (NIST SP 800-232) under a pair key that only the two chips hold:

    nonce           = sender's session number (12 bytes) || frame counter, with the direction as its top bit
                      (4 bytes, little-endian)
    associated data = receiver's session number (12 bytes) || header byte, which is sent in the clear

Each chip draws its session number from its own random-number generator at every reset and sends it in the
clear. The sender's own number keeps nonces from repeating. The receiver's own number makes the frames of an
earlier session fail.
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass, field

KEY_BYTES = NONCE_BYTES = TAG_BYTES = RATE = 16
SID_BYTES = 12
CTR_MAX = 2**31 - 1
_IV = 0x00001000808C0001
_MASK = 2**64 - 1
_ROT = ((19, 28), (61, 39), (1, 6), (10, 17), (7, 41))


def _permute(s: list[int], rounds: int) -> None:
    for r in range(12 - rounds, 12):
        s[2] ^= 0xF0 - 0x0F * r
        s[0] ^= s[4]
        s[4] ^= s[3]
        s[2] ^= s[1]
        t = [s[i] ^ (~s[(i + 1) % 5] & s[(i + 2) % 5] & _MASK) for i in range(5)]
        t[1] ^= t[0]
        t[0] ^= t[4]
        t[3] ^= t[2]
        t[2] ^= _MASK
        for i, (a, b) in enumerate(_ROT):
            s[i] = t[i] ^ (t[i] >> a | t[i] << (64 - a) & _MASK) ^ (t[i] >> b | t[i] << (64 - b) & _MASK)


def _words(block: bytes) -> tuple[int, int]:
    return int.from_bytes(block[:8], "little"), int.from_bytes(block[8:], "little")


def _pad(data: bytes) -> bytes:
    return data + b"\x01" + bytes(RATE - 1 - len(data) % RATE)


def _aead(key: bytes, nonce: bytes, ad: bytes, data: bytes, decrypt: bool) -> tuple[bytes, bytes]:
    if len(key) != KEY_BYTES or len(nonce) != NONCE_BYTES:
        raise ValueError("Ascon-AEAD128 takes a 16-byte key and a 16-byte nonce")
    k0, k1 = _words(key)
    s = [_IV, k0, k1, *_words(nonce)]
    _permute(s, 12)
    s[3] ^= k0
    s[4] ^= k1
    if ad:
        padded = _pad(ad)
        for i in range(0, len(padded), RATE):
            a0, a1 = _words(padded[i : i + RATE])
            s[0] ^= a0
            s[1] ^= a1
            _permute(s, 8)
    s[4] ^= 1 << 63
    out = bytearray()
    full = len(data) // RATE * RATE
    for i in range(0, full + 1, RATE):
        block = data[i : i + RATE]
        rate = bytearray(s[0].to_bytes(8, "little") + s[1].to_bytes(8, "little"))
        mixed = bytes(a ^ b for a, b in zip(rate, block, strict=False))
        out += mixed
        rate[: len(block)] = block if decrypt else mixed
        if i < full:
            s[0], s[1] = _words(bytes(rate))
            _permute(s, 8)
        else:
            rate[len(block)] ^= 0x01
            s[0], s[1] = _words(bytes(rate))
    s[2] ^= k0
    s[3] ^= k1
    _permute(s, 12)
    return bytes(out), ((s[3] ^ k0) | (s[4] ^ k1) << 64).to_bytes(16, "little")


def seal(key: bytes, nonce: bytes, ad: bytes, plaintext: bytes) -> tuple[bytes, bytes]:
    """Ascon-AEAD128 encryption: (ciphertext, tag)."""
    return _aead(key, nonce, ad, plaintext, decrypt=False)


def unseal(key: bytes, nonce: bytes, ad: bytes, ciphertext: bytes, tag: bytes) -> bytes | None:
    """Ascon-AEAD128 decryption: the plaintext, or None when the tag is wrong."""
    plaintext, want = _aead(key, nonce, ad, ciphertext, decrypt=True)
    return plaintext if hmac.compare_digest(want, tag) else None


def frame_nonce(sender_sid: bytes, direction: int, counter: int) -> bytes:
    if len(sender_sid) != SID_BYTES or direction not in (0, 1) or not 0 <= counter <= CTR_MAX:
        raise ValueError("a frame nonce takes a 12-byte session number, a direction bit and a 31-bit counter")
    return sender_sid + (direction << 31 | counter).to_bytes(4, "little")


@dataclass
class LinkEnd:
    """One chip's end of the link, frame by frame. ``direction`` is 0 for frames this end sends, or 1."""

    key: bytes
    sid: bytes
    peer_sid: bytes
    direction: int
    sent: int = 0
    received: int = 0
    dead: bool = field(default=False)

    def send(self, header: int, payload: bytes) -> tuple[bytes, bytes]:
        """(ciphertext, tag) of the next frame."""
        if self.dead or self.sent == CTR_MAX:
            raise RuntimeError("the link is dead or out of nonces")
        nonce = frame_nonce(self.sid, self.direction, self.sent)
        self.sent += 1
        return seal(self.key, nonce, self.peer_sid + bytes([header]), payload)

    def receive(self, header: int, ciphertext: bytes, tag: bytes) -> bytes | None:
        """The payload of the next frame, or None. The first wrong frame kills this end for good."""
        if self.dead or self.received == CTR_MAX:
            return None
        nonce = frame_nonce(self.peer_sid, 1 - self.direction, self.received)
        payload = unseal(self.key, nonce, self.sid + bytes([header]), ciphertext, tag)
        if payload is None:
            self.dead = True
        else:
            self.received += 1
        return payload
