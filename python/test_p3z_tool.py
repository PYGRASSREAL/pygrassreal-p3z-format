"""Unit tests for the .p3z reference packer, validator, and safe unpacker."""

from __future__ import annotations

import hashlib
import json
import stat
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path

from p3z_tool import (
    MIMETYPE,
    MIMETYPE_BYTES,
    P3zError,
    pack_p3z,
    unpack_p3z,
    validate_p3z,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
DEMO_MEDIA = REPO_ROOT / "examples" / "demo_media"


def _make_manifest(files: list[tuple[str, str, bytes]]) -> bytes:
    return json.dumps(
        {
            "format": "p3z",
            "version": "1.0",
            "mediaType": MIMETYPE,
            "files": [
                {
                    "path": path,
                    "category": cat,
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
                for path, cat, data in files
            ],
        }
    ).encode("utf-8")


def _write_raw_zip(path: Path, entries: list[tuple[str, bytes, int, int]]) -> None:
    """Write entries as (name, data, compress_type, external_attr)."""
    with zipfile.ZipFile(path, mode="w") as zf:
        for name, data, method, ext_attr in entries:
            info = zipfile.ZipInfo(filename=name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = method
            info.extra = b""
            info.create_system = 3
            info.external_attr = ext_attr
            zf.writestr(info, data)


class P3zToolTests(unittest.TestCase):
    def test_pack_validate_unpack_roundtrip_and_magic_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            archive = tmp_path / "demo_media.p3z"
            extracted = tmp_path / "out"

            summary = pack_p3z(DEMO_MEDIA, archive)
            self.assertEqual(summary["mimetype"], MIMETYPE)
            self.assertEqual(summary["media_count"], 3)

            raw = archive.read_bytes()
            self.assertEqual(raw[0:4], b"PK\x03\x04")
            self.assertEqual(int.from_bytes(raw[28:30], "little"), 0)
            self.assertEqual(raw[30:38], b"mimetype")
            self.assertEqual(raw[38:73], MIMETYPE_BYTES)

            verified = validate_p3z(archive)
            self.assertEqual(verified["manifest"]["format"], "p3z")
            self.assertEqual(len(verified["manifest"]["files"]), 3)

            unpack_p3z(archive, extracted)
            self.assertEqual(
                (extracted / "images" / "sample_logo.qoi").read_bytes(),
                (DEMO_MEDIA / "images" / "sample_logo.qoi").read_bytes(),
            )
            self.assertEqual(
                (extracted / "text" / "captions.txt").read_bytes(),
                (DEMO_MEDIA / "text" / "captions.txt").read_bytes(),
            )

    def test_rejects_pdf_svg_scripts_3d_and_wrong_category(self) -> None:
        forbidden = [
            ("docs/doc.pdf", "docs"),
            ("images/doc.pdf", "images"),
            ("images/vec.svg", "images"),
            ("text/page.html", "text"),
            ("text/app.js", "text"),
            ("index.p3g", "root"),
            ("images/model.py3s", "images"),
            ("images/clip.mp4", "images"),
            ("misc/logo.png", "misc"),
            ("images/run.exe", "images"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.p3z"
            for bad_path, cat in forbidden:
                manifest = _make_manifest([(bad_path, cat, b"x")])
                _write_raw_zip(
                    p,
                    [
                        ("mimetype", MIMETYPE_BYTES, zipfile.ZIP_STORED, 0o100644 << 16),
                        ("manifest.json", manifest, zipfile.ZIP_DEFLATED, 0o100644 << 16),
                        (bad_path, b"x", zipfile.ZIP_STORED, 0o100644 << 16),
                    ],
                )
                with self.assertRaises(P3zError, msg=f"Should reject {bad_path}"):
                    validate_p3z(p)

    def test_rejects_sha256_tampering_and_manifest_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "tampered.p3z"
            good_img = b"PNGDATA123"
            tampered_img = b"PNGDATA124"

            # SHA-256 mismatch
            manifest = _make_manifest([("images/a.png", "images", good_img)])
            _write_raw_zip(
                p,
                [
                    ("mimetype", MIMETYPE_BYTES, zipfile.ZIP_STORED, 0o100644 << 16),
                    ("manifest.json", manifest, zipfile.ZIP_DEFLATED, 0o100644 << 16),
                    ("images/a.png", tampered_img, zipfile.ZIP_STORED, 0o100644 << 16),
                ],
            )
            with self.assertRaises(P3zError):
                validate_p3z(p)

            # Missing manifest.json
            _write_raw_zip(
                p,
                [
                    ("mimetype", MIMETYPE_BYTES, zipfile.ZIP_STORED, 0o100644 << 16),
                    ("images/a.png", good_img, zipfile.ZIP_STORED, 0o100644 << 16),
                ],
            )
            with self.assertRaises(P3zError):
                validate_p3z(p)

            # Extra unlisted file not present in manifest.json
            _write_raw_zip(
                p,
                [
                    ("mimetype", MIMETYPE_BYTES, zipfile.ZIP_STORED, 0o100644 << 16),
                    ("manifest.json", manifest, zipfile.ZIP_DEFLATED, 0o100644 << 16),
                    ("images/a.png", good_img, zipfile.ZIP_STORED, 0o100644 << 16),
                    ("images/extra.png", b"extra", zipfile.ZIP_STORED, 0o100644 << 16),
                ],
            )
            with self.assertRaises(P3zError):
                validate_p3z(p)

    def test_rejects_control_chars_in_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad_txt.p3z"
            for payload in (b"hello\x00world", b"hello\x7Fworld"):
                manifest = _make_manifest([("text/note.txt", "text", payload)])
                _write_raw_zip(
                    p,
                    [
                        ("mimetype", MIMETYPE_BYTES, zipfile.ZIP_STORED, 0o100644 << 16),
                        ("manifest.json", manifest, zipfile.ZIP_DEFLATED, 0o100644 << 16),
                        ("text/note.txt", payload, zipfile.ZIP_DEFLATED, 0o100644 << 16),
                    ],
                )
                with self.assertRaises(P3zError):
                    validate_p3z(p)

    def test_rejects_zip_slip_duplicates_symlinks_encrypted_and_zip_bomb(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.p3z"
            img = b"ok"
            manifest = _make_manifest([("images/a.png", "images", img)])

            # Zip-Slip path
            _write_raw_zip(
                p,
                [
                    ("mimetype", MIMETYPE_BYTES, zipfile.ZIP_STORED, 0o100644 << 16),
                    ("manifest.json", manifest, zipfile.ZIP_DEFLATED, 0o100644 << 16),
                    ("../evil.png", img, zipfile.ZIP_STORED, 0o100644 << 16),
                ],
            )
            with self.assertRaises(P3zError):
                validate_p3z(p)

            # Duplicate entry
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                _write_raw_zip(
                    p,
                    [
                        ("mimetype", MIMETYPE_BYTES, zipfile.ZIP_STORED, 0o100644 << 16),
                        ("manifest.json", manifest, zipfile.ZIP_DEFLATED, 0o100644 << 16),
                        ("images/a.png", img, zipfile.ZIP_STORED, 0o100644 << 16),
                        ("images/a.png", img, zipfile.ZIP_STORED, 0o100644 << 16),
                    ],
                )
            with self.assertRaises(P3zError):
                validate_p3z(p)

            # POSIX symlink
            _write_raw_zip(
                p,
                [
                    ("mimetype", MIMETYPE_BYTES, zipfile.ZIP_STORED, 0o100644 << 16),
                    ("manifest.json", manifest, zipfile.ZIP_DEFLATED, 0o100644 << 16),
                    ("images/a.png", b"/etc/passwd", zipfile.ZIP_STORED, (stat.S_IFLNK | 0o777) << 16),
                ],
            )
            with self.assertRaises(P3zError):
                validate_p3z(p)

            # Encrypted flag bit set in local & central headers
            _write_raw_zip(
                p,
                [
                    ("mimetype", MIMETYPE_BYTES, zipfile.ZIP_STORED, 0o100644 << 16),
                    ("manifest.json", manifest, zipfile.ZIP_DEFLATED, 0o100644 << 16),
                    ("images/a.png", img, zipfile.ZIP_STORED, 0o100644 << 16),
                ],
            )
            raw = bytearray(p.read_bytes())
            target_name = b"images/a.png"
            lh_name_pos = raw.index(target_name)
            lh_pos = lh_name_pos - 30
            self.assertEqual(raw[lh_pos : lh_pos + 4], b"PK\x03\x04")
            raw[lh_pos + 6] |= 0x01
            cd_name_pos = raw.index(target_name, lh_name_pos + 1)
            cd_pos = cd_name_pos - 46
            self.assertEqual(raw[cd_pos : cd_pos + 4], b"PK\x01\x02")
            raw[cd_pos + 8] |= 0x01
            p.write_bytes(bytes(raw))
            with self.assertRaises(P3zError):
                validate_p3z(p)

            # Compression-ratio zip bomb (>100:1 on >1 MiB)
            zeros = b"\x00" * (2 * 1024 * 1024)
            bomb_manifest = _make_manifest([("audio/bomb.wav", "audio", zeros)])
            _write_raw_zip(
                p,
                [
                    ("mimetype", MIMETYPE_BYTES, zipfile.ZIP_STORED, 0o100644 << 16),
                    ("manifest.json", bomb_manifest, zipfile.ZIP_DEFLATED, 0o100644 << 16),
                    ("audio/bomb.wav", zeros, zipfile.ZIP_DEFLATED, 0o100644 << 16),
                ],
            )
            with self.assertRaises(P3zError):
                validate_p3z(p)


if __name__ == "__main__":
    unittest.main()
