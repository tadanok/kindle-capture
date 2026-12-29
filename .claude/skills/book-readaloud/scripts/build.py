"""out/*.md を名前順に 1 冊へまとめ、閲覧用 .md と読み上げ用 .txt を書き出す。

使い方: python3 .claude/skills/book-readaloud/scripts/build.py 作業フォルダー 出力の基本名 [--force]
        例: 出力の基本名 = output/書名_朗読用
作業フォルダーの fixes.json (任意) は [["直す前", "直した後", 件数], ...]。件数が違えば中止する。
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path


def heading_to_sentence(match: re.Match[str]) -> str:
    text = re.sub(r"^((?:第[0-9]+|序|終)章|セクション[0-9]+) ", r"\1、", match[1])
    return text if text[-1] in "。？！" else text + "。"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("base", type=Path)
    parser.add_argument("--force", action="store_true", help="既存の出力を上書きする")
    args = parser.parse_args()
    parts = sorted((args.work / "out").glob("*.md"))
    text = "\n\n".join(p.read_text(encoding="utf-8").strip() for p in parts)

    fixes = args.work / "fixes.json"
    for before, after, expected in json.loads(fixes.read_text("utf-8")) if fixes.exists() else []:
        found = text.count(before)
        if found != expected:
            raise SystemExit(f"修正の件数が違います: {before!r} は {found} 件 (予定 {expected})")
        text = text.replace(before, after)

    markdown, plain = (args.base.with_name(args.base.name + s) for s in (".md", ".txt"))
    for path in (markdown, plain):
        if path.exists() and not args.force:
            raise SystemExit(f"既にあります: {path} (上書きするなら --force)")
    markdown.write_text(text + "\n", encoding="utf-8")
    plain.write_text(
        re.sub(r"^#+ (.+)$", heading_to_sentence, text, flags=re.M) + "\n", encoding="utf-8"
    )

    print(f"{len(parts)} ファイル、{len(text):,} 字 → {markdown.name}, {plain.name}")
    print("見出し:", dict(Counter(re.findall(r"^(#+) ", text, re.M))))
    print("\n".join(re.findall(r"^##? .+$", text, re.M)))
    for name, pattern in (("章", r"^# 第(\d+)章"), ("セクション", r"^## セクション(\d+) ")):
        numbers = [int(n) for n in re.findall(pattern, text, re.M)]
        if numbers and numbers != list(range(1, len(numbers) + 1)):
            print(f"注意: {name}の番号が続いていません: {numbers}")


if __name__ == "__main__":
    main()
