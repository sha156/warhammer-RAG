"""Focused copy acceptance using F3_F4_ADOPTION_STAGE, an already staged bundle."""

from collections import Counter
import json
import os
from pathlib import Path
import shutil

import pytest

from scripts import stage_f3_f4_source_adoption as adoption


@pytest.fixture(scope="module")
def bundle():
    return Path(os.environ["F3_F4_ADOPTION_STAGE"])


@pytest.fixture(scope="module")
def packet(bundle):
    return bundle.parent


@pytest.fixture(scope="module")
def support(bundle):
    return (bundle / "archive/imperial-agents-mfm.html", bundle / "archive/custodes-printed-errata.json")


@pytest.fixture(scope="module")
def manifest(bundle):
    return json.loads((bundle / adoption.MANIFEST).read_bytes())


def test_real_dry_run_matches_stage_and_preserves_frozen_input(packet, bundle, support, manifest):
    before = sorted(path.name for path in packet.iterdir())
    replay = adoption.build(packet, *support)
    policy_path = f"archive/{adoption.POLICY.name}"
    # The saved bundle predates the checkout's line-ending normalization.
    archived_policy = (bundle / policy_path).read_bytes()
    current_policy = adoption.POLICY.read_bytes()
    assert archived_policy.replace(b"\r\n", b"\n") == current_policy.replace(b"\r\n", b"\n")
    assert replay["supporting_inputs"][policy_path] == adoption.digest(current_policy)
    replay["supporting_inputs"][policy_path] = adoption.digest(archived_policy)
    assert replay == manifest
    assert sorted(path.name for path in packet.iterdir()) == before
    adoption.verify_file(packet / "f3-carrier-check.sqlite", adoption.FROZEN_DB)
    for name, asset in manifest["assets"].items():
        assert adoption.verify_file(bundle / asset["path"], asset["sha256"]) == asset["bytes"], name
    for path, sha in manifest["supporting_inputs"].items():
        adoption.verify_file(bundle / path, sha)


def test_all_dispositions_reconcile_to_actual_document_effect(bundle, manifest):
    counts = manifest["counts"]
    assert counts["listings"] == 46 and counts["pdf_archives"] == 139
    assert counts["pdfs_with_query_documents"] == 51
    assert counts["documents"] == 754 and counts["listings_with_documents"] == 28
    assert counts["current_cards_inserted"] == 0 and counts["blocked_current_carriers"] == 2
    selected = [doc for scope in adoption.SCOPES for locale in adoption.LANGUAGES
                for doc in adoption.select_documents(bundle, locale, scope)]
    totals = Counter(doc["metadata"]["scope"] for doc in selected)
    assert totals == counts["documents_by_scope"] and sum(totals.values()) == 754
    for key, row in manifest["listings"].items():
        docs = Counter(f"{m['scope']}:{m['locale']}" for d in selected
                       if (m := d["metadata"])["listing_id"] == key)
        assert docs == row["documents"]
    none = {k: manifest["listings"][k]["disposition"] for k in counts["listings_without_documents"]}
    assert Counter(none.values()) == {"reference": 6, "reuse": 11, "alias": 1}
    alias = manifest["listings"]["41"]
    assert alias["alias_of"] == "02"
    assert alias["comparisons"]["en"]["before"]["asset"] == manifest["listings"]["02"]["reference"]


@pytest.mark.parametrize("locale,needle", [("en", "disembarking units"), ("zh", "脱离单位的移动类型")])
def test_general_search_only_uses_universal_rules(bundle, locale, needle):
    results = adoption.query(bundle, needle, locale)
    assert [(hit["metadata"]["listing_id"], hit["metadata"]["locale"], hit["metadata"]["page"])
            for hit in results] == [("42", locale, 1)]
    assert results[0]["metadata"]["effective_date"] == "2026-08-26"
    assert adoption.query(bundle, "Aquila Kill Team", locale, listing="26") == []


