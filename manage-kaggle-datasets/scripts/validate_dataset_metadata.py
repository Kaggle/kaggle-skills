#!/usr/bin/env python3
"""Pre-flight validator for Kaggle dataset-metadata.json and upload folders.

Copyright 2026 Google LLC

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    https://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import struct
import sys
from pathlib import Path
from typing import Any

SUPPORTED_LICENSES = frozenset(
    {
        "CC0-1.0",
        "CC-BY-SA-3.0",
        "CC-BY-SA-4.0",
        "CC-BY-NC-SA-4.0",
        "GPL-2.0",
        "ODbL-1.0",
        "DbCL-1.0",
        "copyright-authors",
        "other",
        "unknown",
        "CC-BY-4.0",
        "CC-BY-NC-4.0",
        "PDDL",
        "CC-BY-3.0",
        "CC-BY-3.0-IGO",
        "US-Government-Works",
        "CC-BY-NC-SA-3.0-IGO",
        "CDLA-Permissive-1.0",
        "CDLA-Sharing-1.0",
        "CC-BY-ND-4.0",
        "CC-BY-NC-ND-4.0",
        "ODC-BY-1.0",
        "LGPL-3.0",
        "AGPL-3.0",
        "FDL-1.3",
        "EU-ODP-Legal-Notice",
        "apache-2.0",
        "GPL-3.0",
    }
)

SUPPORTED_DATA_TYPES = frozenset(
    {
        "string",
        "boolean",
        "numeric",
        "datetime",
        "id",
        "uuid",
        "latitude",
        "longitude",
        "coordinates",
        "country",
        "province",
        "postalcode",
        "address",
        "email",
        "url",
        "integer",
        "decimal",
        "city",
    }
)

SUPPORTED_UPDATE_FREQUENCIES = frozenset(
    {
        "not specified",
        "never",
        "annually",
        "quarterly",
        "monthly",
        "weekly",
        "daily",
        "hourly",
    }
)

SUPPORTED_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
TABULAR_EXTENSIONS = frozenset({".parquet", ".xlsx", ".xls", ".tsv", ".feather", ".orc"})
SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
OWNER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
MIN_IMAGE_WIDTH = 560
MIN_IMAGE_HEIGHT = 280


def _read_image_dimensions(path: Path) -> tuple[int, int] | None:
    """Return (width, height) for PNG or JPEG images using only stdlib."""
    try:
        data = path.read_bytes()
    except OSError:
        return None

    # PNG: 8-byte signature + IHDR chunk (width, height at bytes 16..24)
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        width, height = struct.unpack(">II", data[16:24])
        return int(width), int(height)

    # JPEG: walk SOI markers until SOF0/SOF1/SOF2
    if len(data) >= 4 and data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            while i < len(data) and data[i] == 0xFF:
                i += 1
            if i >= len(data):
                break
            marker = data[i]
            i += 1
            if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
                continue
            if i + 2 > len(data):
                break
            seg_len = struct.unpack(">H", data[i : i + 2])[0]
            if seg_len < 2 or i + seg_len > len(data):
                break
            if marker in (0xC0, 0xC1, 0xC2) and seg_len >= 7:
                height, width = struct.unpack(">HH", data[i + 3 : i + 7])
                return int(width), int(height)
            i += seg_len

    return None


def _validate_id(dataset_id: Any, errors: list[str]) -> None:
    if not isinstance(dataset_id, str) or not dataset_id.strip():
        errors.append("Field 'id' must be a non-empty '<owner>/<slug>' string.")
        return
    if "INSERT_SLUG_HERE" in dataset_id or "INSERT_USERNAME_HERE" in dataset_id:
        errors.append("Field 'id' still contains an unedited kaggle datasets init placeholder.")
        return
    parts = dataset_id.split("/")
    if len(parts) != 2:
        errors.append(f"Field 'id' ('{dataset_id}') must be formatted as '<owner>/<slug>'.")
        return
    owner, slug = parts
    if not OWNER_PATTERN.match(owner):
        errors.append(f"Owner segment '{owner}' in 'id' contains unsupported characters.")
    if not (3 <= len(slug) <= 50):
        errors.append(f"Dataset slug '{slug}' must be between 3 and 50 characters (got {len(slug)}).")
    if not SLUG_PATTERN.match(slug):
        errors.append(f"Dataset slug '{slug}' must use lowercase letters, digits, and hyphens only.")


def _validate_resources(
    resources: Any,
    dataset_dir: Path,
    errors: list[str],
    warnings: list[str],
) -> None:
    if not isinstance(resources, list):
        errors.append("Field 'resources' must be a JSON array.")
        return

    for idx, entry in enumerate(resources):
        prefix = f"resources[{idx}]"
        if not isinstance(entry, dict):
            errors.append(f"{prefix} must be an object.")
            continue
        rel_path = entry.get("path")
        if not isinstance(rel_path, str) or not rel_path.strip():
            errors.append(f"{prefix}.path must be a non-empty relative file path.")
            continue
        file_path = dataset_dir / rel_path
        if not file_path.is_file():
            errors.append(f"{prefix}.path '{rel_path}' does not exist in {dataset_dir}.")
            continue

        schema = entry.get("schema")
        if schema is None:
            continue
        if not isinstance(schema, dict) or not isinstance(schema.get("fields"), list):
            errors.append(f"{prefix}.schema.fields must be a JSON array.")
            continue

        fields = schema["fields"]
        declared_names: list[str] = []
        for f_idx, field in enumerate(fields):
            f_prefix = f"{prefix}.schema.fields[{f_idx}]"
            if not isinstance(field, dict):
                errors.append(f"{f_prefix} must be an object.")
                continue
            name = field.get("name")
            if not isinstance(name, str) or not name:
                errors.append(f"{f_prefix}.name must be a non-empty string.")
            else:
                declared_names.append(name)
            ftype = field.get("type")
            if ftype is not None and ftype not in SUPPORTED_DATA_TYPES:
                warnings.append(
                    f"{f_prefix}.type '{ftype}' is not in the documented Kaggle data types list."
                )

        # Verify positional header alignment for CSV/TSV files (required by Kaggle API)
        suffix = file_path.suffix.lower()
        if suffix in (".csv", ".tsv") and declared_names:
            delimiter = "\t" if suffix == ".tsv" else ","
            try:
                with file_path.open("r", encoding="utf-8-sig", newline="") as fh:
                    header = next(csv.reader(fh, delimiter=delimiter), None)
            except OSError as exc:
                warnings.append(f"Could not read header of '{rel_path}': {exc}")
                header = None
            if header is not None and declared_names != header:
                errors.append(
                    f"{prefix}.schema.fields names {declared_names} do not match the exact "
                    f"column order in '{rel_path}' header {header}. Kaggle requires all "
                    "columns in exact order."
                )


def _validate_cover_image(
    metadata: dict[str, Any],
    dataset_dir: Path,
    mode: str,
    errors: list[str],
    warnings: list[str],
) -> None:
    image_rel = metadata.get("image")
    image_path: Path | None = None

    if image_rel is not None:
        if mode != "metadata":
            warnings.append(
                "Field 'image' is processed by 'kaggle datasets metadata --update', not "
                f"'kaggle datasets {mode}'."
            )
        if not isinstance(image_rel, str) or not image_rel.strip():
            errors.append("Field 'image' must be a non-empty relative path.")
            return
        image_path = dataset_dir / image_rel
        if not image_path.is_file():
            errors.append(f"Cover image '{image_rel}' does not exist in {dataset_dir}.")
            return
    else:
        for ext in sorted(SUPPORTED_IMAGE_EXTENSIONS):
            candidate = dataset_dir / f"dataset-cover-image{ext}"
            if candidate.is_file():
                image_path = candidate
                break

    if image_path is None:
        return

    if image_path.suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
        errors.append(
            f"Cover image '{image_path.name}' uses unsupported extension '{image_path.suffix}'. "
            f"Supported: {sorted(SUPPORTED_IMAGE_EXTENSIONS)}."
        )
        return

    dims = _read_image_dimensions(image_path)
    if dims is not None:
        width, height = dims
        if width < MIN_IMAGE_WIDTH or height < MIN_IMAGE_HEIGHT:
            errors.append(
                f"Cover image '{image_path.name}' is {width}x{height}px, below Kaggle's "
                f"minimum {MIN_IMAGE_WIDTH}x{MIN_IMAGE_HEIGHT}px."
            )


def validate_dataset_dir(dataset_dir: Path, mode: str = "create") -> dict[str, Any]:
    """Validate a local Kaggle dataset directory and return a structured report."""
    errors: list[str] = []
    warnings: list[str] = []

    if not dataset_dir.is_dir():
        return {
            "ok": False,
            "mode": mode,
            "path": str(dataset_dir),
            "errors": [f"Dataset directory does not exist: {dataset_dir}"],
            "warnings": [],
        }

    meta_path = dataset_dir / "dataset-metadata.json"
    if not meta_path.is_file():
        return {
            "ok": False,
            "mode": mode,
            "path": str(dataset_dir),
            "errors": [
                (
                    f"Missing '{meta_path.name}' in {dataset_dir}. "
                    "Run 'kaggle datasets init -p <dir>' first."
                )
            ],
            "warnings": [],
        }

    try:
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "ok": False,
            "mode": mode,
            "path": str(dataset_dir),
            "errors": [f"Failed to parse {meta_path.name}: {exc}"],
            "warnings": [],
        }

    if not isinstance(metadata, dict):
        return {
            "ok": False,
            "mode": mode,
            "path": str(dataset_dir),
            "errors": ["dataset-metadata.json root must be a JSON object."],
            "warnings": [],
        }

    # Title validation
    title = metadata.get("title")
    if mode == "create":
        if not isinstance(title, str) or not title.strip():
            errors.append("Field 'title' is required when creating a dataset.")
        elif "INSERT_TITLE_HERE" in title:
            errors.append("Field 'title' still contains placeholder 'INSERT_TITLE_HERE'.")
        elif not (6 <= len(title) <= 50):
            errors.append(f"Field 'title' must be 6 to 50 characters (got {len(title)}).")
    elif title is not None and (not isinstance(title, str) or not (6 <= len(title) <= 50)):
        errors.append("Field 'title' must be a string between 6 and 50 characters.")

    # Subtitle validation
    subtitle = metadata.get("subtitle")
    if subtitle is not None and (not isinstance(subtitle, str) or not (20 <= len(subtitle) <= 80)):
        length = len(subtitle) if isinstance(subtitle, str) else "non-string"
        errors.append(f"Field 'subtitle' must be 20 to 80 characters (got {length}).")

    # Identifier validation (id required on create; id or id_no required on version/metadata)
    has_id = "id" in metadata and metadata["id"] is not None
    has_id_no = "id_no" in metadata and metadata["id_no"] is not None
    if mode == "create":
        _validate_id(metadata.get("id"), errors)
    else:
        if not has_id and not has_id_no:
            errors.append("Either 'id' or 'id_no' must be set for version/metadata updates.")
        if has_id:
            _validate_id(metadata.get("id"), errors)
        if has_id_no and (not isinstance(metadata["id_no"], int) or metadata["id_no"] <= 0):
            errors.append("Field 'id_no' must be a positive integer.")
        if has_id and has_id_no:
            warnings.append("Both 'id' and 'id_no' are set; Kaggle API gives precedence to 'id_no'.")

    # Licenses validation
    licenses = metadata.get("licenses")
    if mode == "create" or licenses is not None:
        if not isinstance(licenses, list) or len(licenses) != 1:
            errors.append("Field 'licenses' must be an array containing exactly 1 license object.")
        else:
            lic = licenses[0]
            lic_name = lic.get("name") if isinstance(lic, dict) else None
            if not isinstance(lic_name, str) or lic_name not in SUPPORTED_LICENSES:
                errors.append(
                    f"Unsupported license '{lic_name}'. Use a documented Kaggle license name "
                    "(for example 'CC0-1.0', 'CC-BY-4.0', 'apache-2.0', or 'copyright-authors')."
                )

    # Expected update frequency
    freq = metadata.get("expectedUpdateFrequency")
    if freq is not None:
        if mode != "metadata":
            warnings.append(
                "Field 'expectedUpdateFrequency' is processed by 'kaggle datasets metadata --update'."
            )
        if freq not in SUPPORTED_UPDATE_FREQUENCIES:
            errors.append(
                f"Invalid expectedUpdateFrequency '{freq}'. Valid values: "
                f"{sorted(SUPPORTED_UPDATE_FREQUENCIES)}."
            )

    # Keywords
    keywords = metadata.get("keywords")
    if keywords is not None and (
        not isinstance(keywords, list) or not all(isinstance(k, str) and k.strip() for k in keywords)
    ):
        errors.append("Field 'keywords' must be an array of non-empty strings.")

    # Resources & CSV column-order check
    if "resources" in metadata and metadata["resources"] is not None:
        _validate_resources(metadata["resources"], dataset_dir, errors, warnings)

    # Cover image checks
    _validate_cover_image(metadata, dataset_dir, mode, errors, warnings)

    # Upload directory advisories (for create / version)
    if mode in ("create", "version"):
        data_files = [
            p
            for p in dataset_dir.iterdir()
            if p.is_file()
            and p.name != "dataset-metadata.json"
            and not p.name.startswith("dataset-cover-image.")
            and not p.name.startswith(".")
        ]
        subdirs = [p for p in dataset_dir.iterdir() if p.is_dir() and not p.name.startswith(".")]
        if not data_files and not subdirs:
            errors.append(f"No data files found in {dataset_dir} besides dataset-metadata.json.")
        if subdirs:
            names = ", ".join(sorted(p.name for p in subdirs[:5]))
            warnings.append(
                f"Subdirectories detected ({names}). 'kaggle datasets {mode}' skips directories "
                "by default; pass '--dir-mode zip' or '--dir-mode tar' to include them."
            )
        tabular_files = [p.name for p in data_files if p.suffix.lower() in TABULAR_EXTENSIONS]
        if tabular_files:
            warnings.append(
                f"Non-CSV tabular file(s) detected ({', '.join(sorted(tabular_files)[:5])}). "
                "Pass '-t' ('--keep-tabular') to avoid automatic CSV conversion."
            )

    return {
        "ok": len(errors) == 0,
        "mode": mode,
        "path": str(dataset_dir),
        "errors": errors,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate dataset-metadata.json and local files before Kaggle upload."
    )
    parser.add_argument(
        "dataset_dir",
        nargs="?",
        default=".",
        help="Path to the dataset folder containing dataset-metadata.json (default: .)",
    )
    parser.add_argument(
        "--mode",
        choices=("create", "version", "metadata"),
        default="create",
        help="Target Kaggle CLI operation to validate against (default: create).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit validation report as JSON.",
    )
    args = parser.parse_args(argv)

    report = validate_dataset_dir(Path(args.dataset_dir), mode=args.mode)

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        status = "PASS" if report["ok"] else "FAIL"
        print(f"[{status}] Kaggle dataset pre-flight ({report['mode']}): {report['path']}")
        for err in report["errors"]:
            print(f"  ERROR: {err}")
        for warn in report["warnings"]:
            print(f"  WARN:  {warn}")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
