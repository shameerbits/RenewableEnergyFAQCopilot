import json

import pytest

from src.ingestion import ingestion_pipeline
from src.ingestion.ingestion_pipeline import run_pipeline
from tests.helpers import numbered_words

EXPECTED_FIELDS = {"chunk_id", "document_id", "topic", "source_file", "title", "publisher",
                   "page_number", "page_end", "chunk_index", "word_count", "text"}

BODY = ("A wind turbine converts the kinetic energy of moving air into elec-\n"
        "tricity. The wind turns the rotor blades, which drive a generator inside the nacelle. ")


@pytest.fixture
def project(tmp_path, make_pdf, make_register):
    """data/ with two registered PDFs in topic folders and one unregistered PDF."""
    data = tmp_path / "data"
    raw = data / "raw"
    make_pdf(raw / "wind" / "wind-basics.pdf", [BODY * 4 + f"Extra detail for page {n}." for n in range(1, 6)],
             header="Wind Energy Basics", footer="Page")
    make_pdf(raw / "solar" / "solar-basics.pdf", [numbered_words(1, 200)])
    make_pdf(raw / "solar" / "unlisted.pdf", ["This document is not approved."])
    make_register(data / "source_register.csv", [("DOC001", "solar-basics.pdf", "solar", "solar"),
                                                 ("DOC002", "wind-basics.pdf", "wind", "wind")])
    return data


def run(project, **kwargs):
    output = project / "processed" / "chunks.jsonl"
    chunks, report = run_pipeline(project / "raw", project / "source_register.csv", output, **kwargs)
    records = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    return chunks, report, records


def test_pipeline_writes_one_json_object_per_chunk(project):
    chunks, _, records = run(project)

    assert len(records) == len(chunks) > 0
    assert all(set(r) == EXPECTED_FIELDS for r in records)
    assert {r["document_id"] for r in records} == {"DOC001", "DOC002"}
    assert len({r["chunk_id"] for r in records}) == len(records)


def test_pipeline_ignores_unregistered_pdfs(project):
    _, report, records = run(project)

    assert all(r["source_file"] != "unlisted.pdf" for r in records)
    assert report["documents_skipped"] == {"unlisted.pdf": "not in the source register"}


def test_pipeline_cleans_the_text(project):
    _, _, records = run(project)

    text = " ".join(r["text"] for r in records if r["document_id"] == "DOC002")
    assert "electricity" in text and "elec-" not in text
    assert "Wind Energy Basics" not in text  # repeated header removed
    assert "Page 3" not in text  # repeated footer removed


def test_pipeline_settings_are_configurable_and_reported(project):
    small, report_small, _ = run(project, chunk_size=50, overlap=10)
    default, report_default, _ = run(project)

    assert len(small) > len(default)
    assert report_small["settings"] == {"chunk_size_words": 50, "overlap_words": 10}
    assert report_default["chunks_per_topic"].keys() == {"solar", "wind"}


def test_pipeline_writes_a_run_report(project):
    run(project)

    report = json.loads((project / "processed" / "ingestion_report.json").read_text(encoding="utf-8"))
    assert report["documents_loaded"] == 2 and report["chunks_written"] > 0


def test_pipeline_output_is_repeatable(project):
    first = run(project)[2]
    second = run(project)[2]

    assert first == second


def test_main_runs_from_the_command_line(project, capsys):
    code = ingestion_pipeline.main(["--raw-dir", str(project / "raw"),
                                    "--register", str(project / "source_register.csv"),
                                    "--output", str(project / "processed" / "chunks.jsonl"),
                                    "--chunk-size", "80", "--overlap", "20"])

    out = capsys.readouterr().out
    assert code == 0
    assert "Chunk size / overlap: 80 / 20 words" in out and "Documents loaded:     2" in out


def test_main_returns_error_code_on_bad_input(project, tmp_path, caplog):
    (tmp_path / "raw").mkdir()
    assert ingestion_pipeline.main(["--raw-dir", str(tmp_path / "raw"),
                                    "--register", str(tmp_path / "missing.csv")]) == 1
    assert ingestion_pipeline.main(["--raw-dir", str(project / "raw"),
                                    "--register", str(project / "source_register.csv"),
                                    "--output", str(tmp_path / "out.jsonl"),
                                    "--chunk-size", "10", "--overlap", "10"]) == 1
    assert "overlap (10) must be smaller than chunk_size (10)" in caplog.text
