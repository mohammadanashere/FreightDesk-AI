"""
Relationship registry loader.

Loads the YAML relationship registry and provides query interfaces.
Used by the query compiler to validate joins and by the semantic registry
to describe entity relationships to the LLM.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yaml

from app.core.logging_config import get_logger

log = get_logger(__name__)

REGISTRY_FILE = Path(__file__).parent / "relationship_registry.yaml"


@dataclass
class Relationship:
    id: str
    name: str
    source_table: str
    source_column: str
    target_table: str
    target_column: str
    evidence: str           # VIEW_JOIN | VIEW_COLUMN | CANDIDATE | DB_VERIFIED | REJECTED
    validation_status: str
    blocked_for_raw_joins: bool
    cardinality: str = "many_to_one"
    nullable: bool = True
    business_meaning: str = ""
    notes: str = ""
    soft_delete_filter: str = ""
    financial_filter: str = ""
    evidence_sources: list[dict] = field(default_factory=list)

    @property
    def is_usable(self) -> bool:
        """True if this relationship may be used in compiled queries."""
        return not self.blocked_for_raw_joins and self.validation_status in (
            "VIEW_JOIN", "DB_VERIFIED"
        )

    @property
    def join_condition(self) -> str:
        """Standard INNER JOIN condition string."""
        return (
            f"{self.source_table}.{self.source_column} = "
            f"{self.target_table}.{self.target_column}"
        )


class RelationshipRegistry:
    def __init__(self) -> None:
        self._relationships: dict[str, Relationship] = {}
        self._loaded = False

    def load(self, path: Path = REGISTRY_FILE) -> None:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)

        for entry in data.get("relationships", []):
            rel = Relationship(
                id=entry["id"],
                name=entry["name"],
                source_table=entry["source_table"],
                source_column=entry["source_column"],
                target_table=entry["target_table"],
                target_column=entry["target_column"],
                evidence=entry.get("evidence", "CANDIDATE"),
                validation_status=entry.get("validation_status", "CANDIDATE"),
                blocked_for_raw_joins=entry.get("blocked_for_raw_joins", True),
                cardinality=entry.get("cardinality", "many_to_one"),
                nullable=entry.get("nullable", True),
                business_meaning=str(entry.get("business_meaning", "")),
                notes=str(entry.get("notes", "")),
                soft_delete_filter=entry.get("soft_delete_filter", ""),
                financial_filter=entry.get("financial_filter", ""),
                evidence_sources=entry.get("evidence_sources", []),
            )
            self._relationships[rel.id] = rel

        self._loaded = True
        usable = sum(1 for r in self._relationships.values() if r.is_usable)
        blocked = len(self._relationships) - usable
        log.info(
            "relationship_registry_loaded",
            total=len(self._relationships),
            usable=usable,
            blocked=blocked,
        )

    def get(self, rel_id: str) -> Optional[Relationship]:
        return self._relationships.get(rel_id)

    def find_by_tables(
        self, source: str, target: str
    ) -> list[Relationship]:
        """Find all relationships between two tables (either direction)."""
        return [
            r for r in self._relationships.values()
            if (r.source_table == source and r.target_table == target)
            or (r.source_table == target and r.target_table == source)
        ]

    def usable_relationships(self) -> list[Relationship]:
        return [r for r in self._relationships.values() if r.is_usable]

    def candidate_relationships(self) -> list[Relationship]:
        return [
            r for r in self._relationships.values()
            if r.validation_status == "CANDIDATE"
        ]

    def all_relationships(self) -> list[Relationship]:
        return list(self._relationships.values())

    def summary(self) -> dict:
        counts: dict[str, int] = {}
        for r in self._relationships.values():
            counts[r.validation_status] = counts.get(r.validation_status, 0) + 1
        return counts


# Module-level singleton
relationship_registry = RelationshipRegistry()
