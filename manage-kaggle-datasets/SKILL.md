---
name: manage-kaggle-datasets
description: Search, download, load, validate, create, version, and update Kaggle Datasets using the kaggle CLI and kagglehub Python library. Use when the user wants to fetch or load a Kaggle dataset into pandas or Hugging Face, initialize and validate dataset-metadata.json (titles, slugs, licenses, CSV schemas, cover images), publish a new dataset or version without silent folder or format pitfalls, update existing metadata, or troubleshoot dataset uploads.
---

# Manage Kaggle Datasets

## Keywords
Kaggle datasets, dataset-metadata.json, kaggle datasets create, kaggle datasets version, kaggle datasets download, kagglehub dataset_load, kagglehub dataset_upload, dataset schema validation.

## Official Resources
- **Kaggle CLI datasets docs**: https://github.com/Kaggle/kaggle-cli/blob/main/docs/datasets.md
- **Kaggle dataset metadata spec**: https://github.com/Kaggle/kaggle-cli/blob/main/docs/datasets_metadata.md
- **kagglehub SDK**: https://github.com/Kaggle/kagglehub

## Tool Choice: `kaggle` CLI vs `kagglehub`

| Goal | Recommended Tool |
| :--- | :--- |
| Search datasets, list files, inspect status, download/update `dataset-metadata.json`, delete a dataset | `kaggle` CLI (`pip install kaggle`) |
| Create or version a dataset with rich `dataset-metadata.json` (column descriptions, licenses, cover image, `--dir-mode`) | `kaggle` CLI |
| Load a CSV, Parquet, Excel, XML, or SQLite table straight into pandas or Hugging Face in Python | `kagglehub.dataset_load(...)` (`pip install kagglehub`) |
| Pull a version-pinned dataset or single subfolder into local cache from Python | `kagglehub.dataset_download(...)` |
| Quick programmatic upload or version bump from Python with ignore patterns | `kagglehub.dataset_upload(...)` |

## Command Hierarchy

```text
kaggle datasets
├── list              - Search and filter datasets (--mine, --search, --file-type, --license)
├── files             - List files inside a dataset (<owner>/<slug>)
├── download          - Download all files or one file (-f, -p, --unzip, -o)
├── init              - Generate starter dataset-metadata.json in a folder (-p)
├── create            - Publish a new dataset (-p, --public, -t, -r skip|zip|tar, --ignore-patterns)
├── version           - Publish a new version (-p, -m, -t, -r skip|zip|tar, -d, --ignore-patterns)
├── metadata          - Fetch or push dataset-metadata.json (<owner>/<slug>, -p, --update)
├── status            - Check processing status of an upload (<owner>/<slug>)
├── delete            - Permanently delete a dataset (<owner>/<slug>, -y) [confirm first]
└── topics            - Read dataset discussions (list, show)
```

## Prerequisites and Auth

- Python 3.10+
- `pip install kaggle` (CLI) and/or `pip install kagglehub` (Python SDK; add `kagglehub[pandas-datasets]` or `kagglehub[hf-datasets]` for direct adapters)
- Credentials configured via one of:
  - `KAGGLE_API_TOKEN` environment variable or `~/.kaggle/access_token`
  - `KAGGLE_USERNAME` + `KAGGLE_KEY` environment variables or `~/.kaggle/kaggle.json` (permissions `0600`)
  - Interactive login: `kaggle auth login` (CLI) or `kagglehub.login()` (Python)

Verify auth before mutating anything:
```bash
kaggle datasets list -m
```

## Core Workflows

### 1. Search and Inspect Before Downloading

```bash
# Search public CSV datasets sorted by votes
kaggle datasets list -s "mars weather" --file-type csv --sort-by votes

# Inspect files inside a dataset without downloading the whole archive
kaggle datasets files <owner>/<dataset-slug>

# Pull existing dataset-metadata.json into ./meta
kaggle datasets metadata <owner>/<dataset-slug> -p ./meta
```

