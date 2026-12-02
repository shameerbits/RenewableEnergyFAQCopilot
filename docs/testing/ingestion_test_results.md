# Document Ingestion: Test Results and Evidence (Tasks 3.1 and 3.2)

Owner: Pallavi | Branch: `feature/document-ingestion` | Run date: 01-Dec-2026

## 1. What was delivered

| Deliverable | Location |
|---|---|
| 15 validated source PDFs (committed) | `data/raw/<topic>/` |
| Source register | [data/source_register.csv](../../data/source_register.csv) |
| Download script (re-downloads `data/raw/` from the register if needed) | [scripts/download_sources.py](../../scripts/download_sources.py) |
| Document loader | [src/ingestion/document_loader.py](../../src/ingestion/document_loader.py) |
| Text processor | [src/ingestion/text_processor.py](../../src/ingestion/text_processor.py) |
| Chunker | [src/ingestion/chunker.py](../../src/ingestion/chunker.py) |
| Pipeline | [src/ingestion/ingestion_pipeline.py](../../src/ingestion/ingestion_pipeline.py) |
| Processed output (input for embeddings) | `data/processed/chunks.jsonl`, `data/processed/ingestion_report.json` |
| Tests | `tests/test_ing_cases.py` (ING-01..07), plus unit tests per module |
| Raw evidence | [evidence/](evidence/) |

## 2. How to reproduce

```
pip install -r requirements.txt
python scripts/download_sources.py           # optional: the PDFs are in Git; this re-downloads missing ones
python -m src.ingestion.ingestion_pipeline   # writes data/processed/chunks.jsonl
python -m pytest -v                          # runs all tests
```

Chunk settings can be changed for experiments: `python -m src.ingestion.ingestion_pipeline --chunk-size 200 --overlap 40`.

## 3. Source collection (Task 3.1)

15 documents from government agencies, international energy organisations and national laboratories. Every document is listed in the source register with its document ID, title, publisher, authority type, URL, publication date and collection date. Each was checked after download: valid PDF, text extractable (no OCR needed), title and date confirmed from the document itself.

| Topic (brief) | Documents |
|---|---|
| Solar energy | DOC001 (U.S. DOE), DOC002 (IRENA) |
| Solar installation / rooftop | DOC003 (SECI), DOC004 (MNRE) |
| Solar costs | DOC005 (IRENA) |
| Solar maintenance, lifespan, degradation | DOC006 (NLR, formerly NREL), DOC007 (IEA PVPS) |
| Grid and net metering | DOC008 (U.S. EPA); also DOC003, DOC004 |
| Solar batteries | DOC009 (IRENA), DOC010 (Queensland Government) |
| Wind energy | DOC011 (IRENA), DOC012 (U.S. DOE) |
| Renewable energy basics (solar, wind, hydro, bioenergy, geothermal, ocean) | DOC013 (IPCC) |
| Environmental impact | DOC014 (NREL); also DOC013 |
| Energy efficiency | DOC015 (U.S. DOE) |

Notes on source choice:

- NREL's document server (now `nlr.gov`, after the lab was renamed National Laboratory of the Rockies) rejects automated downloads, so NREL reports were taken from DOE's OSTI repository, which hosts the same files.
- `pmsuryaghar.gov.in` could not be reached; the MNRE consumer FAQ was taken from the copy published by a state distribution company (JBVNL).
- Dated content is flagged in the register's `notes` column (SECI 2015 subsidy figures, IRENA 2017 storage costs).

## 4. Test results (Task 3.2, Part C)

Environment: Windows 10, Python 3.10.0, PyMuPDF 1.28.2, pytest 9.1.1. Full output: [evidence/ing_test_cases_output.txt](evidence/ing_test_cases_output.txt).

