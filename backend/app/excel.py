"""Excel (.xlsx) dışa aktarma yardımcısı.

Tek sayfalık, başlık satırı + kayıt listesi formatında bir çalışma kitabı üretir.
Hem validasyon raporu hem de filtrelenmiş kayıt export'u bunu kullanır (DRY).
"""
from __future__ import annotations

import io
from collections.abc import Iterable

from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font

XLSX_MEDIA_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


def xlsx_response(
    filename: str,
    sheet_title: str,
    headers: list[str],
    rows: Iterable[list],
) -> StreamingResponse:
    """Verilen başlık ve satırlardan tek sayfalık xlsx üretip indirme yanıtı döner."""
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title

    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)  # başlık satırı (tek dokunuş, okunabilirlik)

    for row in rows:
        ws.append(row)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
