from document_loader import PageText
from text_processor import (clean_pages, clean_text, find_repeated_lines, fix_hyphenation,
                            normalise_characters, remove_repeated_lines)


def make_page(text, page=1, source="doc.pdf"):
    return PageText(text=text, source=source, title="Doc", publisher="NREL", page=page)


def test_normalise_characters():
    text = "eﬃcient ﬁelds of­wind\x00 power\x0c"

    assert normalise_characters(text) == "efficient fields ofwind power"


def test_normalise_characters_drops_placeholder_and_symbol_font_glyphs():
    assert normalise_characters("Wind \ufffd\ufffd projects \uf03d total") == "Wind  projects  total"


def test_fix_hyphenation_joins_words_split_at_line_end():
    assert fix_hyphenation("photo-\nvoltaic cells") == "photovoltaic cells"


def test_fix_hyphenation_leaves_other_hyphens_alone():
    assert fix_hyphenation("a 10-\n20 kW range") == "a 10-\n20 kW range"
    assert fix_hyphenation("solar - wind") == "solar - wind"
    assert fix_hyphenation("on-site power") == "on-site power"
    assert fix_hyphenation("the U.S.-\nBased plant") == "the U.S.-\nBased plant"


def test_clean_text_joins_lines_and_keeps_paragraphs():
    raw = "Wind turbines have\nthree  blades and a\ttower.\n\nThe nacelle holds the gear-\nbox."

    assert clean_text(raw) == (
        "Wind turbines have three blades and a tower.\n\n"
        "The nacelle holds the gearbox."
    )


def test_clean_text_of_empty_input_is_empty():
    assert clean_text(" \n\n \t ") == ""


def pages_with_header_and_footer(count=6):
    return [f"Small Wind Electric Systems\n\nBody text of page {n}.\n\nPage {n}" for n in range(1, count + 1)]


def test_find_repeated_lines_detects_headers_and_page_numbers():
    repeated = find_repeated_lines(pages_with_header_and_footer())

    assert "small wind electric systems" in repeated
    assert "page #" in repeated
    assert "body text of page #." not in repeated  # middle line, not an edge line


def test_single_line_pages_are_never_treated_as_headers():
    pages = [f"Chapter {n} has one line of text." for n in range(1, 7)]

    assert find_repeated_lines(pages) == set()


def test_find_repeated_lines_needs_several_pages():
    assert find_repeated_lines(pages_with_header_and_footer(count=2)) == set()


def test_remove_repeated_lines_only_touches_top_and_bottom_lines():
    repeated = {"small wind electric systems"}
    text = "Small Wind Electric Systems\nOne\nTwo\nThree\nSmall Wind Electric Systems\nFour\nFive\nSix"

    result = remove_repeated_lines(text, repeated)

    # the heading in the middle of the page is real content and stays
    assert result == "One\nTwo\nThree\nSmall Wind Electric Systems\nFour\nFive\nSix"


def test_clean_pages_removes_headers_footers_and_cleans_body():
    pages = [make_page(t, page=n) for n, t in enumerate(pages_with_header_and_footer(), start=1)]

    cleaned = clean_pages(pages)

    assert [p.text for p in cleaned] == [f"Body text of page {n}." for n in range(1, 7)]
    assert [p.page for p in cleaned] == [1, 2, 3, 4, 5, 6]


def test_clean_pages_detects_headers_per_document():
    # "Shared Header" repeats in doc-a only; in doc-b it appears once and must stay.
    doc_a = [make_page(f"Shared Header\n\nA body {n}.\n\nmore a text {n}", page=n, source="a.pdf") for n in range(1, 5)]
    doc_b = [make_page("Shared Header\n\nB body.\n\nmore b text", page=1, source="b.pdf")]

    cleaned = clean_pages(doc_a + doc_b)

    assert all("Shared Header" not in p.text for p in cleaned if p.source == "a.pdf")
    assert "Shared Header" in [p.text for p in cleaned if p.source == "b.pdf"][0]


def test_clean_pages_keeps_metadata_and_drops_empty_pages():
    pages = [make_page("Real text on page one.", page=1), make_page(" \n ", page=2)]

    cleaned = clean_pages(pages)

    assert len(cleaned) == 1
    assert (cleaned[0].source, cleaned[0].title, cleaned[0].publisher, cleaned[0].page) == ("doc.pdf", "Doc", "NREL", 1)


def test_clean_pages_does_not_change_the_input():
    pages = [make_page("Line one\nline two.")]

    clean_pages(pages)

    assert pages[0].text == "Line one\nline two."
