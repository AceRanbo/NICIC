# Manifest

## Source Files

```text
RAG/rag_openrtl/
  README.md
  NEXT_STEPS.md
  requirements.txt
  scripts/
    01_inspect_dataset.py
    02_build_sqlite.py
    03_query_sqlite.py
    04_build_chroma.py
    05_hybrid_search.py
    06_rag_api.py
    07_export_knowledge.py
    07_prepare_delivery.ps1
    start_rag_api.ps1
  reports/
    inventory.json
```

## Generated Runtime Artifacts

These are intentionally excluded from normal Git commits:

```text
RAG/rag_openrtl/db/openrtlset.sqlite
RAG/rag_openrtl/vectors/chroma/
RAG/rag_openrtl/models/all-MiniLM-L6-v2/
```

## Database Summary

```text
Rows: 131,309
SQLite DB: RAG/rag_openrtl/db/openrtlset.sqlite
Vector DB: RAG/rag_openrtl/vectors/chroma
Embedding model: RAG/rag_openrtl/models/all-MiniLM-L6-v2
Default vector collection: openrtlset_modules_desc_all
Code-head collection: openrtlset_modules_code_head_10k
```

## API Summary

Default local URL:

```text
http://127.0.0.1:8765
```

Useful endpoints:

```text
GET  /health
POST /search/hybrid
POST /module
POST /rag/context
```


