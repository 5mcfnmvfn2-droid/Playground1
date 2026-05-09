"""Export phase: roll all cached `ModelRecord`s into a single Excel workbook.

The column schema is the union of fields seen across every record, in this
order:

    url, name, category, sub_category, model_year, price, description,
    spec_<a..z>,      # one per spec key, sorted
    feature_1..N,     # N = max feature count seen
    image_1..M        # M = max image count seen

Cells are blank when a model lacks the field. Image URLs are kept absolute as
captured by the parser.
"""

from __future__ import annotations

import logging
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import ModelRecord

log = logging.getLogger(__name__)

META_COLUMNS = (
    "url",
    "name",
    "category",
    "sub_category",
    "model_year",
    "price",
    "description",
)


def _build_schema(records: list[ModelRecord]) -> tuple[list[str], list[str], int, int]:
    """Return (meta_cols, spec_cols, max_features, max_images)."""
    spec_keys: set[str] = set()
    max_features = 0
    max_images = 0
    for r in records:
        spec_keys.update(r.specs.keys())
        max_features = max(max_features, len(r.features))
        max_images = max(max_images, len(r.images))
    spec_cols = [f"spec_{k}" for k in sorted(spec_keys)]
    return list(META_COLUMNS), spec_cols, max_features, max_images


def _row_for(
    rec: ModelRecord,
    spec_cols: list[str],
    max_features: int,
    max_images: int,
) -> list[str]:
    row: list[str] = [
        rec.url,
        rec.name,
        rec.category,
        rec.sub_category,
        rec.model_year,
        rec.price,
        rec.description,
    ]
    for col in spec_cols:
        key = col[len("spec_"):]
        row.append(rec.specs.get(key, ""))
    for i in range(max_features):
        row.append(rec.features[i] if i < len(rec.features) else "")
    for i in range(max_images):
        row.append(rec.images[i] if i < len(rec.images) else "")
    return row


def export(records: list[ModelRecord], out_path: Path) -> Path:
    if not records:
        raise ValueError("No records to export — run `scrape` first.")

    meta_cols, spec_cols, max_features, max_images = _build_schema(records)
    feature_cols = [f"feature_{i + 1}" for i in range(max_features)]
    image_cols = [f"image_{i + 1}" for i in range(max_images)]
    headers = meta_cols + spec_cols + feature_cols + image_cols

    wb = Workbook()
    ws = wb.active
    ws.title = "Models"

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="FF222222", end_color="FF222222", fill_type="solid")
    header_align = Alignment(vertical="center", wrap_text=True)

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align

    for rec in records:
        ws.append(_row_for(rec, spec_cols, max_features, max_images))

    ws.freeze_panes = "B2"
    _autosize(ws, headers)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    log.info(
        "export: wrote %d rows × %d cols to %s",
        len(records),
        len(headers),
        out_path,
    )
    return out_path


def _autosize(ws, headers: list[str]) -> None:
    """Best-effort column sizing. Capped to avoid absurdly wide image-URL
    columns; the cell still holds the full value, this only affects display."""
    for idx, header in enumerate(headers, start=1):
        max_len = len(header)
        for cell in ws[get_column_letter(idx)][1:]:
            if cell.value is None:
                continue
            max_len = max(max_len, min(len(str(cell.value)), 80))
        ws.column_dimensions[get_column_letter(idx)].width = min(max_len + 2, 60)
