from __future__ import annotations

import argparse
import json
from pathlib import Path

from oracle.migration.file_store import PersistentFileStore


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify a persistent MetroFlow file manifest.")
    parser.add_argument("root", type=Path)
    parser.add_argument("--skip-hashes", action="store_true")
    args = parser.parse_args()
    result = PersistentFileStore(args.root).verify(check_hashes=not args.skip_hashes)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