@pytest.mark.parametrize("listing,count,prior,old_range", [
    ("04", 20, "15", [11, 30]), ("05", 6, "19", [12, 17]), ("40", 36, "32", [10, 45]),
])
def test_legends_replacement_has_exact_pages_and_no_translation_fallback(bundle, manifest, listing, count, prior, old_range):
    current = adoption.select_documents(bundle, "en", "legends", listing)
    assert [doc["metadata"]["page"] for doc in current] == list(range(2, count + 2))
    assert manifest["listings"][listing]["old_pages"] == old_range
    assert manifest["listings"][listing]["historical_listing"] == prior
    assert manifest["listings"][listing]["comparisons"]["en_legends_scope_comparison"]["before"][
        "original_scope"] == "mixed_faction_pack"
    assert adoption.select_documents(bundle, "zh", "legends", listing) == []
    assert adoption.select_documents(bundle, "en", "matched_play", listing) == []
    assert adoption.select_documents(bundle, "en", "legends", prior) == []
    assert adoption.select_documents(bundle, "zh", "history", prior)


def test_aquila_history_and_current_points_are_independently_selectable(bundle, manifest):
    aquila = manifest["facts"]["aquila"]
    assert (aquila["id"], aquila["decision"], aquila["current_rule_body"]) == ("000004174", "preserve", "unverified")
    tiers = aquila["official_mfm"]["tiers"]
    assert [(row["ordinal"], row["cost"]) for row in tiers] == [(20, 110), (21, 210), (57, 110), (58, 210)]
    for locale, title in (("en", "Aquila Kill Team"), ("zh", "天鹰杀戮小队")):
        hits = adoption.query(bundle, title, locale, "history", "26")
        assert {hit["metadata"]["page"] for hit in hits} == {6, 7}
        assert all(hit["metadata"]["status"] == "historical" for hit in hits)
    price, = adoption.query(bundle, "Aquila Kill Team points", "en", "points", "26")
    assert price["metadata"]["ordinal"] == [20, 21] and "110 points" in price["page_content"]
    assert adoption.query(bundle, "天鹰杀戮小队", "zh", "points", "26") == []
    assert adoption.select_documents(bundle, "en", "matched_play", "26") == []


def test_f4_evidence_keeps_authorities_and_historical_id_meanings(bundle, manifest):
    facts = manifest["facts"]["custodes"]
    assert facts["blocked_carriers"] == ["000008930003", "000001449"]
    assert facts["mirror_only_profiles_imported"] == 0
    receipt = json.loads((bundle / facts["printed_errata"]).read_bytes())
    assert receipt["ready_to_apply"] is False
    auric, dawneagle = receipt["entries"]
    assert auric["stored_id_collision"]["name"] == "Inspirational Exemplar"
    assert auric["historical"]["id"] == "000009987002"
    assert dawneagle["stored_datasheet"]["leader_footer"] == ""
    assert adoption.query(bundle, "Dawneagle Leader", "en", "errata", "01")
    assert adoption.query(bundle, "超凡造物", "zh", "errata", "01")
    preview, = adoption.query(bundle, "Custodian Guard Sodality", "en", "preview", "01")
    assert preview["metadata"]["status"] == "preview"
    assert preview["metadata"]["evidence_kind"] == "official_public_preview"
    assert facts["guard_candidate_identity"]["authority"] == "community_mirror"
    assert adoption.select_documents(bundle, "zh", "preview", "01") == []
    assert adoption.select_documents(bundle, "en", "matched_play", "01") == []


