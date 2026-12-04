"""Run ONE command under RLIMIT_AS and a timeout; print one JSON object about it (Linux, stdlib).

    python3 measure_child.py AS_BYTES TIMEOUT_S CMD ...

stdout and stderr are streamed and counted, never held whole: only the last 4 KiB of stdout and
the first 600 bytes of stderr are kept. ru_maxrss is this child's alone (fresh parent).
On timeout the child's process group gets SIGKILL (only the process this script started).
"""
import json
import os
import resource
import signal
import subprocess
import sys
import threading
import time


def pump(fd, keep_tail, store):
    total, head, tail = 0, b"", b""
    while True:
        b = os.read(fd, 1 << 16)
        if not b:
            break
        total += len(b)
        if len(head) < 600:
            head += b[: 600 - len(head)]
        tail = (tail + b)[-4096:] if keep_tail else tail
    store.update(total=total, head=head, tail=tail)


def main():
    as_bytes, timeout, cmd = int(sys.argv[1]), float(sys.argv[2]), sys.argv[3:]

    def pre():
        os.setpgrp()
        if as_bytes > 0:
            resource.setrlimit(resource.RLIMIT_AS, (as_bytes, as_bytes))

    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=pre)
    so, se = {}, {}
    th = [threading.Thread(target=pump, args=(p.stdout.fileno(), True, so)),
          threading.Thread(target=pump, args=(p.stderr.fileno(), False, se))]
    for t in th:
        t.start()
    timed_out = False
    try:
        p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
    for t in th:
        t.join()
    wall = time.perf_counter() - t0
    u = resource.getrusage(resource.RUSAGE_CHILDREN)
    rc = p.returncode
    print(json.dumps({
        "exit": None if timed_out else rc,
        "signal": -rc if (rc is not None and rc < 0) else None,
        "timed_out": timed_out,
        "stdout_bytes": so.get("total", 0), "stdout_tail": so.get("tail", b"").decode("utf-8", "replace"),
        "stderr_bytes": se.get("total", 0), "stderr_head": se.get("head", b"").decode("utf-8", "replace"),
        "wall_s": round(wall, 4), "maxrss_kib": u.ru_maxrss,
        "user_s": round(u.ru_utime, 3), "sys_s": round(u.ru_stime, 3),
    }))


if __name__ == "__main__":
    main()
