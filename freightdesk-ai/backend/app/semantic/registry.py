"""
Semantic entity registry.

Loads YAML entity definitions from the entities/ directory.
Provides lookup by entity name, keyword matching for intent routing,
and validation of entity completeness.

The LLM receives entity descriptions from here — not raw table schemas.
This is what allows the system to give the LLM safe, curated context
rather than exposing the full 401-table schema.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional

import yaml

from app.core.logging_config import get_logger

log = get_logger(__name__)

ENTITIES_DIR = Path(__file__).parent / "entities"


class EntityDefinition:
    """Wrapper around a loaded YAML entity file."""

    def __init__(self, data: dict[str, Any], source_file: Path) -> None:
        self._data = data
        self.source_file = source_file

    @property
    def name(self) -> str:
        return self._data["entity"]

    @property
    def description(self) -> str:
        return self._data.get("description", "")

    @property
    def primary_view(self) -> str:
        return self._data["primary_view"]

    @property
    def alternate_views(self) -> dict[str, str]:
        return self._data.get("alternate_views", {})

    @property
    def all_views(self) -> list[str]:
        views = [self.primary_view] + list(self.alternate_views.values())
        return list(dict.fromkeys(views))  # deduplicated, order preserved

    @property
    def identifiers(self) -> list[dict]:
        return self._data.get("identifiers", [])

    @property
    def fields(self) -> list[dict]:
        return self._data.get("fields", [])

    @property
    def access_control(self) -> dict:
        return self._data.get("access_control", {})

    @property
    def deletion_rules(self) -> list[dict]:
        return self._data.get("deletion_rules", [])

    @property
    def limitations(self) -> list[str]:
        return self._data.get("limitations", [])

    @property
    def financial_formula_status(self) -> str:
        ff = self._data.get("financial_formula")
        if isinstance(ff, dict):
            return ff.get("status", "UNCONFIRMED")
        return "UNCONFIRMED"

    @property
    def sample_questions(self) -> list[str]:
        return self._data.get("sample_questions", [])

    @property
    def currency_rules(self) -> list[dict]:
        return self._data.get("currency_rules", [])

    def to_llm_context(self) -> str:
        """
        Return a compact text summary suitable for injecting into an LLM prompt.
        Contains enough information for the LLM to understand the entity
        without exposing internal DB details.
        """
        lines = [
            f"Entity: {self.name}",
            f"Description: {self.description.strip()}",
            f"Primary view: {self.primary_view}",
        ]

        if self.alternate_views:
            alts = ", ".join(f"{k}={v}" for k, v in self.alternate_views.items())
            lines.append(f"Alternate views: {alts}")

        if self.fields:
            field_list = ", ".join(
                f['column'] + (f" ({f['user_label']})" if f.get('user_label') and f['user_label'] != f['column'] else "")
                for f in self.fields[:20]  # Cap at 20 fields in context
            )
            lines.append(f"Key fields: {field_list}")

        if self.identifiers:
            id_list = ", ".join(i["column"] for i in self.identifiers)
            lines.append(f"Identifiers: {id_list}")

        if self.financial_formula_status != "UNCONFIRMED":
            lines.append(f"Financial formula status: {self.financial_formula_status}")

        if self.access_control.get("office_scoped"):
            lines.append(
                f"Access control: office-scoped — always filter by "
                f"{self.access_control.get('required_filter', 'UserCountry')}"
            )

        if self.limitations:
            lims = "; ".join(str(l).strip() for l in self.limitations[:3])
            lines.append(f"Known limitations: {lims}")

        return "\n".join(lines)


class SemanticRegistry:
    """In-memory registry of all loaded entity definitions."""

    def __init__(self) -> None:
        self._entities: dict[str, EntityDefinition] = {}
        self._loaded = False

    def load(self, entities_dir: Path = ENTITIES_DIR) -> None:
        """Load all YAML files from the entities directory."""
        if not entities_dir.exists():
            log.warning("entities_dir_missing", path=str(entities_dir))
            return

        count = 0
        for yaml_file in sorted(entities_dir.glob("*.yaml")):
            try:
                with open(yaml_file, encoding="utf-8") as f:
                    data = yaml.safe_load(f)
                if not data or "entity" not in data:
                    log.warning("entity_missing_key", file=yaml_file.name)
                    continue
                entity = EntityDefinition(data, yaml_file)
                self._entities[entity.name] = entity
                count += 1
                log.debug("entity_loaded", entity=entity.name, view=entity.primary_view)
            except Exception as exc:
                log.error("entity_load_failed", file=yaml_file.name, error=str(exc))

        self._loaded = True
        log.info("semantic_registry_loaded", entity_count=count)

    def get(self, name: str) -> Optional[EntityDefinition]:
        """Look up an entity by exact name."""
        return self._entities.get(name)

    def find_by_question(self, question: str) -> list[EntityDefinition]:
        """
        Simple keyword matching to find candidate entities for a question.
        The LLM does the definitive routing — this is a pre-filter to narrow context.
        """
        q_lower = question.lower()
        scores: list[tuple[int, EntityDefinition]] = []

        for entity in self._entities.values():
            score = 0
            # Match entity name
            if entity.name.lower().replace("_", " ") in q_lower:
                score += 10
            # Match sample questions similarity (simple word overlap)
            for sample in entity.sample_questions:
                words = set(re.findall(r"\b\w{4,}\b", sample.lower()))
                q_words = set(re.findall(r"\b\w{4,}\b", q_lower))
                overlap = len(words & q_words)
                score += overlap
            if score > 0:
                scores.append((score, entity))

        scores.sort(key=lambda x: x[0], reverse=True)
        return [e for _, e in scores[:3]]  # Return top 3 candidates

    def all_entities(self) -> list[EntityDefinition]:
        return list(self._entities.values())

    def entity_names(self) -> list[str]:
        return list(self._entities.keys())

    def to_llm_context(self, entity_names: list[str] | None = None) -> str:
        """
        Build a combined context string for the LLM.
        If entity_names is None, include all entities.
        """
        targets = (
            [self._entities[n] for n in entity_names if n in self._entities]
            if entity_names
            else list(self._entities.values())
        )
        sections = [e.to_llm_context() for e in targets]
        return "\n\n---\n\n".join(sections)


# Module-level singleton
registry = SemanticRegistry()
