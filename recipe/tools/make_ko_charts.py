#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""KR edition: compare UltraFast and UltraFast-KR from the numbers in docs/results/ko.

SciencePlots IEEE style in Nature (NPG) journal colors.

Writes summary.csv into the results directory and {ultrafast-kr,streams,chat-streams}.png into the
assets directory (defaults: docs/results/ko and docs/assets/ko; recipe/benchmarks/compare.sh points
both at a fresh run).
Run: uv run --with matplotlib --with SciencePlots python recipe/tools/make_ko_charts.py
"""

from __future__ import annotations

import argparse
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
from matplotlib.transforms import blended_transform_factory  # noqa: E402
from matplotlib.ticker import NullLocator  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("--results", type=Path, default=ROOT / "docs/results/ko")
ap.add_argument("--assets", type=Path, default=ROOT / "docs/assets/ko")
ARGS = ap.parse_args()
RES = ARGS.results
PNG = ARGS.assets / "ultrafast-kr.png"
PNG_STREAMS = ARGS.assets / "streams.png"
PNG_CHAT = ARGS.assets / "chat-streams.png"
CONFIGS = [("ultrafast", "UltraFast (baseline)", "#3C5488"), ("ultrafast-kr", "UltraFast-KR", "#E64B35")]  # Nature (NPG) palette
CHAT = [("ko", "off", "Korean non-think", "Korean\nnon-think"), ("ko", "xhigh", "Korean think xhigh", "Korean\nthink xhigh"),
        ("en", "off", "English non-think", "English\nnon-think"), ("en", "xhigh", "English think xhigh", "English\nthink xhigh")]
CODE = [(("code", "code_ko", "func"), "Coding and function calling", "Coding &\nfunction calling"), (("agent",), "Coding agent", "Coding\nagent")]
CODE_PARTS = [(("code",), "Coding, English answer"), (("code_ko",), "Coding, Korean answer"), (("func",), "Function calling")]
LANGS = [("en", "English", "EN"), ("ko", "Korean", "KO")]
STREAMS = range(1, 9)
MODES = [("off", "non-think"), ("xhigh", "think xhigh")]
LICENSE = "SPDX-FileCopyrightText: 2026 kdgyun\nSPDX-License-Identifier: Apache-2.0\n"


def load(name: str) -> dict:
    return json.loads((RES / name).read_text(encoding="utf-8"))


def collect(tag: str) -> list[tuple[str, str, str, float]]:
    """Rows of (section, condition, unit, value) for one configuration."""
    iq, code = load(f"bench_iq-{tag}.json"), load(f"bench_code-{tag}.json")
    turns = load(f"next-turn-{tag}.json")
    out = []
    for lang, mode, name, _ in CHAT:
        rows = [r for r in iq["rows"] if r["lang"] == lang and r["mode"] == mode]
        out.append(("Single request", name, "tok/s", st.mean(r["decode_tok_s"] for r in rows)))
    for kinds, name in CODE_PARTS + [(k, n) for k, n, _ in CODE]:
        out.append(("Single request", name, "tok/s", st.mean(r["decode_tok_s"] for r in code["rows"] if r["kind"] in kinds)))
    for lang, mode, name, _ in CHAT:
        out.append(("8 parallel requests", name, "tok/s", next(p["tok_s"] for p in iq["parallel"] if p["lang"] == lang and p["mode"] == mode)))
    for group, (_, name, _) in zip(("code", "agent"), CODE):
        out.append(("8 parallel requests", name, "tok/s", next(p["tok_s"] for p in code["parallel"] if p["group"] == group)))
    for kind, name in (("agent", "Coding agent"), ("chat", "Korean chat")):
        out.append(("Next turn, time to first token", name, "s", st.median(r["ttft_s"] for r in turns["rows"] if r["kind"] == kind and r["turn"] > 0)))
    for lang, name, _ in LANGS:
        summary = load(f"copy-streams-{tag}-{lang}.json")["summary"]
        for n in STREAMS:
            out.append(("Copy-heavy peak decode", f"{name}, {n} stream{'s' if n > 1 else ''}", "tok/s", summary[str(n)]["window_tok_s"]["peak"]))
    chat = load(f"chat-streams-{tag}.json")["parallel"]
    for mode, mname in MODES:
        for lang, name, _ in LANGS:
            for n in STREAMS:
                out.append((f"Chat total throughput, {mname}", f"{name}, {n} stream{'s' if n > 1 else ''}", "tok/s",
                            next(p["tok_s"] for p in chat if p["lang"] == lang and p["mode"] == mode and p["streams"] == n)))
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

# ---- figures: English, SciencePlots IEEE style in Nature (NPG) journal colors ----
plt.style.use(["science", "ieee", "no-latex"])
plt.rcParams.update({"axes.titlesize": 7.5, "axes.titlepad": 4, "legend.fontsize": 7.5, "savefig.dpi": 600})
COLOR = {tag: color for tag, _, color in CONFIGS}
KR, GRID = COLOR["ultrafast-kr"], "#E6E6E6"
MINUS = lambda t: t.replace("-", "−")
stream_name = lambda name, n: f"{name}, {n} stream{'s' if n > 1 else ''}"
SINGLE = [("Korean non-think", "Korean, non-think"), ("Korean think xhigh", "Korean, think xhigh"),
          ("English non-think", "English, non-think"), ("English think xhigh", "English, think xhigh"),
          ("Coding, English answer", "Coding, English answer"), ("Coding, Korean answer", "Coding, Korean answer"),
          ("Function calling", "Function calling"), ("Coding agent", "Coding agent")]
PARALLEL = SINGLE[:4] + [("Coding and function calling", "Coding & function calling"), ("Coding agent", "Coding agent")]
TURN = [("Coding agent", "Coding agent"), ("Korean chat", "Korean chat")]


def save(fig, path: Path) -> None:
    """Save as PNG with only IHDR, IDAT and IEND chunks, as recipe/ci/check_privacy.py requires."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor="white", metadata={"Software": None})
    plt.close(fig)
    data, pos, keep = buf.getvalue(), 8, [buf.getvalue()[:8]]
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        chunk = data[pos:pos + length + 12]
        if chunk[4:8] in (b"IHDR", b"IDAT", b"IEND"):
            assert zlib.crc32(chunk[4:-4]) == struct.unpack(">I", chunk[-4:])[0]
            keep.append(chunk)
        pos += length + 12
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(keep))
    path.with_name(path.name + ".license").write_text(LICENSE)


