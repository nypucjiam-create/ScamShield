"""Download optional real datasets into datasets/raw (gitignored). Requires --yes (explicit consent).

Sources (CC BY 4.0, UCI ML Repository):
  - SMS Spam Collection   https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip
  - PhiUSIIL Phishing URL https://archive.ics.uci.edu/static/public/967/phiusiil+phishing+url+dataset.zip
Archives are extracted with path checks; nothing downloaded is executed.
"""
from __future__ import annotations

import argparse
import io
import urllib.request
import zipfile
from pathlib import Path

RAW = Path(__file__).resolve().parent / "raw"
SOURCES = {
    "sms": ("https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip", "SMSSpamCollection"),
    "phiusiil": ("https://archive.ics.uci.edu/static/public/967/phiusiil+phishing+url+dataset.zip",
                 "PhiUSIIL_Phishing_URL_Dataset.csv"),
}


def fetch(url: str, member: str) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310 - fixed https URLs above
        data = r.read(200 * 1024 * 1024)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = [n for n in zf.namelist() if Path(n).name == member]
        if not names:
            raise SystemExit(f"{member} not found in archive")
        (RAW / member).write_bytes(zf.read(names[0]))
    print(f"saved raw/{member}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--yes", action="store_true", help="confirm you accept the licences and want to download")
    ap.add_argument("--only", choices=list(SOURCES))
    args = ap.parse_args()
    targets = {k: v for k, v in SOURCES.items() if not args.only or k == args.only}
    for k, (url, member) in targets.items():
        print(f"{k}: {url} -> raw/{member}")
    if not args.yes:
        print("Dry run. Re-run with --yes to download.")
        return
    for url, member in targets.values():
        fetch(url, member)


if __name__ == "__main__":
    main()
