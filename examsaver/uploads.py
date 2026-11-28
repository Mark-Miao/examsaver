from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from PIL import Image

from .config import UPLOADS_DIR, ensure_dirs
from .db import find_upload_by_sha, insert_upload

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_TEXT_CHARS = 200_000
TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".markdown",
    ".csv",
    ".tsv",
    ".json",
    ".jsonl",
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".tex",
    ".log",
    ".yaml",
    ".yml",
    ".html",
    ".htm",
    ".xml",
    ".ini",
    ".toml",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
ALLOWED_EXTENSIONS = TEXT_EXTENSIONS | IMAGE_EXTENSIONS | {".pdf", ".docx"}


class UploadError(ValueError):
    pass


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return data.decode(encoding)[:MAX_TEXT_CHARS]
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")[:MAX_TEXT_CHARS]


def _extract_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        pages = []
        for page in reader.pages[:80]:
            try:
                pages.append(page.extract_text() or "")
            except Exception:
                continue
            if sum(len(item) for item in pages) >= MAX_TEXT_CHARS:
                break
        return "\n\n".join(pages)[:MAX_TEXT_CHARS]
    except Exception:
        return ""


def _extract_docx(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("word/document.xml")
        root = ElementTree.fromstring(xml)
        namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        pieces = []
        for paragraph in root.iter(f"{namespace}p"):
            text = "".join(
                node.text or "" for node in paragraph.iter(f"{namespace}t")
            ).strip()
            if text:
                pieces.append(text)
            if sum(len(item) for item in pieces) >= MAX_TEXT_CHARS:
                break
        return "\n".join(pieces)[:MAX_TEXT_CHARS]
    except Exception:
        return ""


def _extract_image(path: Path) -> str:
    try:
        import pytesseract
        from PIL import Image

        with Image.open(path) as image:
            image = image.convert("RGB")
            if max(image.size) > 2200:
                image.thumbnail((2200, 2200))
            try:
                text = pytesseract.image_to_string(image, lang="chi_sim+eng")
            except Exception:
                try:
                    text = pytesseract.image_to_string(image)
                except Exception:
                    return ""
        return text.strip()[:MAX_TEXT_CHARS]
    except Exception:
        return ""


def extract_text(path: Path, extension: str) -> str:
    if extension == ".pdf":
        return _extract_pdf(path)
    if extension == ".docx":
        return _extract_docx(path)
    if extension in IMAGE_EXTENSIONS:
        return _extract_image(path)
    if extension in TEXT_EXTENSIONS:
        return _decode_text(path.read_bytes())
    return ""


def save_upload(filename: str, mime: str, data: bytes) -> dict[str, Any]:
    ensure_dirs()
    safe_name = Path(filename or "file").name[:180]
    extension = Path(safe_name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise UploadError(
            "暂不支持这种文件类型。支持图片、PDF、DOCX、TXT、Markdown、CSV、JSON 和常见代码文件。"
        )
    if not data:
        raise UploadError("文件是空的。")
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadError("文件超过 20 MB 限制。")

    is_image = extension in IMAGE_EXTENSIONS or (mime or "").startswith("image/")
    if is_image:
        try:
            with Image.open(io.BytesIO(data)) as image:
                image.verify()
        except Exception as exc:
            raise UploadError("图片文件无法读取。") from exc
    if extension == ".pdf" and not data.startswith(b"%PDF"):
        raise UploadError("PDF 文件格式不正确。")

    sha256 = hashlib.sha256(data).hexdigest()
    existing = find_upload_by_sha(sha256)
    if existing:
        return existing

    local_path = f"{sha256}{extension}"
    path = UPLOADS_DIR / local_path
    path.write_bytes(data)
    text_content = extract_text(path, extension)
    return insert_upload(
        {
            "name": safe_name,
            "mime": mime or "application/octet-stream",
            "size": len(data),
            "sha256": sha256,
            "local_path": local_path,
            "text_content": text_content,
            "is_image": is_image,
        }
    )


def public_upload(upload: dict[str, Any]) -> dict[str, Any]:
    text = (upload.get("text_content") or "").strip()
    return {
        "id": upload["id"],
        "name": upload.get("name", "file"),
        "mime": upload.get("mime", "application/octet-stream"),
        "size": upload.get("size", 0),
        "isImage": bool(upload.get("is_image")),
        "textPreview": text[:240],
        "url": f"/api/uploads/{upload['id']}",
    }


def upload_path(upload: dict[str, Any]) -> Path:
    return UPLOADS_DIR / upload["local_path"]
