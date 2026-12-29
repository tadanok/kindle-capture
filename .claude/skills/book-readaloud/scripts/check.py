"""清書した out/*.md を下書きと突き合わせ、抜け、余分な文、表記の問題を表示する。

使い方: python3 .claude/skills/book-readaloud/scripts/check.py 作業フォルダー 開始ページ 終了ページ
        [--draft vision|tess] [--files 'out/01*.md'] [--threshold 0.4]
表示されるのは確認の候補。下書きの誤字、図表の文字、許された変更も混じるので、画像で判断する。
"""
import argparse
import re
import unicodedata
from pathlib import Path

SYMBOLS = re.compile(
    r"[・／→←⇒※〜～~●■◎○◆▶|*`_（）()\[\]<>＆＋=…①-⑳]|Section|Chapter|^[-0-9]+[.、] ?"
)
FIGURE = ("ここで、図の内容を", "ここで、表の内容を")


def norm(text: str) -> str:
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", text)).lower()


def share(text: str, pool: set[str], size: int) -> float:
    grams = [text[i : i + size] for i in range(len(text) - size + 1)]
    return sum(g in pool for g in grams) / len(grams) if grams else 1.0


def grams(text: str, size: int) -> set[str]:
    return {text[i : i + size] for i in range(len(text) - size + 1)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("first", type=int)
    parser.add_argument("last", type=int)
    parser.add_argument("--draft", choices=("vision", "tess"), default="vision")
    parser.add_argument("--files", default="out/*.md")
    parser.add_argument("--threshold", type=float, default=0.4)
    args = parser.parse_args()
    files = {f.name: f.read_text(encoding="utf-8") for f in sorted(args.work.glob(args.files))}
    drafts = {
        n: (args.work / args.draft / f"{n:03}.txt").read_text(encoding="utf-8")
        for n in range(args.first, args.last + 1)
    }

    print("== 下書きにあって清書にない行 (抜けの候補)")
    written = grams(norm("".join(files.values())), 4)
    for page, body in drafts.items():
        for line in body.splitlines():
            text = norm(line)
            if len(text) >= 15 and (score := share(text, written, 4)) < args.threshold:
                print(f"{page}\t{score:.2f}\t{line}")

    print("== 清書にあって下書きにない文 (読み違い、書き足しの候補)")
    source = grams(norm("".join(drafts.values())), 3)
    for name, body in files.items():
        for block in body.split("\n\n"):
            if block.startswith(FIGURE):
                continue
            for sentence in re.split(r"(?<=[。？！])", block):
                text = norm(sentence)
                if len(text) >= 12 and (score := share(text, source, 3)) < args.threshold + 0.2:
                    print(f"{name}\t{score:.2f}\t{sentence.strip()}")

    print("== 表記")
    for name, body in files.items():
        for number, line in enumerate(body.splitlines(), 1):
            for match in SYMBOLS.finditer(line):
                near = line[max(0, match.start() - 15) : match.end() + 15]
                print(f"{name}:{number}\t記号 {match.group()!r}\t{near}")
        for block in body.strip().split("\n\n"):
            if "\n" in block.strip():
                print(f"{name}\t空行がない\t{block[:40]!r}")
            elif not block.startswith("#") and block.strip()[-1:] not in "。？！」』":
                print(f"{name}\t句点がない\t{block[-40:]}")


if __name__ == "__main__":
    main()
