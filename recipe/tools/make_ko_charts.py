#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""KR edition: compare UltraFast and UltraFast-KR from the numbers in docs/results/ko.

Writes docs/results/ko/summary.csv and docs/assets/ko/ultrafast-kr.png.
Run: uv run --with matplotlib --with SciencePlots python recipe/tools/make_ko_charts.py
"""

from __future__ import annotations

import csv
import io
import json
import statistics as st
import struct
import zlib
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import scienceplots  # noqa: E402,F401  registers the science and ieee styles
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import NullLocator  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "docs/results/ko"
PNG = ROOT / "docs/assets/ko/ultrafast-kr.png"
CONFIGS = [("ultrafast", "UltraFast (baseline)", "#C8C8C8"), ("ultrafast-kr", "UltraFast-KR", "#404040")]
CHAT = [("ko", "off", "Korean non-think", "Korean\nnon-think"), ("ko", "xhigh", "Korean think xhigh", "Korean\nthink xhigh"),
        ("en", "off", "English non-think", "English\nnon-think"), ("en", "xhigh", "English think xhigh", "English\nthink xhigh")]
CODE = [(("code", "code_ko", "func"), "Coding and function calling", "Coding &\nfunction calling"), (("agent",), "Coding agent", "Coding\nagent")]
CODE_PARTS = [(("code",), "Coding, English answer"), (("code_ko",), "Coding, Korean answer"), (("func",), "Function calling")]
LENGTHS = ["29.5K", "59K", "118K"]
LICENSE = "SPDX-FileCopyrightText: 2026 kdgyun\nSPDX-License-Identifier: Apache-2.0\n"


def load(name: str) -> dict:
    return json.loads((RES / name).read_text(encoding="utf-8"))


def collect(tag: str) -> list[tuple[str, str, str, float]]:
    """Rows of (section, condition, unit, value) for one configuration."""
    iq, code = load(f"bench_iq-{tag}.json"), load(f"bench_code-{tag}.json")
    copy, turns, long = load(f"copy-streams-1-{tag}.json"), load(f"next-turn-{tag}.json"), load("long-input.json")[tag]
    out = []
    for lang, mode, name, _ in CHAT:
        rows = [r for r in iq["rows"] if r["lang"] == lang and r["mode"] == mode]
        out.append(("Single request", name, "tok/s", st.mean(r["decode_tok_s"] for r in rows)))
    for kinds, name in CODE_PARTS + [(k, n) for k, n, _ in CODE]:
        out.append(("Single request", name, "tok/s", st.mean(r["decode_tok_s"] for r in code["rows"] if r["kind"] in kinds)))
    out.append(("Single request", "Copy-heavy", "tok/s", copy["summary"]["1"]["window_tok_s"]["median"]))
    for lang, mode, name, _ in CHAT:
        out.append(("8 parallel requests", name, "tok/s", next(p["tok_s"] for p in iq["parallel"] if p["lang"] == lang and p["mode"] == mode)))
    for group, (_, name, _) in zip(("code", "agent"), CODE):
        out.append(("8 parallel requests", name, "tok/s", next(p["tok_s"] for p in code["parallel"] if p["group"] == group)))
    for kind, name in (("agent", "Coding agent"), ("chat", "Korean chat")):
        out.append(("Next turn, time to first token", name, "s", st.median(r["ttft_s"] for r in turns["rows"] if r["kind"] == kind and r["turn"] > 0)))
    for n in LENGTHS:
        out.append(("Cold long input, time to first token", f"{n} tokens", "s", st.median(r["ttft_s"] for r in long["runs"][n])))
    return out


DATA = {tag: collect(tag) for tag, _, _ in CONFIGS}
pick = lambda tag, section, name: next(v for s, n, _, v in DATA[tag] if s == section and n == name)
change = lambda a, b: (b - a) / a * 100

with open(RES / "summary.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["section", "condition", "unit", "ultrafast", "ultrafast_kr", "change_pct"])
    for (s, n, u, a), (_, _, _, b) in zip(DATA["ultrafast"], DATA["ultrafast-kr"]):
        digits = 3 if u == "s" else 1
        w.writerow([s, n, u, round(a, digits), round(b, digits), round(change(a, b), 1)])
(RES / "summary.csv.license").write_text(LICENSE)

# ---- figure: English, SciencePlots IEEE style ----
plt.style.use(["science", "ieee", "no-latex"])
plt.rcParams.update({"axes.titlesize": 7.5, "axes.titlepad": 4, "legend.fontsize": 7.5, "savefig.dpi": 600})
MINUS = lambda t: t.replace("-", "−")


def bars(ax, section, names, labels, title, ylabel, fmt):
    w, tops = 0.38, []
    vals = {tag: [pick(tag, section, n) for n in names] for tag, _, _ in CONFIGS}
    for i, (tag, _, color) in enumerate(CONFIGS):
        xs = [j + (i - 0.5) * w for j in range(len(names))]
        ax.bar(xs, vals[tag], w * 0.92, color=color, edgecolor="black", linewidth=0.4, zorder=3)
        for x, v in zip(xs, vals[tag]):
            ax.text(x, v, fmt(v), ha="center", va="bottom", fontsize=5.5)
    tops = [max(a, b) for a, b in zip(vals["ultrafast"], vals["ultrafast-kr"])]
    hi = max(tops) * 1.32
    for j, (a, b) in enumerate(zip(vals["ultrafast"], vals["ultrafast-kr"])):
        ax.text(j, tops[j] + hi * 0.075, MINUS(f"{change(a, b):+.1f}%"), ha="center", va="bottom", fontsize=7, fontweight="bold")
    ax.set_ylim(0, hi)
    ax.set_xticks(range(len(names))); ax.set_xticklabels(labels, fontsize=6.5)
    ax.xaxis.set_minor_locator(NullLocator()); ax.tick_params(axis="x", which="both", top=False, bottom=False)
    ax.set_title(title, loc="left"); ax.set_ylabel(ylabel)


fig = plt.figure(figsize=(7.16, 4.7))
gs = fig.add_gridspec(2, 2, width_ratios=[6, 2.3])
single_names = [n for _, _, n, _ in CHAT] + [n for _, n, _ in CODE] + ["Copy-heavy"]
single_labels = [lab for _, _, _, lab in CHAT] + [lab for _, _, lab in CODE] + ["Copy-heavy\nworkload"]
bars(fig.add_subplot(gs[0, :]), "Single request", single_names, single_labels,
     "(a) Single request: decode speed ↑", "tok/s", lambda v: f"{v:.1f}")
bars(fig.add_subplot(gs[1, 0]), "8 parallel requests", single_names[:-1], single_labels[:-1],
     "(b) 8 parallel requests: total throughput ↑", "tok/s", lambda v: f"{v:.0f}")
bars(fig.add_subplot(gs[1, 1]), "Next turn, time to first token", ["Coding agent", "Korean chat"], ["Coding\nagent", "Korean\nchat"],
     "(c) Next turn: TTFT ↓", "s", lambda v: f"{v:.2f}")
fig.suptitle("One GB10, UltraFast-KR vs UltraFast", x=0.01, y=0.995, ha="left", va="top", fontsize=9, fontweight="bold")
handles = [Patch(facecolor=c, edgecolor="black", linewidth=0.4, label=label) for _, label, c in CONFIGS]
fig.legend(handles=handles, loc="upper right", bbox_to_anchor=(0.995, 1.0), ncol=2, handlelength=1.4, borderaxespad=0.2)
fig.tight_layout(pad=0.5, h_pad=1.2)

buf = io.BytesIO()
fig.savefig(buf, format="png", facecolor="white", metadata={"Software": None})
plt.close(fig)
data, pos, keep = buf.getvalue(), 8, [buf.getvalue()[:8]]
while pos < len(data):  # keep only IHDR, IDAT and IEND, as recipe/ci/check_privacy.py requires
    length = struct.unpack(">I", data[pos:pos + 4])[0]
    chunk = data[pos:pos + length + 12]
    if chunk[4:8] in (b"IHDR", b"IDAT", b"IEND"):
        assert zlib.crc32(chunk[4:-4]) == struct.unpack(">I", chunk[-4:])[0]
        keep.append(chunk)
    pos += length + 12
PNG.parent.mkdir(parents=True, exist_ok=True)
PNG.write_bytes(b"".join(keep))
PNG.with_name(PNG.name + ".license").write_text(LICENSE)
for (s, n, u, a), (_, _, _, b) in zip(DATA["ultrafast"], DATA["ultrafast-kr"]):
    print(f"{s} | {n}: {a:.3f} -> {b:.3f} {u} ({change(a, b):+.1f}%)")
