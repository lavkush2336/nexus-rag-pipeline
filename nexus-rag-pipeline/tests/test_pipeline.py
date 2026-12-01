import asyncio
from types import SimpleNamespace

from backend.evaluation.evaluator import ResponseEvaluator
from backend.metrics import MetricsStore
from backend.pipeline.rag_pipeline import RagPipeline
from backend.schemas import EvaluationResult, SourceDocument


def _source():
    return SourceDocument(doc_id="d1", chunk_id="d1-1", title="Doc", content="RAG combines search and generation.")


class FakeRetriever:
    def __init__(self, sources):
        self.sources = sources
        self.queries = []

    async def retrieve(self, *, query, top_k):
        self.queries.append(query)
        return self.sources


class FakeGemini:
    def __init__(self):
        self.feedbacks = []
        self.rewrite_calls = 0

    async def generate_answer(self, *, question, sources, feedback=None):
        self.feedbacks.append(feedback)
        return "generated answer [1]"

    async def rewrite_grounded(self, *, question, answer, sources, feedback):
        self.rewrite_calls += 1
        return "rewritten answer"


class FakeEvaluator:
    """Returns the prepared results one by one (the last one is repeated)."""

    def __init__(self, results):
        self.results = list(results)
        self.calls = 0

    async def evaluate(self, *, query, answer, sources):
        result = self.results[min(self.calls, len(self.results) - 1)]
        self.calls += 1
        return result


def _build(retriever, evaluator, gemini=None, max_rounds=3):
    settings = SimpleNamespace(max_rag_rounds=max_rounds, retrieve_k=5, gemini_model="test-model")
    gemini = gemini or FakeGemini()
    metrics = MetricsStore()
    pipeline = RagPipeline(
        settings=settings,
        retriever=retriever,
        gemini=gemini,
        evaluator=evaluator,
        metrics=metrics,
    )
    return pipeline, gemini, metrics


def test_passes_on_first_round():
    retriever = FakeRetriever([_source()])
    evaluator = FakeEvaluator([EvaluationResult(verdict="pass", passed=True, confidence_score=0.9)])
    pipeline, gemini, metrics = _build(retriever, evaluator)

    response = asyncio.run(pipeline.run(query="What is RAG?"))

    assert response.answer == "generated answer [1]"
    assert response.evaluation.verdict == "pass"
    assert response.model == "test-model"
    assert len(response.trace) == 1
    assert retriever.queries == ["What is RAG?"]
    assert gemini.rewrite_calls == 0
    assert metrics.total_queries == 1
    assert metrics.passed_evaluations == 1


def test_weak_answer_triggers_refined_query_and_a_second_round():
    retriever = FakeRetriever([_source()])
    evaluator = FakeEvaluator(
        [
            EvaluationResult(verdict="partial", refined_query="what is RAG in detail", feedback="add more detail"),
            EvaluationResult(verdict="pass", passed=True, confidence_score=0.9),
        ]
    )
    pipeline, gemini, _ = _build(retriever, evaluator)

    response = asyncio.run(pipeline.run(query="What is RAG?"))

    assert retriever.queries == ["What is RAG?", "what is RAG in detail"]
    assert gemini.feedbacks == [None, "add more detail"]  # feedback is passed to the retry
    assert len(response.trace) == 2
    assert response.evaluation.verdict == "pass"


def test_no_sources_found_returns_message_and_skips_generation():
    class NoGenerationGemini(FakeGemini):
        async def generate_answer(self, **kwargs):
            raise AssertionError("generate_answer must not be called when nothing is retrieved")

    retriever = FakeRetriever([])
    # The real evaluator returns "fail" for an empty source list, without calling Gemini.
    evaluator = ResponseEvaluator(gemini=NoGenerationGemini())
    pipeline, _, metrics = _build(retriever, evaluator, gemini=NoGenerationGemini())

    response = asyncio.run(pipeline.run(query="Unknown topic"))

    assert response.answer.startswith("No indexed source content")
    assert response.evaluation.verdict == "fail"
    assert response.trace[0].retrieved == 0
    assert metrics.total_queries == 1


def test_stops_at_max_rounds_and_rewrites_the_answer():
    retriever = FakeRetriever([_source()])
    weak = EvaluationResult(verdict="partial", refined_query="try again", feedback="needs more support")
    evaluator = FakeEvaluator([weak])
    pipeline, gemini, _ = _build(retriever, evaluator, max_rounds=2)

    response = asyncio.run(pipeline.run(query="What is RAG?"))

    assert len(retriever.queries) == 2  # never more than max_rag_rounds
    assert gemini.rewrite_calls == 1
    assert response.answer == "rewritten answer"
    assert len(response.trace) == 2


def test_weak_answer_without_refined_query_stops_after_one_round():
    retriever = FakeRetriever([_source()])
    evaluator = FakeEvaluator([EvaluationResult(verdict="fail", feedback="not grounded")])
    pipeline, gemini, _ = _build(retriever, evaluator)

    response = asyncio.run(pipeline.run(query="What is RAG?"))

    assert len(retriever.queries) == 1
    assert gemini.rewrite_calls == 1
    assert response.answer == "rewritten answer"
