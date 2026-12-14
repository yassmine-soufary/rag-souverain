
import hashlib
import json
import os
import time
from pathlib import Path
from tempfile import NamedTemporaryFile


SCHEMA_VERSION = 1


def atomic_json(path, value):

    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    tmp = None

    max_attempts = 6
    delay = 0.2

    try:

        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            delete=False
        ) as f:

            tmp = Path(f.name)

            json.dump(
                value,
                f,
                ensure_ascii=False,
                indent=2
            )

            f.flush()
            os.fsync(f.fileno())

        # Retry avec exponential backoff
        for attempt in range(max_attempts):

            try:

                os.replace(tmp, path)

                return

            except PermissionError:

                if attempt == max_attempts - 1:
                    raise

                print(
                    f"[RETRY] Fichier temporairement "
                    f"inaccessible : {path.name}"
                )

                print(
                    f"Nouvelle tentative dans "
                    f"{delay:.1f} seconde(s)"
                )

                time.sleep(delay)

                delay *= 2

    finally:

        if tmp is not None and tmp.exists():
            tmp.unlink()


def read_manifest(path):
    if not path.exists():
        return {"schema_version": SCHEMA_VERSION, "pipeline": None,
                "documents": {}}
    with path.open(encoding='utf-8') as f:
        state = json.load(f)
    if state.get('schema_version') != SCHEMA_VERSION:
        raise ValueError('Version de manifest non supportee')
    if not isinstance(state.get('documents'), dict):
        raise ValueError('Manifest invalide')
    return state


def fingerprint(metadata):
    # Inclut les permissions, meme si le contenu ne change pas.
    return hashlib.sha256(json.dumps(metadata, sort_keys=True,
                                    ensure_ascii=False).encode('utf-8')).hexdigest()


def synchronize(output_dir, pipeline, list_keys, read_metadata,
                is_valid, process):
    """Un seul writer. Une erreur de listing/stat annule le cycle."""
    output_dir = Path(output_dir)
    manifest_path = output_dir / 'manifest.json'
    chunks_path = output_dir / 'chunks.json'
    old = read_manifest(manifest_path)
    previous = old['documents']

    # Construire un snapshot complet avant toute suppression.
    keys = sorted(set(list_keys()))
    metadata = {key: read_metadata(key) for key in keys}
    new = {}

    stats = dict(added=0, updated=0, unchanged=0, deleted=0,
                 skipped=0, failed=0)

    stats['deleted'] = len(set(previous) - set(keys))

    for key in keys:
        meta = metadata[key]

        if not is_valid(meta) or meta.get('storage_key') != key:
            stats['skipped'] += 1
            print('[SKIP]', key)
            continue

        signature = fingerprint(meta)
        entry = previous.get(key)

        if (entry is not None and old['pipeline'] == pipeline
                and entry['fingerprint'] == signature):
            new[key] = entry
            stats['unchanged'] += 1
            continue

        try:
            chunks = process(key, meta)

            # Detecter un changement survenu pendant le traitement.
            if fingerprint(read_metadata(key)) != signature:
                raise RuntimeError('Document modifie pendant le traitement')

            for chunk in chunks:
                if (chunk['document_id'] != meta['document_id']
                        or chunk['owner_id'] != meta['owner_id']
                        or chunk['collection'] != meta['collection']):
                    raise ValueError('Metadonnees du chunk incoherentes')

        except Exception as exc:
            # Ne pas republier des chunks potentiellement obsoletes.
            stats['failed'] += 1
            print('[ERROR]', key, type(exc).__name__, str(exc))
            continue

        new[key] = {'fingerprint': signature, 'metadata': meta,
                    'chunks': chunks}

        action = 'updated' if entry is not None else 'added'
        stats[action] += 1
        print('[OK]', action, key)

    chunks = [c for key in sorted(new) for c in new[key]['chunks']]
    ids = [c['chunk_id'] for c in chunks]

    if len(ids) != len(set(ids)):
        raise ValueError('Identifiants de chunks dupliques')

    state = {'schema_version': SCHEMA_VERSION, 'pipeline': pipeline,
             'documents': new}

    # Le manifest est la source de verite; l'export est reconstruit
    # au prochain cycle si un arret intervient entre les deux ecritures.
    if state != old or not manifest_path.exists():
        atomic_json(manifest_path, state)

    try:
        with chunks_path.open(encoding='utf-8') as f:
            existing = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        existing = None

    if existing != chunks:
        atomic_json(chunks_path, chunks)

    print('\n===== INGESTION INCREMENTALE =====')
    print('Objets MinIO :', len(keys))

    for name, count in stats.items():
        print(name, ':', count)

    print('Total chunks :', len(chunks))

    return chunks, stats


def pipeline_signature():
    from config import (EMBEDDING_MODEL, TOKENIZER_REVISION,
                        CHUNK_MAX_TOKENS, CHUNK_OVERLAP_TOKENS,
                        CHUNK_MIN_TOKENS, MODEL_MAX_TOKENS,
                        PASSAGE_PREFIX)

    from importlib.metadata import version

    root = Path(__file__).resolve().parent

    # Inclure la revision du tokenizer pour detecter
    # tout changement de version du modele.
    h = hashlib.sha256(repr((EMBEDDING_MODEL, TOKENIZER_REVISION,
                             CHUNK_MAX_TOKENS, CHUNK_OVERLAP_TOKENS,
                             CHUNK_MIN_TOKENS, MODEL_MAX_TOKENS,
                             PASSAGE_PREFIX,
                             version('transformers'), version('tokenizers'),
                             version('pymupdf'), version('python-docx'))).encode())

    paths = [root / name for name in ('ingest.py', 'chunker.py',
             'chunk_optimizer.py', 'tokenizer_utils.py', 'incremental_ingest.py')]

    paths += sorted((root / 'extractors').glob('*.py'))

    for path in paths:
        h.update(str(path.relative_to(root)).encode())
        h.update(path.read_bytes())

    return h.hexdigest()


def sync_documents():
    from ingest import (OUTPUT_DIR, SUPPORTED_EXTENSIONS,
                        validate_metadata, process_document)

    from minio_client import list_documents, get_document_metadata

    def valid(meta):
        return (validate_metadata(meta) and
                Path(meta['filename']).suffix.lower() in SUPPORTED_EXTENSIONS)

    chunks, _ = synchronize(OUTPUT_DIR, pipeline_signature(), list_documents,
                            get_document_metadata, valid, process_document)

    return chunks


if __name__ == '__main__':
    sync_documents()
