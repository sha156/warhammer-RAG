"""Section-aware retrieval over the official numbered rules (F10).

Ranked chunks are cut by size, not by rule section, so a question about how a
rule sequence works can retrieve an overview chunk that only *refers* to the
sections holding the answer ("shoots as described in Making Attacks (04)").
This module indexes the numbered sections (``NN`` / ``NN.NN``) of the current
rules layer straight from the docstore and returns bounded, whole-line
excerpts of the sections that:

* the query names explicitly (``13.08``);
* the top-ranked rules chunks belong to;
* those sections cross-reference (``SEE ALSO`` entries, ``(NN)``, ``NN.NN``),
  up to ``MAX_HOPS`` links away, plus the chapter a section belongs to.

Candidates are scored by the best embedding similarity of one of their
paragraphs to the query. Nothing here names a document ID, page number or
section number. Ambiguous input fails closed: a section key that heads two
different sections (chapter 05 is printed twice) is never excerpted, an
explicitly named ambiguous key disables the lane, and so does a key named in
more than one rules book.
"""
from __future__ import annotations

import math
import re
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from langchain_core.documents import Document

MAX_HOPS = 2
MAX_POOL = 24                 # sections considered after the graph walk
MAX_SECTIONS = 5              # sections excerpted per query
MAX_SECTION_CHARS = 900       # excerpt bound per section (heading included)
MAX_TOTAL_CHARS = 2600        # excerpt bound per query
MAX_UNIT_CHARS = 320          # longer paragraphs are cut into whole-line units
GAP_MARKER = "[…]"            # stands for paragraphs left out of an excerpt
_SEP = "\n\n"
EXCERPT_TAG = "section_excerpt"
EXCERPT_PAGE_VERIFIED = "_single_page_excerpt"


def excerpt_is_on_page(page, section_chunks) -> bool:
    """An excerpt can cite the opening page only when every chunk shares it."""
    return type(page) is int and page > 0 and all(
        chunk.metadata.get("page") == page for chunk in section_chunks
    )

_KEY = r"\d{2}(?:\.\d{2})?"
_HEADING_HASH = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
_HEADING_BOLD = re.compile(r"^\*\*([^*].*?)\*\*\s*$")
_CONTINUED = "（续）"
_REF_DOTTED = re.compile(r"(?<![\d.])(\d{2}\.\d{2})(?![\d.])")
_REF_CHAPTER = re.compile(r"\((\d{2})\)")
_QUERY_KEY = re.compile(r"(?<![\d.])(\d{2}\.\d{2})(?![\d.])")
_QUESTION_END = re.compile(r"[?？]")
_CORE_RULES = re.compile(r"核心规则|\bcore\s+rules\b", re.IGNORECASE)


