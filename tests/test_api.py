"""API tests. Gemini and Elasticsearch are replaced with fakes (monkeypatch),
so no real keys or network are needed."""
from fastapi.testclient import TestClient

import backend.main as main
from backend.schemas import (
    EvaluationResult,
    IndexedDocument,
    QueryResponse,
    SourceDocument,
)

client = TestClient(main.app)


def _fake_query_response() -> QueryResponse:
    source = SourceDocument(doc_id="d1", chunk_id="d1-1", title="Doc", content="RAG text", score=0.9)
    return QueryResponse(
        answer="test answer",
        sources=[source],
        evaluation=EvaluationResult(verdict="pass", passed=True, confidence_score=0.9),
        latency_ms=5,
        model="test-model",
    )


# ---------- status, health, UI ----------

def test_service_status():
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["api_docs"] == "/docs"


def test_app_shell_serves_the_ui():
    response = client.get("/app")
    assert response.status_code == 200
    assert "html" in response.headers["content-type"]


def test_health_is_unhealthy_when_no_services_are_configured():
    response = client.get("/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unhealthy"
    assert body["checks"]["elasticsearch_reachable"] is False


def test_health_is_ok_when_both_services_are_up(monkeypatch):
    async def fake_ping():
        return True

    monkeypatch.setattr(main.elasticsearch_service, "ping", fake_ping)
    monkeypatch.setattr(type(main.gemini_service), "configured", property(lambda self: True))
    monkeypatch.setattr(type(main.elasticsearch_service), "configured", property(lambda self: True))

    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# ---------- /query ----------

def test_query_rejects_invalid_input():
    assert client.post("/query", json={}).status_code == 422
    assert client.post("/query", json={"query": ""}).status_code == 422
    assert client.post("/query", json={"query": "ok", "top_k": 0}).status_code == 422
    assert client.post("/query", json={"query": "ok", "top_k": 21}).status_code == 422


def test_query_returns_the_pipeline_result(monkeypatch):
    seen = {}

    async def fake_run(*, query, top_k=None):
        seen["query"] = query
        seen["top_k"] = top_k
        return _fake_query_response()

    monkeypatch.setattr(main.pipeline, "run", fake_run)

    response = client.post("/query", json={"query": "What is RAG?", "top_k": 3})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "test answer"
    assert body["evaluation"]["verdict"] == "pass"
    assert body["model"] == "test-model"
    assert seen == {"query": "What is RAG?", "top_k": 3}


def test_query_failure_returns_500_and_is_counted(monkeypatch):
    async def fake_run(*, query, top_k=None):
        raise RuntimeError("boom")

    monkeypatch.setattr(main.pipeline, "run", fake_run)
    errors_before = main.metrics.total_errors

    response = client.post("/query", json={"query": "What is RAG?"})

    assert response.status_code == 500
    assert response.json()["detail"] == "boom"
    assert main.metrics.total_errors == errors_before + 1


# ---------- /evaluate ----------

def test_evaluate_rejects_empty_answer():
    response = client.post("/evaluate", json={"query": "q", "answer": ""})
    assert response.status_code == 422


def test_evaluate_returns_evaluation(monkeypatch):
    async def fake_evaluate(*, query, answer, sources):
        return EvaluationResult(verdict="pass", passed=True, confidence_score=0.8)

    monkeypatch.setattr(main.evaluator, "evaluate", fake_evaluate)

    response = client.post("/evaluate", json={"query": "q", "answer": "a"})

    assert response.status_code == 200
    assert response.json()["verdict"] == "pass"
    assert response.json()["confidence_score"] == 0.8


# ---------- /metrics ----------

def test_metrics_endpoint_has_counters_and_runtime_info():
    response = client.get("/metrics")
    assert response.status_code == 200
    body = response.json()
    assert "total_queries" in body
    assert "pass_rate" in body
    assert "model" in body["runtime"]
    assert "indexed_chunks" not in body  # Elasticsearch is not configured in tests


# ---------- /documents ----------

def test_list_documents(monkeypatch):
    async def fake_list_documents(**kwargs):
        return [IndexedDocument(doc_id="d1", title="Notes", chunks=3)]

    monkeypatch.setattr(main.elasticsearch_service, "list_documents", fake_list_documents)

    response = client.get("/documents")

    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    assert body["documents"][0]["title"] == "Notes"


def test_upload_document(monkeypatch):
    async def fake_index_upload(**kwargs):
        return "doc123", "notes", 3

    monkeypatch.setattr(main, "index_upload", fake_index_upload)

    response = client.post("/documents", files={"file": ("notes.txt", b"hello world", "text/plain")})

    assert response.status_code == 200
    body = response.json()
    assert body["doc_id"] == "doc123"
    assert body["title"] == "notes"
    assert body["chunks_indexed"] == 3


def test_upload_failure_returns_500(monkeypatch):
    async def fake_index_upload(**kwargs):
        raise ValueError("Uploaded document did not contain indexable text.")

    monkeypatch.setattr(main, "index_upload", fake_index_upload)

    response = client.post("/documents", files={"file": ("empty.txt", b"", "text/plain")})

    assert response.status_code == 500
    assert "indexable text" in response.json()["detail"]
