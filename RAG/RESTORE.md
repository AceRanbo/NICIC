# Restore Guide

This guide restores the OpenRTLSet RAG system from the Git repository plus large artifact archives.

## 1. Clone Repository

```powershell
git clone -b yyh-dev http://192.168.0.188/AI4IC/ai4ic.git C:\AI4IC
cd C:\AI4IC\RAG\rag_openrtl
```

## 2. Install Dependencies

```powershell
python -m pip install -r requirements.txt
```

## 3. Restore Large Artifacts

Download the runtime archives from GitLab Package Registry:

```text
Package: openrtlset-rag / v0.1.0
URL:     http://192.168.0.188/AI4IC/ai4ic/-/packages
```

Extract the archive files so the following paths exist:

```text
C:\AI4IC\RAG\rag_openrtl\db\openrtlset.sqlite
C:\AI4IC\RAG\rag_openrtl\vectors\chroma\
C:\AI4IC\RAG\rag_openrtl\models\all-MiniLM-L6-v2\
```

Expected archive mapping:

```text
openrtlset_sqlite.zip          -> RAG/rag_openrtl/db/
openrtlset_chroma_vectors.zip  -> RAG/rag_openrtl/vectors/
all-MiniLM-L6-v2_model.zip     -> RAG/rag_openrtl/models/
```

## 4. Start API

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

## 5. Verify

Open:

```text
http://127.0.0.1:8765/health
http://127.0.0.1:8765/docs
```

PowerShell test:

```powershell
$body = @{
  query='axi fifo valid ready handshake'
  limit=3
  candidates=20
} | ConvertTo-Json

Invoke-RestMethod -Uri http://127.0.0.1:8765/search/hybrid `
  -Method Post `
  -Body $body `
  -ContentType 'application/json'
```

## Rebuild Instead of Restore

If large artifacts are not available, rebuild from the original local OpenRTLSet dataset:

```powershell
python .\scripts\02_build_sqlite.py --dataset C:\OpenRTLSet\dataset --db .\db\openrtlset.sqlite
python .\scripts\04_build_chroma.py --db .\db\openrtlset.sqlite --persist-dir .\vectors\chroma --collection openrtlset_modules_desc_all --model .\models\all-MiniLM-L6-v2 --channel description --limit 0 --batch-size 128 --reset
```



