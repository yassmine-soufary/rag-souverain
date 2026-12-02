import os
import time
from incremental_ingest import sync_documents

CHECK_INTERVAL = int(os.getenv('INGEST_CHECK_INTERVAL', '30'))
if CHECK_INTERVAL <= 0:
    raise ValueError('Intervalle invalide')


def watch_documents():
    print('Surveillance incrementale de MinIO demarree...')
    try:
        while True:
            try:
                sync_documents()
            except Exception as exc:
                print('[RETRY]', type(exc).__name__, str(exc))
            time.sleep(CHECK_INTERVAL)
    except KeyboardInterrupt:
        print('Surveillance arretee.')


if __name__ == '__main__':
    watch_documents()
