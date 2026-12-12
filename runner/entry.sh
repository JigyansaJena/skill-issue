#!/bin/sh
# Fixed entrypoint baked into the runner image. It never receives user-controlled strings:
# the host CLI passes only allow-listed tokens (std, sanitize flag, integer limits).
# Usage: entry.sh <c++17|c++20> <0|1 sanitize> <time_limit_s> <n_tests>
set -u
export PATH=/usr/local/bin:/usr/bin:/bin TMPDIR=/tmp HOME=/tmp
cd /tmp || exit 2
STD="$1"; SAN="$2"; TL="$3"; N="$4"
case "$STD" in c++17|c++20) ;; *) echo "bad std" > /out/error.txt; exit 2;; esac
case "$SAN" in 0|1) ;; *) echo "bad flag" > /out/error.txt; exit 2;; esac
case "$TL" in [1-9]|10) ;; *) echo "bad tl" > /out/error.txt; exit 2;; esac
case "$N" in [1-8]) ;; *) echo "bad n" > /out/error.txt; exit 2;; esac

if [ "$SAN" = "1" ]; then
  FLAGS="-O0 -g -std=$STD -fsanitize=undefined -fno-sanitize-recover=undefined"
else
  FLAGS="-O2 -std=$STD"
fi

# Bounded compilation. Binary lives on the tmpfs only.
timeout -s KILL 30 g++ $FLAGS -o /tmp/main /job/main.cpp 2> /tmp/compile.txt
echo "$?" > /out/compile_status.txt
head -c 8000 /tmp/compile.txt > /out/compile_log.txt
[ "$(cat /out/compile_status.txt)" = "0" ] || exit 0

i=0
while [ "$i" -lt "$N" ]; do
  start=$(date +%s%N)
  # stdout goes to the size-capped tmpfs; only the first 64 KiB is copied out.
  timeout -s KILL "$TL" /tmp/main < "/job/in_$i.txt" > /tmp/out.raw 2> /tmp/err.txt
  echo "$?" > "/out/rc_$i.txt"
  end=$(date +%s%N)
  echo "$(( (end - start) / 1000000 ))" > "/out/time_$i.txt"
  head -c 65536 /tmp/out.raw > "/out/out_$i.txt"
  head -c 8000 /tmp/err.txt > "/out/err_$i.txt"
  rm -f /tmp/out.raw /tmp/err.txt
  i=$((i + 1))
done
exit 0
