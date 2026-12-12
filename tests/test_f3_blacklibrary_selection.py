"""F3 staging contracts; no live data or embedding model."""
from hashlib import sha256

import pytest
from langchain_core.documents import Document

from scripts import refresh_blacklibrary_index as staging
from scripts import validate_f3_blacklibrary as gate


@pytest.mark.parametrize('name', list(gate._PINS))
def test_modified_handoff_bytes_are_never_accepted(tmp_path, name):
    path = tmp_path / name
    path.parent.mkdir()
    path.write_bytes(b'unreviewed')
    with pytest.raises(ValueError, match='SHA-256 mismatch'):
        gate._read(tmp_path, name)


@pytest.mark.parametrize('suffix', ['-wal', '-shm', '-journal'])
def test_sidecars_rejected_before_loading_data(tmp_path, suffix):
    path = tmp_path / (gate._DB + suffix)
    path.parent.mkdir()
    path.touch()
    with pytest.raises(ValueError, match='sidecars'):
        gate._validate(tmp_path)


def test_staging_rejects_identity_match_with_new_body():
    with pytest.raises(ValueError, match='2904 body changed'):
        gate._selection([chunk()])


def test_index_requires_complete_unique_positions_and_uuids():
    mapping = {i: str(i) for i in range(3403)}
    entries = dict.fromkeys(mapping.values())
    gate._validate_mapping(3403, mapping, entries)
    for bad in ({**mapping, 1: '0'}, {**mapping, 3403: '0'}, {**mapping, 1: 'unknown'}):
        with pytest.raises(ValueError, match='bijective'):
            gate._validate_mapping(3403, bad, entries)


def chunk(canonical_id="000000148", source_id="2904", source="blacklibrary",
          book="黑图书馆", text="archived needle"):
    return Document(page_content=text, metadata={"source": source, "book": book,
                    "canonical_id": canonical_id, "source_id": source_id})


def select(docs):
    fn = getattr(staging, "select_f3_documents", None)
    assert callable(fn), "F3 needs an explicit pre-index selector"
    return fn(docs)


def test_quarantine_is_exact_and_receipted_without_mutating_documents():
    history = chunk()
    active = [chunk("000000149", "2904", text="same source ID"),
              chunk("000000148", "12904", text="same canonical ID"),
              chunk("1000000148", "2904", text="canonical suffix collision"),
              chunk("000000150", "2905", text=history.page_content)]
    selected, receipt = select([active[0], history, *active[1:]])
    assert selected == active
    assert receipt["metadata"] == {"source": "blacklibrary", "book": "黑图书馆",
                                   "canonical_id": "000000148", "source_id": "2904"}
    assert receipt["effective_date"] is None
    assert receipt["text_sha256"] == sha256(b"archived needle").hexdigest()
    assert "status" not in history.metadata


@pytest.mark.parametrize("docs", [[chunk(source="other")], [chunk(book="other")],
                                  [chunk(), chunk()]])
def test_selection_requires_one_reviewed_source_document(docs):
    with pytest.raises(ValueError, match="exactly one"):
        select(docs)


def test_candidate_validation_rejects_leaked_undated_document_and_identity_drift():
    current = chunk("000000149", "2904", text="current needle")
    docs = [chunk(), current]
    selected, _ = select(docs)
    validate = getattr(staging, "validate_f3_candidate", None)
    assert callable(validate)
    assert validate(selected, {"current-uuid": current}) == 1
    for bad in ({"current-uuid": current, "history-uuid": docs[0]},
                {"current-uuid": chunk("000000149", "2904", text="wrong body")},
                {"current-uuid": current, "duplicate-uuid": current},
                {"legacy-uuid": chunk(None, None)}, {}):
        with pytest.raises(ValueError, match="Black Library membership"):
            validate(selected, bad)


def selected_store():
    from langchain_core.embeddings import Embeddings
    from langchain_community.vectorstores import FAISS

    class FixedQuery(Embeddings):
        def embed_documents(self, texts):
            raise AssertionError("Staging must not embed documents")

        def embed_query(self, text):
            return [0.0]

    history = chunk()
    current = chunk("000000149", "2904", text="current needle")
    selected, _ = staging.select_f3_documents([history, current])
    return FAISS.from_embeddings([(doc.page_content, [1.0]) for doc in selected], FixedQuery(),
                                 metadatas=[doc.metadata for doc in selected])


def test_selected_corpus_excludes_history_from_both_real_hybrid_lanes():
    # Both backends run in the model-free CI environment without the Streamlit app.
    from langchain_community.retrievers import BM25Retriever
    from corpus_manifest import resolve_book_metadata

    manifest = {"defaults": {"edition": "10", "layer": "codex-base"},
                "books": {}, "prefixes": []}
    with pytest.raises(ValueError, match="explicit effective_date"):
        resolve_book_metadata(dict(chunk().metadata, status="historical"), manifest)
    store = selected_store()
    dense = store.similarity_search_by_vector([0.0], k=2)
    sparse = BM25Retriever.from_documents(list(store.docstore._dict.values()), k=2)
    assert [d.page_content for d in dense] == ["current needle"]
    assert [d.page_content for d in sparse.invoke("archived needle")] == ["current needle"]
