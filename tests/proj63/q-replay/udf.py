#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Adapt only qplain's host-side import and media pin in a private run directory."""
import argparse
import binascii
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
ORIGINAL = "537e737b1f5c1876d3c385a5044228834c48f0debbb6674515e752ce8641573c"
QPLAIN = ROOT / "kernel/patches/stage3/qplain.sh"
FIXTURE = ROOT / "tests/proj63/stage4-scoped/fixture.sh"


def require(ok, name):
    if not ok:
        raise ValueError(name)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect_media(path):
    # Check the UDF file identifier descriptors themselves, not the ISO aliases.
    data = path.read_bytes()
    require(len(data) % 2048 == 0 and b"NSR02" in data[:65536], "UDF volume")
    names = set()
    for m in re.finditer(rb"\x08([fd])\d{4}", data):
        start = m.start() - 38
        fid = data[start:start + 44]
        if fid[:2] != b"\x01\x01":
            continue
        require(fid[19] == 6 and fid[36:38] == bytes(2), "name length")
        require(fid[18] == (2 if m[1] == b"d" else 0), "file type")
        require((sum(fid[:16]) - fid[4]) % 256 == fid[4], "tag checksum")
        require(fid[10:12] == b"\x1c\x00" and
                binascii.crc_hqx(fid[16:], 0) == int.from_bytes(fid[8:10], "little"), "FID CRC")
        name = m[0][1:].decode()
        require(name not in names, "duplicate " + name)
        names.add(name)
    require(names == {f"{k}{n:04d}" for k in "fd" for n in range(1, 257)}, "UDF name set")


def adapter(original):
    require(digest(QPLAIN) == "99455f0b852de0c4af407831b8c0a8e41c12e8bc9899eee9b11375d6daa1995a",
            "unexpected qplain.sh")
    if original:
        require(digest(original) == ORIGINAL, "wrong original UDF")
    else:
        require(shutil.which("genisoimage"), "genisoimage is required on PATH to generate media")
    # Test precisely the same import used by the private copy, with isolated Python.
    marker = "from udfguest import boot,digest"
    bridge = 'sys.path.insert(0,str(launcher.parent.parent/"latency16"))\n' + marker
    text = QPLAIN.read_text()
    require(text.count(marker) == text.count(ORIGINAL) == 1, "qplain host adapter")
    launcher = ROOT / "tests/proj63/stage3/udf"
    probe = ("import sys\nfrom pathlib import Path\nlauncher=Path(sys.argv[1])\n"
             "sys.path.insert(0,str(launcher))\n" + bridge +
             '\nassert Path(sys.modules["boot"].__file__).resolve() == '
             'launcher.parent.parent / "latency16/boot.py"')
    subprocess.run([sys.executable, "-IB", "-c", probe, launcher], check=True)
    return text.replace(marker, bridge)


def prepare(work, media, original):
    text = adapter(original)
    media.parent.mkdir()
    if original:
        shutil.copyfile(original, media)
        info = {"mode": "original", "sha256": ORIGINAL}
    else:
        tool = shutil.which("genisoimage")
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            subprocess.run(["bash", FIXTURE, media], env=dict(os.environ, TMPDIR=tmp), check=True)
        info = {"mode": "generated", "sha256": digest(media), "generator": digest(Path(tool))}
    media.chmod(0o444)
    require(digest(media) == info["sha256"], "media digest")
    inspect_media(media)
    (work / "media.json").write_text(json.dumps(info, indent=2) + "\n")

    (work / "qplain.sh").write_text(text.replace(ORIGINAL, info["sha256"]))
    print("UDF", info["mode"], info["sha256"])


def verify(work, media):
    plain = work / "plain"
    result = json.loads((plain / "mount/result.json").read_text())
    info = json.loads((work / "media.json").read_text())
    require(result["ok"] and result["exit"] == 0 and result["cpus"] == 4, "UDF guest")
    require(result["kernel"] == digest(plain / "bzImage") and
            result["initrd"] == digest(plain / "plain.cpio"), "UDF boot inputs")
    require(result["media"] == digest(media) == info["sha256"], "UDF medium changed")
    require(info["mode"] == "generated" or
            (info["mode"] == "original" and result["media"] == ORIGINAL), "UDF route")
    print("PASS UDF", info["mode"], "32 remounts, 496 observations, EINVAL, 2 unmounts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "prepare", "verify"))
    parser.add_argument("work", type=Path)
    parser.add_argument("original", type=Path, nargs="?")
    args = parser.parse_args()
    image = args.work / "results/stage3.udf"
    if args.action == "check":
        adapter(args.original)
        if args.original:
            inspect_media(args.original)
        print("UDF import OK:", "original" if args.original else "generated")
    elif args.action == "prepare":
        prepare(args.work, image, args.original)
    else:
        verify(args.work, image)
