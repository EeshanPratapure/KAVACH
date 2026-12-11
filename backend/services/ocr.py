"""Text extraction from uploaded question papers.

* PDF   — PyMuPDF reads the embedded text layer. Pages without text (scans) are rendered to an
          image and read with PaddleOCR.
* Image — PNG/JPG are verified with Pillow and read with PaddleOCR.

Uploads are validated (extension, magic bytes, size, page count) and processed in memory /
a temporary file that is deleted immediately. The original file is not stored; only its
SHA-256 is recorded in the audit log.
"""

import io
import os
import tempfile
import threading

from fastapi import HTTPException

from config import settings

PDF_MAGIC = b"%PDF-"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPG_MAGIC = b"\xff\xd8\xff"
ALLOWED_EXT = {".pdf": "pdf", ".png": "image", ".jpg": "image", ".jpeg": "image"}
MIN_TEXT_CHARS = 40  # a PDF page with less text than this is treated as a scan

_engine = None
_engine_lock = threading.Lock()
_engine_error: str | None = None


def ocr_status() -> tuple[bool, str]:
    try:
        import paddleocr  # noqa: F401
        import paddle  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        return False, f"PaddleOCR is not installed ({type(exc).__name__}). Text-based PDFs still work."
    if _engine_error:
        return False, f"PaddleOCR failed to start: {_engine_error}"
    return True, "PaddleOCR ready (models download on first use)."


def _get_engine():
    """Load PaddleOCR once (the first call downloads its English PP-OCR models)."""
    global _engine, _engine_error
    with _engine_lock:
        if _engine is None:
            try:
                os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
                from paddleocr import PaddleOCR

                _engine = PaddleOCR(
                    lang="en",
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=False,
                    # Paddle 3.x's oneDNN path crashes on Windows CPUs
                    # ("ConvertPirAttribute2RuntimeAttribute not support"); plain CPU works.
                    enable_mkldnn=False,
                )
                _engine_error = None
            except ImportError as exc:
                raise HTTPException(503, "PaddleOCR is not installed on the backend, so images and scanned "
                                         "PDFs cannot be read. Text-based PDFs still work.") from exc
            except Exception as exc:  # noqa: BLE001
                _engine_error = str(exc)[:200]
                raise HTTPException(503, f"PaddleOCR could not start: {_engine_error}") from exc
        return _engine


def _ocr_image_bytes(png_or_jpg: bytes, suffix: str) -> str:
    engine = _get_engine()
    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(png_or_jpg)
        result = engine.predict(path)
    finally:
        os.remove(path)
    lines: list[str] = []
    for page in result or []:
        texts = page.get("rec_texts") if hasattr(page, "get") else None
        if texts is None and hasattr(page, "json"):
            texts = page.json.get("res", {}).get("rec_texts", [])
        lines += [t for t in (texts or []) if t and t.strip()]
    return "\n".join(lines)


def validate_upload(filename: str, data: bytes, max_mb: int | None = None) -> str:
    ext = os.path.splitext(filename or "")[1].lower()
    kind = ALLOWED_EXT.get(ext)
    if kind is None:
        raise HTTPException(415, "Only PDF, PNG and JPG files are accepted.")
    if not data:
        raise HTTPException(422, "The file is empty.")
    max_mb = max_mb or settings.upload_max_mb
    if len(data) > max_mb * 1024 * 1024:
        raise HTTPException(413, f"The file is larger than {max_mb} MB.")
    ok = (
        data.startswith(PDF_MAGIC) if kind == "pdf"
        else data.startswith(PNG_MAGIC) if ext == ".png"
        else data.startswith(JPG_MAGIC)
    )
    if not ok:
        raise HTTPException(415, "The file content does not match its extension.")
    return kind


def extract(filename: str, data: bytes, *, max_mb: int | None = None, max_pages: int | None = None) -> dict:
    """max_mb / max_pages default to the question-import limits; leak evidence (Phase 9) passes its own."""
    kind = validate_upload(filename, data, max_mb)
    max_pages = max_pages or settings.upload_max_pdf_pages
    warnings: list[str] = []

    if kind == "image":
        from PIL import Image, UnidentifiedImageError

        try:
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
        except (UnidentifiedImageError, OSError) as exc:
            raise HTTPException(422, "The image could not be read; it may be corrupt.") from exc
        suffix = ".png" if data.startswith(PNG_MAGIC) else ".jpg"
        text = _ocr_image_bytes(data, suffix)
        if not text.strip():
            warnings.append("No text was recognised in the image.")
        return {"kind": "image", "pages": 1, "method": "paddleocr", "text": text, "warnings": warnings}

    import pymupdf

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(422, "The PDF could not be opened; it may be corrupt.") from exc
    with doc:
        if doc.needs_pass:
            raise HTTPException(422, "Password-protected PDFs are not supported.")
        if doc.page_count > max_pages:
            raise HTTPException(413, f"The PDF has {doc.page_count} pages; the limit is {max_pages}.")
        parts: list[str] = []
        used_layer = used_ocr = False
        for page in doc:
            page_text = page.get_text("text").strip()
            if len(page_text) >= MIN_TEXT_CHARS:
                used_layer = True
            else:
                pix = page.get_pixmap(dpi=200)
                try:
                    page_text = _ocr_image_bytes(pix.tobytes("png"), ".png")
                    used_ocr = True
                except HTTPException as exc:
                    warnings.append(f"Page {page.number + 1} looks scanned but OCR is unavailable: {exc.detail}")
                    page_text = ""
            parts.append(page_text)
        pages = doc.page_count
    method = " + ".join(m for m, used in (("pdf text layer", used_layer), ("paddleocr", used_ocr)) if used) or "none"
    text = "\n\n".join(p for p in parts if p)
    if not text.strip():
        warnings.append("No text could be extracted from this PDF.")
    return {"kind": "pdf", "pages": pages, "method": method, "text": text, "warnings": warnings}
