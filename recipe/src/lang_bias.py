# SPDX-License-Identifier: Apache-2.0
"""lang_bias — keep answers in one language by lowering the logits of other scripts (vLLM general plugin).

Why: the model now and then slips a word of another language into an answer, such as a Chinese or Japanese
word in a Korean one. This vLLM build rejects per-request `logit_bias` and custom logits processors while
speculative decoding is on, so the bias applies to the whole server. recipe/config/v16b-ko/launch.sh stages
this file, its entry point and the token classes, and serve.sh mounts them when LANG_BIAS_DIR is set.

LANG_BIAS_IDS names the gzip file of "<class> <id>" lines that recipe/tools/build_lang_ids.py writes, and a
mode adds the bias to the classes that MODES lists for it. LANG_BIAS_FILE holds the mode and an optional
bias, such as "ja" or "ja -4"; "off" or an empty file adds nothing. It is checked at most twice a second and
re-read when it changes, so the mode can be switched without a restart. Without the file, LANG_MODE and
LANG_BIAS set them. After the model runner loads the target model, its compute_logits is wrapped to add the
bias in place; that output feeds sampling and the speculative decoding verifier, while the MTP drafter uses
its own model and is left alone.
"""
import gzip
import importlib
import os
import time

MODES = {
    "ko": ("han", "kana"),
    "zh": ("hangul", "kana", "han-ja-only"),
    "ja": ("hangul", "han-not-ja"),
    "en": ("hangul", "han", "kana"),
}


def parse(text, default_bias):
    """Return (mode, bias) for a setting such as "ja" or "ja -4"; mode None means off."""
    words = text.split()
    if not words or words[0].lower() == "off":
        return None, 0.0
    if words[0].lower() not in MODES or len(words) > 2:
        raise ValueError(f"expected ko, zh, ja, en or off and an optional bias: {text.strip()!r}")
    return words[0].lower(), float(words[1]) if len(words) == 2 else default_bias


def load_classes(path):
    classes = {}
    with gzip.open(path, "rt", encoding="ascii") as f:
        for line in f:
            if line.strip() and not line.startswith("#"):
                name, token = line.split()
                classes.setdefault(name, []).append(int(token))
    return classes


def _wrap(model, ids_path, ctl, mode, bias, default_bias):
    if getattr(model, "_lang_bias_wrapped", False):
        return
    import torch
    classes = {name: torch.tensor(ids, dtype=torch.long) for name, ids in load_classes(ids_path).items()}
    inner = model.compute_logits
    st = {"default": default_bias, "mode": None, "bias": 0.0, "sel": None, "vec": None, "key": None,
          "mtime": None, "checked": None, "error": None}

    def select(new_mode, new_bias):
        parts = [classes[name] for name in MODES[new_mode] if name in classes] if new_mode else []
        st["mode"], st["bias"] = new_mode, new_bias
        st["sel"] = torch.unique(torch.cat(parts)) if parts else torch.empty(0, dtype=torch.long)
        st["key"] = None
        print(f"[lang_bias] mode {new_mode or 'off'}, bias {new_bias}, {st['sel'].numel()} tokens", flush=True)

    def refresh():
        now = time.monotonic()
        if not ctl or (st["checked"] is not None and now - st["checked"] < 0.5):
            return
        st["checked"] = now
        try:
            mtime = os.stat(ctl).st_mtime_ns
            if mtime == st["mtime"]:
                return
            st["mtime"] = mtime
            with open(ctl, encoding="utf-8") as f:
                new = parse(f.read(), st["default"])
        except (OSError, ValueError) as e:
            if str(e) != st["error"]:
                st["error"] = str(e)
                print(f"[lang_bias] keeping mode {st['mode'] or 'off'}: {e}", flush=True)
            return
        st["error"] = None
        if new != (st["mode"], st["bias"]):
            select(*new)

    def compute_logits(hidden_states, *args, **kwargs):
        logits = inner(hidden_states, *args, **kwargs)
        if logits is None:
            return logits
        refresh()
        if st["mode"] is None or not st["bias"]:
            return logits
        key = (st["mode"], st["bias"], logits.shape[-1], logits.dtype, logits.device)
        if st["key"] != key:
            vec = torch.zeros(logits.shape[-1], dtype=logits.dtype, device=logits.device)
            vec[st["sel"][st["sel"] < logits.shape[-1]].to(logits.device)] = st["bias"]
            st["vec"], st["key"] = vec, key
        logits.add_(st["vec"])
        return logits

    print(f"[lang_bias] language bias on the target model logits, file {ctl or None}", flush=True)
    select(mode, bias)
    model.compute_logits = compute_logits
    model._lang_bias_wrapped = True


def register():
    ids_path = os.environ.get("LANG_BIAS_IDS", "")
    ctl = os.environ.get("LANG_BIAS_FILE", "")
    try:
        default_bias = float(os.environ.get("LANG_BIAS", "-5") or 0)
    except ValueError:
        print("[lang_bias] LANG_BIAS is not a number; using -5", flush=True)
        default_bias = -5.0
    try:
        mode, bias = parse(os.environ.get("LANG_MODE", ""), default_bias)
    except ValueError as e:
        print(f"[lang_bias] LANG_MODE ignored: {e}", flush=True)
        mode, bias = None, 0.0
    if not ids_path or not (mode or ctl):
        return
    for name in ("vllm.v1.worker.gpu.model_runner", "vllm.v1.worker.gpu_model_runner"):
        try:
            cls = importlib.import_module(name).GPUModelRunner
        except Exception:
            continue
        if getattr(cls, "_lang_bias_patched", False):
            continue
        orig = cls.load_model

        def load_model(self, *args, _orig=orig, **kwargs):
            out = _orig(self, *args, **kwargs)
            _wrap(self.model, ids_path, ctl, mode, bias, default_bias)
            return out

        cls.load_model = load_model
        cls._lang_bias_patched = True
