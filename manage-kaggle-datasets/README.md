# Manage Kaggle Datasets Skill

This skill guides AI coding agents through end-to-end Kaggle Dataset workflows using the `kaggle` CLI and `kagglehub` Python SDK, paired with a zero-dependency pre-flight metadata validator that catches common upload failures locally before hitting Kaggle's API.

## What This Skill Covers

- Searching, inspecting, and downloading datasets or individual files via `kaggle datasets`
- Loading version-pinned CSV, Parquet, Excel, XML, and SQLite tables directly into pandas or Hugging Face via `kagglehub.dataset_load`
- Authoring and pre-flight validating `dataset-metadata.json` (title/subtitle/slug bounds, official license list, CSV header column-order matching, update frequency enum, cover image minimum dimensions, and directory/tabular-format advisories)
- Creating new datasets, pushing new versions, updating metadata, and checking upload status safely

## Structure

```text
manage-kaggle-datasets/
├── SKILL.md                                  # Complete agent instructions and troubleshooting guide
├── README.md                                 # This file
└── scripts/
    ├── validate_dataset_metadata.py          # Zero-dependency pre-flight validator (stdlib only)
    └── test_validate_dataset_metadata.py     # Unit test suite for the validator
```

## Prerequisites

- Python 3.10+
- `kaggle` CLI (`pip install kaggle`) and/or `kagglehub` (`pip install kagglehub`)
- Valid Kaggle credentials (`KAGGLE_API_TOKEN`, `~/.kaggle/access_token`, or `~/.kaggle/kaggle.json`)

## Installation

Point your AI coding agent to read `SKILL.md`.

**Gemini CLI** - Copy to the auto-discovery location:
```bash
cp -r manage-kaggle-datasets ~/.gemini/skills/manage-kaggle-datasets
```

**Other tools** - Ask your agent to read `manage-kaggle-datasets/SKILL.md`.

## Running the Pre-Flight Validator Locally

```bash
python3 manage-kaggle-datasets/scripts/validate_dataset_metadata.py /path/to/dataset --mode create
python3 manage-kaggle-datasets/scripts/validate_dataset_metadata.py /path/to/dataset --mode version --json
```

Run the validator unit tests:
```bash
python3 -m unittest discover -s manage-kaggle-datasets/scripts -p "test_*.py" -v
```

## Official Resources

- [Kaggle CLI datasets reference](https://github.com/Kaggle/kaggle-cli/blob/main/docs/datasets.md)
- [Kaggle dataset metadata specification](https://github.com/Kaggle/kaggle-cli/blob/main/docs/datasets_metadata.md)
- [kagglehub repository](https://github.com/Kaggle/kagglehub)
