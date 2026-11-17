#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""KR edition: compare UltraFast and UltraFast-KR from the numbers in docs/results/ko.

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
CONFIGS = [("ultrafast", "UltraFast (baseline)", "#C8C8C8"), ("ultrafast-kr", "UltraFast-KR", "#404040")]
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
names = [n for _, _, n, _ in CHAT] + [n for _, n, _ in CODE]
labels = [lab for _, _, _, lab in CHAT] + [lab for _, _, lab in CODE]
bars(fig.add_subplot(gs[0, :]), "Single request", names, labels,
     "(a) Single request: decode speed ↑", "tok/s", lambda v: f"{v:.1f}")
bars(fig.add_subplot(gs[1, 0]), "8 parallel requests", names, labels,
     "(b) 8 parallel requests: total throughput ↑", "tok/s", lambda v: f"{v:.0f}")
bars(fig.add_subplot(gs[1, 1]), "Next turn, time to first token", ["Coding agent", "Korean chat"], ["Coding\nagent", "Korean\nchat"],
     "(c) Next turn: TTFT ↓", "s", lambda v: f"{v:.2f}")
fig.suptitle("UltraFast-KR vs UltraFast", x=0.01, y=0.995, ha="left", va="top", fontsize=9, fontweight="bold")
handles = [Patch(facecolor=c, edgecolor="black", linewidth=0.4, label=label) for _, label, c in CONFIGS]
fig.legend(handles=handles, loc="upper right", bbox_to_anchor=(0.995, 1.0), ncol=2, handlelength=1.4, borderaxespad=0.2)
fig.tight_layout(pad=0.5, h_pad=1.2)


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


save(fig, PNG)

# ---- concurrent streams, copy-heavy (same method as the original Results chart) ----
fig, ax = plt.subplots(figsize=(7.16, 3.1))
STYLE = {("ultrafast", "en"): ("#A0A0A0", "--", "o"), ("ultrafast", "ko"): ("#A0A0A0", ":", "s"),
         ("ultrafast-kr", "en"): ("#202020", "-", "o"), ("ultrafast-kr", "ko"): ("#202020", "-.", "s")}
for tag, label, _ in CONFIGS:
    for lang, name, short in LANGS:
        ys = [pick(tag, "Copy-heavy peak decode", f"{name}, {n} stream{'s' if n > 1 else ''}") for n in STREAMS]
        color, ls, mk = STYLE[tag, lang]
        ax.plot(list(STREAMS), ys, color=color, linestyle=ls, marker=mk, markersize=3.5, markerfacecolor="white",
                markeredgecolor=color, linewidth=1.1, label=f"{label.split(' (')[0]} {short}", zorder=3)
        if lang == "ko":  # Korean values between the two Korean lines; the English lines overlap and are in the table
            dy, va = (-6, "top") if tag == "ultrafast-kr" else (5, "bottom")
            for n, y in zip(STREAMS, ys):
                ax.annotate(f"{y:.1f}", (n, y), textcoords="offset points", xytext=(0, dy), ha="center", va=va, fontsize=5.5,
                            bbox=dict(boxstyle="square,pad=0.1", fc="white", ec="none"), zorder=4)
ax.set_xticks(list(STREAMS)); ax.xaxis.set_minor_locator(NullLocator())
ax.set_xlim(0.6, 8.4); ax.set_ylim(0, None)
ax.set_xlabel("Concurrent streams"); ax.set_ylabel("Peak tok/s")
ax.set_title("Copy-heavy decode: peak of three rounds per stream count ↑", loc="left")
ax.legend(loc="upper left", ncol=2, handlelength=2.6, frameon=False)
fig.suptitle("UltraFast-KR vs UltraFast", x=0.01, y=0.995, ha="left", va="top", fontsize=9, fontweight="bold")
fig.tight_layout(pad=0.5)
save(fig, PNG_STREAMS)

# ---- concurrent streams, chat (bench_iq.py parallel phase at 1 to 8 workers) ----
fig, axes = plt.subplots(1, 2, figsize=(7.16, 2.9), sharey=True)
for ax, (mode, mname), letter in zip(axes, MODES, "ab"):
    section = f"Chat total throughput, {mname}"
    ends = []
    for tag, label, _ in CONFIGS:
        for lang, name, short in LANGS:
            ys = [pick(tag, section, f"{name}, {n} stream{'s' if n > 1 else ''}") for n in STREAMS]
            color, ls, mk = STYLE[tag, lang]
            ax.plot(list(STREAMS), ys, color=color, linestyle=ls, marker=mk, markersize=3.2, markerfacecolor="white",
                    markeredgecolor=color, linewidth=1.1, label=f"{label.split(' (')[0]} {short}", zorder=3)
            if tag == "ultrafast-kr":  # change at eight streams, next to the UltraFast-KR line end
                base = pick("ultrafast", section, f"{name}, 8 streams")
                ends.append([ys[-1], MINUS(f"{change(base, ys[-1]):+.1f}%")])
    ends.sort()
    if len(ends) == 2 and ends[1][0] - ends[0][0] < 14:  # keep the two labels apart
        mid = (ends[0][0] + ends[1][0]) / 2
        ends[0][0], ends[1][0] = mid - 7, mid + 7
    for y, txt in ends:
        ax.text(8.18, y, txt, ha="left", va="center", fontsize=6.5, fontweight="bold")
    ax.set_xticks(list(STREAMS)); ax.xaxis.set_minor_locator(NullLocator())
    ax.set_xlim(0.6, 9.3)
    ax.set_xlabel("Concurrent streams")
    ax.set_title(f"({letter}) Chat, {mname}: total throughput ↑", loc="left")
axes[0].set_ylabel("tok/s"); axes[0].set_ylim(0, max(l.get_ydata().max() for ax in axes for l in ax.get_lines()) * 1.1)
handles, labels_ = axes[0].get_legend_handles_labels()
fig.suptitle("UltraFast-KR vs UltraFast", x=0.01, y=0.995, ha="left", va="top", fontsize=9, fontweight="bold")
fig.legend(handles, labels_, loc="upper right", bbox_to_anchor=(0.995, 1.0), ncol=4, handlelength=2.4, frameon=False, borderaxespad=0.2)
fig.tight_layout(pad=0.5, rect=(0, 0, 1, 0.93))
save(fig, PNG_CHAT)
for (s, n, u, a), (_, _, _, b) in zip(DATA["ultrafast"], DATA["ultrafast-kr"]):
    print(f"{s} | {n}: {a:.3f} -> {b:.3f} {u} ({change(a, b):+.1f}%)")
