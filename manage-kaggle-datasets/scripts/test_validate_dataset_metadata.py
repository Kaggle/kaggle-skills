"""Unit tests for validate_dataset_metadata.py.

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

import json
import struct
import tempfile
import unittest
from pathlib import Path

from validate_dataset_metadata import main, validate_dataset_dir


def _minimal_png(width: int, height: int) -> bytes:
    """Create a minimal valid PNG header with the given width and height."""
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", len(ihdr_data)) + b"IHDR" + ihdr_data + b"\x00\x00\x00\x00"


class ValidateDatasetMetadataTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _write_meta(self, data: dict) -> None:
        (self.root / "dataset-metadata.json").write_text(json.dumps(data), encoding="utf-8")

    def test_valid_create_with_matching_csv_schema(self) -> None:
        (self.root / "episodes.csv").write_text("episode_id,turns,winner\n1,20,0\n", encoding="utf-8")
        self._write_meta(
            {
                "title": "Mars Relay Telemetry",
                "subtitle": "Deterministic multi-agent match traces",
                "id": "demo-user/mars-relay-telemetry",
                "licenses": [{"name": "CC0-1.0"}],
                "resources": [
                    {
                        "path": "episodes.csv",
                        "description": "Episode summary table",
                        "schema": {
                            "fields": [
                                {"name": "episode_id", "type": "string"},
                                {"name": "turns", "type": "integer"},
                                {"name": "winner", "type": "integer"},
                            ]
                        },
                    }
                ],
            }
        )
        report = validate_dataset_dir(self.root, mode="create")
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["errors"], [])

    def test_rejects_init_placeholders_and_bad_lengths(self) -> None:
        (self.root / "data.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        self._write_meta(
            {
                "title": "INSERT_TITLE_HERE",
                "subtitle": "Too short",
                "id": "demo/INSERT_SLUG_HERE",
                "licenses": [{"name": "MIT"}],
            }
        )
        report = validate_dataset_dir(self.root, mode="create")
        self.assertFalse(report["ok"])
        joined = "\n".join(report["errors"])
        self.assertIn("INSERT_TITLE_HERE", joined)
        self.assertIn("subtitle", joined)
        self.assertIn("placeholder", joined)
        self.assertIn("Unsupported license", joined)

    def test_catches_csv_schema_column_order_mismatch(self) -> None:
        (self.root / "scores.csv").write_text("id,score,notes\n1,16,ok\n", encoding="utf-8")
        self._write_meta(
            {
                "title": "Valid Dataset Title",
                "id": "demo/valid-dataset",
                "licenses": [{"name": "CC-BY-4.0"}],
                "resources": [
                    {
                        "path": "scores.csv",
                        "schema": {
                            "fields": [
                                {"name": "id", "type": "id"},
                                {"name": "notes", "type": "string"},
                                {"name": "score", "type": "integer"},
                            ]
                        },
                    }
                ],
            }
        )
        report = validate_dataset_dir(self.root, mode="create")
        self.assertFalse(report["ok"])
        self.assertTrue(any("exact column order" in err for err in report["errors"]))

    def test_warns_on_subdirs_and_non_csv_tabular_files(self) -> None:
        (self.root / "nested").mkdir()
        (self.root / "nested" / "part.csv").write_text("x\n1\n", encoding="utf-8")
        (self.root / "table.parquet").write_bytes(b"PAR1")
        self._write_meta(
            {
                "title": "Nested Parquet Data",
                "id": "demo/nested-parquet-data",
                "licenses": [{"name": "apache-2.0"}],
            }
        )
        report = validate_dataset_dir(self.root, mode="create")
        self.assertTrue(report["ok"], report)
        warnings_text = "\n".join(report["warnings"])
        self.assertIn("--dir-mode zip", warnings_text)
        self.assertIn("--keep-tabular", warnings_text)

    def test_metadata_mode_checks_cover_image_dimensions_and_frequency(self) -> None:
        (self.root / "cover_small.png").write_bytes(_minimal_png(320, 200))
        self._write_meta(
            {
                "id_no": 12345,
                "expectedUpdateFrequency": "every-tuesday",
                "image": "cover_small.png",
            }
        )
        report = validate_dataset_dir(self.root, mode="metadata")
        self.assertFalse(report["ok"])
        joined = "\n".join(report["errors"])
        self.assertIn("expectedUpdateFrequency", joined)
        self.assertIn("320x200px", joined)

    def test_metadata_mode_accepts_valid_cover_image_and_frequency(self) -> None:
        (self.root / "dataset-cover-image.png").write_bytes(_minimal_png(1200, 600))
        self._write_meta(
            {
                "id": "demo/valid-meta-only",
                "expectedUpdateFrequency": "monthly",
            }
        )
        report = validate_dataset_dir(self.root, mode="metadata")
        self.assertTrue(report["ok"], report)

    def test_cli_exit_code_and_json_flag(self) -> None:
        (self.root / "data.csv").write_text("col\n1\n", encoding="utf-8")
        self._write_meta(
            {
                "title": "CLI JSON Check",
                "id": "demo/cli-json-check",
                "licenses": [{"name": "CC0-1.0"}],
            }
        )
        self.assertEqual(main([str(self.root), "--mode", "create", "--json"]), 0)


if __name__ == "__main__":
    unittest.main()
