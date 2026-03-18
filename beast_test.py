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
        assert len(d["tools"]) == 26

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


# ─── UTILITY TOOLS TESTS ─────────────────────────────────────────────────────

# --- U1: PDF Master (4) ---

class TestPDFMaster:
    @pytest.fixture(autouse=True)
    def _create_test_pdf(self, tmp_path):
        from reportlab.pdfgen import canvas
        self.pdf_path = str(tmp_path / "test.pdf")
        c = canvas.Canvas(self.pdf_path)
        c.drawString(100, 750, "Hello AMTL World. Email: test@example.com")
        c.save()

    def test_pdf_info(self):
        with open(self.pdf_path, "rb") as f:
            r = httpx.post(f"{BASE_URL}/api/pdf/info", files={"file": ("test.pdf", f, "application/pdf")})
        assert r.status_code == 200
        d = r.json()
        assert d["pages"] == 1
        assert "metadata" in d

    def test_pdf_extract_text(self):
        with open(self.pdf_path, "rb") as f:
            r = httpx.post(f"{BASE_URL}/api/pdf/extract-text", files={"file": ("test.pdf", f, "application/pdf")})
        assert r.status_code == 200
        d = r.json()
        assert d["pages"] == 1
        assert "Hello" in d["pages_text"][0]["text"]

    def test_pdf_detect_pii(self):
        with open(self.pdf_path, "rb") as f:
            r = httpx.post(f"{BASE_URL}/api/pdf/detect-pii", files={"file": ("test.pdf", f, "application/pdf")})
        assert r.status_code == 200
        d = r.json()
        assert "risk_level" in d
        assert "findings" in d

    def test_pdf_rotate(self):
        with open(self.pdf_path, "rb") as f:
            r = httpx.post(f"{BASE_URL}/api/pdf/rotate", files={"file": ("test.pdf", f, "application/pdf")}, data={"angle": "90"})
        assert r.status_code == 200
        assert r.headers.get("content-type") == "application/pdf"


# --- U2: Format Converter (2) ---

class TestFormatConverter:
    def test_convert_data_json_to_yaml(self):
        r = httpx.post(f"{BASE_URL}/api/convert/data", json={
            "data": '{"name": "Mani"}', "source": "json", "target": "yaml"
        })
        assert r.status_code == 200
        d = r.json()
        assert "Mani" in d["result"]

    def test_convert_suggest(self):
        r = httpx.post(f"{BASE_URL}/api/convert/suggest", json={"intent": "email"})
        assert r.status_code == 200
        d = r.json()
        assert "suggestion" in d


# --- U4: File Compressor (2) ---

class TestFileCompressor:
    def test_compress_suggest(self):
        r = httpx.post(f"{BASE_URL}/api/compress/suggest", json={"intent": "email"})
        assert r.status_code == 200
        d = r.json()
        assert "settings" in d

    def test_compress_image(self):
        import io
        from PIL import Image
        img = Image.new("RGB", (200, 200), "blue")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        r = httpx.post(f"{BASE_URL}/api/compress/image",
                       files={"file": ("test.png", buf, "image/png")},
                       data={"quality": "60"})
        assert r.status_code == 200
        assert len(r.content) > 0


# --- U5: File Comparison (2) ---

class TestFileComparison:
    def test_compare_text(self):
        r = httpx.post(f"{BASE_URL}/api/compare/text", json={
            "text_a": "Hello world", "text_b": "Hello World!"
        })
        assert r.status_code == 200
        d = r.json()
        assert d["identical"] is False
        assert "risk_level" in d
        assert "overall_risk_score" in d

    def test_compare_json(self):
        r = httpx.post(f"{BASE_URL}/api/compare/json", json={
            "json_a": {"a": 1, "b": 2}, "json_b": {"a": 1, "b": 3}
        })
        assert r.status_code == 200
        d = r.json()
        assert d["identical"] is False


# --- U6: Clipboard Manager (3) ---

