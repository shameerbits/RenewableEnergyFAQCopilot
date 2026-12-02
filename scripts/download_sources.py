"""Download the source PDFs listed in data/source_register.csv into data/raw/<folder>/.

The raw PDFs are committed to Git; use this to re-download missing files or
to check that the source URLs still work:

    python scripts/download_sources.py            # skip files that already exist
    python scripts/download_sources.py --force    # download everything again

A file is only kept if the server returns a real PDF (it must start with %PDF).
"""

import argparse
import csv
import sys
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REGISTER_PATH = PROJECT_ROOT / "data" / "source_register.csv"
RAW_DIR = PROJECT_ROOT / "data" / "raw"
USER_AGENT = "Mozilla/5.0 (RenewableEnergyFAQCopilot document collection)"


def download(url, target):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    if not data.startswith(b"%PDF"):
        raise ValueError("response is not a PDF")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return len(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="download files that already exist")
    args = parser.parse_args()

    with open(REGISTER_PATH, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    failures = 0
    for row in rows:
        target = RAW_DIR / row["folder"] / row["file_name"]
        if target.exists() and not args.force:
            print(f"{row['document_id']}  exists      {target.relative_to(PROJECT_ROOT)}")
            continue
        try:
            size = download(row["url"], target)
            print(f"{row['document_id']}  downloaded  {target.relative_to(PROJECT_ROOT)} ({size / 1e6:.1f} MB)")
        except Exception as error:  # report and continue with the other files
            failures += 1
            print(f"{row['document_id']}  FAILED      {row['url']}: {error}", file=sys.stderr)

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
