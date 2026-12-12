"""Offline, copy-only F3 gate: python -m scripts.validate_f3_blacklibrary HANDOFF

HANDOFF contains f6/ and reconciled/ from the reviewed post-F6 audit. This
command emits a receipt, never refreshes, embeds, or installs an index.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import pickle
from tempfile import TemporaryDirectory

import numpy as np

from corpus_manifest import classify_book, load_manifest
from db_compile.blacklibrary import build_blacklibrary_docs
from db_compile.datasheet import find_datasheet
from scripts.refresh_blacklibrary_index import select_f3_documents, validate_f3_candidate


# Trust anchors are code-reviewed, never read from the supplied directory.
_DB = 'f6/wh40k.sqlite'
_DETAILS = 'f6/details.json'
_FAISS = 'reconciled/index.faiss'
_PICKLE = 'reconciled/index.pkl'
_PINS = {
    _DB: '7f6c9ec6f72cc538189f38c39a4838167212fe229ca93474b01a136e4938f58c',
    _DETAILS: '5b1fbe256a21862a5e33a20cfbfcef5cecea1c2df19800e99e0443abced46bdd',
    _FAISS: '0853564b1c045d90ce5d61f546b5b00123137f8178f0763ecceaa4db1cb22934',
    _PICKLE: '9e4fe2abb0c285a037994c6ce9303f98d38fd77e33ac77b4de3fe5e7bfae7d69',
}
_BODY = '17672c0078821a16d583335f4e30060abb06d8541ae7bbb28ea589a97f516727'
_PROJECTION = 'bef28bb91df6ba35710704876d1abc3451d155cec4ed6d345d49da9a351c9009'


def _read(root, name):
    data = (root / name).read_bytes()
    if sha256(data).hexdigest() != _PINS[name]:
        raise ValueError(f'F3 SHA-256 mismatch: {name}')
    return data


def _check_sidecars(root):
    for suffix in ('-wal', '-shm', '-journal'):
        if (root / (_DB + suffix)).exists():
            raise ValueError('F3 requires a standalone SQLite snapshot without sidecars')


def _selection(docs):
    selected, receipt = select_f3_documents(docs)
    if receipt['text_sha256'] != _BODY:
        raise ValueError('F3 reviewed 2904 body changed')
    # Pin every rendered field, including the excluded metadata and active
    # records. Source IDs can repeat legitimately; canonical IDs cannot.
    rows = sorted((d.page_content, json.dumps(d.metadata, sort_keys=True)) for d in docs)
    if len(selected) != 1127 or sha256(json.dumps(rows).encode()).hexdigest() != _PROJECTION:
        raise ValueError('F3 rendered projection drift')
    return selected, receipt


def _validate_mapping(total, mapping, entries):
    if (total != 3403 or set(mapping) != set(range(total)) or len(entries) != total
            or set(mapping.values()) != set(entries)):
        raise ValueError('F3 index positions and document UUIDs must be bijective (3403)')


def _validate(root: Path):
    import faiss

    _check_sidecars(root)
    captures = [c for c in json.loads(_read(root, _DETAILS)) if c['id'] == 2904]
    if (len(captures) != 1 or captures[0]['name_en'] != 'Imperial Space Marine'
            or '【传奇】' not in captures[0]['name_zh']
            or captures[0]['provenance']['status'] != 'verified_capture'):
        raise ValueError('F3 reviewed capture identity changed')
    with TemporaryDirectory() as temp:
        db = Path(temp) / 'wh40k.sqlite'
        db.write_bytes(_read(root, _DB))
        manifest = load_manifest(Path(__file__).resolve().parents[1] / 'corpus_manifest.json')
        docs = build_blacklibrary_docs(db)
        for doc in docs:
            doc.metadata.update(classify_book(doc.metadata['book'], manifest))
        selected, receipt = _selection(docs)
        card = find_datasheet(db, '000000148')
        if (not card or card.unit_id != '000000148' or not card.historical_points
                or card.points_min is not None or card.points_options):
            raise ValueError('F3 structured historical lookup changed')

    # Deserialize only authenticated in-memory bytes; never reopen a checked
    # path via FAISS.load_local (a replacement could race a path-based check).
    vectors = _read(root, _FAISS)
    payload = _read(root, _PICKLE)
    index = faiss.deserialize_index(np.frombuffer(vectors, dtype=np.uint8))
    store, mapping = pickle.loads(payload)
    entries = store._dict
    _validate_mapping(index.ntotal, mapping, entries)
    matched = validate_f3_candidate(selected, entries)
    if any(sha256(d.page_content.encode()).hexdigest() == _BODY for d in entries.values()):
        raise ValueError('F3 undated body leaked into search')
    for name in _PINS:
        _read(root, name)
    _check_sidecars(root)
    return {'unchanged_inputs': _PINS, 'projection_sha256': _PROJECTION,
            'projected': len(docs), 'selected': len(selected), 'matched': matched,
            'index_total': index.ntotal, 'excluded': receipt, 'history_index_uuid': None,
            'capture': captures[0]['provenance'], 'canonical_historical_lookup': card.unit_id,
            'current_price_options': 0, 'document_embeddings': 0, 'published': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('handoff', type=Path)
    print(json.dumps(_validate(parser.parse_args().handoff), ensure_ascii=False, indent=2))
