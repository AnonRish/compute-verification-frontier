"""How many bytes closure.traffic.iter_pcap allocates for one pcap record that declares a hostile length.

    python -I alloc_probe.py <path to packages/pilot/src> <declared length in bytes>

Writes a 24-byte header, one record header declaring the length, and 64 bytes of data to a temporary file, then
reads it with tracemalloc on. Run on the pre-fix reader (a worktree of the commit before the fix) and on the fixed one.
"""
import struct, sys, tempfile, tracemalloc, pathlib
sys.path.insert(0, sys.argv[1])
from closure import traffic as TR
n = int(sys.argv[2])
hdr = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
with tempfile.TemporaryDirectory() as td:
    p = pathlib.Path(td) / "h.pcap"
    p.write_bytes(hdr + struct.pack("<IIII", 1, 0, n, n) + b"\x00" * 64)
    st = TR.PcapStats()
    tracemalloc.start()
    list(TR.iter_pcap(p, st))
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
print(f"declared record length {n} B: peak traced allocation {peak/2**20:.1f} MiB; counted {st.unparsed_packets}")
