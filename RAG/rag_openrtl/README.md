# OpenRTLSet Local Database

This workspace builds a local searchable database from `C:\OpenRTLSet`.

The first milestone is a reproducible SQLite + FTS5 index over OpenRTLSet module-level records. The current workspace also includes a Chroma vector index over all module descriptions and a local HTTP search API.

## Data Source

Expected local dataset:

```text
C:\OpenRTLSet\
  dataset\
    data-00000-of-00003.arrow
    data-00001-of-00003.arrow
    data-00002-of-00003.arrow
    dataset_info.json
    state.json
```

## Setup

```powershell
cd C:\AI4IC\RAG\rag_openrtl
python -m pip install -r requirements.txt
```

Embedding model used for local vector search:

```text
C:\AI4IC\RAG\rag_openrtl\models\all-MiniLM-L6-v2
```

## Inspect

```powershell
python .\scripts\01_inspect_dataset.py --dataset C:\OpenRTLSet\dataset --out .\reports\inventory.json
```

## Build SQLite

```powershell
python .\scripts\02_build_sqlite.py --dataset C:\OpenRTLSet\dataset --db .\db\openrtlset.sqlite
```

## Query

```powershell
python .\scripts\03_query_sqlite.py --db .\db\openrtlset.sqlite --query "axi fifo" --limit 5
```

## Build Chroma Vector Index

Development index, first 10k rows:

```powershell
python .\scripts\04_build_chroma.py `
  --db .\db\openrtlset.sqlite `
  --persist-dir .\vectors\chroma `
  --collection openrtlset_modules_10k `
  --model C:\AI4IC\RAG\rag_openrtl\models\all-MiniLM-L6-v2 `
  --channel description `
  --limit 10000 `
  --batch-size 128 `
  --reset
```

Full description index:

```powershell
python .\scripts\04_build_chroma.py `
  --db .\db\openrtlset.sqlite `
  --persist-dir .\vectors\chroma `
  --collection openrtlset_modules_desc_all `
  --model C:\AI4IC\RAG\rag_openrtl\models\all-MiniLM-L6-v2 `
  --channel description `
  --limit 0 `
  --batch-size 128 `
  --reset
```

## Hybrid Search

```powershell
python .\scripts\05_hybrid_search.py `
  --db .\db\openrtlset.sqlite `
  --persist-dir .\vectors\chroma `
  --collection openrtlset_modules_desc_all `
  --model C:\AI4IC\RAG\rag_openrtl\models\all-MiniLM-L6-v2 `
  --query "axi fifo with handshake valid ready signals" `
  --limit 5 `
  --candidates 20
```

Code-head vector search, first 10k rows:

```powershell
python .\scripts\05_hybrid_search.py `
  --db .\db\openrtlset.sqlite `
  --persist-dir .\vectors\chroma `
  --collection openrtlset_modules_code_head_10k `
  --model C:\AI4IC\RAG\rag_openrtl\models\all-MiniLM-L6-v2 `
  --query "always posedge fifo valid ready pointer" `
  --limit 5 `
  --candidates 20
```

## Serve Local API

Start the OpenRTLSet RAG API:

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

If you want a hidden background process on this machine:

```powershell
Start-Process -FilePath python -ArgumentList @(
  '.\scripts\06_rag_api.py',
  '--db','.\db\openrtlset.sqlite',
  '--persist-dir','.\vectors\chroma',
  '--collection','openrtlset_modules_desc_all',
  '--model','.\models\all-MiniLM-L6-v2',
  '--host','127.0.0.1',
  '--port','8765'
) -WorkingDirectory 'C:\AI4IC\RAG\rag_openrtl' -WindowStyle Hidden `
  -RedirectStandardOutput 'C:\AI4IC\RAG\rag_openrtl\reports\rag_api.out.log' `
  -RedirectStandardError 'C:\AI4IC\RAG\rag_openrtl\reports\rag_api.err.log'
```

Health check:

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8765/health -Method Get
```

Hybrid search:

```powershell
$body = @{ query='axi fifo valid ready handshake'; limit=3; candidates=20 } | ConvertTo-Json
Invoke-RestMethod -Uri http://127.0.0.1:8765/search/hybrid `
  -Method Post -Body $body -ContentType 'application/json'
```

Fetch a complete module record:

```powershell
$body = @{ sample_index=777777615857 } | ConvertTo-Json
Invoke-RestMethod -Uri http://127.0.0.1:8765/module `
  -Method Post -Body $body -ContentType 'application/json'
```

Build prompt-ready RAG context:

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

## Current Schema

`modules` stores one OpenRTLSet sample per row:

- `sample_index`
- `module_name`
- `ioheader`
- `verilog_code`
- `full_code`
- `llm_response`
- `repo_url`
- `lic_name`
- `children_index_json`
- `code_len`
- `desc_len`

`modules_fts` is an FTS5 index over module name, code, description, repo URL, and license.

## Current Indexes

- SQLite database: `db/openrtlset.sqlite`
- Chroma MVP collection: `openrtlset_modules_mvp`, first 1k description vectors
- Chroma development collection: `openrtlset_modules_10k`, first 10k description vectors
- Chroma full description collection: `openrtlset_modules_desc_all`, all 131,309 description vectors
- Chroma code-head development collection: `openrtlset_modules_code_head_10k`, first 10k code-head vectors, `max_code_chars=2000`
- Local API: `http://127.0.0.1:8765`

## Optional Full Code-Head Index

CPU indexing is slow for code. The 10k code-head index took about 6.5 minutes without CUDA. Full 131k code-head indexing is expected to take roughly 1.5-2 hours with `max_code_chars=2000`.

```powershell
python .\scripts\04_build_chroma.py `
  --db .\db\openrtlset.sqlite `
  --persist-dir .\vectors\chroma `
  --collection openrtlset_modules_code_head_all `
  --model .\models\all-MiniLM-L6-v2 `
  --channel code `
  --limit 0 `
  --batch-size 128 `
  --max-code-chars 2000 `
  --reset
```


