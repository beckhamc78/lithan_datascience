# Baidu OCR Scanner

A small command-line utility that extracts text from images and PDFs using Baidu AI Cloud's high-accuracy OCR.

## Features

- Reads common image formats supported by Pillow
- Processes PDFs through Baidu's native PDF support, one API request per page
- Detects image orientation automatically
- Offers optional manual rotation for images
- Saves editable UTF-8 text and the complete JSON response
- Optionally includes text coordinates in JSON for reconstructing layouts
- Loads credentials from a local `.env` file without committing them

## 1. Create Baidu OCR credentials

1. Sign in to [Baidu AI Cloud](https://cloud.baidu.com/) and open the OCR console.
2. Create an application and enable the OCR services you plan to use.
3. Ensure high-accuracy OCR is enabled and that your account has sufficient quota.
4. Copy the application's **AppID**, **API Key**, and **Secret Key**.

See the [Baidu OCR documentation](https://cloud.baidu.com/doc/OCR/index.html) for current service and quota details.

## 2. Install

Python 3.10 or later is recommended.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
```

Fill in the three values in `.env`. Do not commit that file or paste its contents into issues, pull requests, or chat.

## 3. Scan documents

Scan an image:

```bash
python ocr_scan.py document.jpg
```

Scan an image that needs a 90-degree clockwise rotation:

```bash
python ocr_scan.py document.jpg --rotate 90
```

Include text coordinates in the JSON output:

```bash
python ocr_scan.py document.jpg --coordinates
```

Scan an entire PDF:

```bash
python ocr_scan.py document.pdf
```

Limit a PDF to its first three pages to control API usage:

```bash
python ocr_scan.py document.pdf --max-pages 3
```

Process several files in one command:

```bash
python ocr_scan.py page-1.jpg page-2.jpg document.pdf
```

The default language is Chinese and English (`CHN_ENG`). Another Baidu language code can be supplied when needed:

```bash
python ocr_scan.py english.jpg --language-type ENG
```

## Output

Results are written to `ocr_output/` by default:

- `name.ocr.txt`: recognised lines, with page markers for PDFs
- `name.ocr.json`: complete responses, including coordinates when requested

Use `--output-dir` to select another directory.

Plain-text output does not preserve columns or table structure. For table-heavy documents, run with `--coordinates` and use the positions in the JSON file to reconstruct the layout.

## Troubleshooting

- **Missing credentials:** confirm that `.env` exists beside `ocr_scan.py` and contains all three required names from `.env.example`.
- **Permission or quota errors:** check the enabled OCR services and available quota in the Baidu AI Cloud console.
- **Sideways text:** automatic direction detection is enabled; `--rotate 90`, `--rotate 180`, or `--rotate 270` can also correct image orientation before submission.
- **Large PDFs:** use `--max-pages` to limit API calls. Each recognised PDF page consumes a separate request.

This project uses the official `baidu-aip` Python package. The older SDK source is available at [Baidu-AIP/python-sdk](https://github.com/Baidu-AIP/python-sdk).
