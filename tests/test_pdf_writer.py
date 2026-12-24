# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
"""Unit tests for the pure-stdlib PDF 1.4 writer and server PDF export."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

from akande._pdf import (
    PdfBlock,
    _decode_png_to_rgb,
    _escape_pdf_text,
    _paeth,
    _unfilter_scanline,
    write_simple_pdf,
)


def _make_png(
    width: int,
    height: int,
    *,
    color_type: int = 6,
    bit_depth: int = 8,
    filter_type: int = 0,
) -> bytes:
    bpp = 4 if color_type == 6 else 3
    rows = bytearray()
    for y in range(height):
        rows.append(filter_type)
        for x in range(width * bpp):
            rows.append((x * 17 + y * 31) & 0xFF)
    idat = zlib.compress(bytes(rows))

    def chunk(ctype: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
        return (
            struct.pack(">I4s", len(payload), ctype)
            + payload
            + struct.pack(">I", crc)
        )

    ihdr = struct.pack(
        ">IIBBBBB", width, height, bit_depth, color_type, 0, 0, 0
    )
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"tEXt", b"Comment\x00test")
        + chunk(b"IDAT", idat)
        + chunk(b"IEND", b"")
    )


class TestStdlibPdfWriter:
    def test_escape_pdf_text_handles_specials_and_unicode(self) -> None:
        escaped = _escape_pdf_text(r"Hello (world) \ emoji 🚀")
        assert r"\(world\)" in escaped
        assert r"\\" in escaped

    def test_paeth_branches(self) -> None:
        assert _paeth(10, 20, 20) == 10
        assert _paeth(20, 10, 20) == 10
        assert _paeth(10, 20, 5) == 25 - 5

    def test_png_filters_rgb_and_rgba(self, tmp_path: Path) -> None:
        for ct in (2, 6):
            for ft in (0, 1, 2, 3, 4):
                png = _make_png(4, 3, color_type=ct, filter_type=ft)
                decoded = _decode_png_to_rgb(png)
                assert decoded is not None
                assert decoded[0] == 4 and decoded[1] == 3

        logo_file = tmp_path / "logo.png"
        logo_file.write_bytes(
            _make_png(8, 8, color_type=6, filter_type=4)
        )
        out_pdf = tmp_path / "with_logo.pdf"
        data = write_simple_pdf(
            out_pdf,
            [
                PdfBlock("Heading", bold=True, font_size=14.0),
                PdfBlock(
                    "Right aligned", align="right", rgb=(0.0, 0.3, 0.8)
                ),
                PdfBlock(""),
            ],
            logo_path=logo_file,
        )
        assert data.startswith(b"%PDF-1.4\n")
        assert b"/Subtype /Image" in data
        assert out_pdf.is_file()

    def test_invalid_png_gracefully_ignored(
        self, tmp_path: Path
    ) -> None:
        assert _decode_png_to_rgb(b"not a png") is None
        assert (
            _decode_png_to_rgb(b"\x89PNG\r\n\x1a\n" + b"\x00" * 30)
            is None
        )
        bad_depth = _make_png(2, 2, bit_depth=16)
        assert _decode_png_to_rgb(bad_depth) is None
        bad_filter = _make_png(2, 2, filter_type=9)
        assert _decode_png_to_rgb(bad_filter) is None

        bad_logo = tmp_path / "bad.png"
        bad_logo.write_bytes(b"corrupt")
        out_pdf = tmp_path / "no_logo.pdf"
        data = write_simple_pdf(
            out_pdf, [PdfBlock("Still works")], logo_path=bad_logo
        )
        assert data.startswith(b"%PDF-1.4\n")
        assert b"/Subtype /Image" not in data

    def test_multipage_pagination(self, tmp_path: Path) -> None:
        blocks = [
            PdfBlock(f"Paragraph {i}: " + ("word " * 30))
            for i in range(45)
        ]
        out_pdf = tmp_path / "multi.pdf"
        data = write_simple_pdf(out_pdf, blocks)
        assert b"/Count 4" in data

    def test_unfilter_unsupported_raises(self) -> None:
        import pytest

        with pytest.raises(ValueError, match="Unsupported PNG filter"):
            _unfilter_scanline(7, b"\x01\x02\x03", bytearray(3), 3)

    def test_server_build_pdf_export(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        import cherrypy

        from akande.server.server import AkandeServer

        monkeypatch.setenv("AKANDE_HOME", str(tmp_path))
        srv = AkandeServer.__new__(AkandeServer)
        clean = [
            {
                "role": "user",
                "content": "Hello (there)",
                "timestamp": "10:00",
            },
            {
                "role": "assistant",
                "content": "General response",
                "timestamp": "",
            },
        ]
        pdf_bytes = srv._build_pdf_export(
            clean, "Briefing Export", tmp_path
        )
        assert pdf_bytes.startswith(b"%PDF-1.4\n")
        assert (
            cherrypy.response.headers["Content-Type"]
            == "application/pdf"
        )
