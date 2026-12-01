"""Shared test setup.

These values are set BEFORE the app is imported, so the tests never use real
Gemini or Elasticsearch keys (even if a local .env file exists) and never make
network calls.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Empty keys => GeminiService and ElasticsearchService create no real clients.
os.environ["GEMINI_API_KEY"] = ""
os.environ["ELASTICSEARCH_URL"] = ""
os.environ["ELASTICSEARCH_API_KEY"] = ""
# "development" skips the rate-limit and security middleware used in production.
os.environ["ENVIRONMENT"] = "development"
# Absolute path, so tests work from any working directory.
os.environ["STATIC_DIR"] = str(ROOT / "frontend")