def question_parts(query: str) -> list[str]:
    """Bound the independently asked core rules questions; do not reroute card searches."""
    if not (_CORE_RULES.search(query) or _QUERY_KEY.search(query)):
        return []
    parts = [part.strip() for part in _QUESTION_END.split(query)[:-1] if part.strip()]
    return parts[:MAX_SECTIONS // 2] if len(parts) > 1 else []


def _normalize_heading(text: str) -> tuple[str, bool]:
    text = text.replace("\x08", "").strip()
    continued = _CONTINUED in text
    text = text.replace(_CONTINUED, "")
    text = re.sub(r"\(\d+\s*CP\)", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^\d+\.\s+", "", text.strip())
    return text.strip(), continued


def _heading_key(text: str, chapter_allowed: bool) -> str | None:
    end = re.search(rf"\(?({_KEY})\)?$", text)
    start = re.match(rf"^\(?({_KEY})\)?(?![\d.,])", text)
    for match in (end, start):
        if match:
            key = match.group(1)
            if "." in key or chapter_allowed:
                return key
    return None


def parse_heading(line: str):
    """Return ``(level, key, title, continued)`` for a heading line, else None.

    ``#`` lines are headings at their depth; a whole-line bold label is a
    heading only when it carries a dotted section key. Chapter keys (``NN``)
    come only from ``#`` headings.
    """
    stripped = line.strip()
    match = _HEADING_HASH.match(stripped)
    if match:
        title, continued = _normalize_heading(match.group(2))
        return len(match.group(1)), _heading_key(title, True), title, continued
    match = _HEADING_BOLD.match(stripped)
    if match:
        title, continued = _normalize_heading(match.group(1))
        key = _heading_key(title, False)
        if key:
            return 4, key, title, continued
    return None


@dataclass
class Section:
    key: str
    book: str
    level: int
    heading: str                        # first heading line, as printed
    lines: list = field(default_factory=list)
    chunks: list = field(default_factory=list)   # docstore positions, in order
    starts: int = 1                     # non-continuation headings with this key

    @property
    def text(self) -> str:
        return "\n".join(self.lines).strip()

    def refs(self) -> set[str]:
        body = self.text
        found = set(_REF_DOTTED.findall(body)) | set(_REF_CHAPTER.findall(body))
        found.discard(self.key)
        return found


@dataclass
class BookIndex:
    book: str
    sections: dict = field(default_factory=dict)      # key -> Section
    chunk_sections: dict = field(default_factory=dict)  # docstore position -> [key]

    def ambiguous(self, key: str) -> bool:
        section = self.sections.get(key)
        return section is not None and section.starts > 1

    def resolve(self, key: str) -> list[str]:
        """Unambiguous sections a reference to ``key`` stands for."""
        found = []
        if key in self.sections and not self.ambiguous(key):
            found.append(key)
        if "." not in key and key in self.sections:
            # A chapter reference also covers its numbered children.
            found += sorted(k for k in self.sections
                            if k.startswith(key + ".") and not self.ambiguous(k))
        return found

    def parent(self, key: str) -> list[str]:
        if "." not in key:
            return []
        chapter = key.split(".")[0]
        return [chapter] if chapter in self.sections and not self.ambiguous(chapter) else []


def build_index(documents) -> dict[str, BookIndex]:
    """Index numbered sections per book from ``(position, Document)`` pairs in docstore order."""
    books: dict[str, BookIndex] = {}
    current: dict[str, Section | None] = {}
    for position, document in documents:
        book = str(document.metadata.get("book", ""))
        index = books.setdefault(book, BookIndex(book))
        section = current.get(book)
        for line in document.page_content.splitlines():
            heading = parse_heading(line)
            if heading:
                level, key, _title, continued = heading
                if key:
                    existing = index.sections.get(key)
                    if existing is None:
                        section = Section(key, book, level, line.strip().replace(_CONTINUED, "")
                                          .replace("\x08", ""))
                        index.sections[key] = section
                    else:
                        section = existing
                        if not continued:
                            existing.starts += 1
                elif section is not None and level <= section.level:
                    section = None
                    continue
            if section is None:
                continue
            section.lines.append(line)
            if not section.chunks or section.chunks[-1] != position:
                section.chunks.append(position)
                index.chunk_sections.setdefault(position, []).append(section.key)
        current[book] = section
    return {book: index for book, index in books.items() if index.sections}


def _blocks(text: str) -> tuple[list[str], list[int]]:
    """Whole-line units of ``text`` and, for each unit, the index of its paragraph's first unit.

    Paragraphs are separated by blank lines; a heading standing alone opens the
    paragraph after it; a paragraph longer than ``MAX_UNIT_CHARS`` is split at
    line boundaries into several units.
    """
    paragraphs, current = [], []
    for line in text.splitlines():
        if line.strip():
            current.append(line.rstrip())
        elif current:
            paragraphs.append(current)
            current = []
    if current:
        paragraphs.append(current)
    joined, pending = [], []
    for lines in paragraphs:
        if len(lines) == 1 and parse_heading(lines[0]) is not None:
            pending += lines
            continue
        joined.append(pending + lines)
        pending = []
    if pending:
        joined.append(pending)
    blocks, leads = [], []
    for lines in joined:
        lead = len(blocks)
        group, size = [], 0
        for line in lines:
            if group and size + 1 + len(line) > MAX_UNIT_CHARS:
                blocks.append("\n".join(group))
                leads.append(lead)
                group, size = [], 0
            group.append(line)
            size += len(line) + (1 if size else 0)
        if group:
            blocks.append("\n".join(group))
            leads.append(lead)
    return blocks, leads


def _cosine(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


class _Scorer:
    """Embedding similarity of query and paragraphs; deterministic without a model."""

    def __init__(self, embedding, query: str, cache: dict):
        self.embedding = embedding
        self.cache = cache
        self.query_vector = None
        if embedding is not None:
            try:
                self.query_vector = embedding.embed_query(query)
            except Exception:
                self.query_vector = None

    def scores(self, texts: list[str]) -> list[float] | None:
        if self.query_vector is None:
            return None
        missing = [text for text in dict.fromkeys(texts) if text not in self.cache]
        if missing:
            try:
                vectors = self.embedding.embed_documents(missing)
            except Exception:
                return None
            self.cache.update(zip(missing, vectors))
        return [_cosine(self.query_vector, self.cache[text]) for text in texts]


_MARKER_COST = len(_SEP) + len(GAP_MARKER)


def _opening_cost(section: Section) -> int:
    # The heading plus room for a gap marker at each end of the excerpt.
    return len(section.heading) + 2 * _MARKER_COST


def _unit_cost(unit: str) -> int:
    # The unit, its separator and at most one gap marker before it. Summed with
    # the opening cost this is an exact upper bound of the rendered excerpt.
    return len(_SEP) + len(unit) + _MARKER_COST


def _body(section: Section) -> tuple[list[str], list[int]]:
    """Whole-line units of a section (and their paragraph leads), without its own heading lines.

    The excerpt always opens with the heading, so a heading line (including a
    continuation heading printed at a chunk break) is not repeated as content.
    """
    def own_heading(line: str) -> bool:
        heading = parse_heading(line)
        return heading is not None and heading[1] == section.key
    text = "\n".join(line for line in section.lines if not own_heading(line))
    return _blocks(text)


def _render(section: Section, body: list[str], chosen: list[int]) -> str:
    """Heading plus the chosen whole-line units in document order, gaps marked."""
    heading = section.heading
    chosen = sorted(chosen)
    parts, previous = [heading], None
    if chosen[0] != 0:
        parts.append(GAP_MARKER)            # paragraphs left out before the first kept one
    for i in chosen:
        if previous is not None and i != previous + 1:
            parts.append(GAP_MARKER)
        parts.append(body[i])
        previous = i
    if chosen[-1] != len(body) - 1:
        parts.append(GAP_MARKER)
    return _SEP.join(parts)


class SectionLane:
    """Caches the section index and paragraph embeddings for one vectorstore."""

    def __init__(self):
        self._store = None            # held, so its id can never be reused by another store
        self._key = None
        self._index: dict[str, BookIndex] = {}
        self._positions: dict[int, Document] = {}
        self._embeddings: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def index_for(self, vectorstore, include, scope=None) -> dict[str, BookIndex]:
        """Section index of the docstore chunks ``include`` admits.

        ``scope`` names whatever ``include`` depends on besides the store (the
        corpus manifest); a different scope rebuilds the index.
        """
        store = getattr(getattr(vectorstore, "docstore", None), "_dict", None) or {}
        key = (len(store), scope)
        if store is not self._store or key != self._key:
            documents = [(i, doc) for i, doc in enumerate(store.values()) if include(doc.metadata)]
            self._positions = dict(documents)
            self._index = build_index(documents)
            self._embeddings = {}
            self._store = store
            self._key = key
        return self._index

    def passages(self, query: str, vectorstore, include, anchors, delivered,
                 scope=None) -> list[tuple[Document, list[Document]]]:
        """Return ``[(excerpt, source_chunks)]`` for the query, or ``[]`` to leave RRF alone.

        ``include(metadata)`` admits current official rules chunks only.
        ``anchors`` are ranked retrieval hits; ``delivered`` holds the texts
        that will stay in the result, so sections they carry whole are not repeated.
        """
        with self._lock:
            return self._passages(query, vectorstore, include, anchors, delivered, scope)

    def _passages(self, query, vectorstore, include, anchors, delivered, scope):
        index = self.index_for(vectorstore, include, scope)
        if not index:
            return []
        content_position = {doc.page_content: pos for pos, doc in self._positions.items()}

        seeds: list[tuple[str, str]] = []
        for key in dict.fromkeys(_QUERY_KEY.findall(query)):
            books = [book for book, idx in index.items() if key in idx.sections]
            if len(books) > 1 or any(index[book].ambiguous(key) for book in books):
                return []                    # an explicit but ambiguous key: fail closed
            seeds += [(books[0], key)] if books else []
        explicit = len(seeds)
        for document in anchors:
            position = content_position.get(document.page_content)
            book = str(document.metadata.get("book", ""))
            if position is None or book not in index:
                continue
            for key in index[book].chunk_sections.get(position, []):
                if not index[book].ambiguous(key):
                    seeds.append((book, key))
        if not seeds:
            return []

        hops: dict[tuple[str, str], int] = {}
        frontier = []
        for seed in seeds:
            if seed not in hops:
                hops[seed] = 0
                frontier.append(seed)
        for depth in range(1, MAX_HOPS + 1):
            following = []
            for book, key in frontier:
                idx = index[book]
                linked = idx.parent(key)
                for ref in sorted(idx.sections[key].refs()):
                    linked += idx.resolve(ref)
                for target in linked:
                    node = (book, target)
                    if node not in hops:
                        hops[node] = depth
                        following.append(node)
            frontier = following
        pool = sorted(hops, key=lambda node: hops[node])[:MAX_POOL]

        def delivered_whole(section: Section) -> bool:
            return all(self._positions[pos].page_content in delivered for pos in section.chunks)

        candidates = [index[book].sections[key] for book, key in pool
                      if not delivered_whole(index[book].sections[key])]
        if not candidates:
            return []

        embedding = getattr(vectorstore, "embedding_function", None)
        scorer = _Scorer(embedding, query, self._embeddings)
        split = [_body(section) for section in candidates]
        bodies = [units for units, _leads in split]
        leads = [lead for _units, lead in split]
        positions = [(s, u) for s, body in enumerate(bodies) for u in range(len(body))]
        flat = [bodies[s][u] for s, u in positions]
        values = scorer.scores(flat)
        named = {key for _book, key in seeds[:explicit]}

        # Give the best match for each subquestion room, along with the best
        # child of a chapter those matches refer to (e.g. a subsequent step in
        # a sequence). The runner-up may otherwise crowd out the referenced rule.
        parts = question_parts(query) if values is not None else []
        priority = {}
        for part in parts:
            part_scores = _Scorer(embedding, part, self._embeddings).scores(flat)
            if part_scores is None:
                continue
            best_by_section = {}
            for i in sorted(range(len(flat)), key=part_scores.__getitem__, reverse=True):
                s, u = positions[i]
                best_by_section.setdefault(s, u)
            top = list(best_by_section.items())[:2]
            for rank, (s, u) in enumerate(top):
                priority[s, u] = min(rank * 2, priority.get((s, u), 2))
            chapters = {(candidates[s].book, chapter) for s, _ in top
                        for chapter in _REF_CHAPTER.findall(candidates[s].text)}
            covered = {(candidates[s].book, candidates[s].key.partition(".")[0]) for s, _ in top}
            for s, u in best_by_section.items():
                book = candidates[s].book
                chapter, dot, _ = candidates[s].key.partition(".")
                if dot and (book, chapter) in chapters and (book, chapter) not in covered:
                    priority[s, u] = min(1, priority.get((s, u), 1))
                    break

        def ranking(i):
            s, u = positions[i]
            section = candidates[s]
            return (section.key not in named, priority.get((s, u), 3),
                    -values[i] if values is not None else 0.0,
                    hops[(section.book, section.key)], s, u)

        units = sorted(range(len(flat)), key=ranking)
        chosen: dict[int, list[int]] = {}
        spent: dict[int, int] = {}
        total = 0
        for i in units:
            s, u = positions[i]
            # A unit cut from a longer paragraph comes with that paragraph's
            # opening unit, so a list item is never shown without its lead-in.
            picked = [i for i in dict.fromkeys((leads[s][u], u)) if i not in chosen.get(s, [])]
            if not picked:
                continue
            cost = sum(_unit_cost(bodies[s][i]) for i in picked)
            if s not in chosen:
                if len(chosen) >= MAX_SECTIONS:
                    continue
                cost += _opening_cost(candidates[s])
                if parts:
                    # Keep the opening rule or the first instruction after a lead-in.
                    body = bodies[s]
                    opening_count = 2 if len(body) > 1 and body[0].endswith(":") else 1
                    opening = [j for j in range(opening_count) if j not in picked]
                    opening_cost = sum(_unit_cost(body[j]) for j in opening)
                    if cost + opening_cost <= min(MAX_SECTION_CHARS, MAX_TOTAL_CHARS - total):
                        picked.extend(opening)
                        cost += opening_cost
            if spent.get(s, 0) + cost > MAX_SECTION_CHARS or total + cost > MAX_TOTAL_CHARS:
                continue
            chosen.setdefault(s, []).extend(picked)
            spent[s] = spent.get(s, 0) + cost
            total += cost
        selected = [(candidates[s], _render(candidates[s], bodies[s], picked))
                    for s, picked in chosen.items()]
        # Present the sections in book order, like the rulebook.
        selected.sort(key=lambda item: (item[0].book, item[0].chunks[0], item[0].key))

        from langchain_core.documents import Document

        results = []
        for section, excerpt in selected:
            first = self._positions[section.chunks[0]]
            metadata = {**first.metadata, EXCERPT_TAG: section.key}
            if excerpt_is_on_page(first.metadata.get("page"),
                                  (self._positions[pos] for pos in section.chunks)):
                metadata[EXCERPT_PAGE_VERIFIED] = True
            sources = [self._positions[pos] for pos in section.chunks
                       if set(index[section.book].chunk_sections.get(pos, [])) <= {s.key for s, _ in selected}]
            results.append((Document(page_content=excerpt, metadata=metadata), sources))
        return results
