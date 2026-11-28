#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""KR edition: print the token classes that the language modes of recipe/src/lang_bias.py lower.

recipe/config/v16b-ko/lang-ids.txt.gz is this list for the pinned checkpoint's tokenizer. Rebuild it in
the serving image, which has the tokenizers package:

  image="$(tr -d '[:space:]' < recipe/config/v16b/image)"
  docker run --rm --entrypoint python3 \
    -v "$HOME/models/Qwen3.8-Flash-Next-W4A16-AutoRound-hybrid:/model:ro" \
    -v "$PWD/recipe/tools:/tools:ro" "$image" /tools/build_lang_ids.py /model \
    | gzip -n -9 > recipe/config/v16b-ko/lang-ids.txt.gz

Each vocabulary id is decoded on its own. Byte pieces of a longer character decode to a replacement
character and count for nothing. A token joins a class when its text holds at least one character of it:

  hangul       Hangul syllables and jamo, with their extensions and half-width forms
  han          CJK ideographs: unified, extension A, the supplementary ideographic planes and compatibility
  kana         hiragana and katakana with their extensions and half-width forms, except the U+30FB middle dot
  han-not-ja   an ideograph that Japanese does not use: outside CP932 (JIS X 0208 with its vendor
               extensions) and not one of the four 2010 Jōyō kanji that CP932 lacks
  han-ja-only  a JIS X 0208 kanji that neither GB 2312 nor Big5 (CP950) has, such as 気, 込 and 駅

The output is one "<class> <id>" line per membership, in class order and then id order.
"""
import functools
import re
import sys
from pathlib import Path

from tokenizers import Tokenizer

CLASSES = ("hangul", "han", "kana", "han-not-ja", "han-ja-only")
HANGUL = re.compile("[ᄀ-ᇿ㄰-㆏ꥠ-꥿가-힯ힰ-퟿ﾠ-ￜ]")
HAN = re.compile("[㐀-䶿一-鿿豈-﫿\U00020000-\U0002ffff]")
KANA = re.compile("[぀-ゟ゠-ヺー-ヿㇰ-ㇿｦ-ﾟ]")
JOYO_2010_OUTSIDE_CP932 = "\U00020b9f塡剝頰"


def encodes(ch: str, codec: str) -> bool:
    try:
        ch.encode(codec)
    except UnicodeEncodeError:
        return False
    return True


@functools.cache
def japanese(ch: str) -> bool:
    return ch in JOYO_2010_OUTSIDE_CP932 or encodes(ch, "cp932")


@functools.cache
def japanese_only(ch: str) -> bool:
    return encodes(ch, "shift_jis") and not any(encodes(ch, c) for c in ("gb2312", "big5", "cp950"))


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: build_lang_ids.py <checkpoint directory or tokenizer.json>")
    path = Path(sys.argv[1])
    tok = Tokenizer.from_file(str(path / "tokenizer.json" if path.is_dir() else path))
    members = {name: [] for name in CLASSES}
    for i in range(tok.get_vocab_size(with_added_tokens=True)):
        text = tok.decode([i], skip_special_tokens=False)
        han = HAN.findall(text)
        for name, hit in (("hangul", HANGUL.search(text)), ("han", han), ("kana", KANA.search(text)),
                          ("han-not-ja", any(not japanese(c) for c in han)),
                          ("han-ja-only", any(japanese_only(c) for c in han))):
            if hit:
                members[name].append(i)
    for name in CLASSES:
        for i in members[name]:
            print(name, i)


if __name__ == "__main__":
    main()
