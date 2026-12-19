"""Re-embed every chunk with the configured EMBEDDING_PROVIDER, without re-parsing filings.

Run with `uv run python -m ingest.reembed --provider gemini` from `backend/`.
Resumable: each chunk records the model it was embedded with, and only chunks
embedded with a different model are processed. Set EMBEDDING_PROVIDER in .env to
the same provider once it finishes, so queries use matching vectors.
"""

from __future__ import annotations

import argparse
import sys
import time

from sqlalchemy import select, update

from app.config import settings
from app.database.documents import count_chunks_with_other_embeddings, embedding_model_expr
from app.database.models import DocumentChunk
from app.database.session import get_session
from ingest.embeddings import embed_texts

_PAGE = 64


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["hash", "openai", "gemini"])
    args = parser.parse_args()
    if args.provider:
        settings.embedding_provider = args.provider
    target = settings.embedding_model_name

    remaining = count_chunks_with_other_embeddings(target)
    print(f"Re-embedding {remaining} chunk(s) with {target}", flush=True)
    done, started = 0, time.perf_counter()
    while True:
        with get_session() as session:
            rows = session.execute(
                select(DocumentChunk.id, DocumentChunk.text, DocumentChunk.chunk_metadata)
                .where(embedding_model_expr() != target)
                .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
                .limit(_PAGE)
            ).all()
        if not rows:
            break
        vectors = embed_texts([row.text for row in rows])
        with get_session() as session:
            for row, vector in zip(rows, vectors, strict=True):
                session.execute(
                    update(DocumentChunk)
                    .where(DocumentChunk.id == row.id)
                    .values(
                        embedding=vector,
                        chunk_metadata={**(row.chunk_metadata or {}), "embedding_model": target},
                    )
                )
            session.commit()
        done += len(rows)
        rate = done / (time.perf_counter() - started)
        print(f"  {done}/{remaining}  ({rate:.1f} chunks/s)", flush=True)
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
