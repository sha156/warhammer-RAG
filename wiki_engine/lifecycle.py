"""Apply the database policy to wiki identities and rendered historical pages."""
from dataclasses import asdict


def page_scope(fm, policy):
    from wiki_engine.from_db import FACTION_DIRS

    faction = next((fid for fid, name in FACTION_DIRS.items() if name == fm.faction), fm.faction)
    eid = str(fm.id)
    parent_name = fm.name_en if fm.type == "detachment" else fm.detachment
    parent_id = fm.detachment_id
    if fm.type == "detachment":
        # Older pages use a rule ID in fm.id. Only a catalogue binding can
        # promote that page to a container identity.
        eid = parent_id or policy.detachment_id_for_name(faction, parent_name or "")
    return faction, fm.type, eid, parent_id, parent_name


def historical_page(wiki_root, hit, policy):
    """Resolve an archived page independently of the current navigation index."""
    from wiki_engine.from_db import FACTION_DIRS
    from wiki_engine.models import WikiPage, WikiPageFrontmatter
    from wiki_engine.operations.query_op import read_page_header

    directory = {"unit": "units", "enhancement": "enhancements",
                 "stratagem": "stratagems", "detachment": "detachments"}.get(hit["entity_type"])
    if directory is None:
        return None
    faction = FACTION_DIRS.get(hit["faction_id"], hit["faction_id"])
    parent = wiki_root / "factions" / faction if faction else wiki_root / "core-rules"
    matches = []
    for path in (parent / directory).glob("*.md"):
        header = read_page_header(path)
        fm = WikiPageFrontmatter.from_yaml_text(header) if header is not None else None
        if fm is None:
            continue
        faction_id, kind, eid, _, _ = page_scope(fm, policy)
        if (faction_id, kind, eid) == (hit["faction_id"], hit["entity_type"], hit["id"]):
            matches.append(path)
    if len(matches) != 1:
        return None
    page = WikiPage.from_markdown(matches[0].read_text(encoding="utf-8"))
    if page is not None:
        faction_id, kind, eid, _, _ = page_scope(page.fm, policy)
        if (faction_id, kind, eid) == (hit["faction_id"], hit["entity_type"], hit["id"]):
            return page
    return None


def current_page(fm, policy=None):
    if fm.lifecycle or fm.current_play is False:
        return False
    if policy is None or not (policy.decisions or policy.containers):
        return True
    faction, kind, eid, parent_id, parent_name = page_scope(fm, policy)
    return policy.current(faction, kind, eid, parent_id=parent_id, parent_name=parent_name)


def mark_page(page, policy, *, faction=None, parent_id=None):
    fid, kind, eid, bound_parent, name = page_scope(page.fm, policy)
    fid = faction or fid
    parent_id = parent_id or bound_parent
    decision = policy.archived(fid, kind, eid, parent_id=parent_id, parent_name=name)
    if decision:
        page.fm.lifecycle = asdict(decision)
        page.body = (
            f"> 历史资料 · {decision.source} ({decision.revision}) · {decision.reason}\n\n"
            + page.body
        )
    if not policy.current(fid, kind, eid, parent_id=parent_id, parent_name=name):
        page.fm.current_play = False
