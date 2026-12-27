#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Create a new, disposable GROUP + SOLO tree. No compilation or boot.
set -euo pipefail
export LC_ALL=C
here=$(dirname "$(realpath "$0")")
root=$(realpath "$here/../../..")
out=$(realpath -m "${1:?new directory outside checkout}")
[[ ! -e $out ]]
extra="$root/kernel/patches/stage5-solo"
(cd "$extra"; sha256sum --strict -c series.sha256)
bash "$root/tests/proj63/stage4-enhanced/assemble.sh" "$out"
p="$out/kernel/patches/stage4-scoped"
cp "$extra/0008-solo-owner.patch" "$p/"
cat "$extra/series.sha256" >> "$p/series.sha256"
(cd "$p"; sha256sum --strict -c series.sha256)
s="$out/tests/proj63/stage4-scoped/prepare.sh"
test "$(grep -c '^cfg -d PROJ63_GROUP_UDF' "$s")" = 1
sed -i '/^cfg -d PROJ63_GROUP_UDF/a if [[ $arm == group || $arm == both ]]; then cfg -e PROJ63_GROUP_SOLO; fi' "$s"
test "$(grep -c 'cfg -e PROJ63_GROUP_SOLO' "$s")" = 1
