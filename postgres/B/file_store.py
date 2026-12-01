from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


MANIFEST_VERSION = 1


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_file(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


class PersistentFileStore:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.objects_dir = self.root / "objects"
        self.manifest_dir = self.root / "manifests"
        self.manifest_path = self.manifest_dir / "files.json"
        self.lock_path = self.root / ".manifest.lock"

    @contextmanager
    def _lock(self, timeout: float = 30.0):
        self.root.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + timeout
        while True:
            try:
                descriptor = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(descriptor, f"{os.getpid()} {utc_now()}".encode("utf-8"))
                os.close(descriptor)
                break
            except FileExistsError:
                try:
                    lock_age = time.time() - self.lock_path.stat().st_mtime
                    if lock_age > 3600:
                        self.lock_path.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Could not acquire persistence lock: {self.lock_path}")
                time.sleep(0.1)
        try:
            yield
        finally:
            try:
                self.lock_path.unlink()
            except FileNotFoundError:
                pass

    def load_manifest(self) -> dict[str, Any]:
        if not self.manifest_path.exists():
            return {"version": MANIFEST_VERSION, "updated_at": None, "files": []}
        with self.manifest_path.open(encoding="utf-8") as stream:
            manifest = json.load(stream)
        if manifest.get("version") != MANIFEST_VERSION:
            raise RuntimeError("Unsupported persistent file manifest version")
        return manifest

    def _object_path(self, sha256: str) -> Path:
        return self.objects_dir / sha256[:2] / sha256

    def persist(
        self,
        source: Path,
        category: str,
        *,
        logical_name: str | None = None,
        batch_ids: Iterable[int] = (),
        source_root: Path | None = None,
    ) -> dict[str, Any]:
        source = source.resolve()
        if not source.is_file():
            raise FileNotFoundError(source)
        self.objects_dir.mkdir(parents=True, exist_ok=True)
        temporary = self.objects_dir / f".{uuid.uuid4().hex}.tmp"
        digest = hashlib.sha256()
        size = 0
        try:
            with source.open("rb") as reader, temporary.open("wb") as writer:
                while chunk := reader.read(8 * 1024 * 1024):
                    digest.update(chunk)
                    writer.write(chunk)
                    size += len(chunk)
                writer.flush()
                os.fsync(writer.fileno())
            sha256 = digest.hexdigest()
            destination = self._object_path(sha256)
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                if destination.stat().st_size != size:
                    raise RuntimeError(f"Content-address collision or corrupt object: {destination}")
                temporary.unlink()
            else:
                os.replace(temporary, destination)
        finally:
            if temporary.exists():
                temporary.unlink()

        try:
            relative_original = str(source.relative_to(source_root.resolve()))
        except (ValueError, AttributeError):
            relative_original = str(source)

        record = {
            "sha256": sha256,
            "object_key": sha256,
            "relative_path": destination.relative_to(self.root).as_posix(),
            "category": category,
            "logical_name": logical_name or source.name,
            "size": size,
            "batch_ids": sorted({int(value) for value in batch_ids}),
            "original_path": Path(relative_original).as_posix(),
            "persisted_at": utc_now(),
        }
        with self._lock():
            manifest = self.load_manifest()
            records = [
                item for item in manifest["files"]
                if not (
                    item["sha256"] == sha256
                    and item["category"] == category
                    and item["logical_name"] == record["logical_name"]
                )
            ]
            records.append(record)
            records.sort(key=lambda item: (item["category"], item["logical_name"], item["sha256"]))
            manifest = {
                "version": MANIFEST_VERSION,
                "updated_at": utc_now(),
                "files": records,
            }
            atomic_write_json(self.manifest_path, manifest)
        return record

    def verify(self, *, check_hashes: bool = True) -> dict[str, Any]:
        manifest = self.load_manifest()
        errors = []
        if not self.manifest_path.is_file():
            errors.append({"type": "missing_manifest"})
        checked = 0
        seen = set()
        for record in manifest["files"]:
            object_path = self.root / record["relative_path"]
            identity = (record["sha256"], record["logical_name"], record["category"])
            if identity in seen:
                errors.append({"type": "duplicate_manifest_entry", "record": record})
                continue
            seen.add(identity)
            if not object_path.is_file():
                errors.append({"type": "missing_object", "record": record})
                continue
            if object_path.stat().st_size != record["size"]:
                errors.append({"type": "size_mismatch", "record": record})
                continue
            if check_hashes and hash_file(object_path) != record["sha256"]:
                errors.append({"type": "hash_mismatch", "record": record})
                continue
            checked += 1
        return {
            "status": "ok" if not errors else "error",
            "checked_files": checked,
            "errors": errors,
            "manifest": str(self.manifest_path),
        }

    def disk_free_bytes(self) -> int:
        self.root.mkdir(parents=True, exist_ok=True)
        return shutil.disk_usage(self.root).free
