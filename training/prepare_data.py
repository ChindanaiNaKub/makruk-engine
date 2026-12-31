"""Preprocess a datagen JSONL corpus into the compact per-split binary cache.

Usage:
  python -m training.prepare_data --data tools/data/bootstrap-d6.jsonl --out tools/data/bootstrap-d6.cache

Then pass the cache directory wherever training/eval took --data. The cache is
about half the JSONL size, loads in seconds via memmap, and keeps peak memory
low enough for a 16 GB Mac.
"""

import argparse
import json
import os
import time

from .makruk.dataset import prepare_cache


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="datagen JSONL file")
    ap.add_argument("--out", required=True, help="output cache directory")
    a = ap.parse_args()
    t0 = time.time()
    meta = prepare_cache(a.data, a.out)
    total = sum(s["rows"] for s in meta["splits"].values())
    print(f"wrote {a.out}: {total} rows in {time.time() - t0:.1f}s")
    print(json.dumps(meta["splits"], indent=2))


if __name__ == "__main__":
    main()
