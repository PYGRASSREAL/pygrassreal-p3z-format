# PyGrassReal `.p3z` Zero-Script Passive Media Pack Specification

- **Media Type:** `application/vnd.pygrassreal.p3z+zip` *(IANA Registration Pending)*
- **Structured Syntax Suffix:** `+zip` (RFC 6839)
- **Specification Version:** `1.0`
- **File Extension:** `.p3z`
- **Developer / Change Controller:** PyGrassReal AI (`Prachaya Buapad`, `admin@pygrassreal.ai`)
- **License:** MIT (see [`LICENSE`](LICENSE))

---

## 1. Overview & Ecosystem Role

`.p3z` (`application/vnd.pygrassreal.p3z+zip`) is a **zero-script, passive web media archive** designed to organize and transport clean raster images, video, audio, and plain UTF-8 text over `py3s://` and HTTPS with strict per-file SHA-256 integrity.

To preserve a minimal attack surface with **zero active scripting**, `.p3z` strictly excludes **`.pdf`**, **`.svg`**, HTML/CSS/JS/XML, executables, `.p3g` page scripts, and 3D/4D model containers. Each layer of the PyGrassReal ecosystem has a single unambiguous responsibility:

| Standard | Media Type / Scheme | Role |
| :--- | :--- | :--- |
| **`.p3z`** | `application/vnd.pygrassreal.p3z+zip` *(IANA Pending)* | **Zero-script passive media pack** organizing `images/`, `video/`, `audio/`, and `text/` with SHA-256 manifest verification (no PDF, SVG, HTML, JS, `.p3g`, or 3D). |
| **`.p3gz`** | `application/vnd.pygrassreal.p3gz+zip` *(IANA Pending)* | **Self-contained offline page bundle** containing `index.p3g`, `.py3s`/`.py4s`, and assets. |
| **`.p3g`** | `text/vnd.pygrassreal.p3g` *(IANA Pending)* | **Declarative plain-text script** (UTF-8) controlling images, video, audio, HUD widgets, scroll timelines, and safe vector overlays. |
| **`.py3s`** | `model/vnd.pygrassreal.py3s` *(IANA Registered)* | **Binary 3D asset container** combining compressed `.spz` 3DGS, 1:1 physics collision mesh, metadata, thumbnail, and optional 3D print package. |
| **`.py4s`** | `model/vnd.pygrassreal.py4s` *(IANA Registered)* | **Binary 4D dynamic asset container** with temporal motion fields and deformable physics collision. |
| **`py3s://`** | Provisional URI Scheme (RFC 7595, IANA Pending) | **OS deep-link scheme** launching native spatial browsers directly without an HTML browser. |

---

## 2. Media Type, Magic Bytes & Packaging Format

- **Media Type:** `application/vnd.pygrassreal.p3z+zip` *(IANA Registration Pending, structured `+zip` suffix per RFC 6839)*
- **File Extension:** `.p3z`
- **Container Format:** Standard PKZIP 2.0 archive using UTF-8 entry names and forward slashes (`/`) as path separators.
- **Entry 0 (`mimetype`) Requirement (EPUB/ODF Convention):**
  - MUST be the very first entry in the archive (index `0`).
  - Entry name MUST be exactly `mimetype` (8 ASCII bytes).
  - Compression method MUST be `STORED` (`0`, uncompressed).
  - Local file header extra field length MUST be `0` (`extra = b""`).
  - Content MUST be the exact **35-byte** ASCII string `application/vnd.pygrassreal.p3z+zip` with no trailing newline or whitespace.
  - Resultant fixed magic signature:
    - Offset `0`: `0x50 0x4B 0x03 0x04` (`"PK\x03\x04"`)
    - Offset `30`: ASCII `"mimetypeapplication/vnd.pygrassreal.p3z+zip"`

---

## 3. Strict Category Directory Layout & `manifest.json` Schema

Only two files are permitted at the archive root (`mimetype` and `manifest.json`), and every media entry MUST reside inside one of the **four** whitelisted category directories:

```text
demo_media.p3z (PKZIP 2.0)
├── mimetype                  # REQUIRED — Entry 0, STORED, exact 35 ASCII bytes
├── manifest.json             # REQUIRED — UTF-8 JSON index with SHA-256 checksums
├── images/                   # .qoi, .png, .jpg, .jpeg, .webp
├── video/                    # .mp4, .webm
├── audio/                    # .ogg, .opus, .mp3, .wav, .m4a
└── text/                     # .txt (UTF-8 plain text, <= 2 MiB each)
```

| Directory | Allowed Extensions (lowercase) | Notes |
| :--- | :--- | :--- |
| `images/` | `.qoi`, `.png`, `.jpg`, `.jpeg`, `.webp` | Pure raster images only. Producers SHOULD strip EXIF/metadata from JPEG files to reduce attack surface and protect privacy. |
| `video/` | `.mp4`, `.webm` | Passive video media streams; viewers MUST ignore interactive/script tracks. |
| `audio/` | `.ogg`, `.opus`, `.mp3`, `.wav`, `.m4a` | Passive audio media streams. |
| `text/` | `.txt` | Valid UTF-8 plain text (`<= 2 MiB` per file). MUST reject NUL (`0x00`), C0 control characters (`0x01..0x1F` except `\t`, `\n`, `\r`), and DEL (`0x7F`). |

### Required `manifest.json` Schema

`manifest.json` MUST be a valid UTF-8 JSON object (`<= 64 KiB`) containing:

- `format`: MUST be `"p3z"`
- `version`: MUST be `"1.0"`
- `mediaType`: MUST be `"application/vnd.pygrassreal.p3z+zip"`
- `title` *(optional string)*: human-readable pack title
- `author` *(optional string)*: author or organization name
- `files`: REQUIRED array of objects describing **every** media entry in the archive **1:1**:
  - `path`: exact archive path (e.g., `"images/sample_logo.qoi"`)
  - `category`: directory name matching the path prefix (`"images"`, `"video"`, `"audio"`, or `"text"`)
  - `bytes`: non-negative integer matching the actual decompressed byte length
  - `sha256`: 64-character lowercase hexadecimal SHA-256 digest matching the actual entry bytes

Validators MUST reject archives where any file is missing from `manifest.json`, where `manifest.json` references a non-existent file, or where any `bytes` / `sha256` value disagrees with the streamed entry content.

---

## 4. Explicitly Forbidden Content (Zero Active Scripting)

To guarantee that `.p3z` contains **no embedded programming, markup, or active document languages**, the following are strictly forbidden anywhere inside the archive:

- **`.pdf`** — can carry PDF JavaScript, Launch Actions, XFA/XML forms, and embedded attachments (use `text/*.txt` or raster `images/*.png`/`.webp`/`.qoi` instead).
- **`.svg`** — XML format capable of embedding `<script>` (JavaScript), `<foreignObject>` (HTML), and XXE payloads.
- **Web & markup languages:** `.html`, `.htm`, `.css`, `.js`, `.mjs`, `.ts`, `.xml`, `.json` (except root `manifest.json`), `.wasm`.
- **Office documents / macros:** `.docx`, `.xlsx`, `.pptx`, `.doc`, `.xls`, `.ppt`.
- **Spatial scripts & 3D/4D containers:** `.p3g` (kept in `.p3g` / `.p3gz`), `.py3s`, `.py4s`, `.spz`, `.splat` (kept in dedicated `model/vnd.pygrassreal.*` containers).
- **Executables & shell scripts:** `.exe`, `.dll`, `.so`, `.dylib`, `.bat`, `.ps1`, `.sh`, `.cmd`, `.py`.
- **Nested archives:** `.zip`, `.p3gz`, `.p3z`, `.tar`, `.gz`, `.7z`, `.jar`.
- Any file placed outside the root special files or the 4 whitelisted category directories, or with an extension not matching its directory.

---

## 5. Security, SHA-256 Integrity & Anti-Zip-Bomb Requirements

| Limit Constant | Value |
| :--- | :--- |
| `MAX_ENTRIES` | `2,500` entries |
| `MAX_ARCHIVE_BYTES` | `256 MiB` (`268,435,456` bytes) |
| `MAX_UNCOMPRESSED_TOTAL_BYTES` | `512 MiB` (`536,870,912` bytes) |
| `MAX_SINGLE_ENTRY_BYTES` | `192 MiB` (`201,326,592` bytes) |
| `MAX_MANIFEST_JSON_BYTES` | `64 KiB` (`65,536` bytes) |
| `MAX_TEXT_ENTRY_BYTES` | `2 MiB` (`2,097,152` bytes) |
| `MAX_COMPRESSION_RATIO` | `100.0` (enforced for uncompressed entries `> 1 MiB`) |

Additional mandatory checks:
1. **Zip-Slip & Path Sanitization:** Reject empty paths, leading `/`, backslashes `\`, colons `:`, directory entries ending in `/`, path segments `.` or `..`, NUL bytes, C0 control characters (`0x00..0x1F`), and DEL (`0x7F`). Canonical extraction targets MUST remain strictly inside the destination directory.
2. **Duplicate Entries:** Reject archives with duplicate entry names (case-sensitive).
3. **No Symlinks:** Reject POSIX symlink entries (`(external_attr >> 16) & 0o170000 == 0o120000`).
4. **No Encryption:** Reject encrypted ZIP entries (general purpose bit flag bit `0`).
5. **Allowed Compression Methods:** Only `STORED (0)` and `DEFLATE (8)` are permitted. Pre-compressed media (`.png`, `.jpg`, `.jpeg`, `.webp`, `.mp4`, `.webm`, `.ogg`, `.opus`, `.mp3`, `.m4a`) SHOULD use `STORED (0)`; `.qoi`, `.wav`, `.txt`, and `manifest.json` SHOULD use `DEFLATE (8)`.
6. **Streaming Byte Count & SHA-256 Verification:** Count actual decompressed bytes and compute SHA-256 incrementally while reading; abort immediately on any mismatch or limit breach.

---

## 6. Reference Tooling & Protocol Integration (`py3s://`)

This repository ships a zero-dependency Python 3 reference tool at [`python/p3z_tool.py`](python/p3z_tool.py):

```bash
# Pack a folder containing images/, video/, audio/, and/or text/ into a .p3z archive
# (automatically generates manifest.json with per-file bytes and SHA-256 checksums)
python python/p3z_tool.py pack examples/demo_media examples/demo_media.p3z

# Validate magic bytes, mimetype, category/extension rules, SHA-256 digests, and anti-zip-bomb limits
python python/p3z_tool.py validate examples/demo_media.p3z

# Validate first, then safely extract to a destination directory
python python/p3z_tool.py unpack examples/demo_media.p3z out_dir
```

Over `py3s://` *(Provisional, IANA Pending)* and HTTPS, servers MAY deliver `.p3z` packs as organized, integrity-checked passive media libraries shared across multiple `.p3g` pages.
