import copy
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("dripa_catalog", ROOT / "scripts/dripa_policy_catalog.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def valid_catalogue():
    return {
        "schema_version": 1,
        "catalogue_id": "dripa-bc-test",
        "observed_at": "2026-12-17T00:00:00Z",
        "jurisdiction": {"id": "ca-bc", "name": "British Columbia", "country": "Canada"},
        "instrument": {
            "id": "bc-dripa-2019",
            "title": "Declaration on the Rights of Indigenous Peoples Act",
            "citation": "SBC 2019, c 44",
            "assented_on": "2019-11-28",
            "in_force_on": "2019-11-29",
            "current_as_of": "2026-10-27",
            "source_url": "https://www.bclaws.gov.bc.ca/civix/document/id/complete/statreg/19044",
            "legal_caution": "Metadata only; not legal advice.",
        },
        "resources": [{
            "id": "dripa.bc.statute",
            "title": "DRIPA current consolidation",
            "canonical_url": "https://www.bclaws.gov.bc.ca/civix/document/id/complete/statreg/19044",
            "publisher": "King's Printer, Province of British Columbia",
            "resource_type": "statute",
            "source_status": "in_force_as_of_source_date",
            "summary": "Current consolidation source.",
            "last_checked": "2026-12-17T00:00:00Z",
            "provenance": [{
                "url": "https://www.bclaws.gov.bc.ca/civix/document/id/complete/statreg/19044",
                "observed_at": "2026-12-17T00:00:00Z",
                "evidence_type": "current_statute",
            }],
        }, {
            "id": "dripa.bc.repeal-announcement",
            "title": "Proposed repeal announcement",
            "canonical_url": "https://news.gov.bc.ca/releases/2026AG0070-001157",
            "publisher": "Government of British Columbia",
            "resource_type": "government_policy_statement",
            "source_status": "proposed_repeal_not_enacted",
            "summary": "Statement of intent, not enacted repeal.",
            "last_checked": "2026-12-17T00:00:00Z",
            "provenance": [{
                "url": "https://news.gov.bc.ca/releases/2026AG0070-001157",
                "observed_at": "2026-12-17T00:00:00Z",
                "evidence_type": "government_statement",
            }],
        }],
    }


def test_valid_catalogue_accepts_separate_statute_and_proposal():
    assert MODULE.validate_catalogue(valid_catalogue()) == []


def test_duplicate_resource_ids_are_rejected():
    data = valid_catalogue()
    data["resources"].append(copy.deepcopy(data["resources"][0]))
    assert any("duplicate resource identifier" in error for error in MODULE.validate_catalogue(data))


def test_non_https_sources_are_rejected():
    data = valid_catalogue()
    data["resources"][0]["canonical_url"] = "http://example.org/dripa"
    assert any("must be HTTPS" in error for error in MODULE.validate_catalogue(data))


def test_person_or_community_sensitive_fields_are_rejected():
    data = valid_catalogue()
    data["resources"][0]["community_member_record"] = {}
    assert any("sensitive data" in error for error in MODULE.validate_catalogue(data))


def test_unknown_fields_are_rejected():
    data = valid_catalogue()
    data["resources"][0]["endorsement"] = "official"
    assert any("unknown fields" in error for error in MODULE.validate_catalogue(data))


def test_boolean_schema_version_is_rejected():
    data = valid_catalogue()
    data["schema_version"] = True
    assert any("schema_version" in error for error in MODULE.validate_catalogue(data))


def test_proposed_repeal_cannot_replace_statute_status():
    data = valid_catalogue()
    data["resources"][0]["source_status"] = "proposed_repeal_not_enacted"
    assert any("must remain separate" in error for error in MODULE.validate_catalogue(data))


def test_wrong_statute_citation_is_rejected():
    data = valid_catalogue()
    data["instrument"]["citation"] = "SBC 2020, c 44"
    assert any("citation" in error for error in MODULE.validate_catalogue(data))

def test_unhashable_enum_values_are_rejected_without_crashing():
    data = valid_catalogue()
    data["resources"][0]["resource_type"] = {"unexpected": "object"}
    data["resources"][0]["source_status"] = ["in_force_as_of_source_date"]
    data["resources"][0]["provenance"][0]["evidence_type"] = []
    errors = MODULE.validate_catalogue(data)
    assert any("resource_type" in error for error in errors)
    assert any("source_status" in error for error in errors)
    assert any("evidence_type" in error for error in errors)
