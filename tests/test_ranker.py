from backend.retrieval.ranker import rank_context
from backend.schemas import SourceDocument


def _doc(chunk_id, content, score=0.0, title="Doc"):
    return SourceDocument(doc_id="d1", chunk_id=chunk_id, title=title, content=content, score=score)


def test_chunk_with_more_query_words_ranks_first():
    docs = [
        _doc("c1", "cooking pasta recipes at home"),
        _doc("c2", "fastapi python tutorial guide"),
    ]
    ranked = rank_context("python fastapi tutorial", docs, limit=5)

    assert [d.chunk_id for d in ranked] == ["c2", "c1"]
    assert ranked[0].score == 1.0  # all 3 query words found, search score was 0


def test_limit_is_respected():
    docs = [_doc(f"c{i}", "python python") for i in range(5)]
    assert len(rank_context("python", docs, limit=2)) == 2


def test_search_score_is_added_to_word_overlap_score():
    docs = [
        _doc("low", "python fastapi tutorial", score=0.0),
        _doc("high", "unrelated text", score=2.0),
    ]
    ranked = rank_context("python fastapi tutorial", docs, limit=5)
    assert ranked[0].chunk_id == "high"


def test_original_documents_are_not_changed():
    docs = [_doc("c1", "python", score=0.5)]
    rank_context("python", docs, limit=5)
    assert docs[0].score == 0.5
