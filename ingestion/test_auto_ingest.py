
import sys
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

import auto_ingest


class TestAutoIngest(unittest.TestCase):

    def setUp(self):

        self.manager = MagicMock()

        self.manager.synchronize.return_value = {
            "pending": 0,
            "failed": 0
        }

    def run_watcher(
        self,
        enabled=True,
        token="test-token",
        cycles=1,
        ingestion_results=None,
        sync_results=None,
        monotonic_results=None
    ):

        fake_ingest = SimpleNamespace(
            OUTPUT_DIR=Path("test-output")
        )

        with (
            patch.object(
                auto_ingest,
                "RAG_SYNC_ENABLED",
                enabled
            ),
            patch.object(
                auto_ingest,
                "RAG_INTERNAL_TOKEN",
                token
            ),
            patch.object(
                auto_ingest,
                "RAG_RECONCILE_INTERVAL",
                300
            ),
            patch.object(
                auto_ingest,
                "sync_documents"
            ) as ingestion,
            patch.object(
                auto_ingest,
                "SyncManager",
                return_value=self.manager
            ) as manager_class,
            patch.object(
                auto_ingest,
                "RagClient"
            ),
            patch.object(
                auto_ingest.time,
                "sleep",
                side_effect=(
                    [None] * (cycles - 1)
                    + [KeyboardInterrupt()]
                )
            ),
            patch.object(
                auto_ingest.time,
                "monotonic",
                return_value=0,
                side_effect=monotonic_results
            ),
            patch.dict(
                sys.modules,
                {"ingest": fake_ingest}
            )
        ):

            if ingestion_results is not None:
                ingestion.side_effect = ingestion_results

            if sync_results is not None:
                self.manager.synchronize.side_effect = (
                    sync_results
                )

            auto_ingest.watch_documents()

            return ingestion, manager_class

    def test_sync_disabled(self):

        ingestion, manager_class = self.run_watcher(
            enabled=False
        )

        ingestion.assert_called_once()
        manager_class.assert_not_called()

    def test_sync_enabled(self):

        ingestion, manager_class = self.run_watcher()

        ingestion.assert_called_once()
        manager_class.assert_called_once()

        self.manager.synchronize.assert_called_once_with(
            reconcile=True
        )

    def test_missing_token(self):

        with self.assertRaises(ValueError):

            self.run_watcher(token="")

    def test_ingestion_failure(self):

        self.run_watcher(
            ingestion_results=[
                ConnectionError("MinIO indisponible")
            ]
        )

        self.manager.synchronize.assert_not_called()

    def test_rag_failure_does_not_stop_ingestion(self):

        ingestion, _ = self.run_watcher(
            cycles=2,
            sync_results=[
                ConnectionError("RAG indisponible"),
                {"pending": 0, "failed": 0}
            ]
        )

        self.assertEqual(ingestion.call_count, 2)

        self.assertEqual(
            self.manager.synchronize.call_count,
            2
        )

    def test_reconciliation_at_startup(self):

        self.run_watcher(cycles=2)

        calls = self.manager.synchronize.call_args_list

        self.assertTrue(
            calls[0].kwargs["reconcile"]
        )

        self.assertFalse(
            calls[1].kwargs["reconcile"]
        )

    def test_pending_operations_retry(self):

        self.run_watcher(
            cycles=2,
            sync_results=[
                {"pending": 1, "failed": 1},
                {"pending": 0, "failed": 0}
            ]
        )

        calls = self.manager.synchronize.call_args_list

        self.assertEqual(len(calls), 2)

        self.assertTrue(
            calls[0].kwargs["reconcile"]
        )

        self.assertTrue(
            calls[1].kwargs["reconcile"]
        )

    def test_ingestion_recovery(self):

        ingestion, _ = self.run_watcher(
            cycles=2,
            ingestion_results=[
                ConnectionError("MinIO indisponible"),
                []
            ]
        )

        self.assertEqual(ingestion.call_count, 2)

        self.manager.synchronize.assert_called_once_with(
            reconcile=True
        )

    def test_periodic_reconciliation(self):

        self.run_watcher(
            cycles=4,
            monotonic_results=[
                0, 0,
                150,
                299,
                300, 300
            ]
        )

        calls = self.manager.synchronize.call_args_list

        self.assertEqual(
            [call.kwargs["reconcile"] for call in calls],
            [True, False, False, True]
        )

    def test_periodic_reconciliation_failure(self):

        self.run_watcher(
            cycles=3,
            monotonic_results=[
                0, 0,
                300,
                330, 330
            ],
            sync_results=[
                {"pending": 0, "failed": 0},
                ConnectionError("RAG indisponible"),
                {"pending": 0, "failed": 0}
            ]
        )

        calls = self.manager.synchronize.call_args_list

        self.assertEqual(
            [call.kwargs["reconcile"] for call in calls],
            [True, True, True]
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
