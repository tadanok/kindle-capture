"""PDF の全ページから、見開き画像と Vision OCR の下書きを作る。

使い方: .venv/bin/python -W ignore .claude/skills/book-readaloud/scripts/prepare.py PDF 作業フォルダー [--vertical]

--vertical: 縦書きの本。Vision は縦書きを読めないので、画像を 1 ページずつ原寸で出す。
"""
import argparse
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pikepdf
from pikepdf import PdfImage
from PIL import Image

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from kindle_capture_support.ocr_runner import build_vision_ocr_helper  # noqa: E402

PAGE_HEIGHT = 1410
LARGE_TEXT = 0.026  # ページの高さに対する行の高さ。見出しの候補を拾う目安


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--vertical", action="store_true", help="縦書きの本")
    args = parser.parse_args()
    pdf_path, work = args.pdf.resolve(), args.work.resolve()
    per_sheet = 1 if args.vertical else 2
    for name in ("img", "vision", "tess", "out"):
        (work / name).mkdir(parents=True, exist_ok=True)
    for old in (work / "img").glob("*.png"):
        old.unlink()
    failed, empty, heads = [], [], []
    reasons: set[str] = set()
    with tempfile.TemporaryDirectory() as tmp, pikepdf.open(pdf_path) as pdf:
        helper = Path(tmp) / "vision"
        build_vision_ocr_helper(helper)

        def ocr(page: int) -> tuple[int, str, list[list[str]]]:
            png = Path(tmp) / f"{page}.png"
            result = subprocess.run(
                [helper, png], capture_output=True, text=True, timeout=300
            )
            png.unlink()
            rows = [line.split("\t", 5) for line in result.stdout.splitlines()]
            error = ""
            if result.returncode:
                error = result.stderr.strip() or f"終了コード {result.returncode}"
            return page, error, [r for r in rows if len(r) == 6]

        total = len(pdf.pages)
        pair: list[tuple[int, Image.Image]] = []
        jobs = []
        with ThreadPoolExecutor(4) as pool:
            for page in range(1, total + 1):
                raw = next(iter(pdf.pages[page - 1].images.values()))
                image = PdfImage(raw).as_pil_image().convert("RGB")
                image.save(Path(tmp) / f"{page}.png", compress_level=1)
                jobs.append(pool.submit(ocr, page))
                if page == 1:
                    # 初回は macOS がモデルを準備する。その間に並列で動かすと全部失敗する。
                    jobs[0].result()
                height = min(image.height, 2100) if args.vertical else PAGE_HEIGHT
                width = round(image.width * height / image.height)
                pair.append((page, image.resize((width, height), Image.LANCZOS)))
                if len(pair) == per_sheet or page == total:
                    sheet = Image.new("RGB", (sum(i.width for _, i in pair), height))
                    x = 0
                    for _, i in pair:
                        sheet.paste(i, (x, 0))
                        x += i.width
                    name = "-".join(f"{n:03}" for n, _ in pair)
                    sheet.save(work / "img" / f"{name}.png")
                    pair = []
            for job in jobs:
                page, error, rows = job.result()
                if error:
                    failed.append(page)
                    reasons.add(error)
                if len(rows) < 3:
                    empty.append(page)
                (work / "vision" / f"{page:03}.txt").write_text(
                    "\n".join(r[5] for r in rows) + "\n", encoding="utf-8"
                )
                large = [r[5] for r in rows if float(r[3]) >= LARGE_TEXT]
                if large:
                    heads.append(f"{page}\t" + " / ".join(large))

    text = pdf_path.with_name(pdf_path.stem + "_ocr.txt")
    if text.exists():
        for page, body in enumerate(text.read_text(encoding="utf-8").split("\f"), 1):
            body = re.sub(r"(?<=[^\x00-\x7f]) +(?=[^\x00-\x7f])", "", body)
            (work / "tess" / f"{page:03}.txt").write_text(body, encoding="utf-8")
    (work / "heads.txt").write_text("\n".join(heads) + "\n", encoding="utf-8")
    print(f"{total} ページ / OCR失敗: {failed} / 文字が3行未満: {empty}")
    if len(empty) > total / 2 and not args.vertical:
        print("半分以上のページで文字が読めません。縦書きなら --vertical で作り直してください。")
    for reason in sorted(reasons):
        print(f"失敗の理由: {reason}")
    print(f"見出しの候補: {work / 'heads.txt'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
