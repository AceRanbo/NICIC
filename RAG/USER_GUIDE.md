# OpenRTLSet RAG User Guide

## 1. What This Delivery Provides

This delivery provides a local OpenRTLSet retrieval system. After restoring the
runtime artifacts, users can search RTL module records by keyword, semantic
meaning, or hybrid retrieval, and generate prompt-ready RAG context for later
use with a local or cloud LLM.

## 2. Required Files

Git repository files:

```text
RAG/rag_openrtl/
```

Package Registry artifacts:

```text
openrtlset_sqlite.zip
openrtlset_chroma_vectors.zip
all-MiniLM-L6-v2_model.zip
final_artifact_manifest.json
```

Artifact package:

```text
openrtlset-rag / v0.1.0
```

GitLab package page:

```text
http://192.168.0.188/AI4IC/ai4ic/-/packages
```

## 3. Restore Runtime Artifacts

Restore archives into the project directory so the final layout is:

```text
C:\AI4IC\RAG\rag_openrtl\db\openrtlset.sqlite
C:\AI4IC\RAG\rag_openrtl\vectors\chroma
C:\AI4IC\RAG\rag_openrtl\models\all-MiniLM-L6-v2
```

The exact download method depends on GitLab permissions. After downloading the
three zip files from Package Registry, extract them under:

```text
C:\AI4IC\RAG\rag_openrtl
```

## 4. Install Python Dependencies

From PowerShell:

```powershell
cd C:\AI4IC\RAG\rag_openrtl
python -m pip install -r requirements.txt
```

Recommended Python version: Python 3.10 or 3.11.

## 5. Start the Local API

Foreground startup:

```powershell
cd C:\AI4IC\RAG\rag_openrtl
python .\scripts\06_rag_api.py `
  --db .\db\openrtlset.sqlite `
  --persist-dir .\vectors\chroma `
  --collection openrtlset_modules_desc_all `
  --model .\models\all-MiniLM-L6-v2 `
  --host 127.0.0.1 `
  --port 8765
```

Background startup:

```powershell
cd C:\AI4IC\RAG\rag_openrtl
.\scripts\start_rag_api.ps1
```

The browser URL is:

```text
http://127.0.0.1:8765/health
```

If `/health` cannot be opened, confirm that the API process is running and that
the runtime artifacts were restored to the expected paths.

## 6. Health Check

PowerShell:

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8765/health -Method Get
```

Expected high-level result:

```text
status: ok
modules: 131309
default_collection: openrtlset_modules_desc_all
default_collection_count: 131309
```

## 7. Keyword Search

```powershell
$body = @{
  query='axi fifo'
  limit=5
  candidates=20
} | ConvertTo-Json

Invoke-RestMethod -Uri http://127.0.0.1:8765/search/keyword `
  -Method Post -Body $body -ContentType 'application/json'
```

Use keyword search when exact terms matter, for example signal names, module
names, or license names.

## 8. Vector Search

```powershell
$body = @{
  query='fifo with valid ready handshake'
  limit=5
  candidates=20
  collection='openrtlset_modules_desc_all'
} | ConvertTo-Json

Invoke-RestMethod -Uri http://127.0.0.1:8765/search/vector `
  -Method Post -Body $body -ContentType 'application/json'
```

Use vector search when the query is expressed as design intent.

## 9. Hybrid Search

```powershell
$body = @{
  query='axi fifo valid ready handshake'
  limit=5
  candidates=30
} | ConvertTo-Json

Invoke-RestMethod -Uri http://127.0.0.1:8765/search/hybrid `
  -Method Post -Body $body -ContentType 'application/json'
```

Hybrid search is the recommended default for normal use.

## 10. Fetch a Module Record

```powershell
$body = @{ sample_index=777777615857 } | ConvertTo-Json

Invoke-RestMethod -Uri http://127.0.0.1:8765/module `
  -Method Post -Body $body -ContentType 'application/json'
```

The response includes module metadata, I/O header, code fields, description,
repository URL, and license name.

## 11. Build RAG Context

```powershell
$body = @{
  query='fifo with read and write pointers'
  collection='openrtlset_modules_code_head_10k'
  limit=2
  candidates=20
  include_code=$true
  max_code_chars=1200
  max_description_chars=800
} | ConvertTo-Json

Invoke-RestMethod -Uri http://127.0.0.1:8765/rag/context `
  -Method Post -Body $body -ContentType 'application/json'
```

Use `/rag/context` when the next step is to call an LLM. The returned
`prompt_context` can be inserted into a prompt, while the structured `evidence`
field can be used for citations and filtering.

## 12. Collection Selection

Recommended default:

```text
openrtlset_modules_desc_all
```

Use this for most semantic searches because it covers all 131,309 records.

Development code search:

```text
openrtlset_modules_code_head_10k
```

Use this for code-oriented experiments. It only covers the first 10,000 rows.

## 13. Troubleshooting

Problem: `http://127.0.0.1:8765/health` cannot open.

Checks:

- Confirm the API was started and did not exit.
- Confirm `openrtlset.sqlite` exists under `db`.
- Confirm Chroma files exist under `vectors\chroma`.
- Confirm the embedding model exists under `models\all-MiniLM-L6-v2`.
- Confirm the port is not already occupied.

Problem: Chroma collection not found.

Checks:

- Use `/health` to list available collections.
- Start the API with a collection that exists.

Problem: Search is slow.

Checks:

- First request may load the embedding model.
- CPU embedding is slower than GPU embedding.
- Reduce `candidates` or use keyword search for exact queries.

Problem: Other machines cannot access the API.

Checks:

- The service binds to `127.0.0.1` by default.
- Start with `--host 0.0.0.0` only on a trusted network.
- Configure Windows firewall rules if remote access is required.
