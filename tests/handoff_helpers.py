"""Shared inputs for handoff CLI tests. Callers supply the page contents."""

import json
from pathlib import Path


def make_book_dir(root: Path, name: str) -> Path:
    book = root / name
    book.mkdir(parents=True)
    manifest = {
        "book_id": name,
        "source_filename": "x.pdf",
        "source_sha256": "abc",
        "extraction_version": "v13",
    }
    (book / "astra_handoff_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (book / "strict_audit.json").write_text(json.dumps({"strict_audit_status": "pass"}), encoding="utf-8")
    return book


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
