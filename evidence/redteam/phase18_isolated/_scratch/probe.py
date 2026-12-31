import sys
sys.stdout.reconfigure(encoding="utf-8")
import py_ecc
import py_ecc.bls.point_compression as pc
import py_ecc.optimized_bls12_381 as o
print("point_compression:", [x for x in dir(pc) if not x.startswith("_")])
print("curve_order", o.curve_order)
print("field_modulus", o.field_modulus)
import py_ecc.bls.hash_to_curve as h2c
print("h2c:", [x for x in dir(h2c) if not x.startswith("_")])
import py_ecc.bls.g2_primitives as g2p
print("g2p:", [x for x in dir(g2p) if not x.startswith("_")])
from py_ecc.bls import G2Basic
print("G2Basic:", [x for x in dir(G2Basic) if not x.startswith("_")])
