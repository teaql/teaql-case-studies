"""Produce three revisions, or read their history from a fresh Python process."""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from E import E
from filing_service import (add_source, create_filing, revise_filing, revision_history,
                            trusted_context)
from history_store import HistoryStore


async def demonstrate(database, history, *, initialize=False, filing_id=1):
    store = HistoryStore(history)
    if initialize:
        fixtures = json.loads((Path(__file__).parent / "fixtures.json").read_text())
        for revision, fixture in enumerate(fixtures, 1):
            context = trusted_context(database, store, fixture["actor"])
            if revision == 1:
                await context.ensure_schema()
            source = await add_source(context, key=fixture["key"], text=fixture["text"],
                                      supersedes=fixture["supersedes"])
            source_id = E.source_document(source).id().eval()
            if revision == 1:
                row = await create_filing(context, source_id, fixture["revenue_minor"])
                filing_id = E.financial_filing(row).id().eval()
            else:
                await revise_filing(context, filing_id, source_id, fixture["revenue_minor"],
                                    fixture["note"], revision - 1)
    reader = trusted_context(database, store, "auditor-casey")
    records = await revision_history(reader, store, filing_id)
    last = records[-1]["snapshot"]
    lineage = store.source_lineage(1, last["source"]["source_key"])
    return {"filing_id": filing_id, "revisions": [
        {"revision": r["snapshot"]["revision_number"],
         "revenue_minor": r["snapshot"]["revenue_minor"],
         "currency": r["snapshot"]["currency_code"], "actor": r["actor"],
         "reason": r["snapshot"]["revision_note"],
         "source_key": r["snapshot"]["source"]["source_key"],
         "source_sha256": r["snapshot"]["source"]["content_sha256"]}
        for r in records], "source_lineage": [s["source_key"] for s in lineage]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--initialize", action="store_true")
    parser.add_argument("--filing-id", type=int, default=1)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(demonstrate(args.database, args.history,
          initialize=args.initialize, filing_id=args.filing_id)), sort_keys=True))
