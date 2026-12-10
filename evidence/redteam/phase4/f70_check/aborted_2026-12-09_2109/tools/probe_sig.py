"""Black-box probe: which message does signature.json sign? (my own sim trial)"""
import json
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

d = sys.argv[1]
seed = open(d + "/signing_key.bin", "rb").read()
sk = Ed25519PrivateKey.from_private_bytes(seed)
pk = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
sig = json.load(open(d + "/signature.json"))
print("pk match", pk == sig["public_key"])
head = sig["chain_head"]
for name, msg in [("hex-ascii", head.encode()), ("raw", bytes.fromhex(head))]:
    print(name, sk.sign(msg).hex() == sig["signature"])
