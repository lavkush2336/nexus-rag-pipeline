from backend.metrics import MetricsStore


def _record(store, verdict="pass", latency_ms=100):
    store.record_query(
        query="what is rag?",
        latency_ms=latency_ms,
        retrieval_ms=10,
        generation_ms=70,
        evaluation_ms=20,
        verdict=verdict,
        confidence_score=0.9,
        source_count=3,
    )


def test_empty_snapshot_has_zero_values_and_no_division_error():
    snapshot = MetricsStore().snapshot()
    assert snapshot["total_queries"] == 0
    assert snapshot["pass_rate"] == 0
    assert snapshot["average_latency_ms"] == 0
    assert snapshot["recent_queries"] == []


def test_pass_rate_and_average_latency():
    store = MetricsStore()
    _record(store, verdict="pass", latency_ms=100)
    _record(store, verdict="fail", latency_ms=300)

    snapshot = store.snapshot()
    assert snapshot["total_queries"] == 2
    assert snapshot["pass_rate"] == 0.5
    assert snapshot["average_latency_ms"] == 200
    assert snapshot["average_retrieval_ms"] == 10


def test_recent_queries_keep_only_the_last_25():
    store = MetricsStore()
    for _ in range(30):
        _record(store)
    recent = store.snapshot()["recent_queries"]
    assert len(recent) == 25


def test_record_documents_and_errors():
    store = MetricsStore()
    store.record_documents(documents=1, chunks=4)
    store.record_error(RuntimeError("boom"))

    snapshot = store.snapshot()
    assert snapshot["total_documents_indexed"] == 1
    assert snapshot["total_chunks_indexed"] == 4
    assert snapshot["total_errors"] == 1
    assert snapshot["last_error"] == "boom"
