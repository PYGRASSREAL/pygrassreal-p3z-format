"""Reference zero-dependency packer, validator, and safe unpacker for .p3z passive media packs."""

from __future__ import annotations

import hashlib
import json
import stat
import sys
import zipfile
from pathlib import Path

MIMETYPE = "application/vnd.pygrassreal.p3z+zip"
MIMETYPE_BYTES = MIMETYPE.encode("ascii")
ZIP_LOCAL_MAGIC = b"PK\x03\x04"

SPECIAL_ROOT_FILES = {"mimetype", "manifest.json"}
CATEGORY_EXTS: dict[str, set[str]] = {
    "images": {".qoi", ".png", ".jpg", ".jpeg", ".webp"},
    "video": {".mp4", ".webm"},
    "audio": {".ogg", ".opus", ".mp3", ".wav", ".m4a"},
    "text": {".txt"},
}
PRECOMPRESSED_EXTS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".mp4",
    ".webm",
    ".ogg",
    ".opus",
    ".mp3",
    ".m4a",
}

MAX_ENTRIES = 2500
MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
MAX_UNCOMPRESSED_TOTAL_BYTES = 512 * 1024 * 1024
MAX_SINGLE_ENTRY_BYTES = 192 * 1024 * 1024
MAX_MANIFEST_JSON_BYTES = 64 * 1024
MAX_TEXT_ENTRY_BYTES = 2 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100.0
RATIO_CHECK_MIN_BYTES = 1 * 1024 * 1024