| Test ID | Test | Expected result | Actual result | Status |
|---|---|---|---|---|
| ING-01 | Process a valid PDF | Text extracted successfully | Page 1 text extracted exactly: "Solar photovoltaic systems convert sunlight directly into electricity." | PASS |
| ING-02 | Process a multi-page PDF | Text extracted with page tracking | 3-page PDF returns pages 1, 2, 3 with the correct text on each, plus `document_id` and `topic` from the register | PASS |
| ING-03 | PDF with excessive whitespace | Text cleaned correctly | Repeated spaces, tabs and blank lines collapsed; paragraphs kept; "gear-\nbox" joined to "gearbox". Checked on a string and on a generated PDF | PASS |
| ING-04 | Process a long document | Multiple chunks generated | 1,200-word, 4-page PDF gives 10 chunks (150 words, overlap 30); IDs `DOC007_CHUNK_001`...; first chunk starts on page 1, last ends on page 4 | PASS |
| ING-05 | Verify chunk overlap | Adjacent chunks contain intended overlap | For 150/30, 500/100 and 50/0: last N words of each chunk equal the first N words of the next, no more than N are shared, and no word is lost | PASS |
| ING-06 | Process an unreadable PDF | Graceful error handling | Corrupted PDF and password-protected PDF are skipped with a logged reason; the valid PDF in the same run is still processed | PASS |
| ING-07 | Process empty PDF / text | Appropriate validation or error handling | PDF with blank pages and a 0-byte file are skipped as "no extractable text" / "cannot open"; no chunks means the previous `chunks.jsonl` is not overwritten; empty text gives no chunks | PASS |

Full suite: 55 tests, 55 passed ([evidence/full_test_suite_output.txt](evidence/full_test_suite_output.txt)). It also covers register validation, header/footer removal, list and heading preservation, NFKC character normalisation, chunk metadata, invalid chunk settings and the command-line entry point.

## 5. Run on the real documents

Output: [evidence/pipeline_run_output.txt](evidence/pipeline_run_output.txt), sample records: [evidence/sample_chunks.json](evidence/sample_chunks.json).

- 15 of 15 documents loaded, 0 skipped, 787 pages with text, **2,759 chunks**.
- Chunks per document: DOC001 32, DOC002 244, DOC003 21, DOC004 28, DOC005 43, DOC006 149, DOC007 11, DOC008 131, DOC009 437, DOC010 67, DOC011 258, DOC012 8, DOC013 1,183, DOC014 10, DOC015 137.
- Each line of `chunks.jsonl` has: `chunk_id`, `document_id`, `topic`, `source_file`, `title`, `publisher`, `page_number`, `page_end`, `chunk_index`, `word_count`, `text`.

## 6. Decisions and deviations from the brief

| Item | Brief | Implemented | Reason |
|---|---|---|---|
| Chunk size / overlap | 500 / 100 words | 150 / 30 words, configurable | The design's embedding model (all-MiniLM-L6-v2) reads only 256 word pieces (~180-200 words). 500-word chunks would be cut to their first ~200 words when embedded. Agreed before implementation |
| Code location | `src/ingestion/` | `src/ingestion/` | The earlier root-level files were moved here and extended; the old copies and committed `__pycache__` were removed |
| Raw PDFs in Git | Team decision | Committed in `data/raw/<topic>/` (15 files, ~61 MB; largest 19.4 MB) | Team chose to keep the originals in the repository as evidence; `scripts/download_sources.py` can still re-download them |
| Chunking across pages | Not specified | Chunks follow the document text across page breaks; `page_number` is the start page and `page_end` the end page | Avoids tiny fragments at page ends; citations still have a page |
| Extra folders | solar, wind, batteries, basics, efficiency | Same five folders; costs, maintenance and net-metering documents sit in `solar/` with their own `topic` value | Keeps the brief's folder layout while topic metadata stays precise |

## 7. Known limitations (for retrieval testing)

1. **IPCC report dominates the index.** DOC013 produces 1,183 of 2,759 chunks (43%). If it crowds out consumer-level answers during retrieval testing, keep only its Summary for Policymakers pages or add a topic filter.
2. **Contents pages** become low-value chunks (e.g. `DOC004_CHUNK_003` is the FAQ's contents list).
3. **Data tables** (mainly DOC006, the PV Lifetime report) give 86 number-heavy chunks with under 60% letters.
4. **Lost "fi"/"fl" glyphs** in DOC012: the PDF itself drops them ("benefts", "certifed"), so they cannot be recovered by cleaning.
5. **Some chunks may exceed 256 word pieces**: 74 chunks are over 1,200 characters (numbers and references tokenise into many pieces). Worth checking with the real tokenizer when embeddings are built.
6. **Dated figures**: SECI FAQ (2015) subsidies and IRENA (2017) storage costs; flagged in the register.

## 8. Evidence still to add by hand

- Screenshots of the terminal while running the three commands in Section 2. The text output of those same runs is already saved in [evidence/](evidence/).
- Git commit IDs: see `git log --oneline feature/document-ingestion`.
