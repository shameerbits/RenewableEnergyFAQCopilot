# Knowledge base data

| Path | Contents | In Git? |
|---|---|---|
| `source_register.csv` | One row per approved source document: ID, file, folder, topic, title, publisher, authority, URL, dates, notes | Yes |
| `raw/<topic>/*.pdf` | The original PDFs (15 files, ~61 MB) | Yes (can also be re-downloaded with `python scripts/download_sources.py`) |
| `processed/chunks.jsonl` | Cleaned, chunked text with metadata, one chunk per line (input to the embedding step) | Yes |
| `processed/ingestion_report.json` | Summary of the last ingestion run | Yes |

To add a document: put the PDF in the right `raw/<topic>/` folder, add a row to `source_register.csv` with the next `DOCnnn` ID, then run `python -m src.ingestion.ingestion_pipeline`. PDFs that are not in the register are ignored.
