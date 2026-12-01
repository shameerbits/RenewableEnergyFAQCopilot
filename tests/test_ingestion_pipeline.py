import json

import pytest

import ingestion_pipeline
from ingestion_pipeline import run_pipeline

BODY = (
    "A wind turbine converts the kinetic energy of moving air into elec-\n"
    "tricity. The wind turns the rotor blades, which drive a generator "
    "inside the nacelle. "
)


@pytest.fixture
def project(tmp_path, make_pdf, make_register):
    """A small data folder with two registered PDFs and one unregistered PDF."""
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    pages = [BODY * 4 + f"Extra detail for page {n}." for n in range(1, 6)]
    make_pdf(raw / "wind-basics.pdf", pages, header="Wind Energy Basics", footer="Page")
    make_pdf(raw / "solar-basics.pdf", ["Solar cells made of silicon convert sunlight directly into electricity."] * 2)
    make_pdf(raw / "unlisted.pdf", ["This document is not approved."])
    make_register(tmp_path / "data" / "source_register.csv", ["wind-basics.pdf", "solar-basics.pdf"])
    return tmp_path / "data"


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def test_pipeline_writes_chunks_jsonl_with_the_expected_fields(project):
    output = project / "processed" / "chunks.jsonl"

    chunks = run_pipeline(project / "raw", project / "source_register.csv", output)

    records = read_jsonl(output)
    assert len(records) == len(chunks) > 0
    assert set(records[0]) == {"chunk_id", "source", "title", "publisher", "page", "chunk_index", "text"}
    assert {r["source"] for r in records} == {"wind-basics.pdf", "solar-basics.pdf"}
    assert len({r["chunk_id"] for r in records}) == len(records)


def test_pipeline_ignores_unregistered_pdfs(project):
    output = project / "processed" / "chunks.jsonl"

    run_pipeline(project / "raw", project / "source_register.csv", output)

    assert all(r["source"] != "unlisted.pdf" for r in read_jsonl(output))


def test_pipeline_cleans_the_text(project):
    output = project / "processed" / "chunks.jsonl"

    run_pipeline(project / "raw", project / "source_register.csv", output)

    wind = [r for r in read_jsonl(output) if r["source"] == "wind-basics.pdf"]
    text = " ".join(r["text"] for r in wind)
    assert "electricity" in text and "elec-" not in text  # hyphenation repaired
    assert "Wind Energy Basics" not in text  # repeated page header removed
    assert "Page 3" not in text  # repeated page footer removed
    assert all("\n" not in r["text"].replace("\n\n", "") for r in wind)  # no hard line breaks left


def test_pipeline_keeps_metadata_from_the_register(project):
    output = project / "processed" / "chunks.jsonl"

    run_pipeline(project / "raw", project / "source_register.csv", output)

    first = read_jsonl(output)[0]
    assert first["title"] == "Title of " + first["source"]
    assert first["publisher"] == "NREL"
    assert first["page"] >= 1 and first["chunk_index"] >= 1


def test_pipeline_output_is_repeatable(project):
    first_output = project / "processed" / "first.jsonl"
    second_output = project / "processed" / "second.jsonl"

    run_pipeline(project / "raw", project / "source_register.csv", first_output)
    run_pipeline(project / "raw", project / "source_register.csv", second_output)

    assert first_output.read_bytes() == second_output.read_bytes()


def test_pipeline_prints_a_summary(project, capsys):
    run_pipeline(project / "raw", project / "source_register.csv", project / "processed" / "chunks.jsonl")

    summary = capsys.readouterr().out
    assert "PDFs found:       3" in summary
    assert "Files processed:  2" in summary
    assert "Files skipped:    1" in summary


def test_pipeline_without_chunks_does_not_overwrite_the_output(tmp_path, make_register, caplog):
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    make_register(tmp_path / "data" / "source_register.csv", [])
    output = tmp_path / "data" / "processed" / "chunks.jsonl"
    output.parent.mkdir()
    output.write_text("previous run\n", encoding="utf-8")

    chunks = run_pipeline(raw, tmp_path / "data" / "source_register.csv", output)

    assert chunks == []
    assert output.read_text(encoding="utf-8") == "previous run\n"
    assert "No chunks were created" in caplog.text


def test_main_returns_error_code_when_the_register_is_missing(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    monkeypatch.setattr(ingestion_pipeline, "RAW_DIR", raw)
    monkeypatch.setattr(ingestion_pipeline, "REGISTER_PATH", tmp_path / "missing.csv")
    monkeypatch.setattr(ingestion_pipeline, "OUTPUT_PATH", tmp_path / "out.jsonl")

    assert ingestion_pipeline.main() == 1
