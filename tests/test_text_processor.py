from src.ingestion.text_processor import (clean_pages, clean_text, find_repeated_lines, fix_hyphenation,
                                          normalise_characters, remove_artifacts, remove_repeated_lines)
from tests.helpers import make_page


def test_normalise_characters():
    assert normalise_characters("eﬃcient ﬁelds of­wind\x00 power\x0c") == "efficient fields ofwind power"
    assert normalise_characters("Wind �� projects  total") == "Wind  projects  total"


def test_fix_hyphenation_joins_only_words_split_at_line_end():
    assert fix_hyphenation("photo-\nvoltaic cells") == "photovoltaic cells"
    assert fix_hyphenation("a 10-\n20 kW range") == "a 10-\n20 kW range"
    assert fix_hyphenation("on-site power") == "on-site power"


def test_maths_letters_and_subscripts_become_plain_text():
    assert normalise_characters("𝑃𝐴 = 𝐸 × CO₂") == "PA = E × CO2"


def test_text_rules_are_removed_but_single_dashes_stay():
    assert remove_artifacts("Table 1\n–––––––\nRows") == "Table 1\n \nRows"
    assert remove_artifacts("1–2 GW -- ok") == "1–2 GW -- ok"


def test_dot_leaders_from_contents_pages_are_removed():
    assert remove_artifacts("1.1 What is rooftop PV? ............ 3") == "1.1 What is rooftop PV? 3"
    assert remove_artifacts("Efficiency is 20.5% (approx.)") == "Efficiency is 20.5% (approx.)"


def test_headings_and_paragraphs_are_kept_separate():
    raw = "Battery Types\n\nLithium-ion batteries are\ncommon in homes.\n\nLead-acid batteries are\ncheaper."

    assert clean_text(raw) == ("Battery Types\n\nLithium-ion batteries are common in homes.\n\n"
                               "Lead-acid batteries are cheaper.")


def test_list_items_keep_their_own_line():
    raw = ("A rooftop system has:\n• solar panels that are\nmounted on the roof\n• an inverter\n"
           "1. a net meter\n2) cables")

    assert clean_text(raw) == ("A rooftop system has:\n• solar panels that are mounted on the roof\n"
                               "• an inverter\n1. a net meter\n2) cables")


def test_technical_content_is_not_removed():
    raw = "Degradation of -0.5%/yr at 25°C; 1 kW needs ~10 m² (MNRE)."

    # NFKC writes the superscript as a plain digit; every value and unit is kept
    assert clean_text(raw) == "Degradation of -0.5%/yr at 25°C; 1 kW needs ~10 m2 (MNRE)."


def pages_with_header_and_footer(count=6):
    return [f"Small Wind Electric Systems\n\nBody text of page {n}.\n\nPage {n}" for n in range(1, count + 1)]


def test_find_repeated_lines_detects_headers_and_page_numbers():
    repeated = find_repeated_lines(pages_with_header_and_footer())

    assert {"small wind electric systems", "page #"} <= repeated
    assert "body text of page #." not in repeated


def test_short_documents_and_single_line_pages_have_no_headers():
    assert find_repeated_lines(pages_with_header_and_footer(count=2)) == set()
    assert find_repeated_lines([f"Chapter {n} has one line." for n in range(1, 7)]) == set()


def test_remove_repeated_lines_only_touches_top_and_bottom_lines():
    text = "Small Wind Electric Systems\nOne\nTwo\nThree\nSmall Wind Electric Systems\nFour\nFive\nSix"

    result = remove_repeated_lines(text, {"small wind electric systems"})

    assert result == "One\nTwo\nThree\nSmall Wind Electric Systems\nFour\nFive\nSix"


def test_clean_pages_removes_headers_per_document_and_keeps_metadata():
    doc_a = [make_page(t, page_number=n, document_id="DOC001")
             for n, t in enumerate(pages_with_header_and_footer(), start=1)]
    doc_b = [make_page("Small Wind Electric Systems\n\nB body.\n\nmore b", document_id="DOC002")]

    cleaned = clean_pages(doc_a + doc_b)

    assert [p.text for p in cleaned if p.document_id == "DOC001"] == [f"Body text of page {n}." for n in range(1, 7)]
    assert "Small Wind Electric Systems" in [p.text for p in cleaned if p.document_id == "DOC002"][0]
    assert cleaned[0].page_number == 1 and cleaned[0].topic == "solar"


def test_clean_pages_does_not_change_the_input():
    pages = [make_page("Line one\nline two.")]

    clean_pages(pages)

    assert pages[0].text == "Line one\nline two."
