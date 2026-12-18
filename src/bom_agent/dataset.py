"""本地元器件参数数据集加载（带时间戳快照，见 data/SOURCES.md）。"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from .models import Component

_DEFAULT = Path(__file__).resolve().parents[2] / "data" / "components_snapshot.json"


class Dataset:
    def __init__(self, components: list[Component], snapshot_date: str, version: str):
        self.components = components
        self.snapshot_date = snapshot_date
        self.version = version
        self.by_mpn = {c.mpn.upper(): c for c in components}

    def find(self, mpn: str) -> Component | None:
        return self.by_mpn.get(mpn.strip().upper())

    def age_days(self, today: date | None = None) -> int:
        y, m, d = (int(x) for x in self.snapshot_date.split("-"))
        return ((today or date.today()) - date(y, m, d)).days


def load_dataset(path: str | Path | None = None) -> Dataset:
    raw = json.loads(Path(path or _DEFAULT).read_text(encoding="utf-8"))
    comps = [Component(**c) for c in raw["components"]]
    return Dataset(comps, raw.get("snapshot_date", ""), raw.get("version", ""))
