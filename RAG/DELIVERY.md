# OpenRTLSet RAG System Delivery

GitLab target:

```text
Project page: http://192.168.0.188/AI4IC/ai4ic/-/tree/yyh-dev?ref_type=heads
Repository:   http://192.168.0.188/AI4IC/ai4ic.git
Branch:       yyh-dev
```

## Delivery Strategy

Use a split delivery:

1. Commit source code, scripts, and documentation to Git.
2. Upload generated large artifacts as GitLab Release assets, Generic Packages, or manually managed archive files.

Do not commit the generated SQLite database, Chroma vector store, or embedding model files directly to normal Git history.

## Repository Contents

Commit these files/directories:

```text
RAG/rag_openrtl/README.md
RAG/rag_openrtl/NEXT_STEPS.md
RAG/rag_openrtl/requirements.txt
RAG/rag_openrtl/scripts/
RAG/rag_openrtl/reports/inventory.json
.gitignore
DELIVERY.md
MANIFEST.md
RESTORE.md
DEVELOPMENT.md
USER_GUIDE.md
API_REFERENCE.md
DELIVERY_REPORT.md
```

The detailed handover documents are:

- `DEVELOPMENT.md`: development background, architecture, data model, retrieval
  design, limitations, and next engineering work.
- `USER_GUIDE.md`: restore, setup, startup, query examples, and troubleshooting.
- `API_REFERENCE.md`: endpoint definitions and request/response examples.
- `DELIVERY_REPORT.md`: completed work, delivered assets, acceptance checklist,
  and follow-up plan.

## Large Artifacts

Package and upload these archive files outside normal Git:

```text
delivery_artifacts/openrtlset_sqlite.zip
delivery_artifacts/openrtlset_chroma_vectors.zip
delivery_artifacts/all-MiniLM-L6-v2_model.zip
```

These artifacts restore:

```text
RAG/rag_openrtl/db/openrtlset.sqlite
RAG/rag_openrtl/vectors/chroma/
RAG/rag_openrtl/models/all-MiniLM-L6-v2/
```

Uploaded package:

```text
GitLab Package Registry: http://192.168.0.188/AI4IC/ai4ic/-/packages
Package: openrtlset-rag / v0.1.0
```

## Current Implemented Capabilities

- SQLite metadata database for 131,309 OpenRTLSet module records.
- SQLite FTS5 keyword search.
- Chroma semantic vector search.
- Full description vector collection: `openrtlset_modules_desc_all`.
- Code-head development vector collection: `openrtlset_modules_code_head_10k`.
- FastAPI local service with:
  - `GET /health`
  - `POST /search/keyword`
  - `POST /search/vector`
  - `POST /search/hybrid`
  - `POST /module`
  - `POST /rag/context`

## Notes

- The original OpenRTLSet dataset is not included in this delivery.
- OpenRTLSet entries include mixed licenses; downstream code generation must preserve license awareness.
- The current machine does not expose CUDA to PyTorch, so embedding generation has been CPU-bound.



