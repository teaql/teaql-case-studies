"""Native generated-API scenarios and explicitly labelled subscriber controls."""
from __future__ import annotations

from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from E import E
from teaql.runtime.graph_session import GraphCommittedError

from filing_service import (add_source, capture_snapshot, create_filing, load_filing,
                            load_source, revise_filing, revision_history, trusted_context)
from history_store import HistoryError, HistoryStore, canonical


FIXTURES = json.loads((Path(__file__).parent / "fixtures.json").read_text())


class RecordingSubscriber:
    """Test spy: events arrive only from the real runtime's on_safe_event call."""
    def __init__(self, store):
        self.store, self.events, self.fail = store, [], False

    def on_safe_event(self, context, event):
        self.events.append(event)
        if self.fail and event.entity == "FinancialFiling":
            raise HistoryError("INJECTED_SUBSCRIBER_FAILURE")
        self.store.on_safe_event(context, event)


class FilingHistoryExample(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix="teaql-filing-tests-")
        self.addCleanup(self.scratch.cleanup)
        self.database = Path(self.scratch.name) / "live.sqlite"
        self.history = Path(self.scratch.name) / "history.sqlite"
        self.store = HistoryStore(self.history)
        self.subscriber = RecordingSubscriber(self.store)
        self.context = trusted_context(self.database, self.subscriber)
        await self.context.ensure_schema()
        source = await self.source(0)
        filing = await create_filing(self.context, E.source_document(source).id().eval())
        self.filing_id = E.financial_filing(filing).id().eval()

    async def source(self, index):
        fixture = FIXTURES[index]
        return await add_source(self.context, key=fixture["key"], text=fixture["text"],
                                supersedes=fixture["supersedes"])

    async def advance(self, index):
        fixture = FIXTURES[index]
        source = await self.source(index)
        context = trusted_context(self.database, self.subscriber, fixture["actor"])
        return await revise_filing(context, self.filing_id, E.source_document(source).id().eval(),
                                   fixture["revenue_minor"], fixture["note"], index)

    def live_row(self):
        # Independent read-only oracle; it never writes the generated business tables.
        with closing(sqlite3.connect(f"file:{self.database}?mode=ro", uri=True)) as db:
            return db.execute("SELECT revenue_minor, revision_number, version FROM financial_filing_data WHERE id=?",
                              (self.filing_id,)).fetchone()

    def filing_events(self):
        return [e for e in self.subscriber.events if e.entity == "FinancialFiling"]

    async def test_three_revisions_preserve_values_actors_reasons_and_source_chain(self):
        await self.advance(1)
        await self.advance(2)
        rows = await revision_history(self.context, self.store, self.filing_id)
        self.assertEqual([r["snapshot"]["revenue_minor"] for r in rows], [12500000, 12000000, 12150000])
        self.assertEqual([r["actor"] for r in rows], ["analyst-alex", "reviewer-blair", "analyst-alex"])
        self.assertEqual(rows[1]["snapshot"]["revision_note"], "Correct revenue classification")
        self.assertIn("Correct revenue classification", [t["comment"] for t in rows[1]["audit_trace"]])
        lineage = self.store.source_lineage(1, "annual-amendment-2")
        self.assertEqual([s["source_key"] for s in lineage], [f["key"] for f in FIXTURES])
        self.assertEqual([s["source_text"] for s in lineage], [f["text"] for f in FIXTURES])
        self.assertEqual(self.live_row(), (12150000, 3, 3))

    async def test_fresh_process_reads_the_persisted_history(self):
        await self.advance(1)
        await self.advance(2)
        result = subprocess.run([sys.executable, str(Path(__file__).parent / "demo.py"),
            "--database", str(self.database), "--history", str(self.history),
            "--filing-id", str(self.filing_id)], text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(len(data["revisions"]), 3)
        self.assertEqual(data["source_lineage"], [f["key"] for f in FIXTURES])

    async def test_rollback_emits_no_committed_revision(self):
        before, events = self.live_row(), len(self.filing_events())
        with self.assertRaisesRegex(RuntimeError, "INJECTED_ROLLBACK"):
            await revise_filing(self.context, self.filing_id, 1, 12000000,
                                "Rollback this revision", 1, fail_before_commit=True)
        self.assertEqual(self.live_row(), before)
        self.assertEqual(len(self.filing_events()), events)
        self.assertEqual(len(await revision_history(self.context, self.store, self.filing_id)), 1)

    async def test_replaying_the_same_real_event_is_idempotent(self):
        await self.advance(1)
        event = self.filing_events()[-1]
        self.store.on_safe_event(self.context, event)
        self.store.on_safe_event(self.context, event)
        self.assertEqual(len(await revision_history(self.context, self.store, self.filing_id)), 2)

    async def test_stale_entity_is_rejected_by_native_optimistic_locking(self):
        stale = await load_filing(self.context, self.filing_id)
        await self.advance(1)
        stale.update_revenue_minor(9900000)
        stale.update_revision_number(2)
        stale.update_revision_note("Attempt a stale overwrite")
        capture_snapshot(stale, await load_source(self.context, 1))
        with self.assertRaisesRegex(RuntimeError, "authoritative persisted state") as failure:
            await stale.audit_as("Attempt a stale overwrite").save(self.context)
        self.assertNotIsInstance(failure.exception, GraphCommittedError)
        self.assertEqual(self.live_row(), (12000000, 2, 2))
        self.assertEqual(len(self.filing_events()), 2)

    async def test_wrong_workspace_cannot_read_filing_or_history(self):
        other = trusted_context(self.database, self.subscriber, "other-auditor", workspace_id=2)
        with self.assertRaises(PermissionError):
            await revision_history(other, self.store, self.filing_id)
        self.assertEqual(self.live_row(), (12500000, 1, 1))

    async def test_subscriber_failure_is_after_commit_and_exposes_capture_gap(self):
        self.subscriber.fail = True
        with self.assertRaises(GraphCommittedError):
            await revise_filing(self.context, self.filing_id, 1, 12000000,
                                "Committed while history storage is unavailable", 1)
        self.assertEqual(self.live_row(), (12000000, 2, 2))
        with self.assertRaisesRegex(HistoryError, "CAPTURE_GAP"):
            await revision_history(self.context, self.store, self.filing_id)

    async def test_generated_write_without_snapshot_is_detected_as_a_gap(self):
        row = await load_filing(self.context, self.filing_id)
        row.update_revenue_minor(12000000)
        with self.assertRaises(GraphCommittedError):
            await row.audit_as("Controlled bypass of the revision application service").save(self.context)
        self.assertEqual(self.live_row(), (12000000, 1, 2))
        with self.assertRaisesRegex(HistoryError, "CAPTURE_GAP"):
            await revision_history(self.context, self.store, self.filing_id)

    async def test_subscriber_control_rejects_conflicting_replay(self):
        event = replace(self.filing_events()[0], actor="different-actor")
        with self.assertRaisesRegex(HistoryError, "CONFLICTING_REVISION_REPLAY"):
            self.store.on_safe_event(self.context, event)
        self.assertEqual(len(await revision_history(self.context, self.store, self.filing_id)), 1)

    async def test_subscriber_controls_reject_masked_or_truncated_fields(self):
        event = self.filing_events()[0]
        for flags in ({"masked": True}, {"truncated": True}):
            altered = replace(event, fields=(replace(event.fields[0], **flags), *event.fields[1:]))
            with self.assertRaisesRegex(HistoryError, "INCOMPLETE_SAFE_EVENT"):
                self.store.on_safe_event(self.context, altered)

    async def test_missing_revision_is_not_silently_skipped(self):
        await self.advance(1)
        await self.advance(2)
        other = HistoryStore(Path(self.scratch.name) / "replay.sqlite")
        for event in self.subscriber.events:
            if event.entity == "SourceDocument":
                other.on_safe_event(self.context, event)
        other.on_safe_event(self.context, self.filing_events()[0])
        with self.assertRaisesRegex(HistoryError, "REVISION_GAP"):
            other.on_safe_event(self.context, self.filing_events()[2])

    async def test_historical_snapshot_corruption_is_detected(self):
        with closing(sqlite3.connect(self.history)) as db, db:
            row = json.loads(db.execute("SELECT record_json FROM filing_revision").fetchone()[0])
            row["snapshot"]["revenue_minor"] = 1
            db.execute("UPDATE filing_revision SET record_json=?", (canonical(row),))
        with self.assertRaisesRegex(HistoryError, "HISTORY_INTEGRITY_FAILURE"):
            await revision_history(self.context, self.store, self.filing_id)

    async def test_source_content_corruption_is_detected(self):
        with closing(sqlite3.connect(self.history)) as db, db:
            body = json.loads(db.execute("SELECT body_json FROM source_record").fetchone()[0])
            body["source_text"] = "Altered synthetic source"
            db.execute("UPDATE source_record SET body_json=?", (canonical(body),))
        with self.assertRaisesRegex(HistoryError, "SOURCE_DIGEST_MISMATCH"):
            self.store.source_lineage(1, FIXTURES[0]["key"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