def test_locale_and_mode_scopes_block_unreviewed_fields(bundle):
    assert adoption.query(bundle, "按顺序轮换布局", "zh", "event_doubles", "44")
    assert adoption.query(bundle, "120 92 Wazbom Blastajet", "en", "event_companion", "45")
    assert adoption.select_documents(bundle, "zh", "event_teams", "44") == []
    assert adoption.select_documents(bundle, "en", "general", "03") == []
    assert adoption.select_documents(bundle, "en", "matched_play", "08") == []
    assert not any("根除者" in doc["page_content"] for doc in adoption.select_documents(bundle, "zh", "errata", "39"))
    assert adoption.select_documents(bundle, "zh", "matched_play", "33") == []
    assert adoption.select_documents(bundle, "en", "imperial_armour", "33")


@pytest.mark.parametrize("tamper,message", [("locale", "locale mismatch"), ("page", "page coverage mismatch"),
                                           ("anchor", "missing page anchor")])
def test_projection_rejects_unbound_locale_page_and_heading(packet, tamper, message):
    rows = json.loads((packet / adoption.PACKET).read_bytes())
    row = rows[0]
    projection = adoption.Projection(packet / "pdf")
    asset = adoption.body(row, "en", "after")
    with pytest.raises(ValueError, match=message):
        projection.pdf(row, asset, "zh" if tamper == "locale" else "en", "errata",
                       range(2, 3) if tamper == "page" else range(1, 2), ("absent heading", "placeholder"))
    assert projection.documents == []


def test_policy_rejects_unapproved_general_promotion(packet):
    policy = json.loads(adoption.POLICY.read_bytes())
    policy["claims"]["01"][0][2] = "general"
    rows, _, _ = adoption.load_packet(packet, policy)
    with pytest.raises(ValueError, match="unapproved locale or scope"):
        adoption.apply_disposition(rows[0], rows, adoption.Projection(packet / "pdf"), policy)


def test_missing_reviewed_claim_row_fails_coverage(packet):
    policy = json.loads(adoption.POLICY.read_bytes())
    del policy["claims"]["22"]
    with pytest.raises(ValueError, match="claim coverage"):
        adoption.load_packet(packet, policy)


@pytest.mark.parametrize("failure", ["missing", "pdf_drift", "packet_drift"])
def test_stage_rolls_back_without_publishing_on_missing_or_drifted_input(packet, support, tmp_path, failure):
    sparse = tmp_path / "inputs"
    (sparse / "pdf").mkdir(parents=True)
    for filename in (adoption.PACKET, adoption.INVENTORY):
        shutil.copyfile(packet / filename, sparse / filename)
    inventory = json.loads((sparse / adoption.INVENTORY).read_bytes())
    first, second = sorted(inventory)[:2]
    # The first PDF is exact, allowing the copy transaction to make progress before failure.
    shutil.copyfile(packet / "pdf" / first, sparse / "pdf" / first)
    if failure == "pdf_drift":
        (sparse / "pdf" / second).write_bytes(b"drift")
    if failure == "packet_drift":
        (sparse / adoption.PACKET).write_bytes(b"[]")
    output = tmp_path / "candidate"
    before = set(tmp_path.iterdir())
    expected = FileNotFoundError if failure == "missing" else ValueError
    with pytest.raises(expected, match=second if failure == "missing" else "hash mismatch"):
        adoption.stage(sparse, *support, output)
    assert set(tmp_path.iterdir()) == before
    adoption.verify_file(sparse / "pdf" / first, inventory[first]["sha256"])


def test_existing_bundle_cannot_be_replaced(packet, bundle, support, manifest):
    before = (bundle / adoption.MANIFEST).read_bytes()
    with pytest.raises(FileExistsError, match="stage already exists"):
        adoption.stage(packet, *support, bundle)
    assert (bundle / adoption.MANIFEST).read_bytes() == before
    adoption.verify_file(bundle / adoption.CORPUS, manifest["corpus_sha256"])


def test_query_rejects_corpus_drift(bundle, tmp_path):
    shutil.copyfile(bundle / adoption.MANIFEST, tmp_path / adoption.MANIFEST)
    (tmp_path / adoption.CORPUS).write_bytes(b"{}\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        adoption.query(tmp_path, "disembark", "en")
