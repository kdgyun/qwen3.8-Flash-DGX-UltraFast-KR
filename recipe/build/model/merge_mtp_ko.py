#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""KR edition: put the retrained MTP drafter tensors into a copy of the base extra-tensor file.

Every tensor in --mtp must exist in --base with the same dtype and shape, so the output keeps
the base header and byte layout and only those tensors' bytes change. The base file is only
read. Standard library only; the copy streams, so memory use stays small.
"""

from __future__ import annotations

import argparse
import json
import os
import struct

CHUNK = 8 << 20


def header(path: str) -> tuple[dict, int]:
    with open(path, "rb") as fh:
        n = struct.unpack("<Q", fh.read(8))[0]
        hdr = json.loads(fh.read(n))
    hdr.pop("__metadata__", None)
    return hdr, 8 + n


def copy(src, dst, start: int, length: int) -> None:
    src.seek(start)
    while length:
        b = src.read(min(CHUNK, length))
        if not b:
            raise OSError("short read")
        dst.write(b)
        length -= len(b)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", required=True, help="pinned base model_extra_tensors.safetensors")
    ap.add_argument("--mtp", required=True, help="mtp-dense-ko-v1.safetensors")
    ap.add_argument("--out", required=True, help="new file; must not exist")
    a = ap.parse_args()
    assert not os.path.exists(a.out), f"output already exists: {a.out}"

    base_hdr, base_data = header(a.base)
    mtp_hdr, mtp_data = header(a.mtp)
    assert mtp_hdr, "no tensors in --mtp"
    for name, info in mtp_hdr.items():
        assert name.startswith("mtp."), f"not an MTP tensor: {name}"
        assert name in base_hdr, f"not in the base file: {name}"
        b = base_hdr[name]
        assert (info["dtype"], info["shape"]) == (b["dtype"], b["shape"]), name
        assert info["data_offsets"][1] - info["data_offsets"][0] == b["data_offsets"][1] - b["data_offsets"][0], name

    spans = sorted((base_hdr[n]["data_offsets"][0], base_hdr[n]["data_offsets"][1], n) for n in mtp_hdr)
    end = os.path.getsize(a.base) - base_data
    tmp = a.out + ".partial"
    with open(a.base, "rb") as src, open(a.mtp, "rb") as new, open(tmp, "xb") as dst:
        copy(src, dst, 0, base_data)  # base header, unchanged
        pos = 0
        for start, stop, name in spans:
            assert start >= pos, f"overlapping tensors at {name}"
            copy(src, dst, base_data + pos, start - pos)
            s = mtp_hdr[name]["data_offsets"][0]
            copy(new, dst, mtp_data + s, stop - start)
            pos = stop
        copy(src, dst, base_data + pos, end - pos)
    assert os.path.getsize(tmp) == os.path.getsize(a.base)
    os.chmod(tmp, 0o644)
    os.replace(tmp, a.out)
    print(f"Replaced {len(spans)} of {len(base_hdr)} tensors with the retrained MTP drafter: {a.out}")


if __name__ == "__main__":
    main()