class TestClipboardManager:
    def test_clipboard_save(self):
        r = httpx.post(f"{BASE_URL}/api/clipboard/save", json={
            "content": "test clip v2", "content_type": "text", "source_app": "beast_test"
        })
        assert r.status_code == 200
        assert r.json()["saved"] is True

    def test_clipboard_history(self):
        r = httpx.get(f"{BASE_URL}/api/clipboard/history")
        assert r.status_code == 200
        d = r.json()
        assert "items" in d
        assert "count" in d

    def test_clipboard_transform(self):
        r = httpx.post(f"{BASE_URL}/api/clipboard/transform", json={
            "content": "hello world", "transform": "uppercase"
        })
        assert r.status_code == 200
        assert r.json()["transformed"] == "HELLO WORLD"


# --- U7: QR Code (2) ---

class TestQRCode:
    def test_qr_generate_png(self):
        r = httpx.post(f"{BASE_URL}/api/qr/generate", json={
            "data": "https://almostmagic.tech", "type": "url"
        })
        assert r.status_code == 200
        assert r.headers.get("content-type") == "image/png"

    def test_qr_generate_types(self):
        for qr_type in ["text", "email", "phone"]:
            r = httpx.post(f"{BASE_URL}/api/qr/generate", json={
                "data": "test@example.com" if qr_type == "email" else "0400000000" if qr_type == "phone" else "Hello",
                "type": qr_type
            })
            assert r.status_code == 200, f"QR type {qr_type} failed"


# --- U8: Text Transformer (4) ---

class TestTextTransformer:
    def test_transform_case_upper(self):
        r = httpx.post(f"{BASE_URL}/api/transform/case", json={"text": "hello", "mode": "upper"})
        assert r.status_code == 200
        assert r.json()["transformed"] == "HELLO"

    def test_transform_case_snake(self):
        r = httpx.post(f"{BASE_URL}/api/transform/case", json={"text": "Hello World", "mode": "snake"})
        assert r.status_code == 200
        assert r.json()["transformed"] == "hello_world"

    def test_transform_encode_base64(self):
        r = httpx.post(f"{BASE_URL}/api/transform/encode", json={"text": "Hello", "mode": "base64_encode"})
        assert r.status_code == 200
        assert r.json()["result"] == "SGVsbG8="

    def test_transform_detect_structure(self):
        r = httpx.post(f"{BASE_URL}/api/transform/detect-structure", json={
            "text": '{"name": "Mani"}'
        })
        assert r.status_code == 200
        assert "detected_structure" in r.json()


# --- U9: Ebook Creator (1) ---

class TestEbookCreator:
    def test_ebook_create(self):
        r = httpx.post(f"{BASE_URL}/api/ebook/create", json={
            "title": "Test Book",
            "author": "Mani Padisetti",
            "chapters": [
                {"title": "Chapter 1", "content": "This is the first chapter."},
                {"title": "Chapter 2", "content": "This is the second chapter."}
            ]
        })
        assert r.status_code == 200
        assert "epub" in r.headers.get("content-type", "").lower() or int(r.headers.get("content-length", 0)) > 0


# --- U10: Image Tools (2) ---

class TestImageTools:
    @pytest.fixture(autouse=True)
    def _create_test_image(self, tmp_path):
        from PIL import Image
        self.img_path = str(tmp_path / "test.png")
        img = Image.new("RGB", (200, 200), "green")
        img.save(self.img_path)

    def test_image_analyse(self):
        with open(self.img_path, "rb") as f:
            r = httpx.post(f"{BASE_URL}/api/image/analyse", files={"file": ("test.png", f, "image/png")})
        assert r.status_code == 200
        d = r.json()
        assert d["width"] == 200
        assert d["height"] == 200
        assert d["mode"] == "RGB"

    def test_image_resize(self):
        with open(self.img_path, "rb") as f:
            r = httpx.post(f"{BASE_URL}/api/image/resize",
                           files={"file": ("test.png", f, "image/png")},
                           data={"width": "100", "height": "100"})
        assert r.status_code == 200
        assert len(r.content) > 0


# --- U11: E-Signature (2) ---

