from pathlib import Path
from fastapi.testclient import TestClient
import main as sw_main

client = TestClient(sw_main.app)


def test_health_and_dashboard():
    assert client.get("/health").status_code == 200
    assert client.get("/healthz").status_code == 200
    assert client.get("/api/health").status_code == 200
    r = client.get("/")
    assert r.status_code == 200
    assert "Almost Brilliant" in r.text


def test_mit_license_and_no_patent_labels():
    root = Path(__file__).resolve().parent.parent
    lic = (root / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in lic
    src = (root / "main.py").read_text(encoding="utf-8")
    assert "Patent #" not in src


def test_core_text_tools():
    sample = "The quick brown fox jumps over the lazy dog. At the end of the day, GST and ABN rules apply in Australia."
    for ep in [
        "/api/word-count", "/api/readability", "/api/acronym-expand", "/api/cliche-detect",
        "/api/passive-voice", "/api/sentence-complexity", "/api/vocabulary-score",
        "/api/tone-detect", "/api/oxford-comma", "/api/quote-extract",
    ]:
        resp = client.post(ep, json={"text": sample})
        assert resp.status_code == 200, f"{ep} failed: {resp.status_code} {resp.text}"
