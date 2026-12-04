#!/usr/bin/env bash
# Phase 2C T1d: re-run gcov on the -O0 --coverage build's existing .gcda, from the COMPILE directory
# (the first gcov call in t1d_sanitizer_seq.py ran from gcov-out/ and could not resolve the relative
# source path ../../blocks/frame/lin_frame.h, producing a header-only lin_frame.h.gcov).
#   bash gcov_rerun.sh OUT_DIR
set -eu
OUT=$1
SRC=/var/tmp/cvf-phase2c/gcov/verifier/src
cd "$SRC"
gcov -o /var/tmp/cvf-phase2c/gcov /var/tmp/cvf-phase2c/gcov/cp_verify.gcov-cp_verify.gcda > /tmp/p2c_gcov_stdout.txt 2>&1 || echo "gcov exit=$?"
echo "gcov wrote: $(ls *.gcov | wc -l) files"
mkdir -p "$OUT"
cp lin_frame.h.gcov "$OUT/lin_frame.h.gcov"
echo "--- lin_frame.h.gcov lines 170-180 (count:line:source) ---"
grep -E '^ *[^:]+: *17[0-9]:' lin_frame.h.gcov