class TestESignature:
    def test_signature_save_and_list(self):
        r = httpx.post(f"{BASE_URL}/api/signature/save", json={
            "name": "Beast Test Sig", "type": "typed", "data": "BeastTest"
        })
        assert r.status_code == 200
        assert r.json()["saved"] is True

        r2 = httpx.get(f"{BASE_URL}/api/signature/list")
        assert r2.status_code == 200
        names = [s["name"] for s in r2.json()["signatures"]]
        assert "Beast Test Sig" in names

    def test_signature_detect_fields(self):
        from reportlab.pdfgen import canvas
        import tempfile, os
        fd, path = tempfile.mkstemp(suffix=".pdf")
        os.close(fd)
        c = canvas.Canvas(path)
        c.drawString(100, 750, "Please sign here: ___________ Date: ___________")
        c.drawString(100, 700, "Signature of the authorised representative")
        c.save()
        with open(path, "rb") as f:
            r = httpx.post(f"{BASE_URL}/api/signature/detect-fields", files={"file": ("sig.pdf", f, "application/pdf")})
        os.unlink(path)
        assert r.status_code == 200
        assert r.json()["field_count"] >= 1


# --- U12: Markdown Editor (3) ---

class TestMarkdownEditor:
    def test_markdown_preview(self):
        r = httpx.post(f"{BASE_URL}/api/markdown/preview", json={"text": "# Hello\n\nBold **text**."})
        assert r.status_code == 200
        d = r.json()
        assert "<h1" in d["html"]
        assert "<strong>" in d["html"]

    def test_markdown_export_html(self):
        r = httpx.post(f"{BASE_URL}/api/markdown/export-html", json={
            "text": "# Report\n\nContent.", "title": "Test"
        })
        assert r.status_code == 200
        assert "text/html" in r.headers.get("content-type", "")

    def test_markdown_export_docx(self):
        r = httpx.post(f"{BASE_URL}/api/markdown/export-docx", json={
            "text": "# Doc\n\nParagraph here.", "title": "Test Doc"
        })
        assert r.status_code == 200
        assert len(r.content) > 0


# --- U13: JSON/CSV Converter (4) ---

class TestJsonCsvConverter:
    def test_json_format(self):
        r = httpx.post(f"{BASE_URL}/api/json/format", json={"data": {"name": "Mani", "age": 40}})
        assert r.status_code == 200
        assert "result" in r.json()
        assert r.json()["valid"] is True

    def test_json_query(self):
        r = httpx.post(f"{BASE_URL}/api/json/query", json={
            "data": {"users": [{"name": "Mani"}, {"name": "Test"}]},
            "path": "users.0.name"
        })
        assert r.status_code == 200
        assert r.json()["result"] == "Mani"

    def test_json_schema(self):
        r = httpx.post(f"{BASE_URL}/api/json/schema", json={"data": {"name": "Mani", "age": 40}})
        assert r.status_code == 200
        d = r.json()
        assert d["schema"]["name"] == "string"
        assert d["schema"]["age"] == "integer"

    def test_csv_to_json(self):
        r = httpx.post(f"{BASE_URL}/api/csv/to-json", json={"data": "name,age\nMani,40\nTest,30"})
        assert r.status_code == 200
        d = r.json()
        assert len(d["records"]) == 2
        assert d["records"][0]["name"] == "Mani"

    def test_json_to_csv(self):
        r = httpx.post(f"{BASE_URL}/api/json/to-csv", json={
            "data": [{"name": "Mani", "age": 40}, {"name": "Test", "age": 30}]
        })
        assert r.status_code == 200
        d = r.json()
        assert "Mani" in d["csv"]


# --- LLM Router (2) ---

class TestLLMRouter:
    def test_llm_route(self):
        r = httpx.post(f"{BASE_URL}/api/llm/route", json={
            "task": "summarise this text", "text": "Hello world"
        })
        assert r.status_code == 200
        d = r.json()
        assert "recommended_model" in d
        assert "complexity" in d
        assert "cost_per_1k_tokens" in d

    def test_llm_stats(self):
        r = httpx.get(f"{BASE_URL}/api/llm/stats")
        assert r.status_code == 200
        d = r.json()
        assert "total_routes" in d
        assert "by_model" in d