def hbars(ax, section, rows, title, xlabel, fmt):
    """One pair of horizontal bars per row, in the order of the README table, and the change in a column at the right."""
    names, labels = zip(*rows)
    vals = {tag: [pick(tag, section, n) for n in names] for tag, _, _ in CONFIGS}
    h = 0.4
    for i, (tag, _, color) in enumerate(CONFIGS):
        ys = [j + (i - 0.5) * h for j in range(len(names))]
        ax.barh(ys, vals[tag], h * 0.86, color=color, edgecolor="none", zorder=3)
        for y, v in zip(ys, vals[tag]):
            ax.text(v, y, " " + fmt(v), ha="left", va="center", fontsize=5.5, color="#404040")
    column = blended_transform_factory(ax.transAxes, ax.transData)
    ax.text(1.03, -0.75, "Change", transform=column, ha="left", va="center", fontsize=6, style="italic", color="#606060")
    for j, (a, b) in enumerate(zip(vals["ultrafast"], vals["ultrafast-kr"])):
        ax.text(1.03, j, MINUS(f"{change(a, b):+.1f}%"), transform=column, ha="left", va="center", fontsize=6.5, fontweight="bold", color=KR)
    ax.set_xlim(0, max(max(v) for v in vals.values()) * 1.2)
    ax.set_ylim(len(names) - 0.5, -0.5)
    ax.set_yticks(range(len(names))); ax.set_yticklabels(labels, fontsize=6.5)
    ax.yaxis.set_minor_locator(NullLocator()); ax.tick_params(axis="y", which="both", left=False, right=False)
    ax.tick_params(axis="x", which="both", top=False)
    ax.grid(axis="x", color=GRID, linewidth=0.5); ax.set_axisbelow(True)
    ax.set_title(title, loc="left", pad=9); ax.set_xlabel(xlabel)


