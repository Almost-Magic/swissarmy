# Author: Mani Padisetti
"""Beast integration tests for Swiss Army Knife."""

import pytest
import httpx

BASE_URL = "http://localhost:5014"
NGINX_URL = "http://amtl"
PREFIX = "/swissarmy"

SAMPLE_TEXT = """The quick brown fox jumps over the lazy dog. This is a sample text
that contains multiple sentences for testing purposes. At the end of the day,
we need to think outside the box and leverage our synergy to move the needle.
The report was written by the committee and the results were analysed carefully.
"Innovation is the ability to see change as an opportunity," said the CEO.
The team discussed AI, ML, and API integration strategies."""


# --- Health (3) ---

class TestHealth:
    def test_health_returns_ok(self):
        r = httpx.get(f"{BASE_URL}/health")
        assert r.status_code == 200
        d = r.json()
        assert d["status"] == "ok"
        assert d["service"] == "swissarmy"
        assert d["port"] == 5014

    def test_api_health(self):
        r = httpx.get(f"{BASE_URL}/api/health")
        assert r.status_code == 200
        assert r.json()["database_connected"] is True

    def test_health_has_version(self):
        r = httpx.get(f"{BASE_URL}/health")
        assert "version" in r.json()


# --- 12 Tool Endpoints (12) ---

class TestTools:
    def test_word_count(self):
        r = httpx.post(f"{BASE_URL}/api/word-count", json={"text": SAMPLE_TEXT})
        assert r.status_code == 200
        d = r.json()
        assert d["words"] > 0
        assert "reading_time_mins" in d
        assert "sentences" in d

    def test_text_to_speech(self):
        r = httpx.post(f"{BASE_URL}/api/text-to-speech", json={"text": "Hello world"})
        assert r.status_code == 200
        assert "status" in r.json()

    def test_quote_extract(self):
        r = httpx.post(f"{BASE_URL}/api/quote-extract", json={"text": SAMPLE_TEXT})
        assert r.status_code == 200
        assert "quotes" in r.json()
        assert "total" in r.json()

    def test_acronym_expand(self):
        r = httpx.post(f"{BASE_URL}/api/acronym-expand", json={"text": SAMPLE_TEXT})
        assert r.status_code == 200
        d = r.json()
        assert "AI" in d["acronyms"]
        assert d["acronyms"]["AI"] == "Artificial Intelligence"

    def test_readability(self):
        r = httpx.post(f"{BASE_URL}/api/readability", json={"text": SAMPLE_TEXT})
        assert r.status_code == 200
        d = r.json()
        assert "flesch_reading_ease" in d
        assert "flesch_kincaid_grade" in d
        assert "reading_level" in d

    def test_plagiarism_check(self):
        r = httpx.post(f"{BASE_URL}/api/plagiarism-check", json={"text": SAMPLE_TEXT})
        assert r.status_code == 200
        d = r.json()
        assert "uniformity_score" in d
        assert "sentence_count" in d

    def test_cliche_detect(self):
        r = httpx.post(f"{BASE_URL}/api/cliche-detect", json={"text": SAMPLE_TEXT})
        assert r.status_code == 200
        d = r.json()
        assert d["total"] > 0  # Sample text has clichés
        assert "verdict" in d

    def test_passive_voice(self):
        r = httpx.post(f"{BASE_URL}/api/passive-voice", json={"text": SAMPLE_TEXT})
        assert r.status_code == 200
        d = r.json()
        assert "passive_percentage" in d
        assert "verdict" in d

    def test_sentence_complexity(self):
        r = httpx.post(f"{BASE_URL}/api/sentence-complexity", json={"text": SAMPLE_TEXT})
        assert r.status_code == 200
        d = r.json()
        assert "sentences" in d
        assert d["total_sentences"] > 0

    def test_vocabulary_score(self):
        r = httpx.post(f"{BASE_URL}/api/vocabulary-score", json={"text": SAMPLE_TEXT})
        assert r.status_code == 200
        d = r.json()
        assert "type_token_ratio" in d
        assert "diversity_rating" in d

    def test_tone_detect(self):
        r = httpx.post(f"{BASE_URL}/api/tone-detect", json={"text": SAMPLE_TEXT})
        assert r.status_code == 200
        d = r.json()
        assert "dominant_tone" in d
        assert "sentiment" in d

    def test_oxford_comma(self):
        text = "I bought apples, oranges and bananas at the store."
        r = httpx.post(f"{BASE_URL}/api/oxford-comma", json={"text": text})
        assert r.status_code == 200
        d = r.json()
        assert d["missing_oxford_commas"] >= 1


