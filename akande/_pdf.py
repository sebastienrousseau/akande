# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
"""Minimal pure-stdlib PDF 1.4 writer for briefing and transcript exports.

Uses built-in PDF Standard 14 Type 1 fonts (``Helvetica`` and
``Helvetica-Bold``) and ``zlib`` Flate compression so PDF exports
require zero third-party imaging or layout dependencies.
"""

from __future__ import annotations

import struct
import textwrap
import zlib
from dataclasses import dataclass
from pathlib import Path

PAGE_WIDTH = 612.0
PAGE_HEIGHT = 792.0
MARGIN = 72.0
CONTENT_WIDTH = PAGE_WIDTH - 2.0 * MARGIN
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@dataclass(frozen=True)
class PdfBlock:
    """Single styled paragraph block in a generated PDF document."""

    text: str
    bold: bool = False
    font_size: float = 12.0
    leading: float = 14.0
    space_after: float = 6.0
    indent: float = 0.0
    align: str = "left"
    rgb: tuple[float, float, float] = (0.0, 0.0, 0.0)


def _escape_pdf_text(text: str) -> str:
    """Encode *text* to Latin-1 safe characters and escape PDF literals."""
    latin = text.encode("latin-1", errors="replace").decode("latin-1")
    return (
        latin.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


def _wrap_block_lines(block: PdfBlock) -> list[str]:
    """Wrap *block.text* to fit within the printable content width."""
    usable = max(120.0, CONTENT_WIDTH - block.indent)
    avg_char_width = block.font_size * (0.56 if block.bold else 0.52)
    max_chars = max(20, int(usable / avg_char_width))
    wrapped: list[str] = []
    for raw_line in block.text.splitlines() or [""]:
        stripped = raw_line.strip()
        if not stripped:
            continue
        wrapped.extend(
            textwrap.wrap(
                stripped,
                width=max_chars,
                break_long_words=True,
                break_on_hyphens=False,
            )
        )
    return wrapped or [""]


def _paeth(a: int, b: int, c: int) -> int:
    """PNG Paeth predictor helper (RFC 2083 section 6.6)."""
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _unfilter_scanline(
    ftype: int,
    raw: bytes | memoryview,
    prev: bytearray,
    bpp: int,
) -> bytearray:
    """Reconstruct one PNG scanline from filter type *ftype*."""
    out = bytearray(len(raw))
    for i, val in enumerate(raw):
        left = out[i - bpp] if i >= bpp else 0
        up = prev[i]
        up_left = prev[i - bpp] if i >= bpp else 0
        if ftype == 0:
            recon = val
        elif ftype == 1:
            recon = (val + left) & 0xFF
        elif ftype == 2:
            recon = (val + up) & 0xFF
        elif ftype == 3:
            recon = (val + ((left + up) >> 1)) & 0xFF
        elif ftype == 4:
            recon = (val + _paeth(left, up, up_left)) & 0xFF
        else:
            raise ValueError(f"Unsupported PNG filter: {ftype}")
        out[i] = recon
    return out


def _decode_png_to_rgb(
    png_bytes: bytes,
) -> tuple[int, int, bytes] | None:
    """Decode an 8-bit non-interlaced RGB/RGBA PNG to compressed RGB bytes."""
    if len(png_bytes) < 33 or not png_bytes.startswith(PNG_SIGNATURE):
        return None
    pos = 8
    width = height = color_type = -1
    idat_parts: list[bytes] = []
    while pos + 8 <= len(png_bytes):
        length, ctype = struct.unpack(">I4s", png_bytes[pos : pos + 8])
        pos += 8
        if pos + length + 4 > len(png_bytes):
            return None
        chunk = png_bytes[pos : pos + length]
        pos += length + 4
        if ctype == b"IHDR" and len(chunk) >= 13:
            width, height, bit_depth, color_type, comp, filt, inter = (
                struct.unpack(">IIBBBBB", chunk[:13])
            )
            if (
                bit_depth != 8
                or color_type not in (2, 6)
                or comp != 0
                or filt != 0
                or inter != 0
            ):
                return None
        elif ctype == b"IDAT":
            idat_parts.append(chunk)
        elif ctype == b"IEND":
            break
    if width <= 0 or height <= 0 or not idat_parts:
        return None
    return _reconstruct_rgb(
        width, height, color_type, b"".join(idat_parts)
    )


def _reconstruct_rgb(
    width: int,
    height: int,
    color_type: int,
    idat_stream: bytes,
) -> tuple[int, int, bytes] | None:
    """Decompress PNG IDAT bytes and return ``(width, height, zlib_rgb)``."""
    bpp = 4 if color_type == 6 else 3
    row_bytes = width * bpp
    try:
        raw = zlib.decompress(idat_stream)
    except zlib.error:
        return None
    if len(raw) < height * (1 + row_bytes):
        return None
    rgb = bytearray(width * height * 3)
    prev = bytearray(row_bytes)
    view = memoryview(raw)
    out_idx = 0
    offset = 0
    for _ in range(height):
        ftype = view[offset]
        scan = view[offset + 1 : offset + 1 + row_bytes]
        offset += 1 + row_bytes
        try:
            prev = _unfilter_scanline(ftype, scan, prev, bpp)
        except ValueError:
            return None
        if bpp == 3:
            rgb[out_idx : out_idx + row_bytes] = prev
            out_idx += row_bytes
        else:
            for px in range(0, row_bytes, 4):
                a = prev[px + 3]
                inv = 255 - a
                rgb[out_idx] = (prev[px] * a + 255 * inv) // 255
                rgb[out_idx + 1] = (prev[px + 1] * a + 255 * inv) // 255
                rgb[out_idx + 2] = (prev[px + 2] * a + 255 * inv) // 255
                out_idx += 3
    return width, height, zlib.compress(bytes(rgb))


def _paginate_blocks(
    blocks: list[PdfBlock],
    *,
    has_logo: bool,
    logo_size: float = 48.0,
) -> list[list[str]]:
    """Lay out *blocks* into per-page PDF content stream command lists."""
    pages: list[list[str]] = [[]]
    y = PAGE_HEIGHT - MARGIN
    if has_logo:
        lx = PAGE_WIDTH - MARGIN - logo_size
        ly = y - logo_size
        pages[0].append(
            f"q {logo_size:.2f} 0 0 {logo_size:.2f} {lx:.2f} {ly:.2f} cm /Im1 Do Q"
        )
        y = ly - 12.0

    for block in blocks:
        lines = _wrap_block_lines(block)
        font_ref = "/F2" if block.bold else "/F1"
        r, g, b = block.rgb
        avg_w = block.font_size * (0.56 if block.bold else 0.52)
        for line in lines:
            if y - block.leading < MARGIN:
                pages.append([])
                y = PAGE_HEIGHT - MARGIN
            y -= block.leading
            if block.align == "right":
                est_w = min(CONTENT_WIDTH, len(line) * avg_w)
                x = max(MARGIN, PAGE_WIDTH - MARGIN - est_w)
            else:
                x = MARGIN + block.indent
            esc = _escape_pdf_text(line)
            pages[-1].append(
                f"BT {font_ref} {block.font_size:.2f} Tf "
                f"{r:.3f} {g:.3f} {b:.3f} rg "
                f"1 0 0 1 {x:.2f} {y:.2f} Tm ({esc}) Tj ET"
            )
        y -= block.space_after
    return pages


def _assemble_pdf(
    page_commands: list[list[str]],
    logo_data: tuple[int, int, bytes] | None,
) -> bytes:
    """Serialize PDF 1.4 objects, xref table, and trailer."""
    objects: list[bytes] = []

    def add_obj(payload: bytes) -> int:
        objects.append(payload)
        return len(objects)

    f1_id = add_obj(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    f2_id = add_obj(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    )
    im_id = 0
    if logo_data is not None:
        w, h, zrgb = logo_data
        header = (
            f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 "
            f"/Filter /FlateDecode /Length {len(zrgb)} >>\nstream\n"
        ).encode("ascii")
        im_id = add_obj(header + zrgb + b"\nendstream")

    pages_placeholder_idx = len(objects)
    pages_id = add_obj(b"")
    xobj_entry = f" /XObject << /Im1 {im_id} 0 R >>" if im_id else ""
    resources = (
        f"<< /Font << /F1 {f1_id} 0 R /F2 {f2_id} 0 R >>{xobj_entry} >>"
    ).encode("ascii")

    kid_refs: list[str] = []
    for cmds in page_commands:
        stream_raw = "\n".join(cmds).encode("latin-1")
        comp = zlib.compress(stream_raw)
        content_id = add_obj(
            f"<< /Filter /FlateDecode /Length {len(comp)} >>\nstream\n".encode(
                "ascii"
            )
            + comp
            + b"\nendstream"
        )
        page_dict = (
            f"<< /Type /Page /Parent {pages_id} 0 R "
            f"/MediaBox [0 0 {PAGE_WIDTH:.0f} {PAGE_HEIGHT:.0f}] "
            f"/Resources ".encode("ascii")
            + resources
            + f" /Contents {content_id} 0 R >>".encode("ascii")
        )
        page_id = add_obj(page_dict)
        kid_refs.append(f"{page_id} 0 R")

    objects[pages_placeholder_idx] = (
        f"<< /Type /Pages /Kids [{' '.join(kid_refs)}] /Count {len(kid_refs)} >>".encode(
            "ascii"
        )
    )
    catalog_id = add_obj(
        f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    )

    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(buf))
        buf.extend(f"{idx} 0 obj\n".encode("ascii"))
        buf.extend(obj)
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buf)


def write_simple_pdf(
    file_path: Path,
    blocks: list[PdfBlock],
    *,
    logo_path: Path | None = None,
) -> bytes:
    """Render *blocks* to *file_path* as a PDF 1.4 file and return its bytes."""
    logo_data: tuple[int, int, bytes] | None = None
    if logo_path is not None and logo_path.is_file():
        try:
            logo_data = _decode_png_to_rgb(logo_path.read_bytes())
        except OSError:
            logo_data = None
    pages = _paginate_blocks(blocks, has_logo=logo_data is not None)
    pdf_bytes = _assemble_pdf(pages, logo_data)
    file_path.write_bytes(pdf_bytes)
    return pdf_bytes
