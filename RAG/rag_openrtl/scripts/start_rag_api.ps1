Set-Location "C:\AI4IC\RAG\rag_openrtl"
python .\scripts\06_rag_api.py `
  --db .\db\openrtlset.sqlite `
  --persist-dir .\vectors\chroma `
  --collection openrtlset_modules_desc_all `
  --model .\models\all-MiniLM-L6-v2 `
  --host 127.0.0.1 `
  --port 8765 `
  *> .\reports\rag_api.combined.log


