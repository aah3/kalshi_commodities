"""Raw responses, byte for byte, with an index of where each one came from."""

from __future__ import annotations

import gzip
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


class RawStore:
    """Files are never overwritten. ``final`` marks a window that cannot change."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.index_path = self.root / "index.jsonl"
        self.index: dict[str, dict] = {}
        if self.index_path.exists():
            for line in self.index_path.read_text().splitlines():
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue  # half-written last line after a crash: refetch it
                self.index[row["key"]] = row

    def has_final(self, key: str) -> bool:
        row = self.index.get(key)
        return bool(row and row["final"] and self.path(key).exists())

    def path(self, key: str) -> Path:
        return self.root / f"{key}.gz"

    def save(self, key: str, body: bytes, url: str, final: bool) -> Path:
        path = self.path(key)
        if key in self.index and path.exists():
            raise FileExistsError(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(body, mtime=0))
        tmp.replace(path)
        row = {
            "key": key,
            "url": url,
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
            "final": final,
        }
        with self.index_path.open("a") as handle:
            handle.write(json.dumps(row) + "\n")
        self.index[key] = row
        return path

    def read(self, key: str) -> bytes:
        return gzip.decompress(self.path(key).read_bytes())

    def keys(self, prefix: str) -> list[str]:
        """Matching keys, oldest fetch first, so later rows win when deduplicating."""
        rows = [r for k, r in self.index.items() if k.startswith(prefix)]
        return [r["key"] for r in sorted(rows, key=lambda r: r["fetched_at"])]
