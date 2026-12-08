"""Tests for the relationship registry."""
import pytest
from app.intelligence.relationships.loader import RelationshipRegistry


@pytest.fixture
def registry():
    r = RelationshipRegistry()
    r.load()
    return r


def test_registry_loads(registry):
    assert len(registry.all_relationships()) > 0


def test_all_core_relationships_present(registry):
    ids = {r.id for r in registry.all_relationships()}
    # Core relationships that must exist
    for required in ["R001", "R002", "R004", "R005", "R006", "R007",
                     "R008", "R011", "R012", "R014", "R016", "R017"]:
        assert required in ids, f"Missing relationship {required}"


def test_view_join_relationships_are_usable(registry):
    for r in registry.all_relationships():
        if r.validation_status == "VIEW_JOIN":
            assert r.is_usable, f"R{r.id} is VIEW_JOIN but marked unusable"


def test_candidate_relationships_are_blocked(registry):
    for r in registry.all_relationships():
        if r.validation_status == "CANDIDATE":
            assert r.blocked_for_raw_joins, (
                f"{r.id} is CANDIDATE but not blocked"
            )


def test_job_no_candidate_is_blocked(registry):
    """JobNo joins must be blocked — JobNo is not unique."""
    rc001 = registry.get("RC001")
    assert rc001 is not None
    assert rc001.blocked_for_raw_joins is True


def test_receivables_typo_noted(registry):
    """The 'Recievables' typo must be documented in the registry."""
    r = registry.get("R011")
    assert r is not None
    assert "Recievables" in r.notes or "misspelled" in r.notes.lower()


def test_usable_count(registry):
    usable = registry.usable_relationships()
    assert len(usable) >= 20, f"Expected at least 20 usable relationships, got {len(usable)}"


def test_find_by_tables(registry):
    rels = registry.find_by_tables("SellBills", "M_Parties")
    assert len(rels) > 0
    assert any(r.id == "R007" for r in rels)
