"""
Data Intelligence API — Phase 2 endpoints.

These endpoints expose the relationship registry, financial metrics registry,
and data quality check status. Used for:
  - Admin visibility into what the system knows about the data
  - Running quality checks when DB is connected
  - Tracking view change detection status
"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.intelligence.metrics_registry import metrics_registry
from app.intelligence.relationships.loader import relationship_registry
from app.intelligence.views.quality_checks import QUALITY_CHECKS

router = APIRouter(prefix="/api/intelligence")


class RelationshipSummary(BaseModel):
    id: str
    name: str
    source_table: str
    target_table: str
    validation_status: str
    is_usable: bool
    business_meaning: str
    notes: str


class MetricSummary(BaseModel):
    id: str
    name: str
    display_name: str
    status: str
    source_view: str
    is_computable: bool
    requires_caveat: bool
    caveats: list[str]


class QualityCheckSummary(BaseModel):
    id: str
    name: str
    description: str
    severity: str
    status: str
    relationship_id: str | None


@router.get("/relationships", response_model=list[RelationshipSummary])
async def list_relationships(usable_only: bool = False) -> list[RelationshipSummary]:
    """List all relationships in the registry."""
    rels = (
        relationship_registry.usable_relationships()
        if usable_only
        else relationship_registry.all_relationships()
    )
    return [
        RelationshipSummary(
            id=r.id,
            name=r.name,
            source_table=r.source_table,
            target_table=r.target_table,
            validation_status=r.validation_status,
            is_usable=r.is_usable,
            business_meaning=r.business_meaning[:200],
            notes=r.notes[:200],
        )
        for r in rels
    ]


@router.get("/relationships/summary")
async def relationship_summary() -> dict:
    """Count of relationships by validation status."""
    return {
        "total": len(relationship_registry.all_relationships()),
        "by_status": relationship_registry.summary(),
        "usable": len(relationship_registry.usable_relationships()),
        "candidate": len(relationship_registry.candidate_relationships()),
    }


@router.get("/metrics", response_model=list[MetricSummary])
async def list_metrics(computable_only: bool = False) -> list[MetricSummary]:
    """List all financial metrics."""
    metrics = (
        metrics_registry.computable_metrics()
        if computable_only
        else metrics_registry.all_metrics()
    )
    return [
        MetricSummary(
            id=m.id,
            name=m.name,
            display_name=m.display_name,
            status=m.status,
            source_view=m.source_view,
            is_computable=m.is_computable,
            requires_caveat=m.requires_caveat,
            caveats=m.caveats,
        )
        for m in metrics
    ]


@router.get("/quality-checks", response_model=list[QualityCheckSummary])
async def list_quality_checks() -> list[QualityCheckSummary]:
    """List all data quality checks and their current status."""
    return [
        QualityCheckSummary(
            id=c.id,
            name=c.name,
            description=c.description,
            severity=c.severity,
            status=c.status,
            relationship_id=c.relationship_id,
        )
        for c in QUALITY_CHECKS
    ]
