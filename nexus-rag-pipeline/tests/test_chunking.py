from backend.ingestion.documents import _decode_text, chunk_text


def test_empty_and_whitespace_text_gives_no_chunks():
    assert chunk_text("", chunk_size=1000, overlap=100) == []
    assert chunk_text("   \n\n  \n", chunk_size=1000, overlap=100) == []


def test_short_text_is_one_chunk():
    assert chunk_text("Hello world", chunk_size=1000, overlap=100) == ["Hello world"]


def test_small_paragraphs_are_merged_into_one_chunk():
    text = "First paragraph.\n\nSecond paragraph."
    chunks = chunk_text(text, chunk_size=1000, overlap=100)
    assert chunks == ["First paragraph.\n\nSecond paragraph."]


def test_windows_line_endings_are_normalised():
    chunks = chunk_text("line one\r\nline two", chunk_size=1000, overlap=100)
    assert chunks == ["line one\nline two"]


def test_paragraphs_that_do_not_fit_together_are_split_into_separate_chunks():
    paragraphs = ["p%d " % i + "x" * 600 for i in range(5)]
    chunks = chunk_text("\n\n".join(paragraphs), chunk_size=1000, overlap=100)
    assert len(chunks) == 5
    assert all(len(chunk) <= 1000 for chunk in chunks)


def test_long_paragraph_is_split_with_overlap():
    text = "".join(chr(97 + i % 26) for i in range(3500))  # one long paragraph
    chunks = chunk_text(text, chunk_size=1000, overlap=200)

    assert len(chunks) == 5
    assert all(len(chunk) <= 1000 for chunk in chunks)
    # The end of each chunk is repeated at the start of the next one.
    assert chunks[0][-200:] == chunks[1][:200]


def test_decode_text_reads_utf8():
    assert _decode_text("héllo".encode("utf-8")) == "héllo"


def test_decode_text_falls_back_to_latin1():
    # b"caf\xe9s" is not valid UTF-8, and has an odd length so it is not UTF-16.
    assert _decode_text(b"caf\xe9s") == "cafés"