### 2. Download or Load into Python

#### CLI download
```bash
# Download and extract full dataset into ./data
kaggle datasets download <owner>/<dataset-slug> -p ./data --unzip

# Download a single file (always pass --unzip for large files that Kaggle wraps in .zip)
kaggle datasets download <owner>/<dataset-slug> -f path/to/file.csv -p ./data --unzip
```

#### Python (`kagglehub`)
```python
import kagglehub
from kagglehub import KaggleDatasetAdapter

# Download latest or version-pinned dataset to local cache (or custom output_dir)
local_dir = kagglehub.dataset_download("<owner>/<dataset-slug>/versions/1", output_dir="./data")

# Load directly into a pandas DataFrame (supports CSV, Parquet, Excel, XML, SQLite)
df = kagglehub.dataset_load(
    KaggleDatasetAdapter.PANDAS,
    "<owner>/<dataset-slug>",
    "data.csv",
)

# Load a SQLite query directly into pandas
df_sql = kagglehub.dataset_load(
    KaggleDatasetAdapter.PANDAS,
    "<owner>/<dataset-slug>",
    "database.sqlite",
    sql_query="SELECT * FROM items LIMIT 100",
)

# Load directly into a Hugging Face Dataset
hf_ds = kagglehub.dataset_load(
    KaggleDatasetAdapter.HUGGING_FACE,
    "<owner>/<dataset-slug>",
    "data.csv",
)
```

### 3. Prepare and Pre-Flight Validate `dataset-metadata.json`

Initialize a template inside the upload folder:
```bash
kaggle datasets init -p ./my_dataset
```

Edit `./my_dataset/dataset-metadata.json` to replace placeholder defaults. Example:
```json
{
  "title": "Mars Relay Telemetry Benchmark",
  "subtitle": "Deterministic multi-agent orbital relay match traces",
  "description": "Structured JSON and CSV telemetry traces for Mars relay simulations.",
  "id": "<owner>/<dataset-slug>",
  "licenses": [
    {
      "name": "CC0-1.0"
    }
  ],
  "keywords": ["space", "reinforcement-learning"],
  "resources": [
    {
      "path": "episodes.csv",
      "description": "Per-episode scores and termination statuses.",
      "schema": {
        "fields": [
          {"name": "episode_id", "description": "Unique match ID", "type": "string"},
          {"name": "turns", "description": "Total turns played", "type": "integer"},
          {"name": "winner", "description": "Winning seat index", "type": "integer"}
        ]
      }
    }
  ]
}
```

#### Required Constraints (Verified Against Kaggle Spec)
- **`title`**: 6 to 50 characters (required on `create`).
- **`subtitle`**: 20 to 80 characters when provided.
- **`id`**: `<owner>/<slug>` where `<slug>` is 3 to 50 lowercase alphanumeric/hyphen characters. On `version` or `metadata --update`, either `id` or numeric `id_no` must be set (if both are present, `id_no` wins).
- **`licenses`**: Required on `create`; must contain **exactly 1** entry whose `name` is in Kaggle's supported list (`CC0-1.0`, `CC-BY-4.0`, `CC-BY-SA-4.0`, `CC-BY-NC-4.0`, `CC-BY-NC-SA-4.0`, `CC-BY-ND-4.0`, `CC-BY-NC-ND-4.0`, `CC-BY-3.0`, `CC-BY-3.0-IGO`, `CC-BY-SA-3.0`, `CC-BY-NC-SA-3.0-IGO`, `PDDL`, `ODbL-1.0`, `ODC-BY-1.0`, `DbCL-1.0`, `CDLA-Permissive-1.0`, `CDLA-Sharing-1.0`, `US-Government-Works`, `EU-ODP-Legal-Notice`, `apache-2.0`, `GPL-2.0`, `GPL-3.0`, `LGPL-3.0`, `AGPL-3.0`, `FDL-1.3`, `copyright-authors`, `other`, `unknown`).
- **`resources[].schema.fields`**: Must include **all** columns of the CSV in their exact header order, using valid types (`string`, `boolean`, `numeric`, `datetime`, `id`, `uuid`, `latitude`, `longitude`, `coordinates`, `country`, `province`, `postalcode`, `address`, `email`, `url`, `integer`, `decimal`, `city`).
- **`expectedUpdateFrequency`** (`metadata --update` only): `not specified`, `never`, `annually`, `quarterly`, `monthly`, `weekly`, `daily`, or `hourly`.
- **Cover image** (`metadata --update` only): Place `dataset-cover-image.{png,jpg,jpeg,webp}` beside `dataset-metadata.json` or set `"image": "relative/path.png"`. Minimum size is **560 x 280 px** (2:1 header crop, 1:1 centered thumbnail crop).

