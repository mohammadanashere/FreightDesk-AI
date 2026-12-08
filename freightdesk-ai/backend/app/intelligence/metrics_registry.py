"""
Financial metrics registry.

Loads financial_metrics.yaml and provides lookup and validation
for the query planner and compiler.

The key rule: a metric with status CANDIDATE must trigger a caveat in
the response. A metric with status UNCONFIRMED or BLOCKED must refuse
to compute and explain why.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yaml

from app.core.logging_config import get_logger

log = get_logger(__name__)

METRICS_FILE = Path(__file__).parent / "financial_metrics.yaml"

COMPUTABLE_STATUSES = {"APPROVED", "CANDIDATE"}
BLOCKED_STATUSES = {"UNCONFIRMED", "BLOCKED"}


@dataclass
class FinancialMetric:
    id: str
    name: str
    display_name: str
    status: str
    description: str
    formula: str
    source_view: str = ""
    source_column: str = ""
    currency_note: str = ""
    caveats: list[str] = field(default_factory=list)
    includes_draft: bool = False
    includes_nullified: bool = False

    @property
    def is_computable(self) -> bool:
        return self.status in COMPUTABLE_STATUSES

    @property
    def requires_caveat(self) -> bool:
        return self.status == "CANDIDATE"

    @property
    def is_blocked(self) -> bool:
        return self.status in BLOCKED_STATUSES

    def blocked_message(self) -> str:
        if self.status == "UNCONFIRMED":
            return (
                f"'{self.display_name}' cannot be calculated yet. "
                f"The business definition has not been approved. "
                f"{' '.join(self.caveats[:2])}"
            )
        return f"'{self.display_name}' is blocked and cannot be computed."

    def caveat_text(self) -> str:
        if not self.caveats:
            return ""
        return "⚠️ " + " | ".join(self.caveats)


class MetricsRegistry:
    def __init__(self) -> None:
        self._metrics: dict[str, FinancialMetric] = {}
        self._loaded = False

    def load(self, path: Path = METRICS_FILE) -> None:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)

        for entry in data.get("metrics", []):
            metric = FinancialMetric(
                id=entry["id"],
                name=entry["name"],
                display_name=entry["display_name"],
                status=entry["status"],
                description=str(entry.get("description", "")),
                formula=str(entry.get("formula", "NOT DEFINED")),
                source_view=entry.get("source_view", ""),
                source_column=entry.get("source_column", ""),
                currency_note=str(entry.get("currency_note", "")),
                caveats=entry.get("caveats", []),
                includes_draft=entry.get("includes_draft", False),
                includes_nullified=entry.get("includes_nullified", False),
            )
            self._metrics[metric.name] = metric

        self._loaded = True
        approved = sum(1 for m in self._metrics.values() if m.status == "APPROVED")
        candidate = sum(1 for m in self._metrics.values() if m.status == "CANDIDATE")
        blocked = sum(1 for m in self._metrics.values() if m.is_blocked)
        log.info(
            "metrics_registry_loaded",
            total=len(self._metrics),
            approved=approved,
            candidate=candidate,
            blocked=blocked,
        )

    def get(self, name: str) -> Optional[FinancialMetric]:
        return self._metrics.get(name)

    def get_by_view(self, view_name: str) -> list[FinancialMetric]:
        return [m for m in self._metrics.values() if m.source_view == view_name]

    def computable_metrics(self) -> list[FinancialMetric]:
        return [m for m in self._metrics.values() if m.is_computable]

    def all_metrics(self) -> list[FinancialMetric]:
        return list(self._metrics.values())


# Module-level singleton
metrics_registry = MetricsRegistry()