ALLOWED_METHODS = {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
CHUNK_SIZE = 64 * 1024


class P3zError(ValueError):
    """Raised when a .p3z archive or input violates specification rules."""


def validate_entry_path(name: str) -> str:
    """Validate path safety and strict root/category extension mapping.

    Returns "root" for mimetype/manifest.json, or the category directory name.
    """
    if not name:
        raise P3zError("Empty entry path")
    if name.startswith("/") or "\\" in name or ":" in name:
        raise P3zError(f"Unsafe entry path: {name!r}")
    for ch in name:
        code = ord(ch)
        if code < 0x20 or code == 0x7F:
            raise P3zError(f"Control character in entry path: {name!r}")
    if name.endswith("/"):
        raise P3zError(f"Directory entry not allowed: {name!r}")

    parts = name.split("/")
    for seg in parts:
        if seg in ("", ".", ".."):
            raise P3zError(f"Invalid path segment in entry: {name!r}")

    if len(parts) == 1:
        if name in SPECIAL_ROOT_FILES:
            return "root"
        raise P3zError(f"Disallowed root file: {name!r}")

    category = parts[0]
    if category not in CATEGORY_EXTS:
        raise P3zError(f"Disallowed top-level directory {category!r} in entry: {name!r}")
    if parts[-1] in SPECIAL_ROOT_FILES:
        raise P3zError(f"Reserved filename outside root: {name!r}")

    ext = Path(parts[-1]).suffix.lower()
    if ext not in CATEGORY_EXTS[category]:
        raise P3zError(f"Extension {ext!r} is not allowed in {category!r}/: {name!r}")
    return category


def validate_plain_text(data: bytes, label: str) -> None:
    """Validate UTF-8 plain text inside text/*.txt with control-character rejection."""
    if len(data) > MAX_TEXT_ENTRY_BYTES:
        raise P3zError(f"{label} exceeds {MAX_TEXT_ENTRY_BYTES} bytes")
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise P3zError(f"{label} is not valid UTF-8") from exc
    for ch in text:
        code = ord(ch)
        if code == 0x7F or (code < 0x20 and ch not in ("\t", "\n", "\r")):
            raise P3zError(f"{label} contains forbidden control character 0x{code:02X}")


def _is_valid_sha256_hex(val: object) -> bool:
    if not isinstance(val, str) or len(val) != 64:
        return False
    return all(c in "0123456789abcdef" for c in val)


def _validate_manifest_schema(data: bytes) -> dict:
    if len(data) > MAX_MANIFEST_JSON_BYTES:
        raise P3zError(f"manifest.json exceeds {MAX_MANIFEST_JSON_BYTES} bytes")
    try:
        parsed = json.loads(data.decode("utf-8", errors="strict"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise P3zError("manifest.json is not valid UTF-8 JSON") from exc
    if not isinstance(parsed, dict):
        raise P3zError("manifest.json root must be a JSON object")
    if parsed.get("format") != "p3z":
        raise P3zError("manifest.json 'format' must be 'p3z'")
    if parsed.get("version") != "1.0":
        raise P3zError("manifest.json 'version' must be '1.0'")
    if parsed.get("mediaType") != MIMETYPE:
        raise P3zError(f"manifest.json 'mediaType' must be {MIMETYPE!r}")
    files = parsed.get("files")
    if not isinstance(files, list):
        raise P3zError("manifest.json 'files' must be a list")

    seen_paths: set[str] = set()
    for item in files:
        if not isinstance(item, dict):
            raise P3zError("manifest.json 'files' items must be objects")
        p = item.get("path")
        cat = item.get("category")
        size = item.get("bytes")
        digest = item.get("sha256")
        if not isinstance(p, str):
            raise P3zError("manifest.json file entry missing string 'path'")
        expected_cat = validate_entry_path(p)
        if expected_cat == "root" or cat != expected_cat:
            raise P3zError(f"manifest.json category mismatch for {p!r}")
        if p in seen_paths:
            raise P3zError(f"Duplicate path in manifest.json: {p!r}")
        seen_paths.add(p)
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise P3zError(f"manifest.json invalid 'bytes' for {p!r}")
        if not _is_valid_sha256_hex(digest):
            raise P3zError(f"manifest.json invalid 'sha256' for {p!r}")
    return parsed


def _make_zip_info(arcname: str, compress_type: int) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(filename=arcname, date_time=(2026, 1, 1, 0, 0, 0))
    info.compress_type = compress_type
    info.extra = b""
    info.create_system = 3  # POSIX
    info.external_attr = 0o100644 << 16
    return info


def pack_p3z(source_dir: Path, output_path: Path) -> dict:
    """Pack a validated media directory into a .p3z archive with SHA-256 manifest."""
    src = source_dir.resolve()
    if not src.is_dir():
        raise P3zError(f"Source directory does not exist: {src}")

    base_meta: dict[str, object] = {}
    manifest_src = src / "manifest.json"
    if manifest_src.is_file():
        raw_m = manifest_src.read_bytes()
        if len(raw_m) > MAX_MANIFEST_JSON_BYTES:
            raise P3zError(f"manifest.json exceeds {MAX_MANIFEST_JSON_BYTES} bytes")
        try:
            loaded = json.loads(raw_m.decode("utf-8", errors="strict"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise P3zError("Source manifest.json is not valid UTF-8 JSON") from exc
        if not isinstance(loaded, dict):
            raise P3zError("Source manifest.json root must be a JSON object")
        for key in ("title", "author"):
            if isinstance(loaded.get(key), str):
                base_meta[key] = loaded[key]

    media_entries: list[tuple[str, str, Path]] = []
    for path in sorted(src.rglob("*")):
        if path.is_symlink():
            raise P3zError(f"Symlink not allowed in source directory: {path}")
        if not path.is_file():
            continue
        rel = path.relative_to(src).as_posix()
        if rel in SPECIAL_ROOT_FILES:
            continue
        category = validate_entry_path(rel)
        media_entries.append((rel, category, path))

    if len(media_entries) + 2 > MAX_ENTRIES:
        raise P3zError(f"Too many entries (max {MAX_ENTRIES})")

    manifest_files: list[dict[str, object]] = []
    prepared_data: list[tuple[str, bytes, int]] = []
    for rel, category, path in media_entries:
        data = path.read_bytes()
        if category == "text":
            validate_plain_text(data, rel)
        digest = hashlib.sha256(data).hexdigest()
        manifest_files.append(
            {
                "path": rel,
                "category": category,
                "bytes": len(data),
                "sha256": digest,
            }
        )
        ext = path.suffix.lower()
        method = zipfile.ZIP_STORED if ext in PRECOMPRESSED_EXTS else zipfile.ZIP_DEFLATED
        prepared_data.append((rel, data, method))

    manifest_obj = {
        "format": "p3z",
        "version": "1.0",
        **base_meta,
        "mediaType": MIMETYPE,
        "files": manifest_files,
    }
    manifest_bytes = json.dumps(manifest_obj, indent=2).encode("utf-8")
    _validate_manifest_schema(manifest_bytes)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, mode="w", allowZip64=True) as zf:
        zf.writestr(_make_zip_info("mimetype", zipfile.ZIP_STORED), MIMETYPE_BYTES)
        zf.writestr(_make_zip_info("manifest.json", zipfile.ZIP_DEFLATED), manifest_bytes)
        for rel, data, method in prepared_data:
            zf.writestr(_make_zip_info(rel, method), data)

    return validate_p3z(output_path)


def validate_p3z(archive_path: Path) -> dict:
    """Strictly validate a .p3z archive including category rules, SHA-256, and zip-bomb guards."""
    path = Path(archive_path)
    if not path.is_file():
        raise P3zError(f"Archive not found: {path}")

    archive_size = path.stat().st_size
    if archive_size > MAX_ARCHIVE_BYTES:
        raise P3zError(f"Archive exceeds {MAX_ARCHIVE_BYTES} bytes")
    if archive_size < 30 + len("mimetype") + len(MIMETYPE_BYTES):
        raise P3zError("Archive is too small to be a valid .p3z pack")

    with path.open("rb") as raw_f:
        header = raw_f.read(30 + len("mimetype") + len(MIMETYPE_BYTES))
    if header[:4] != ZIP_LOCAL_MAGIC:
        raise P3zError("Missing PKZIP local header magic at offset 0")
    extra_len = int.from_bytes(header[28:30], "little")
    if extra_len != 0:
        raise P3zError("Entry 0 'mimetype' must not contain extra fields")
    if header[30:38] != b"mimetype" or header[38 : 38 + len(MIMETYPE_BYTES)] != MIMETYPE_BYTES:
        raise P3zError("Entry 0 must be uncompressed 'mimetype' with exact application/vnd.pygrassreal.p3z+zip bytes")

    try:
        zf = zipfile.ZipFile(path, mode="r")
    except zipfile.BadZipFile as exc:
        raise P3zError("Corrupt or invalid ZIP archive") from exc

    with zf:
        infos = zf.infolist()
        if not infos:
            raise P3zError("Archive is empty")
        if len(infos) > MAX_ENTRIES:
            raise P3zError(f"Archive exceeds max entry count ({MAX_ENTRIES})")

        first = infos[0]
        if first.filename != "mimetype" or first.compress_type != zipfile.ZIP_STORED:
            raise P3zError("Entry 0 must be STORED 'mimetype'")

        seen: set[str] = set()
        total_uncompressed = 0
        manifest: dict | None = None
        actual_media: dict[str, tuple[str, int, str]] = {}

        for info in infos:
            name = info.filename
            if name in seen:
                raise P3zError(f"Duplicate entry in archive: {name!r}")
            seen.add(name)

            category = validate_entry_path(name)

            if info.flag_bits & 0x1:
                raise P3zError(f"Encrypted entry not allowed: {name!r}")
            if info.compress_type not in ALLOWED_METHODS:
                raise P3zError(f"Unsupported compression method {info.compress_type} for {name!r}")
            mode = (info.external_attr >> 16) & 0o170000
            if mode == stat.S_IFLNK:
                raise P3zError(f"Symlink entry not allowed: {name!r}")
            if info.file_size > MAX_SINGLE_ENTRY_BYTES:
                raise P3zError(f"Entry exceeds max single-entry size: {name!r}")

            read_total = 0
            hasher = hashlib.sha256()
            keep_bytes = name in SPECIAL_ROOT_FILES or category == "text"
            chunks: list[bytes] = []

            with zf.open(info, "r") as stream:
                while True:
                    chunk = stream.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    read_total += len(chunk)
                    total_uncompressed += len(chunk)
                    if read_total > MAX_SINGLE_ENTRY_BYTES:
                        raise P3zError(f"Actual entry size exceeds limit: {name!r}")
                    if total_uncompressed > MAX_UNCOMPRESSED_TOTAL_BYTES:
                        raise P3zError("Total uncompressed size exceeds limit")
                    if category == "text" and read_total > MAX_TEXT_ENTRY_BYTES:
                        raise P3zError(f"Text entry exceeds {MAX_TEXT_ENTRY_BYTES} bytes: {name!r}")
                    hasher.update(chunk)
                    if keep_bytes:
                        chunks.append(chunk)

            if read_total > RATIO_CHECK_MIN_BYTES:
                if info.compress_size == 0 or (read_total / info.compress_size) > MAX_COMPRESSION_RATIO:
                    raise P3zError(f"Compression ratio exceeds {MAX_COMPRESSION_RATIO}:1 for {name!r}")

            payload = b"".join(chunks) if keep_bytes else b""
            if name == "mimetype":
                if payload != MIMETYPE_BYTES:
                    raise P3zError("Invalid 'mimetype' content")
            elif name == "manifest.json":
                manifest = _validate_manifest_schema(payload)
            else:
                if category == "text":
                    validate_plain_text(payload, name)
                actual_media[name] = (category, read_total, hasher.hexdigest())

        if manifest is None:
            raise P3zError("Archive is missing required root 'manifest.json'")

        manifest_map = {
            item["path"]: (item["category"], item["bytes"], item["sha256"])
            for item in manifest["files"]
        }
        if set(manifest_map.keys()) != set(actual_media.keys()):
            missing = sorted(set(manifest_map.keys()) - set(actual_media.keys()))
            extra = sorted(set(actual_media.keys()) - set(manifest_map.keys()))
            raise P3zError(f"Manifest file mismatch (missing={missing}, unlisted={extra})")

        for rel_path, expected in manifest_map.items():
            actual = actual_media[rel_path]
            if actual != expected:
                raise P3zError(f"Integrity check failed for {rel_path!r}: expected {expected}, got {actual}")

        return {
            "mimetype": MIMETYPE,
            "entry_count": len(infos),
            "media_count": len(actual_media),
            "archive_bytes": archive_size,
            "uncompressed_bytes": total_uncompressed,
            "manifest": manifest,
        }


def unpack_p3z(archive_path: Path, dest_dir: Path) -> dict:
    """Validate (including SHA-256) and safely extract a .p3z archive into dest_dir."""
    summary = validate_p3z(archive_path)
    dest_root = dest_dir.resolve()
    dest_root.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(archive_path, mode="r") as zf:
        for info in zf.infolist():
            target = (dest_root / info.filename).resolve()
            if not target.is_relative_to(dest_root):
                raise P3zError(f"Refusing to extract outside destination: {info.filename!r}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                while True:
                    chunk = src.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    dst.write(chunk)
    return summary


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) < 2:
        print("Usage: p3z_tool.py <pack <src_dir> <out.p3z> | validate <file.p3z> | unpack <file.p3z> <dest_dir>>")
        return 2
    cmd = args[0]
    try:
        if cmd == "pack" and len(args) == 3:
            res = pack_p3z(Path(args[1]), Path(args[2]))
            print(json.dumps({"ok": True, "action": "pack", **res}, indent=2))
            return 0
        if cmd == "validate" and len(args) == 2:
            res = validate_p3z(Path(args[1]))
            print(json.dumps({"ok": True, "action": "validate", **res}, indent=2))
            return 0
        if cmd == "unpack" and len(args) == 3:
            res = unpack_p3z(Path(args[1]), Path(args[2]))
            print(json.dumps({"ok": True, "action": "unpack", **res}, indent=2))
            return 0
        raise P3zError(f"Invalid arguments for command {cmd!r}")
    except P3zError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