def gain(ax, section, name, title):
    """UltraFast and UltraFast-KR by concurrent streams, the gap between them shaded and the change at eight streams."""
    xs = list(STREAMS)
    ys = {tag: [pick(tag, section, stream_name(name, n)) for n in xs] for tag, _, _ in CONFIGS}
    for up, color in ((True, KR), (False, COLOR["ultrafast"])):  # shaded red where UltraFast-KR is ahead, navy where behind
        ax.fill_between(xs, ys["ultrafast"], ys["ultrafast-kr"], where=[(b >= a) == up for a, b in zip(ys["ultrafast"], ys["ultrafast-kr"])],
                        interpolate=True, color=color, alpha=0.13, linewidth=0, zorder=1)
    for tag, label, color in CONFIGS:
        base = tag == "ultrafast"
        ax.plot(xs, ys[tag], color=color, linestyle="--" if base else "-", marker="s" if base else "o", markersize=3,
                markerfacecolor="white" if base else color, markeredgecolor=color, linewidth=1.1, label=label, zorder=3)
    a, b = ys["ultrafast"][-1], ys["ultrafast-kr"][-1]
    ax.annotate(MINUS(f"{change(a, b):+.1f}%"), (8, max(a, b)), xytext=(5, 0), textcoords="offset points", ha="left", va="center",
                fontsize=6.5, fontweight="bold", color=KR)
    ax.set_xticks(xs); ax.xaxis.set_minor_locator(NullLocator()); ax.set_xlim(0.6, 9.7)
    ax.tick_params(axis="x", which="both", top=False)
    ax.grid(axis="y", color=GRID, linewidth=0.5); ax.set_axisbelow(True)
    ax.set_title(title, loc="left")


def legend(fig, top, handles=None, right=1.0):
    handles = handles or [Patch(facecolor=c, edgecolor="none", label=label) for _, label, c in CONFIGS]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=2, frameon=False, handlelength=1.4,
               columnspacing=2.0, borderaxespad=0.2)
    fig.tight_layout(pad=0.5, h_pad=1.0, w_pad=1.6, rect=(0, 0, right, top))


# ---- (a) single request, (b) 8 parallel requests, (c) next-turn TTFT ----
fig = plt.figure(figsize=(7.16, 4.2))
gs = fig.add_gridspec(2, 2, height_ratios=[6.4, 2.6])
hbars(fig.add_subplot(gs[:, 0]), "Single request", SINGLE, "(a) Single request: decode speed ↑", "tok/s", lambda v: f"{v:.1f}")
hbars(fig.add_subplot(gs[0, 1]), "8 parallel requests", PARALLEL, "(b) 8 parallel requests: total throughput ↑", "tok/s", lambda v: f"{v:.0f}")
hbars(fig.add_subplot(gs[1, 1]), "Next turn, time to first token", TURN, "(c) Next turn: time to first token ↓", "s", lambda v: f"{v:.2f}")
legend(fig, 0.95, right=0.975)
save(fig, PNG)

# ---- chat throughput by concurrent streams: Korean and English, non-think and think xhigh ----
fig, axes = plt.subplots(2, 2, figsize=(7.16, 4.0), sharex=True, sharey=True)
for r, (_, name, _) in enumerate(reversed(LANGS)):
    for c, (_, mname) in enumerate(MODES):
        gain(axes[r][c], f"Chat total throughput, {mname}", name, f"({'abcd'[2 * r + c]}) {name} chat, {mname}: total throughput ↑")
for ax in axes[1]:
    ax.set_xlabel("Concurrent streams")
for ax in axes[:, 0]:
    ax.set_ylabel("tok/s")
axes[0][0].set_ylim(0, max(l.get_ydata().max() for ax in axes.flat for l in ax.get_lines()) * 1.12)
legend(fig, 0.95, axes[0][0].get_legend_handles_labels()[0])
save(fig, PNG_CHAT)

# ---- copy-heavy throughput by concurrent streams (same method as the original Results chart) ----
fig, axes = plt.subplots(1, 2, figsize=(7.16, 2.5), sharey=True)
for ax, (_, name, _), letter in zip(axes, reversed(LANGS), "ab"):
    gain(ax, "Copy-heavy peak decode", name, f"({letter}) {name} copy-heavy: peak of three rounds ↑")
    ax.set_xlabel("Concurrent streams")
axes[0].set_ylabel("Peak tok/s")
axes[0].set_ylim(0, max(l.get_ydata().max() for ax in axes for l in ax.get_lines()) * 1.12)
legend(fig, 0.9, axes[0].get_legend_handles_labels()[0])
save(fig, PNG_STREAMS)
for (s, n, u, a), (_, _, _, b) in zip(DATA["ultrafast"], DATA["ultrafast-kr"]):
    print(f"{s} | {n}: {a:.3f} -> {b:.3f} {u} ({change(a, b):+.1f}%)")