#### Run the Pre-Flight Validator Before Uploading
Always validate locally before calling `create`, `version`, or `metadata --update`:
```bash
# Validate before creating a new dataset
python3 scripts/validate_dataset_metadata.py ./my_dataset --mode create

# Validate before pushing a new version or metadata update (supports --json for agent parsing)
python3 scripts/validate_dataset_metadata.py ./my_dataset --mode version --json
python3 scripts/validate_dataset_metadata.py ./my_dataset --mode metadata
```

### 4. Publish, Version, and Update Metadata

Wait for explicit user confirmation before publishing public datasets, deleting old versions (`-d`), or running `kaggle datasets delete`.

```bash
# Create a new private dataset (add --public only if requested)
# Use -t to preserve Parquet/Excel/JSON instead of converting to CSV
# Use -r zip (or tar) whenever your folder contains subdirectories
kaggle datasets create -p ./my_dataset -t -r zip

# Publish a new version with release notes (-m is required)
kaggle datasets version -p ./my_dataset -m "Add validation split and column metadata" -t -r zip

# Update metadata only (description, sources, expectedUpdateFrequency, cover image)
kaggle datasets metadata <owner>/<dataset-slug> -p ./my_dataset --update

# Check upload processing status until ready
kaggle datasets status <owner>/<dataset-slug>
```

#### Programmatic Upload with `kagglehub`
```python
import kagglehub

kagglehub.dataset_upload(
    "<owner>/<dataset-slug>",
    "./my_dataset",
    version_notes="Add cleaned telemetry traces",
    ignore_patterns=["tmp/", "*.bak"],
)
```

## Gotchas and Troubleshooting

1. **Subdirectories silently disappear on upload**: `kaggle datasets create` and `version` default to `--dir-mode skip`. Pass `-r zip` or `-r tar` whenever the folder contains nested directories.
2. **Parquet or Excel files converted unexpectedly**: By default, `create` and `version` convert tabular files to CSV. Pass `-t` (`--keep-tabular`) to keep original file formats intact.
3. **Single-file download lands as a `.zip`**: Large files fetched with `-f <file>` are served wrapped in `<file>.zip`. Always include `--unzip` so the extracted file lands on disk.
4. **CSV column descriptions fail or misalign**: Kaggle matches `resources[].schema.fields` positionally. If any column is omitted or reordered relative to the CSV header, fields mismatch. Run `scripts/validate_dataset_metadata.py` to catch this before uploading.
5. **Unedited `init` placeholders fail with 400**: Replace both `INSERT_TITLE_HERE` and `INSERT_SLUG_HERE` after running `kaggle datasets init`.
6. **Multiple licenses rejected**: The `licenses` array must contain exactly one object (`[{"name": "..."}]`).
7. **Cover image ignored or cropped poorly**: `image` and `expectedUpdateFrequency` apply via `kaggle datasets metadata --update`. Keep cover images at least `560x280` in `.png`, `.jpg`, `.jpeg`, or `.webp` format.
8. **Destructive flags**: Never pass `-d` (`--delete-old-versions`) or run `kaggle datasets delete <slug> --yes` without explicit user confirmation.
