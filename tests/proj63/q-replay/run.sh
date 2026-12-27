#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Three independent functional boots of Q, without a performance workload.
set -euo pipefail
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1 GIT_OPTIONAL_LOCKS=0
here=$(dirname "$(realpath "$0")")
root=$(realpath "$here/../../..")
tools="$root/tests/proj63/stage4-scoped"
die() { echo "$*" >&2; exit 1; }
[[ $# -ge 1 && $# -le 2 && -n $1 ]] ||
    die "usage: bash run.sh {--check|EMPTY_WORK_DIR} [ORIGINAL_UDF]"
if [[ $# == 2 && ! -f $2 ]]; then die "Original UDF file not found"; fi
top=$(git -C "$root" rev-parse --show-toplevel 2>/dev/null) || top=
[[ $top == "$root" ]] || die "Use a Git checkout for boots. For a TAR snapshot run make review."
[[ -z $(git -C "$root" status --porcelain) ]] || die "Git checkout is not clean"
FROZEN_SHA=$(git -C "$root" rev-parse HEAD)
export FROZEN_SHA CPUS=6 CPU_MASK=0,2,4,6,8,10,12
export LINUX_TAR="$HOME/proj63-runtime/cache/linux-6.18.tar.xz"
export QEMU_ROOT="$HOME/proj63-runtime/qemu"

# Exercise the actual loader and KVM API without creating a VM or a work directory.
for tool in python3 make gcc ld bc bison flex perl file busybox patch tar xz flock taskset timeout; do
    command -v "$tool" >/dev/null || die "Missing command: $tool"
done
[[ -r $LINUX_TAR ]] || die "Missing Linux 6.18 archive: $LINUX_TAR"
echo "9106a4605da9e31ff17659d958782b815f9591ab308d03b0ee21aad6c7dced4b  $LINUX_TAR" |
    sha256sum --quiet --strict -c -
file "$(command -v busybox)" | grep -q 'statically linked' || die "Need static busybox"
[[ -f $(gcc -print-file-name=libc.a) ]] || die "Need static glibc for the UDF guest"
q=$QEMU_ROOT
for data in usr/share/seabios/bios-256k.bin usr/share/qemu/linuxboot.bin; do
    [[ -s "$q/$data" ]] || die "Missing firmware: $q/$data"
done
qemu="$q/usr/bin/qemu-system-x86_64"
[[ -x $qemu ]] || die "Missing QEMU executable: $qemu"
LD_LIBRARY_PATH="$q/usr/lib/x86_64-linux-gnu:$q/lib/x86_64-linux-gnu" \
    "$qemu" -accel help | grep -x kvm >/dev/null || die "Check QEMU dynamic libraries and KVM backend"
[[ -r /dev/kvm && -w /dev/kvm ]] || die "Need read/write access to /dev/kvm"
python3 -IB - <<'PY'
import fcntl, os, sys
if sys.version_info < (3, 10) or os.uname().machine != "x86_64":
    sys.exit("Need x86-64 Linux and Python 3.10+")
if not set(map(int, os.environ["CPU_MASK"].split(","))) <= os.sched_getaffinity(0):
    sys.exit("Need logical CPUs " + os.environ["CPU_MASK"])
with open("/dev/kvm", "r+b", buffering=0) as kvm:
    if fcntl.ioctl(kvm, 0xAE00) != 12:  # KVM_GET_API_VERSION
        sys.exit("Unsupported KVM API")
PY
if [[ $1 == --check ]]; then
    python3 -IB "$here/udf.py" check "$root" "${@:2}"
    echo "Q prerequisites passed. No builds or guest boots."
    exit 0
fi
work=$(realpath -m -- "$1")
[[ "$work/" != "$root/"* && $work != *[[:space:],]* ]] ||
    die "Use a directory outside the checkout, without spaces or commas"
mkdir -p "$HOME/.cache/kernadapt-proj63"
exec 9>>"$HOME/.cache/kernadapt-proj63/host-heavy.lock"
flock -xn 9 || die "Host heavy-work lock busy"
mkdir -p "$work"
[[ -z $(find "$work" -mindepth 1 -print -quit) ]] || die "Output directory is not empty"
trap 'echo "Q replay failed at line $LINENO. Logs retained in $work" >&2' ERR
printf '%s\n' "$FROZEN_SHA" > "$work/revision"
export S="$work" T="$root/tests/proj63/stage3"
shift
python3 -IB "$here/udf.py" prepare "$work" "$@"

for profile in release debug; do
    fixture=none
    args=()
    if [[ $profile == debug ]]; then fixture=off; args=(1); fi
    d="$work/Q-$profile"
    echo "$(date -Is) Q $profile"
    bash "$tools/prepare.sh" "$d" reference "$profile" "$fixture" > "$d.prep" 2>&1
    bash "$tools/build.sh" "$d" > "$d.build" 2>&1
    test ! -s "$d/receipt/git-status"
    test ! -s "$d/receipt/git-diff"
    bash "$tools/boot.sh" "$d" "$d-boot" "${args[@]}"
    test -s "$d-boot/accepted"
    sha256sum --strict --quiet -c "$d-boot/serial.sha256"
    sha256sum --strict --quiet -c "$d-boot/boot-inputs.sha256"
done

echo "$(date -Is) Q UDF"
bash "$work/qplain.sh" plain > "$work/udf.log" 2>&1
(cd "$work/plain"; sha256sum --quiet --strict -c files.sha256)
cmp "$work/revision" "$work/plain/checkout"
test ! -s "$work/plain/worktree"
python3 -IB "$here/udf.py" verify "$work"
test "$(git -C "$root" rev-parse HEAD)" = "$FROZEN_SHA"
test -z "$(git -C "$root" status --porcelain)"
(cd "$work"; sha256sum Q-{release,debug}/bzImage plain/{bzImage,plain.cpio,mount/serial.log} \
    results/stage3.udf Q-{release,debug}-boot/serial.log media.json revision > artifacts.sha256)
date -Is > "$work/accepted"
echo "Q functional replay passed: $work"
