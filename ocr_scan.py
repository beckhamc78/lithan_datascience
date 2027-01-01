#!/usr/bin/env python3
"""Extract text from images and PDFs with Baidu AI Cloud OCR."""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
from pathlib import Path
from typing import Any

import requests
from aip import AipOcr
from dotenv import load_dotenv
from PIL import Image, ImageOps

CREDENTIAL_NAMES = (
    "BAIDU_OCR_APP_ID",
    "BAIDU_OCR_API_KEY",
    "BAIDU_OCR_SECRET_KEY",
)


class OcrError(RuntimeError):
    """An OCR request failed or returned an invalid response."""


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scan images and PDFs with Baidu high-accuracy OCR."
    )
    parser.add_argument("inputs", nargs="+", type=Path, help="Image or PDF files")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("ocr_output"),
        help="Output directory (default: ocr_output)",
    )
    parser.add_argument(
        "--coordinates",
        action="store_true",
        help="Include text locations in the JSON output",
    )
    parser.add_argument(
        "--language-type",
        default="CHN_ENG",
        help="Baidu language code (default: CHN_ENG)",
    )
    parser.add_argument(
        "--rotate",
        type=int,
        choices=(0, 90, 180, 270),
        default=0,
        help="Rotate an image clockwise before OCR; not available for PDFs",
    )
    parser.add_argument(
        "--max-pages",
        type=positive_int,
        help="Maximum PDF pages to scan, to control API usage",
    )
    return parser.parse_args()


def validate_response(response: Any) -> dict[str, Any]:
    if not isinstance(response, dict):
        raise OcrError("Baidu OCR returned an unexpected response")
    if "error_code" in response:
        code = response["error_code"]
        message = response.get("error_msg", "Unknown Baidu OCR error")
        raise OcrError(f"Baidu OCR error {code}: {message}")
    return response


def recognise(
    client: AipOcr,
    data: bytes,
    *,
    is_pdf: bool,
    page: int,
    coordinates: bool,
    language_type: str,
) -> dict[str, Any]:
    options = {
        "language_type": language_type,
        "detect_direction": "true",
    }
    if is_pdf:
        options["pdf_file_num"] = str(page)
        method = client.accuratePdf if coordinates else client.basicAccuratePdf
    else:
        method = client.accurate if coordinates else client.basicAccurate
    return validate_response(method(data, options))


def prepare_image(path: Path, rotate: int) -> bytes:
    """Normalise EXIF orientation, optionally rotate, and encode as PNG."""
    with Image.open(path) as opened:
        image = ImageOps.exif_transpose(opened)
        if rotate:
            image = image.rotate(-rotate, expand=True)
        output = io.BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()


def extract_text(response: dict[str, Any]) -> str:
    lines = []
    for item in response.get("words_result", []):
        if isinstance(item, dict) and item.get("words"):
            lines.append(str(item["words"]))
    return "\n".join(lines)


def recognise_document(
    client: AipOcr,
    path: Path,
    *,
    coordinates: bool,
    language_type: str,
    rotate: int,
    max_pages: int | None,
) -> list[dict[str, Any]]:
    is_pdf = path.suffix.lower() == ".pdf"
    if is_pdf and rotate:
        raise ValueError("--rotate applies to images only, not PDFs")

    if not is_pdf:
        image = prepare_image(path, rotate)
        response = recognise(
            client,
            image,
            is_pdf=False,
            page=1,
            coordinates=coordinates,
            language_type=language_type,
        )
        return [{"page": 1, "response": response}]

    pdf_data = path.read_bytes()
    pages: list[dict[str, Any]] = []
    page = 1
    total_pages: int | None = None

    while total_pages is None or page <= total_pages:
        response = recognise(
            client,
            pdf_data,
            is_pdf=True,
            page=page,
            coordinates=coordinates,
            language_type=language_type,
        )
        pages.append({"page": page, "response": response})

        if total_pages is None:
            try:
                total_pages = int(response.get("pdf_file_size", 1))
            except (TypeError, ValueError) as exc:
                raise OcrError("Baidu OCR returned an invalid PDF page count") from exc
            if total_pages < 1:
                raise OcrError("Baidu OCR returned an invalid PDF page count")
            if max_pages is not None:
                total_pages = min(total_pages, max_pages)
        page += 1

    return pages


def save_results(
    source: Path,
    pages: list[dict[str, Any]],
    output_dir: Path,
    coordinates: bool,
) -> tuple[Path, Path, int]:
    output_dir.mkdir(parents=True, exist_ok=True)
    is_pdf = source.suffix.lower() == ".pdf"

    text_sections = []
    for item in pages:
        text = extract_text(item["response"])
        if is_pdf:
            text_sections.append(f"--- Page {item['page']} ---\n{text}")
        else:
            text_sections.append(text)
    text_output = "\n\n".join(text_sections).rstrip()
    if text_output:
        text_output += "\n"

    payload = {
        "source": str(source),
        "coordinates": coordinates,
        "pages": pages,
    }
    text_path = output_dir / f"{source.stem}.ocr.txt"
    json_path = output_dir / f"{source.stem}.ocr.json"
    text_path.write_text(text_output, encoding="utf-8")
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    line_count = sum(len(extract_text(item["response"]).splitlines()) for item in pages)
    return text_path, json_path, line_count


def main() -> int:
    args = parse_args()
    load_dotenv()

    missing = [name for name in CREDENTIAL_NAMES if not os.getenv(name)]
    if missing:
        print(
            "Missing Baidu credentials: "
            + ", ".join(missing)
            + ". Copy .env.example to .env and fill in your credentials.",
            file=sys.stderr,
        )
        return 2

    client = AipOcr(
        os.environ["BAIDU_OCR_APP_ID"],
        os.environ["BAIDU_OCR_API_KEY"],
        os.environ["BAIDU_OCR_SECRET_KEY"],
    )

    failures = 0
    for source in args.inputs:
        try:
            if not source.is_file():
                raise FileNotFoundError(f"File not found: {source}")
            pages = recognise_document(
                client,
                source,
                coordinates=args.coordinates,
                language_type=args.language_type,
                rotate=args.rotate,
                max_pages=args.max_pages,
            )
            text_path, json_path, line_count = save_results(
                source, pages, args.output_dir, args.coordinates
            )
            print(
                f"{source}: scanned {len(pages)} page(s), {line_count} text line(s)\n"
                f"  Text: {text_path}\n"
                f"  JSON: {json_path}"
            )
        except (OcrError, OSError, ValueError, RuntimeError, requests.RequestException) as exc:
            failures += 1
            print(f"{source}: {exc}", file=sys.stderr)

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