# --- Tool Quality Tests (5) ---

class TestToolQuality:
    def test_readability_scores_numeric(self):
        d = httpx.post(f"{BASE_URL}/api/readability", json={"text": SAMPLE_TEXT}).json()
        assert isinstance(d["flesch_reading_ease"], (int, float))
        assert isinstance(d["flesch_kincaid_grade"], (int, float))

    def test_cliche_finds_known_cliche(self):
        text = "At the end of the day, we need to think outside the box."
        d = httpx.post(f"{BASE_URL}/api/cliche-detect", json={"text": text}).json()
        cliche_texts = [c["cliche"] for c in d["cliches_found"]]
        assert "at the end of the day" in cliche_texts

    def test_passive_detects_passive(self):
        text = "The cake was eaten by the children. The book was written by the author."
        d = httpx.post(f"{BASE_URL}/api/passive-voice", json={"text": text}).json()
        assert d["passive_sentence_count"] > 0

    def test_vocabulary_diversity_varies(self):
        repetitive = " ".join(["the cat sat on the mat"] * 20)
        d = httpx.post(f"{BASE_URL}/api/vocabulary-score", json={"text": repetitive}).json()
        assert d["type_token_ratio"] < 0.5  # Very repetitive

    def test_acronym_finds_australian(self):
        text = "The ABN and GST registration must be submitted to the ATO before the BAS deadline."
        d = httpx.post(f"{BASE_URL}/api/acronym-expand", json={"text": text}).json()
        assert "ABN" in d["acronyms"]
        assert "Australian Business Number" in d["acronyms"]["ABN"]


# --- Meta Endpoints (3) ---

class TestMeta:
    def test_tools_list(self):
        r = httpx.get(f"{BASE_URL}/api/tools")
        assert r.status_code == 200
        d = r.json()
        assert len(d["tools"]) == 12

    def test_stats_endpoint(self):
        r = httpx.get(f"{BASE_URL}/api/stats")
        assert r.status_code == 200
        assert "total_uses" in r.json()

    def test_empty_text_rejected(self):
        r = httpx.post(f"{BASE_URL}/api/word-count", json={"text": ""})
        assert r.status_code == 422


# --- NGINX (2) ---

class TestNginx:
    def test_nginx_subpath_200(self):
        r = httpx.get(f"{NGINX_URL}{PREFIX}/health", follow_redirects=True)
        assert r.status_code == 200

    def test_nginx_api_health(self):
        r = httpx.get(f"{NGINX_URL}{PREFIX}/api/health", follow_redirects=True)
        assert r.status_code == 200
        assert r.json()["status"] == "ok"


# --- Security (2) ---

class TestSecurity:
    def test_xss_in_text(self):
        r = httpx.post(f"{BASE_URL}/api/word-count", json={"text": "<script>alert('xss')</script>"})
        assert r.status_code == 200

    def test_large_payload(self):
        r = httpx.post(f"{BASE_URL}/api/word-count", json={"text": "X " * 50000})
        assert r.status_code in (200, 422, 500)


# --- ELAINE (1) ---

class TestElaine:
    def test_elaine_summary(self):
        r = httpx.get(f"{BASE_URL}/api/elaine/summary")
        assert r.status_code == 200
        d = r.json()
        assert d["app"] == "Swiss Army Knife"
        assert "top_tools_this_week" in d
        assert "summary" in d


# --- Dashboard (1) ---

class TestDashboard:
    def test_dashboard_html(self):
        r = httpx.get(f"{BASE_URL}/")
        assert r.status_code == 200
        assert "Swiss Army" in r.text
