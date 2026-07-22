# OpenRTLSet RAG API Reference

Default base URL:

```text
http://127.0.0.1:8765
```

Implementation:

```text
RAG/rag_openrtl/scripts/06_rag_api.py
```

## GET /health

Returns service status, database path, row count, vector store path, available
collections, and embedding model path.

Example:

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8765/health -Method Get
```

Important response fields:

```json
{
  "status": "ok",
  "modules": 131309,
  "default_collection": "openrtlset_modules_desc_all",
  "default_collection_count": 131309,
  "collections": {
    "openrtlset_modules_desc_all": 131309,
    "openrtlset_modules_code_head_10k": 10000
  }
}
```

## POST /search/keyword

Runs SQLite FTS5 keyword search.

Request body:

```json
{
  "query": "axi fifo",
  "limit": 5,
  "candidates": 20,
  "license_allow": null,
  "license_deny": null
}
```

Field notes:

- `query`: required non-empty string.
- `limit`: returned result count, 1 to 50.
- `candidates`: internal candidate count, 1 to 200.
- `license_allow`: optional exact license allow list.
- `license_deny`: optional exact license deny list.

Response shape:

```json
{
  "results": [
    {
      "sample_index": 123,
      "module_name": "example_module",
      "lic_name": "MIT",
      "repo_url": "https://example/repo",
      "snippet": "...",
      "source": "fts"
    }
  ]
}
```

## POST /search/vector

Runs semantic vector search through Chroma.

Request body:

```json
{
  "query": "fifo with valid ready handshake",
  "limit": 5,
  "candidates": 20,
  "collection": "openrtlset_modules_desc_all",
  "license_allow": null,
  "license_deny": null
}
```

Field notes:

- `collection` is optional. When omitted, the API default collection is used.
- Use `openrtlset_modules_desc_all` for complete description search.
- Use `openrtlset_modules_code_head_10k` only for code-channel experiments.

Response shape:

```json
{
  "results": [
    {
      "sample_index": 123,
      "module_name": "example_module",
      "lic_name": "MIT",
      "repo_url": "https://example/repo",
      "channel": "description",
      "vector_id": "123",
      "distance": 0.31,
      "snippet": "...",
      "source": "vector",
      "collection": "openrtlset_modules_desc_all"
    }
  ]
}
```

## POST /search/hybrid

Runs keyword search and vector search, then merges candidates with rank-based
scoring.

Request body:

```json
{
  "query": "axi fifo valid ready handshake",
  "limit": 5,
  "candidates": 30,
  "collection": "openrtlset_modules_desc_all"
}
```

Response shape:

```json
{
  "results": [
    {
      "sample_index": 123,
      "module_name": "example_module",
      "lic_name": "MIT",
      "repo_url": "https://example/repo",
      "snippet": "...",
      "source": "vector",
      "collection": "openrtlset_modules_desc_all",
      "sources": ["fts", "vector"],
      "score": 0.032
    }
  ]
}
```

Hybrid search is the recommended default retrieval endpoint.

## POST /module

Fetches the complete SQLite module record by `sample_index`.

Request body:

```json
{
  "sample_index": 777777615857
}
```

Response shape:

```json
{
  "sample_index": 777777615857,
  "module_name": "example_module",
  "ioheader": "module example(...);",
  "verilog_code": "...",
  "full_code": "...",
  "llm_response": "...",
  "repo_url": "https://example/repo",
  "lic_name": "MIT",
  "children_index_json": "[]",
  "code_len": 2048,
  "desc_len": 512
}
```

Returns HTTP 404 if `sample_index` is not found.

## POST /rag/context

Runs hybrid retrieval, fetches full module records, and returns structured
evidence plus a prompt-ready text block.

Request body:

```json
{
  "query": "fifo with read and write pointers",
  "collection": "openrtlset_modules_code_head_10k",
  "limit": 2,
  "candidates": 20,
  "include_code": true,
  "max_code_chars": 1200,
  "max_description_chars": 800
}
```

Field notes:

- `include_code`: include or omit code excerpts.
- `max_code_chars`: code excerpt limit, 0 to 12000.
- `max_description_chars`: description excerpt limit, 0 to 12000.

Response shape:

```json
{
  "query": "fifo with read and write pointers",
  "collection": "openrtlset_modules_code_head_10k",
  "evidence": [
    {
      "rank": 1,
      "sample_index": 123,
      "module_name": "example_module",
      "license": "MIT",
      "repo_url": "https://example/repo",
      "retrieval_score": 0.031,
      "retrieval_sources": ["fts", "vector"],
      "ioheader": "module example(...);",
      "description": "...",
      "code_excerpt": "..."
    }
  ],
  "prompt_context": "Use the following retrieved OpenRTLSet evidence..."
}
```

Use this endpoint as the input boundary for future local or cloud LLM calls.
