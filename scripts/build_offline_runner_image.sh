#!/usr/bin/env bash
# Fallback for Linux hosts that cannot pull gcc:13.3.0 from Docker Hub (e.g. restricted networks).
# Packs the host's own g++ toolchain into a minimal root filesystem and imports it as
# skill-issue-runner:local. The normal path is: docker build -t skill-issue-runner:local runner/
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/usr/bin" "$STAGE/usr/lib" "$STAGE/usr/lib64"
ln -s usr/bin "$STAGE/bin"; ln -s usr/lib "$STAGE/lib"; ln -s usr/lib64 "$STAGE/lib64"

copy() { for p in "$@"; do [ -e "$p" ] || continue; mkdir -p "$STAGE$(dirname "$p")"; cp -a "$p" "$STAGE$p"; done; }
deps() { for b in "$@"; do ldd "$b" 2>/dev/null | grep -oE '/[^ ]+' | while read -r l; do
  case "$l" in */ld-linux*) copy "$l" "$(readlink -f "$l")";;
  *) mkdir -p "$STAGE/usr/lib/$TRIPLE"; cp -L "$l" "$STAGE/usr/lib/$TRIPLE/$(basename "$l")";; esac; done; done; }

GXX="$(readlink -f "$(command -v g++)")"
GCCVER="$("$GXX" -dumpversion)"
TRIPLE="$("$GXX" -dumpmachine)"
BINS=(/usr/bin/sh /usr/bin/dash /usr/bin/timeout /usr/bin/head /usr/bin/cat /usr/bin/date /usr/bin/rm /usr/bin/env
      "$GXX" /usr/bin/g++ /usr/bin/as /usr/bin/ld /usr/bin/ld.bfd "/usr/bin/$TRIPLE-as" "/usr/bin/$TRIPLE-ld" "/usr/bin/$TRIPLE-ld.bfd")
for b in "${BINS[@]}"; do copy "$b" "$(readlink -f "$b" 2>/dev/null || echo "$b")"; done
ln -sf "$(basename "$GXX")" "$STAGE/usr/bin/g++"
copy /usr/lib/gcc "/usr/libexec/gcc" /usr/include
deps "${BINS[@]/#/}" $(find "/usr/libexec/gcc/$TRIPLE/$GCCVER" -maxdepth 1 -type f -perm -u+x)
LIB="/usr/lib/$TRIPLE"
copy $LIB/crt1.o $LIB/crti.o $LIB/crtn.o $LIB/Scrt1.o $LIB/libc.so $LIB/libc.so.6 $LIB/libc_nonshared.a \
     $LIB/libm.so $LIB/libm.so.6 $LIB/libmvec.so* $LIB/libm.a $LIB/libmvec.a $LIB/libstdc++.so* $LIB/libgcc_s.so* $LIB/libubsan.so* \
     $LIB/libdl.so* $LIB/libpthread.so* $LIB/librt.so* $LIB/ld-linux-x86-64.so.2 /usr/lib64/ld-linux-x86-64.so.2
mkdir -p "$STAGE/tmp" "$STAGE/job" "$STAGE/out" "$STAGE/etc" "$STAGE/opt/runner"
echo "nobody:x:65534:65534:nobody:/nonexistent:/usr/sbin/nologin" > "$STAGE/etc/passwd"
install -m 0555 "$ROOT/runner/entry.sh" "$STAGE/opt/runner/entry.sh"
tar -C "$STAGE" -c . | docker import --change 'USER 65534:65534' --change 'WORKDIR /tmp' --change 'ENV PATH=/usr/local/bin:/usr/bin:/bin' - skill-issue-runner:local
echo "built skill-issue-runner:local from host toolchain (g++ $GCCVER)"
