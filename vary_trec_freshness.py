"""Create a TREC-COVID feature CSV with a different freshness half-life."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import date
from pathlib import Path

from prepare_trec_covid import ALLOWED_LICENSES, SNAPSHOT_DATE
from acpr import freshness_score


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_variant(candidates: Path, metadata: Path, output: Path, half_life_days: float) -> dict:
    dates = {}
    with metadata.open("r", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            license_values = {value.strip().lower() for value in (row["license"] or "").split(";")}
            if not license_values & ALLOWED_LICENSES:
                continue
            doc_id = row["cord_uid"].strip()
            raw_date = (row["publish_time"] or "").strip()
            if doc_id not in dates and raw_date:
                try:
                    dates[doc_id] = date.fromisoformat(raw_date[:10])
                except ValueError:
                    pass

    output.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    missing_dates = 0
    future_dates = 0
    with candidates.open("r", newline="", encoding="utf-8") as source, \
            output.open("w", newline="", encoding="utf-8") as target:
        reader = csv.DictReader(source)
        writer = csv.DictWriter(target, fieldnames=reader.fieldnames)
        writer.writeheader()
        for row in reader:
            rows += 1
            published = dates.get(row["doc_id"])
            if published is None:
                row["freshness"] = "0.0"
                missing_dates += 1
            else:
                age_days = (SNAPSHOT_DATE - published).days
                if age_days < 0:
                    age_days = 0
                    future_dates += 1
                row["freshness"] = str(freshness_score(age_days, half_life_days))
            writer.writerow(row)

    manifest = {
        "dataset": "TREC-COVID Round 5 / CORD-19 2020-07-16",
        "snapshot_date": SNAPSHOT_DATE.isoformat(),
        "license_filter": sorted(ALLOWED_LICENSES),
        "freshness_half_life_days": half_life_days,
        "candidate_rows": rows,
        "missing_date_rows": missing_dates,
        "future_dates_clamped": future_dates,
        "preprocessor_sha256": sha256_file(Path(__file__)),
        "input_csv_sha256": sha256_file(candidates),
        "metadata_sha256": sha256_file(metadata),
        "output_csv_sha256": sha256_file(output),
    }
    manifest_path = output.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--half-life-days", type=float, required=True)
    args = parser.parse_args()
    if args.half_life_days <= 0:
        parser.error("--half-life-days must be positive")
    print(json.dumps(write_variant(args.candidates, args.metadata, args.output, args.half_life_days), indent=2))


if __name__ == "__main__":
    main()
