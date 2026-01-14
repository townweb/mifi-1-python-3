from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


class JsonStorage:
    """JSON storage with atomic writes (tmp -> fsync -> replace)."""

    def ensure_json(self, path: Path, default: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            self.save_json(path, default)
            return
        # If file exists but empty/corrupt -> reset to default
        try:
            _ = self.load_json(path, default=default)
        except Exception:  # noqa: BLE001
            self.save_json(path, default)

    def load_json(self, path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            return default
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return default

    def save_json(self, path: Path, data: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, ensure_ascii=False, indent=2)
        self._atomic_write_text(path, payload + "\n")

    def _atomic_write_text(self, path: Path, text: str) -> None:
        dir_path = path.parent
        dir_path.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(dir_path))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, path)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
