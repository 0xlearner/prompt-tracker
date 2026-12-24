"""Spend ledger. Every run is reserved at its cap before launch, then settled."""
import json
import threading
from pathlib import Path


class BudgetExceeded(RuntimeError):
    pass


class Budget:
    def __init__(self, path, total_usd, group_caps=None):
        self.path = Path(path)
        self.total = total_usd
        self.group_caps = group_caps or {}
        self.reserved = {}
        self.lock = threading.Lock()

    def rows(self):
        if not self.path.exists():
            return []
        return [json.loads(x) for x in self.path.read_text().splitlines() if x.strip()]

    def spent(self, group=None):
        done = sum(r["counted_usd"] for r in self.rows() if group in (None, r["group"]))
        held = sum(v for g, v in self.reserved.values() if group in (None, g))
        return done + held

    def reserve(self, key, group, cap_usd):
        with self.lock:
            if self.spent() + cap_usd > self.total:
                raise BudgetExceeded(f"{key}: total cap ${self.total} would be exceeded")
            limit = self.group_caps.get(group)
            if limit is not None and self.spent(group) + cap_usd > limit:
                raise BudgetExceeded(f"{key}: {group} cap ${limit} would be exceeded")
            self.reserved[key] = (group, cap_usd)

    def settle(self, key, row):
        """Count the larger of list price and actual platform usage."""
        with self.lock:
            group, _ = self.reserved[key]
            row = {**row, "group": group,
                   "counted_usd": max(row["list_price_usd"], row["usage_usd"])}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps(row) + "\n")
            del self.reserved[key]
            return row
