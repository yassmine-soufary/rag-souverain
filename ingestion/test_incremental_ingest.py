import json
from pathlib import Path
from tempfile import TemporaryDirectory
from incremental_ingest import synchronize


def run_tests():
    objects = {}
    calls = []
    failures = set()

    def add(key, etag='v1', owner='user1'):
        objects[key] = dict(document_id=key, storage_key=key, etag=etag,
                            owner_id=owner, collection='private-' + owner)

    def read(key):
        return objects[key].copy()

    def process(key, meta):
        calls.append(key)
        if key in failures:
            raise RuntimeError('Erreur simulee')
        return [dict(chunk_id=key + '-chunk', document_id=key,
                     owner_id=meta['owner_id'], collection=meta['collection'],
                     text=meta['etag'])]

    with TemporaryDirectory() as directory:
        path = Path(directory)
        def sync(pipeline='v1', listing=lambda: list(objects)):
            return synchronize(path, pipeline, listing, read,
                               lambda m: bool(m.get('owner_id')), process)

        add('a'); add('b')
        chunks, stats = sync()
        assert stats['added'] == 2 and len(chunks) == 2
        print('[OK] Premiere ingestion')
        calls.clear()
        assert sync()[1]['unchanged'] == 2 and not calls
        print('[OK] Aucun retraitement apres redemarrage logique')
        add('c')
        assert sync()[1]['added'] == 1 and calls == ['c']
        print('[OK] Ajout incremental')
        calls.clear(); add('a', 'v2')
        chunks, stats = sync()
        assert stats['updated'] == 1 and calls == ['a']
        assert next(c for c in chunks if c['document_id']=='a')['text']=='v2'
        print('[OK] Modification du contenu')
        calls.clear(); add('a', 'v2', 'admin')
        chunks, stats = sync()
        assert calls == ['a'] and next(c for c in chunks if c['document_id']=='a')['owner_id']=='admin'
        print('[OK] Modification des permissions sans changement ETag')
        del objects['b']; calls.clear()
        chunks, stats = sync()
        assert stats['deleted'] == 1 and len(chunks) == 2 and not calls
        print('[OK] Suppression')
        add('legacy', owner='')
        assert sync()[1]['skipped'] == 1
        print('[OK] Document sans proprietaire ignore')
        add('a', 'v3'); failures.add('a')
        chunks, stats = sync()
        assert stats['failed'] == 1 and all(c['document_id']!='a' for c in chunks)
        failures.clear()
        assert sync()[1]['added'] == 1
        print('[OK] Erreur et nouvelle tentative sans anciens chunks')
        calls.clear()
        assert sync('v2')[1]['updated'] == 2 and len(calls) == 2
        print('[OK] Changement de configuration')
        (path/'chunks.json').unlink(); calls.clear()
        sync('v2')
        assert (path/'chunks.json').exists() and not calls
        print('[OK] Reconstruction export depuis manifest')
        before = (path/'chunks.json').read_bytes()
        def broken_listing():
            raise ConnectionError('MinIO indisponible')
        try:
            sync('v2', broken_listing)
            raise AssertionError('Erreur attendue')
        except ConnectionError:
            pass
        assert (path/'chunks.json').read_bytes() == before
        print('[OK] Panne listing sans suppression accidentelle')
    print('\nTous les tests simules sont passes.')


if __name__ == '__main__':
    run_tests()
