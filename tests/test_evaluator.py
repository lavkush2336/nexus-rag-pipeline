import asyncio

from backend.evaluation.evaluator import ResponseEvaluator
from backend.schemas import EvaluationResult, SourceDocument


def _source():
    return SourceDocument(doc_id="d1", chunk_id="d1-1", title="Doc", content="RAG combines search and generation.")


class FakeGemini:
    """Stands in for GeminiService. No network calls."""

    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = 0

    async def evaluate_response(self, *, question, answer, sources):
        self.calls += 1
        if self.error:
            raise self.error
        return self.result


def test_no_sources_fails_without_calling_gemini():
    gemini = FakeGemini()
    evaluator = ResponseEvaluator(gemini=gemini)

    result = asyncio.run(evaluator.evaluate(query="What is RAG?", answer="Anything", sources=[]))

    assert result.verdict == "fail"
    assert result.confidence_score == 0
    assert gemini.calls == 0


def test_gemini_result_is_returned_as_is():
    expected = EvaluationResult(verdict="pass", passed=True, confidence_score=0.9)
    evaluator = ResponseEvaluator(gemini=FakeGemini(result=expected))

    result = asyncio.run(evaluator.evaluate(query="q", answer="a [1]", sources=[_source()]))

    assert result.verdict == "pass"
    assert result.confidence_score == 0.9


def test_fallback_when_gemini_fails_and_answer_has_citation():
    evaluator = ResponseEvaluator(gemini=FakeGemini(error=RuntimeError("API down")))

    result = asyncio.run(evaluator.evaluate(query="q", answer="RAG uses search [1].", sources=[_source()]))

    assert result.verdict == "partial"
    assert result.passed is False
    assert result.confidence_score == 0.55


def test_fallback_when_gemini_fails_and_answer_has_no_citation():
    evaluator = ResponseEvaluator(gemini=FakeGemini(error=RuntimeError("API down")))

    result = asyncio.run(evaluator.evaluate(query="q", answer="RAG uses search.", sources=[_source()]))

    assert result.verdict == "partial"
    assert result.confidence_score == 0.35
