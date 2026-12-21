<div align="center">

<a href="https://pygrassreal.ai">
  <img src="assets/logo.png" alt="PyGrassReal Logo" width="220" />
</a>

# PyGrassReal Passive Media Pack (`.p3z`)
### Zero-Script Web Media Archive (Images, Video, Audio, UTF-8 Text) with SHA-256 Integrity

[![Specification](https://img.shields.io/badge/Specification-v1.0-blue.svg)](SPECIFICATION.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![MIME Type](https://img.shields.io/badge/MIME%20(Pending)-application%2Fvnd.pygrassreal.p3z%2Bzip-yellow.svg)](SPECIFICATION.md)
[![NVIDIA Inception](https://img.shields.io/badge/NVIDIA%20Inception-Program%20Member-76B900?logo=nvidia&logoColor=white)](https://www.nvidia.com/en-us/startups/)
[![NASA Space Apps 2026](https://img.shields.io/badge/NASA%20Space%20Apps-2026%20Global%20Participant-0B3D91?logo=nasa&logoColor=white)](https://www.spaceappschallenge.org/)

**A clean, organized PKZIP 2.0 media pack for `py3s://` and web delivery — strictly limited to passive raster images, video, audio, and UTF-8 text. Explicitly forbids `.pdf`, `.svg`, HTML, CSS, JavaScript, XML, `.p3g`, and 3D containers.**

[📖 Read Specification](SPECIFICATION.md) • [🐍 Reference Tool](python/) • [🧪 Examples](examples/) • [🏛️ Official Platform](https://pygrassreal.ai)

</div>

---

## Ecosystem Role

| Standard | MIME / Scheme | Purpose |
| :--- | :--- | :--- |
| **`.p3z`** | `application/vnd.pygrassreal.p3z+zip` *(IANA Pending)* | **Zero-script passive media pack** organizing `images/`, `video/`, `audio/`, and `text/` with SHA-256 manifest verification. |
| **`.p3gz`** | `application/vnd.pygrassreal.p3gz+zip` *(IANA Pending)* | **Self-contained offline page bundle** packing `index.p3g`, `.py3s`/`.py4s`, and assets into one file. |
| **`.p3g`** | `text/vnd.pygrassreal.p3g` *(IANA Pending)* | **Declarative plain-text script** (UTF-8) controlling images, video, audio, HUD controls, scroll timelines, and safe vector overlays. |
| **`.py3s`** | `model/vnd.pygrassreal.py3s` *(IANA Registered)* | **Binary 3D asset container** combining compressed `.spz` 3DGS, 1:1 physics collision mesh, metadata, thumbnail, and optional 3D print package. |
| **`.py4s`** | `model/vnd.pygrassreal.py4s` *(IANA Registered)* | **Binary 4D dynamic asset container** with temporal motion fields and deformable physics collision. |
| **`py3s://`** | Provisional URI Scheme (RFC 7595, IANA Pending) | **OS deep-link scheme** launching native spatial browsers directly without an HTML browser. |

---

## Strict 4-Category Layout

```text
demo_media.p3z (PKZIP 2.0)
├── mimetype                  # Entry 0, STORED, exact ASCII "application/vnd.pygrassreal.p3z+zip"
├── manifest.json             # Required UTF-8 JSON index with per-file bytes & SHA-256 digests
├── images/                   # .qoi, .png, .jpg, .jpeg, .webp (no .svg)
├── video/                    # .mp4, .webm
├── audio/                    # .ogg, .opus, .mp3, .wav, .m4a
└── text/                     # .txt UTF-8 only (no .pdf, .html, .js, .xml)
```

---

## Quick Start (Reference Python Tool)

Requires Python 3.10+ (standard library only, zero external dependencies):

```bash
# Pack a media directory (auto-generates manifest.json with SHA-256 checksums)
python python/p3z_tool.py pack examples/demo_media examples/demo_media.p3z

# Validate magic bytes, strict categories, extensions, SHA-256 digests, and anti-zip-bomb limits
python python/p3z_tool.py validate examples/demo_media.p3z

# Validate first, then safely extract into a destination folder
python python/p3z_tool.py unpack examples/demo_media.p3z ./extracted_media
```

Run the security & integrity test suite:

```bash
python -m unittest discover -s python -v
```

---

## Repository Layout

- [`SPECIFICATION.md`](SPECIFICATION.md) — Full `.p3z` v1.0 specification (English).
- [`python/p3z_tool.py`](python/p3z_tool.py) — Zero-dependency reference packer, validator, and safe unpacker with SHA-256 checks.
- [`python/test_p3z_tool.py`](python/test_p3z_tool.py) — Unit tests covering round-trips, forbidden `.pdf`/`.svg`/scripts/3D rejection, SHA-256 tampering, wrong categories, Zip-Slip, symlinks, encryption, and zip-bomb limits.
- [`examples/demo_media/`](examples/demo_media/) — Sample unpacked media directory (`manifest.json`, `images/`, `text/`).
- [`examples/demo_media.p3z`](examples/demo_media.p3z) — Pre-built valid `.p3z` archive generated with `p3z_tool.py`.
- [`LICENSE`](LICENSE) — MIT License.

---

## License & Contact

Released under the [MIT License](LICENSE).  
**PyGrassReal AI** — Prachaya Buapad (`admin@pygrassreal.ai`) · https://pygrassreal.ai
