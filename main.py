# Author: Mani Padisetti
"""Swiss Army Knife v2 — 13 Utility Tools + 12 CK Text Tools + LLM Router."""

import re
import io
import os
import csv
import json
import uuid
import math
import hashlib
import base64
import zipfile
import tempfile
import difflib
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from collections import Counter
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import HTMLResponse, StreamingResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, Column, String, Integer, Float, Boolean, DateTime, Text, text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import sessionmaker, declarative_base

import textstat
import yaml
import xmltodict
from PIL import Image
from pypdf import PdfReader, PdfWriter, PageObject
from pypdf.annotations import FreeText
import qrcode
import markdown as md_lib
from docx import Document as DocxDocument
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from ebooklib import epub

DB_URL = "postgresql://amtl:amtl@localhost:5433/swissarmy"
engine = create_engine(DB_URL)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


class ToolUsage(Base):
    __tablename__ = "tool_usage"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tool_name = Column(String(100))
    input_length = Column(Integer)
    used_at = Column(DateTime(timezone=True), server_default=func.now())


Base.metadata.create_all(engine)


def log_usage(tool_name: str, input_length: int):
    try:
        db = SessionLocal()
        db.add(ToolUsage(tool_name=tool_name, input_length=input_length))
        db.commit()
        db.close()
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield

app = FastAPI(title="Swiss Army Knife", version="2.0.0", lifespan=lifespan)
app.mount("/swissarmy/static", StaticFiles(directory="/home/mani/swissarmy/static"), name="static")


@app.middleware("http")
async def strip_subpath(request: Request, call_next):
    """Strip /swissarmy prefix so all routes work behind NGINX subpath."""
    if request.url.path.startswith("/swissarmy"):
        scope = request.scope
        scope["path"] = request.url.path[len("/swissarmy"):] or "/"
    return await call_next(request)


# ─── Health ───

@app.get("/health")
async def health():
    db_ok = False
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db_ok = True
        db.close()
    except Exception:
        pass
    return {
        "status": "ok", "service": "swissarmy", "port": 5014,
        "version": "2.0.0", "timestamp": datetime.now(timezone.utc).isoformat(),
        "database_connected": db_ok,
    }


@app.get("/api/health")
async def api_health():
    db_ok = False
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db_ok = True
        db.close()
    except Exception:
        pass
    return {"status": "ok", "database_connected": db_ok}


# ─── Helper to get text from request ───

async def get_text(request: Request) -> str:
    body = await request.json()
    txt = body.get("text", "")
    if not txt:
        raise HTTPException(422, "text field is required")
    return txt


# ─── Tool 1: Word Count + Reading Time ───

@app.post("/api/word-count")
async def word_count(request: Request):
    txt = await get_text(request)
    log_usage("word-count", len(txt))
    words = txt.split()
    chars = len(txt)
    sentences = len(re.split(r'[.!?]+', txt.strip()))
    paragraphs = len([p for p in txt.split("\n\n") if p.strip()])
    reading_time_mins = max(1, round(len(words) / 238))
    speaking_time_mins = max(1, round(len(words) / 150))
    return {
        "words": len(words), "characters": chars,
        "characters_no_spaces": chars - txt.count(" "),
        "sentences": sentences, "paragraphs": paragraphs,
        "reading_time_mins": reading_time_mins,
        "speaking_time_mins": speaking_time_mins,
    }


# ─── Tool 2: Text to Speech (stub — calls Helsinki) ───

@app.post("/api/text-to-speech")
async def text_to_speech(request: Request):
    body = await request.json()
    txt = body.get("text", "")
    if not txt:
        raise HTTPException(422, "text field is required")
    log_usage("text-to-speech", len(txt))
    # Stub — Helsinki integration placeholder
    return {
        "status": "stub",
        "message": "Text-to-speech via Helsinki (port 5503) — integration pending",
        "text_length": len(txt),
        "language_detected": "en",
    }


# ─── Tool 3: Quote Extractor ───

@app.post("/api/quote-extract")
async def quote_extract(request: Request):
    txt = await get_text(request)
    log_usage("quote-extract", len(txt))
    # Find quoted text
    double_quotes = re.findall(r'"([^"]{10,})"', txt)
    single_quotes = re.findall(r"'([^']{10,})'", txt)
    # Also find sentences with strong attributive verbs
    said_quotes = re.findall(r'(?:said|stated|argued|claimed|noted|explained)\s*(?:that\s+)?[""]?([^.!?]{15,})[.!?]', txt, re.I)
    all_quotes = list(set(double_quotes + single_quotes + said_quotes))
    return {"quotes": all_quotes, "total": len(all_quotes)}


# ─── Tool 4: Acronym Expander ───

COMMON_ACRONYMS = {
    "AI": "Artificial Intelligence", "ML": "Machine Learning",
    "API": "Application Programming Interface", "UI": "User Interface",
    "UX": "User Experience", "CEO": "Chief Executive Officer",
    "CFO": "Chief Financial Officer", "CTO": "Chief Technology Officer",
    "CIO": "Chief Information Officer", "CISO": "Chief Information Security Officer",
    "HR": "Human Resources", "IT": "Information Technology",
    "ROI": "Return on Investment", "KPI": "Key Performance Indicator",
    "SLA": "Service Level Agreement", "MFA": "Multi-Factor Authentication",
    "GDPR": "General Data Protection Regulation", "PII": "Personally Identifiable Information",
    "SaaS": "Software as a Service", "IaaS": "Infrastructure as a Service",
    "PaaS": "Platform as a Service", "CI": "Continuous Integration",
    "CD": "Continuous Delivery", "MVP": "Minimum Viable Product",
    "POC": "Proof of Concept", "RFP": "Request for Proposal",
    "SOW": "Statement of Work", "NDA": "Non-Disclosure Agreement",
    "ABN": "Australian Business Number", "GST": "Goods and Services Tax",
    "BAS": "Business Activity Statement", "ATO": "Australian Taxation Office",
    "ASIC": "Australian Securities and Investments Commission",
    "ACSC": "Australian Cyber Security Centre",
    "APRA": "Australian Prudential Regulation Authority",
    "OAIC": "Office of the Australian Information Commissioner",
}


@app.post("/api/acronym-expand")
async def acronym_expand(request: Request):
    txt = await get_text(request)
    log_usage("acronym-expand", len(txt))
    found = {}
    words = re.findall(r'\b[A-Z]{2,6}\b', txt)
    for w in set(words):
        if w in COMMON_ACRONYMS:
            found[w] = COMMON_ACRONYMS[w]
        else:
            found[w] = "Unknown — consider defining on first use"
    return {"acronyms": found, "total": len(found)}


# ─── Tool 5: Readability Scorer ───

@app.post("/api/readability")
async def readability(request: Request):
    txt = await get_text(request)
    log_usage("readability", len(txt))
    return {
        "flesch_reading_ease": round(textstat.flesch_reading_ease(txt), 1),
        "flesch_kincaid_grade": round(textstat.flesch_kincaid_grade(txt), 1),
        "gunning_fog": round(textstat.gunning_fog(txt), 1),
        "coleman_liau": round(textstat.coleman_liau_index(txt), 1),
        "automated_readability": round(textstat.automated_readability_index(txt), 1),
        "dale_chall": round(textstat.dale_chall_readability_score(txt), 1),
        "text_standard": textstat.text_standard(txt),
        "reading_level": _reading_level(textstat.flesch_reading_ease(txt)),
    }


def _reading_level(score):
    if score >= 90: return "Very Easy (Year 5)"
    if score >= 80: return "Easy (Year 6)"
    if score >= 70: return "Fairly Easy (Year 7)"
    if score >= 60: return "Standard (Year 8-9)"
    if score >= 50: return "Fairly Difficult (Year 10-12)"
    if score >= 30: return "Difficult (University)"
    return "Very Difficult (Post-graduate)"


# ─── Tool 6: Plagiarism Checker (Structure Analysis) ───

@app.post("/api/plagiarism-check")
async def plagiarism_check(request: Request):
    txt = await get_text(request)
    log_usage("plagiarism-check", len(txt))
    sentences = re.split(r'[.!?]+', txt.strip())
    sentences = [s.strip() for s in sentences if len(s.strip()) > 10]
    # Structural analysis (not content-based)
    avg_len = sum(len(s.split()) for s in sentences) / max(len(sentences), 1)
    lengths = [len(s.split()) for s in sentences]
    variance = sum((l - avg_len) ** 2 for l in lengths) / max(len(lengths), 1)
    std_dev = math.sqrt(variance)
    # Low variance in sentence length can indicate copy-paste
    uniformity = 1 - min(std_dev / max(avg_len, 1), 1)
    # Check for repeated phrases
    three_grams = []
    words = txt.lower().split()
    for i in range(len(words) - 2):
        three_grams.append(" ".join(words[i:i+3]))
    repeated = {k: v for k, v in Counter(three_grams).items() if v > 2}
    return {
        "sentence_count": len(sentences),
        "avg_sentence_length": round(avg_len, 1),
        "length_std_deviation": round(std_dev, 1),
        "uniformity_score": round(uniformity * 100, 1),
        "repeated_phrases": dict(list(repeated.items())[:10]),
        "note": "Structure analysis only — not content plagiarism detection",
    }


# ─── Tool 7: Cliché Detector ───

CLICHES = [
    "at the end of the day", "think outside the box", "low-hanging fruit",
    "move the needle", "synergy", "paradigm shift", "deep dive",
    "circle back", "touch base", "on the same page", "game changer",
    "value add", "best practice", "going forward", "leverage",
    "stakeholder engagement", "robust solution", "scalable",
    "holistic approach", "strategic alignment", "quick win",
    "win-win", "bleeding edge", "cutting edge", "mission critical",
    "bandwidth", "unpack", "drill down", "pivot", "disrupt",
    "innovative solution", "thought leader", "empower",
    "take it offline", "open the kimono", "boil the ocean",
    "put a pin in it", "peel back the onion", "move the goalposts",
]


@app.post("/api/cliche-detect")
async def cliche_detect(request: Request):
    txt = await get_text(request)
    log_usage("cliche-detect", len(txt))
    lower = txt.lower()
    found = []
    for c in CLICHES:
        count = lower.count(c)
        if count > 0:
            found.append({"cliche": c, "count": count})
    found.sort(key=lambda x: x["count"], reverse=True)
    density = len(found) / max(len(txt.split()) / 100, 1)
    return {
        "cliches_found": found,
        "total": len(found),
        "cliche_density_per_100_words": round(density, 2),
        "verdict": "Clean" if len(found) == 0 else "Moderate" if len(found) <= 3 else "Heavy",
    }


# ─── Tool 8: Passive Voice Highlighter ───

PASSIVE_PATTERNS = [
    r'\b(?:is|are|was|were|be|been|being)\s+(?:\w+\s+)*?\w+ed\b',
    r'\b(?:is|are|was|were|be|been|being)\s+(?:\w+\s+)*?\w+en\b',
    r'\b(?:has|have|had)\s+been\s+\w+ed\b',
    r'\b(?:has|have|had)\s+been\s+\w+en\b',
]


@app.post("/api/passive-voice")
async def passive_voice(request: Request):
    txt = await get_text(request)
    log_usage("passive-voice", len(txt))
    instances = []
    for pattern in PASSIVE_PATTERNS:
        for m in re.finditer(pattern, txt, re.I):
            instances.append(m.group())
    sentences = re.split(r'[.!?]+', txt.strip())
    sentences = [s.strip() for s in sentences if s.strip()]
    passive_sentences = 0
    for s in sentences:
        for p in PASSIVE_PATTERNS:
            if re.search(p, s, re.I):
                passive_sentences += 1
                break
    pct = (passive_sentences / max(len(sentences), 1)) * 100
    return {
        "passive_instances": list(set(instances))[:20],
        "passive_sentence_count": passive_sentences,
        "total_sentences": len(sentences),
        "passive_percentage": round(pct, 1),
        "verdict": "Good" if pct < 15 else "Moderate" if pct < 30 else "Too passive",
    }


# ─── Tool 9: Sentence Complexity Analyser ───

@app.post("/api/sentence-complexity")
async def sentence_complexity(request: Request):
    txt = await get_text(request)
    log_usage("sentence-complexity", len(txt))
    sentences = re.split(r'[.!?]+', txt.strip())
    sentences = [s.strip() for s in sentences if s.strip()]
    analysis = []
    for i, s in enumerate(sentences[:50]):
        words = s.split()
        clauses = len(re.findall(r',|;|—|–|\band\b|\bbut\b|\bor\b|\bwhile\b|\balthough\b|\bbecause\b', s, re.I))
        complexity = "simple"
        if len(words) > 30 or clauses > 3:
            complexity = "complex"
        elif len(words) > 20 or clauses > 1:
            complexity = "moderate"
        analysis.append({
            "sentence_num": i + 1,
            "word_count": len(words),
            "clause_count": clauses + 1,
            "complexity": complexity,
            "preview": s[:80] + ("..." if len(s) > 80 else ""),
        })
    complex_count = sum(1 for a in analysis if a["complexity"] == "complex")
    return {
        "sentences": analysis,
        "total_sentences": len(sentences),
        "complex_sentences": complex_count,
        "avg_words_per_sentence": round(sum(len(s.split()) for s in sentences) / max(len(sentences), 1), 1),
    }


# ─── Tool 10: Vocabulary Diversity Score ───

@app.post("/api/vocabulary-score")
async def vocabulary_score(request: Request):
    txt = await get_text(request)
    log_usage("vocabulary-score", len(txt))
    words = re.findall(r'\b[a-zA-Z]+\b', txt.lower())
    total = len(words)
    unique = len(set(words))
    ttr = unique / max(total, 1)  # Type-Token Ratio
    # Hapax legomena (words occurring once)
    freq = Counter(words)
    hapax = sum(1 for w, c in freq.items() if c == 1)
    most_common = freq.most_common(10)
    return {
        "total_words": total,
        "unique_words": unique,
        "type_token_ratio": round(ttr, 3),
        "hapax_legomena": hapax,
        "hapax_percentage": round(hapax / max(unique, 1) * 100, 1),
        "most_common": [{"word": w, "count": c} for w, c in most_common],
        "diversity_rating": "Rich" if ttr > 0.7 else "Good" if ttr > 0.5 else "Limited" if ttr > 0.3 else "Repetitive",
    }


# ─── Tool 11: Tone Detector ───

TONE_WORDS = {
    "formal": ["therefore", "consequently", "furthermore", "nevertheless",
               "henceforth", "pursuant", "hereby", "whereas", "notwithstanding",
               "accordingly", "respectively", "aforementioned"],
    "informal": ["kinda", "gonna", "wanna", "cool", "awesome", "btw",
                 "lol", "hey", "yeah", "nah", "stuff", "thing", "basically",
                 "literally", "super", "totally", "pretty much"],
    "aggressive": ["must", "demand", "unacceptable", "failure", "immediately",
                   "never", "always", "terrible", "worst", "ridiculous",
                   "incompetent", "pathetic", "outrageous"],
    "neutral": [],
}


@app.post("/api/tone-detect")
async def tone_detect(request: Request):
    txt = await get_text(request)
    log_usage("tone-detect", len(txt))
    lower = txt.lower()
    words = lower.split()
    scores = {}
    for tone, markers in TONE_WORDS.items():
        if tone == "neutral":
            continue
        count = sum(1 for w in words if w.strip(".,!?;:") in markers)
        scores[tone] = count
    total_markers = sum(scores.values())
    if total_markers == 0:
        dominant = "neutral"
    else:
        dominant = max(scores, key=scores.get)
    # Sentiment approximation
    positive_words = ["good", "great", "excellent", "wonderful", "pleased", "happy", "impressed", "thank"]
    negative_words = ["bad", "poor", "terrible", "disappointed", "unhappy", "frustrated", "annoyed", "problem"]
    pos = sum(1 for w in words if w.strip(".,!?") in positive_words)
    neg = sum(1 for w in words if w.strip(".,!?") in negative_words)
    sentiment = "positive" if pos > neg else "negative" if neg > pos else "neutral"
    return {
        "dominant_tone": dominant,
        "tone_scores": scores,
        "sentiment": sentiment,
        "positive_markers": pos,
        "negative_markers": neg,
        "formality_level": "high" if scores.get("formal", 0) > 2 else "medium" if scores.get("formal", 0) > 0 else "low",
    }


# ─── Tool 12: Oxford Comma Enforcer ───

@app.post("/api/oxford-comma")
async def oxford_comma(request: Request):
    txt = await get_text(request)
    log_usage("oxford-comma", len(txt))
    # Find lists without Oxford comma: "X, Y and Z" -> "X, Y, and Z"
    pattern = r'(\w+(?:,\s*\w+)+)\s+and\s+(\w+)'
    missing = []
    corrected = txt
    for m in re.finditer(pattern, txt):
        full = m.group(0)
        if not full.rstrip().endswith(","):
            # Check if the part before 'and' has commas (indicating a list)
            before_and = m.group(1)
            if "," in before_and:
                after = m.group(2)
                fixed = before_and + ", and " + after
                missing.append({"original": full, "corrected": fixed})
                corrected = corrected.replace(full, fixed, 1)
    return {
        "missing_oxford_commas": len(missing),
        "instances": missing[:20],
        "corrected_text": corrected if missing else txt,
        "verdict": "Compliant" if not missing else f"{len(missing)} Oxford comma(s) missing",
    }


# ══════════════════════════════════════════════════════════════════════════════
# UTILITY TOOLS 1-13 + LLM ROUTER (Patents #1-23)
# ══════════════════════════════════════════════════════════════════════════════

UPLOAD_DIR = Path(tempfile.gettempdir()) / "swissarmy_uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


async def get_upload(request: Request) -> tuple:
    """Get uploaded file from multipart form."""
    form = await request.form()
    upload = form.get("file")
    if not upload:
        raise HTTPException(422, "file field is required")
    content = await upload.read()
    return content, upload.filename


# ─── TOOL U1: PDF Master (Patents #1, 2, 3) ──────────────────────────────────

PII_PATTERNS = {
    "email": r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
    "phone_au": r'\b(?:04\d{2}[\s.-]?\d{3}[\s.-]?\d{3}|\+61\s?\d[\s.-]?\d{4}[\s.-]?\d{4})\b',
    "phone_intl": r'\b\+?\d{1,3}[\s.-]?\(?\d{2,4}\)?[\s.-]?\d{3,4}[\s.-]?\d{3,4}\b',
    "abn": r'\b\d{2}\s?\d{3}\s?\d{3}\s?\d{3}\b',
    "credit_card": r'\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b',
    "tfn": r'\b\d{3}\s?\d{3}\s?\d{3}\b',
}


@app.post("/api/pdf/info")
async def pdf_info(request: Request):
    """Get PDF metadata and page count."""
    content, filename = await get_upload(request)
    log_usage("pdf-info", len(content))
    reader = PdfReader(io.BytesIO(content))
    meta = reader.metadata
    return {
        "filename": filename,
        "pages": len(reader.pages),
        "metadata": {
            "title": meta.title if meta else None,
            "author": meta.author if meta else None,
            "subject": meta.subject if meta else None,
            "creator": meta.creator if meta else None,
        },
    }


@app.post("/api/pdf/merge")
async def pdf_merge(request: Request):
    """Merge multiple PDFs. Upload as multipart with multiple 'files' fields."""
    form = await request.form()
    files = form.getlist("files")
    if len(files) < 2:
        raise HTTPException(400, "At least 2 files required for merge")
    log_usage("pdf-merge", len(files))
    writer = PdfWriter()
    for f in files:
        data = await f.read()
        reader = PdfReader(io.BytesIO(data))
        for page in reader.pages:
            writer.add_page(page)
    output = io.BytesIO()
    writer.write(output)
    output.seek(0)
    return StreamingResponse(output, media_type="application/pdf",
                             headers={"Content-Disposition": "attachment; filename=merged.pdf"})


@app.post("/api/pdf/split")
async def pdf_split(request: Request):
    """Split PDF into individual pages or ranges. Upload file + JSON params."""
    form = await request.form()
    upload = form.get("file")
    pages_param = form.get("pages", "all")
    if not upload:
        raise HTTPException(422, "file field is required")
    content = await upload.read()
    log_usage("pdf-split", len(content))
    reader = PdfReader(io.BytesIO(content))

    if pages_param == "all":
        page_nums = list(range(len(reader.pages)))
    else:
        page_nums = []
        for part in pages_param.split(","):
            part = part.strip()
            if "-" in part:
                start, end = part.split("-")
                page_nums.extend(range(int(start) - 1, int(end)))
            else:
                page_nums.append(int(part) - 1)

    writer = PdfWriter()
    for i in page_nums:
        if 0 <= i < len(reader.pages):
            writer.add_page(reader.pages[i])
    output = io.BytesIO()
    writer.write(output)
    output.seek(0)
    return StreamingResponse(output, media_type="application/pdf",
                             headers={"Content-Disposition": "attachment; filename=split.pdf"})


@app.post("/api/pdf/rotate")
async def pdf_rotate(request: Request):
    """Rotate PDF pages. Upload file + rotation angle (90, 180, 270)."""
    form = await request.form()
    upload = form.get("file")
    angle = int(form.get("angle", "90"))
    pages_param = form.get("pages", "all")
    if not upload:
        raise HTTPException(422, "file field is required")
    if angle not in (90, 180, 270):
        raise HTTPException(400, "angle must be 90, 180, or 270")
    content = await upload.read()
    log_usage("pdf-rotate", len(content))
    reader = PdfReader(io.BytesIO(content))
    writer = PdfWriter()
    for i, page in enumerate(reader.pages):
        if pages_param == "all" or str(i + 1) in pages_param.split(","):
            page.rotate(angle)
        writer.add_page(page)
    output = io.BytesIO()
    writer.write(output)
    output.seek(0)
    return StreamingResponse(output, media_type="application/pdf",
                             headers={"Content-Disposition": "attachment; filename=rotated.pdf"})


@app.post("/api/pdf/extract-text")
async def pdf_extract_text(request: Request):
    """Extract text from PDF (Patent #1 — semantic analysis of content)."""
    content, filename = await get_upload(request)
    log_usage("pdf-extract-text", len(content))
    reader = PdfReader(io.BytesIO(content))
    pages_text = []
    full_text = ""
    for i, page in enumerate(reader.pages):
        txt = page.extract_text() or ""
        pages_text.append({"page": i + 1, "text": txt[:2000]})
        full_text += txt + "\n"

    # Patent #1: semantic document ordering hints
    doc_type = "unknown"
    lower = full_text.lower()
    if "invoice" in lower or "total due" in lower:
        doc_type = "invoice"
    elif "contract" in lower or "agreement" in lower or "parties" in lower:
        doc_type = "contract"
    elif "resume" in lower or "curriculum vitae" in lower:
        doc_type = "resume"
    elif "report" in lower or "findings" in lower:
        doc_type = "report"

    return {
        "filename": filename,
        "pages": len(reader.pages),
        "pages_text": pages_text[:20],
        "total_characters": len(full_text),
        "detected_document_type": doc_type,
    }


@app.post("/api/pdf/detect-pii")
async def pdf_detect_pii(request: Request):
    """Patent #3: Privacy-Preserving Auto-Redaction — detect PII in PDF text."""
    content, filename = await get_upload(request)
    log_usage("pdf-detect-pii", len(content))
    reader = PdfReader(io.BytesIO(content))
    full_text = ""
    for page in reader.pages:
        full_text += (page.extract_text() or "") + "\n"

    findings = {}
    for pii_type, pattern in PII_PATTERNS.items():
        matches = re.findall(pattern, full_text)
        if matches:
            findings[pii_type] = {"count": len(matches), "samples": [m[:4] + "***" for m in matches[:5]]}

    risk_level = "high" if findings else "low"
    return {
        "filename": filename,
        "pii_detected": bool(findings),
        "risk_level": risk_level,
        "findings": findings,
        "recommendation": "Auto-redaction recommended" if findings else "No PII detected",
    }


@app.post("/api/pdf/watermark")
async def pdf_watermark(request: Request):
    """Add text watermark to PDF."""
    form = await request.form()
    upload = form.get("file")
    watermark_text = form.get("text", "CONFIDENTIAL")
    if not upload:
        raise HTTPException(422, "file field is required")
    content = await upload.read()
    log_usage("pdf-watermark", len(content))
    reader = PdfReader(io.BytesIO(content))
    writer = PdfWriter()

    # Create watermark page
    wm_buf = io.BytesIO()
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas as rl_canvas
    c = rl_canvas.Canvas(wm_buf, pagesize=A4)
    c.setFont("Helvetica", 50)
    c.setFillAlpha(0.15)
    c.translate(A4[0] / 2, A4[1] / 2)
    c.rotate(45)
    c.drawCentredString(0, 0, watermark_text)
    c.save()
    wm_buf.seek(0)
    wm_reader = PdfReader(wm_buf)
    wm_page = wm_reader.pages[0]

    for page in reader.pages:
        page.merge_page(wm_page)
        writer.add_page(page)

    output = io.BytesIO()
    writer.write(output)
    output.seek(0)
    return StreamingResponse(output, media_type="application/pdf",
                             headers={"Content-Disposition": "attachment; filename=watermarked.pdf"})


# ─── TOOL U2: Format Converter (Patent #4) ───────────────────────────────────

FORMAT_SUGGESTIONS = {
    "email": {"format": "jpg", "quality": 70, "reason": "Compressed JPG for email attachment size limits"},
    "print": {"format": "pdf", "quality": 100, "reason": "High-resolution PDF for professional printing"},
    "web": {"format": "webp", "quality": 80, "reason": "WEBP for optimal web performance"},
    "archive": {"format": "png", "quality": 100, "reason": "Lossless PNG for archival quality"},
    "presentation": {"format": "png", "quality": 95, "reason": "High-quality PNG for slides"},
    "social_media": {"format": "jpg", "quality": 85, "reason": "Balanced quality for social media platforms"},
}


@app.post("/api/convert/image")
async def convert_image(request: Request):
    """Convert image between formats (JPG, PNG, WEBP, GIF, BMP, TIFF)."""
    form = await request.form()
    upload = form.get("file")
    target = form.get("format", "png").lower()
    quality = int(form.get("quality", "85"))
    if not upload:
        raise HTTPException(422, "file field is required")
    valid_formats = {"jpg", "jpeg", "png", "webp", "gif", "bmp", "tiff"}
    if target not in valid_formats:
        raise HTTPException(400, f"Supported formats: {', '.join(valid_formats)}")
    content = await upload.read()
    log_usage("convert-image", len(content))
    img = Image.open(io.BytesIO(content))
    if target in ("jpg", "jpeg") and img.mode == "RGBA":
        img = img.convert("RGB")
    output = io.BytesIO()
    save_fmt = "JPEG" if target in ("jpg", "jpeg") else target.upper()
    save_args = {"quality": quality} if save_fmt in ("JPEG", "WEBP") else {}
    img.save(output, format=save_fmt, **save_args)
    output.seek(0)
    mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
            "webp": "image/webp", "gif": "image/gif", "bmp": "image/bmp", "tiff": "image/tiff"}
    return StreamingResponse(output, media_type=mime.get(target, "application/octet-stream"),
                             headers={"Content-Disposition": f"attachment; filename=converted.{target}"})


@app.post("/api/convert/suggest")
async def convert_suggest(request: Request):
    """Patent #4: Intent-based format suggestion."""
    body = await request.json()
    intent = body.get("intent", "").lower().strip()
    log_usage("convert-suggest", len(intent))
    for key, suggestion in FORMAT_SUGGESTIONS.items():
        if key in intent:
            return {"intent": intent, "suggestion": suggestion}
    return {"intent": intent, "suggestion": FORMAT_SUGGESTIONS["web"],
            "note": "Default suggestion — specify intent for better match"}


@app.post("/api/convert/data")
async def convert_data(request: Request):
    """Convert between data formats: JSON, CSV, XML, YAML."""
    body = await request.json()
    data = body.get("data", "")
    source_fmt = body.get("source", "").lower()
    target_fmt = body.get("target", "").lower()
    if not data or not source_fmt or not target_fmt:
        raise HTTPException(400, "data, source, and target are required")
    log_usage("convert-data", len(data))

    # Parse source
    parsed = None
    if source_fmt == "json":
        parsed = json.loads(data)
    elif source_fmt == "yaml":
        parsed = yaml.safe_load(data)
    elif source_fmt == "xml":
        parsed = xmltodict.parse(data)
    elif source_fmt == "csv":
        reader_csv = csv.DictReader(io.StringIO(data))
        parsed = list(reader_csv)
    else:
        raise HTTPException(400, f"Unsupported source format: {source_fmt}")

    # Convert to target
    if target_fmt == "json":
        result = json.dumps(parsed, indent=2, default=str)
    elif target_fmt == "yaml":
        result = yaml.dump(parsed, default_flow_style=False)
    elif target_fmt == "xml":
        if isinstance(parsed, list):
            parsed = {"items": {"item": parsed}}
        result = xmltodict.unparse(parsed, pretty=True)
    elif target_fmt == "csv":
        if isinstance(parsed, dict) and not isinstance(parsed, list):
            parsed = [parsed]
        if isinstance(parsed, list) and parsed:
            output_csv = io.StringIO()
            writer_csv = csv.DictWriter(output_csv, fieldnames=parsed[0].keys())
            writer_csv.writeheader()
            writer_csv.writerows(parsed)
            result = output_csv.getvalue()
        else:
            result = ""
    else:
        raise HTTPException(400, f"Unsupported target format: {target_fmt}")

    return {"source": source_fmt, "target": target_fmt, "result": result}


# ─── TOOL U3: Document Scanner / OCR (Patents #5, 6) ─────────────────────────

DOCUMENT_TYPES = {
    "receipt": ["total", "subtotal", "tax", "gst", "paid", "change", "receipt"],
    "invoice": ["invoice", "due date", "payment", "bill to", "amount due", "abn"],
    "business_card": ["tel", "fax", "email", "mobile", "www", "linkedin"],
    "contract": ["agreement", "parties", "whereas", "obligations", "termination"],
    "form": ["please fill", "applicant", "date of birth", "signature"],
    "letter": ["dear", "sincerely", "regards", "yours faithfully"],
    "article": ["abstract", "introduction", "conclusion", "references", "methodology"],
}

DOCUMENT_ACTIONS = {
    "receipt": "Add to expense tracker",
    "invoice": "Schedule payment",
    "business_card": "Add to contacts",
    "contract": "Send to legal for review",
    "form": "Fill and submit",
    "letter": "Draft response",
    "article": "Save to reading list",
}


@app.post("/api/ocr/extract")
async def ocr_extract(request: Request):
    """Extract text from image using basic OCR. Patent #6: Document-Action Inference."""
    content, filename = await get_upload(request)
    log_usage("ocr-extract", len(content))

    # Try Tesseract if available, otherwise fall back to stub
    extracted_text = ""
    ocr_engine = "stub"
    try:
        import pytesseract
        img = Image.open(io.BytesIO(content))
        extracted_text = pytesseract.image_to_string(img)
        ocr_engine = "tesseract"
    except (ImportError, Exception):
        extracted_text = "[OCR stub — install tesseract-ocr for full extraction]"

    # Patent #6: Detect document type and suggest action
    lower = extracted_text.lower()
    detected_type = "unknown"
    confidence = 0
    for doc_type, keywords in DOCUMENT_TYPES.items():
        matches = sum(1 for kw in keywords if kw in lower)
        if matches > confidence:
            confidence = matches
            detected_type = doc_type

    suggested_action = DOCUMENT_ACTIONS.get(detected_type, "Review document")

    return {
        "filename": filename,
        "ocr_engine": ocr_engine,
        "text": extracted_text[:5000],
        "text_length": len(extracted_text),
        "detected_document_type": detected_type,
        "suggested_action": suggested_action,
        "confidence": min(confidence / 3, 1.0),
    }


@app.post("/api/ocr/detect-type")
async def ocr_detect_type(request: Request):
    """Patent #6: Detect document type from text and suggest actions."""
    body = await request.json()
    txt = body.get("text", "")
    if not txt:
        raise HTTPException(422, "text field is required")
    log_usage("ocr-detect-type", len(txt))
    lower = txt.lower()
    detected_type = "unknown"
    confidence = 0
    for doc_type, keywords in DOCUMENT_TYPES.items():
        matches = sum(1 for kw in keywords if kw in lower)
        if matches > confidence:
            confidence = matches
            detected_type = doc_type
    return {
        "detected_type": detected_type,
        "suggested_action": DOCUMENT_ACTIONS.get(detected_type, "Review document"),
        "confidence": min(confidence / 3, 1.0),
    }


# ─── TOOL U4: File Compressor (Patent #7) ────────────────────────────────────

COMPRESSION_INTENTS = {
    "email": {"max_size_mb": 10, "quality": 60, "strategy": "aggressive"},
    "archive": {"max_size_mb": None, "quality": 100, "strategy": "lossless"},
    "web": {"max_size_mb": 2, "quality": 75, "strategy": "balanced"},
    "mobile": {"max_size_mb": 5, "quality": 65, "strategy": "aggressive"},
    "print": {"max_size_mb": None, "quality": 95, "strategy": "minimal"},
}


@app.post("/api/compress/image")
async def compress_image(request: Request):
    """Compress image with quality control."""
    form = await request.form()
    upload = form.get("file")
    quality = int(form.get("quality", "75"))
    if not upload:
        raise HTTPException(422, "file field is required")
    content = await upload.read()
    log_usage("compress-image", len(content))
    img = Image.open(io.BytesIO(content))
    original_size = len(content)
    output = io.BytesIO()
    fmt = img.format or "JPEG"
    if fmt == "PNG":
        img.save(output, format="PNG", optimize=True)
    else:
        if img.mode == "RGBA":
            img = img.convert("RGB")
        img.save(output, format="JPEG", quality=quality, optimize=True)
    compressed_size = output.tell()
    ratio = round((1 - compressed_size / max(original_size, 1)) * 100, 1)
    output.seek(0)
    return StreamingResponse(output, media_type="image/jpeg",
                             headers={
                                 "Content-Disposition": "attachment; filename=compressed.jpg",
                                 "X-Original-Size": str(original_size),
                                 "X-Compressed-Size": str(compressed_size),
                                 "X-Compression-Ratio": f"{ratio}%",
                             })


@app.post("/api/compress/preview")
async def compress_preview(request: Request):
    """Preview compression ratios before applying."""
    form = await request.form()
    upload = form.get("file")
    if not upload:
        raise HTTPException(422, "file field is required")
    content = await upload.read()
    log_usage("compress-preview", len(content))
    original_size = len(content)
    previews = []
    for quality in [30, 50, 70, 85, 95]:
        img = Image.open(io.BytesIO(content))
        out = io.BytesIO()
        if img.mode == "RGBA":
            img = img.convert("RGB")
        img.save(out, format="JPEG", quality=quality, optimize=True)
        size = out.tell()
        previews.append({
            "quality": quality,
            "estimated_size_bytes": size,
            "estimated_size_kb": round(size / 1024, 1),
            "reduction_percent": round((1 - size / max(original_size, 1)) * 100, 1),
        })
    return {"original_size_bytes": original_size, "previews": previews}


@app.post("/api/compress/suggest")
async def compress_suggest(request: Request):
    """Patent #7: Intent-Based Compression suggestion."""
    body = await request.json()
    intent = body.get("intent", "").lower().strip()
    log_usage("compress-suggest", len(intent))
    for key, settings in COMPRESSION_INTENTS.items():
        if key in intent:
            return {"intent": intent, "settings": settings}
    return {"intent": intent, "settings": COMPRESSION_INTENTS["web"],
            "note": "Default balanced compression — specify intent for optimal settings"}


@app.post("/api/compress/zip")
async def compress_zip(request: Request):
    """Create ZIP archive from uploaded files."""
    form = await request.form()
    files = form.getlist("files")
    if not files:
        raise HTTPException(422, "files field is required")
    log_usage("compress-zip", len(files))
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            data = await f.read()
            zf.writestr(f.filename, data)
    output.seek(0)
    return StreamingResponse(output, media_type="application/zip",
                             headers={"Content-Disposition": "attachment; filename=archive.zip"})


# ─── TOOL U5: File Comparison (Patent #8) ─────────────────────────────────────

RISK_KEYWORDS = {
    "high": ["shall", "must", "obligated", "liable", "penalty", "termination",
             "indemnify", "warranty", "damages", "confidential"],
    "medium": ["should", "may", "recommend", "expected", "deadline", "payment"],
    "low": ["font", "colour", "color", "spacing", "margin", "format", "style"],
}


@app.post("/api/compare/text")
async def compare_text(request: Request):
    """Compare two texts with diff. Patent #8: Semantic Change Risk Scoring."""
    body = await request.json()
    text_a = body.get("text_a", "")
    text_b = body.get("text_b", "")
    if not text_a or not text_b:
        raise HTTPException(400, "text_a and text_b are required")
    log_usage("compare-text", len(text_a) + len(text_b))

    lines_a = text_a.splitlines(keepends=True)
    lines_b = text_b.splitlines(keepends=True)
    diff = list(difflib.unified_diff(lines_a, lines_b, fromfile="original", tofile="modified"))

    # Patent #8: Semantic Change Risk Scoring
    changes = []
    risk_total = 0
    change_count = 0
    for line in diff:
        if line.startswith("+") and not line.startswith("+++"):
            risk = 0
            for level, keywords in RISK_KEYWORDS.items():
                if any(kw in line.lower() for kw in keywords):
                    risk = {"high": 90, "medium": 50, "low": 10}[level]
                    break
            if risk == 0:
                risk = 30  # default moderate risk for unknown changes
            changes.append({"line": line.strip(), "risk_score": risk, "type": "added"})
            risk_total += risk
            change_count += 1
        elif line.startswith("-") and not line.startswith("---"):
            risk = 0
            for level, keywords in RISK_KEYWORDS.items():
                if any(kw in line.lower() for kw in keywords):
                    risk = {"high": 90, "medium": 50, "low": 10}[level]
                    break
            if risk == 0:
                risk = 30
            changes.append({"line": line.strip(), "risk_score": risk, "type": "removed"})
            risk_total += risk
            change_count += 1

    overall_risk = round(risk_total / max(change_count, 1), 1)

    return {
        "diff": "".join(diff),
        "changes": changes[:50],
        "total_changes": change_count,
        "overall_risk_score": overall_risk,
        "risk_level": "HIGH" if overall_risk >= 70 else "MEDIUM" if overall_risk >= 40 else "LOW",
        "identical": text_a == text_b,
    }


@app.post("/api/compare/json")
async def compare_json(request: Request):
    """Compare two JSON objects structurally."""
    body = await request.json()
    json_a = body.get("json_a")
    json_b = body.get("json_b")
    if json_a is None or json_b is None:
        raise HTTPException(400, "json_a and json_b are required")
    log_usage("compare-json", 0)

    if isinstance(json_a, str):
        json_a = json.loads(json_a)
    if isinstance(json_b, str):
        json_b = json.loads(json_b)

    str_a = json.dumps(json_a, indent=2, sort_keys=True)
    str_b = json.dumps(json_b, indent=2, sort_keys=True)
    diff = list(difflib.unified_diff(str_a.splitlines(), str_b.splitlines(), lineterm=""))
    return {
        "diff": "\n".join(diff),
        "identical": json_a == json_b,
        "keys_added": [k for k in (json_b.keys() if isinstance(json_b, dict) else [])
                       if k not in (json_a if isinstance(json_a, dict) else {})],
        "keys_removed": [k for k in (json_a.keys() if isinstance(json_a, dict) else [])
                         if k not in (json_b if isinstance(json_b, dict) else {})],
    }


# ─── TOOL U6: Clipboard Manager (Patents #9, 10, 11, 12) ────────────────────

SENSITIVE_PATTERNS = {
    "password": r'(?:password|passwd|pwd)\s*[=:]\s*\S+',
    "api_key": r'(?:api[_-]?key|secret[_-]?key|token)\s*[=:]\s*[A-Za-z0-9_\-]{16,}',
    "credit_card": r'\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b',
    "aws_key": r'AKIA[A-Z0-9]{16}',
}


@app.post("/api/clipboard/save")
async def clipboard_save(request: Request):
    """Save content to clipboard history. Patent #12: Privacy Guardian scan."""
    body = await request.json()
    content = body.get("content", "")
    source_app = body.get("source_app", "unknown")
    if not content:
        raise HTTPException(422, "content is required")
    log_usage("clipboard-save", len(content))

    # Patent #12: Detect sensitive content
    warnings = []
    for ptype, pattern in SENSITIVE_PATTERNS.items():
        if re.search(pattern, content, re.I):
            warnings.append({"type": ptype, "warning": f"Sensitive data detected: {ptype}"})

    # Detect content type for Patent #11
    content_type = "text"
    if re.match(r'https?://', content):
        content_type = "url"
    elif re.match(r'\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b', content):
        content_type = "credit_card"
    elif re.match(r'[\w.+-]+@[\w-]+\.[\w.]+', content):
        content_type = "email"
    elif re.match(r'\+?\d[\d\s\-()]{7,}', content):
        content_type = "phone"

    # Patent #11: Predictive actions
    actions = {
        "url": ["Open in browser", "Save bookmark", "Share link"],
        "email": ["Compose email", "Save contact"],
        "phone": ["Call number", "Save contact", "Send SMS"],
        "credit_card": ["WARNING: sensitive data"],
        "text": ["Paste", "Transform", "Search"],
    }

    db = SessionLocal()
    try:
        db.execute(text(
            "INSERT INTO clipboard_history (content_type, content, source_app) VALUES (:ct, :c, :sa)"
        ), {"ct": content_type, "c": content[:10000], "sa": source_app})
        db.commit()
    except Exception:
        pass
    finally:
        db.close()

    return {
        "saved": True,
        "content_type": content_type,
        "suggested_actions": actions.get(content_type, ["Paste"]),
        "privacy_warnings": warnings,
        "auto_clear_recommended": bool(warnings),
    }


@app.get("/api/clipboard/history")
async def clipboard_history(request: Request):
    """Return clipboard history with search."""
    search = request.query_params.get("search", "")
    limit = int(request.query_params.get("limit", "50"))
    db = SessionLocal()
    try:
        if search:
            rows = db.execute(text(
                "SELECT id, content_type, content, source_app, pinned, created_at "
                "FROM clipboard_history WHERE content ILIKE :s ORDER BY created_at DESC LIMIT :l"
            ), {"s": f"%{search}%", "l": limit}).fetchall()
        else:
            rows = db.execute(text(
                "SELECT id, content_type, content, source_app, pinned, created_at "
                "FROM clipboard_history ORDER BY created_at DESC LIMIT :l"
            ), {"l": limit}).fetchall()
    finally:
        db.close()
    items = [{"id": r[0], "content_type": r[1], "content": r[2][:200],
              "source_app": r[3], "pinned": r[4], "created_at": r[5].isoformat() if r[5] else None}
             for r in rows]
    return {"items": items, "count": len(items)}


@app.post("/api/clipboard/pin/{item_id}")
async def clipboard_pin(item_id: int):
    """Pin/unpin a clipboard item."""
    db = SessionLocal()
    try:
        db.execute(text("UPDATE clipboard_history SET pinned = NOT pinned WHERE id = :id"), {"id": item_id})
        db.commit()
    finally:
        db.close()
    return {"pinned_toggled": True, "item_id": item_id}


@app.post("/api/clipboard/transform")
async def clipboard_transform(request: Request):
    """Transform clipboard content. Patent #9: Cross-App Clipboard Orchestration."""
    body = await request.json()
    content = body.get("content", "")
    transform = body.get("transform", "").lower()
    target_app = body.get("target_app", "").lower()
    if not content:
        raise HTTPException(422, "content is required")
    log_usage("clipboard-transform", len(content))

    result = content
    # Direct transforms
    if transform == "uppercase":
        result = content.upper()
    elif transform == "lowercase":
        result = content.lower()
    elif transform == "trim":
        result = content.strip()
    elif transform == "base64_encode":
        result = base64.b64encode(content.encode()).decode()
    elif transform == "base64_decode":
        try:
            result = base64.b64decode(content.encode()).decode()
        except Exception:
            raise HTTPException(400, "Invalid base64 input")
    elif transform == "url_encode":
        from urllib.parse import quote
        result = quote(content)
    elif transform == "url_decode":
        from urllib.parse import unquote
        result = unquote(content)
    # Patent #9: Context-aware transforms for target app
    elif target_app:
        if "excel" in target_app or "sheets" in target_app:
            result = content.replace(",", "\t")  # tab-separated for spreadsheets
        elif "email" in target_app:
            result = re.sub(r'```[\s\S]*?```', '', content)  # strip code blocks
            result = re.sub(r'[*_`#]', '', result)  # strip markdown
        elif "slack" in target_app or "teams" in target_app:
            result = content  # keep as-is for chat
        elif "terminal" in target_app:
            result = content.strip().replace("\r\n", "\n")

    return {"original": content[:200], "transformed": result, "transform": transform or f"app:{target_app}"}


# ─── TOOL U7: QR Code Generator / Reader ─────────────────────────────────────

@app.post("/api/qr/generate")
async def qr_generate(request: Request):
    """Generate QR code from data."""
    body = await request.json()
    data = body.get("data", "")
    qr_type = body.get("type", "text")
    fmt = body.get("format", "png").lower()
    fg_color = body.get("fg_color", "#000000")
    bg_color = body.get("bg_color", "#FFFFFF")
    if not data:
        raise HTTPException(422, "data is required")
    log_usage("qr-generate", len(data))

    # Format data based on type
    qr_data = data
    if qr_type == "url" and not data.startswith("http"):
        qr_data = f"https://{data}"
    elif qr_type == "email":
        qr_data = f"mailto:{data}"
    elif qr_type == "phone":
        qr_data = f"tel:{data}"
    elif qr_type == "wifi":
        ssid = body.get("ssid", data)
        password = body.get("password", "")
        auth = body.get("auth", "WPA")
        qr_data = f"WIFI:T:{auth};S:{ssid};P:{password};;"
    elif qr_type == "vcard":
        name = body.get("name", data)
        phone = body.get("phone", "")
        email_addr = body.get("email", "")
        qr_data = f"BEGIN:VCARD\nVERSION:3.0\nFN:{name}\nTEL:{phone}\nEMAIL:{email_addr}\nEND:VCARD"

    import qrcode as qr_lib
    import qrcode.image.svg as qr_svg_mod
    qr_obj = qr_lib.QRCode(version=None, error_correction=qr_lib.constants.ERROR_CORRECT_H, box_size=10, border=4)
    qr_obj.add_data(qr_data)
    qr_obj.make(fit=True)

    output = io.BytesIO()
    if fmt == "svg":
        qr_svg = qr_lib.QRCode(version=None, error_correction=qr_lib.constants.ERROR_CORRECT_H, box_size=10, border=4,
                                image_factory=qr_svg_mod.SvgImage)
        qr_svg.add_data(qr_data)
        qr_svg.make(fit=True)
        svg_img = qr_svg.make_image()
        svg_img.save(output)
        output.seek(0)
        return StreamingResponse(output, media_type="image/svg+xml",
                                 headers={"Content-Disposition": "attachment; filename=qrcode.svg"})
    else:
        img = qr_obj.make_image(fill_color=fg_color, back_color=bg_color)
        img.save(output, format="PNG")
        output.seek(0)
        return StreamingResponse(output, media_type="image/png",
                                 headers={"Content-Disposition": "attachment; filename=qrcode.png"})


@app.post("/api/qr/read")
async def qr_read(request: Request):
    """Read QR code from uploaded image."""
    content, filename = await get_upload(request)
    log_usage("qr-read", len(content))
    img = Image.open(io.BytesIO(content))

    # Try pyzbar if available
    decoded = []
    try:
        from pyzbar.pyzbar import decode as pyzbar_decode
        results = pyzbar_decode(img)
        decoded = [{"data": r.data.decode("utf-8"), "type": r.type} for r in results]
    except ImportError:
        decoded = [{"data": "[pyzbar not installed — install for QR reading]", "type": "stub"}]

    # Auto-detect content type
    for d in decoded:
        data = d["data"]
        if data.startswith("http"):
            d["content_type"] = "url"
        elif data.startswith("mailto:"):
            d["content_type"] = "email"
        elif data.startswith("tel:"):
            d["content_type"] = "phone"
        elif data.startswith("WIFI:"):
            d["content_type"] = "wifi"
        elif data.startswith("BEGIN:VCARD"):
            d["content_type"] = "vcard"
        else:
            d["content_type"] = "text"

    return {"filename": filename, "qr_codes": decoded, "count": len(decoded)}


# ─── TOOL U8: Text Transformer (Patent #13) ──────────────────────────────────

@app.post("/api/transform/case")
async def transform_case(request: Request):
    """Case conversion: upper, lower, title, sentence, camelCase, PascalCase, snake_case, kebab-case."""
    body = await request.json()
    txt = body.get("text", "")
    mode = body.get("mode", "title").lower()
    if not txt:
        raise HTTPException(422, "text is required")
    log_usage("transform-case", len(txt))

    if mode == "upper":
        result = txt.upper()
    elif mode == "lower":
        result = txt.lower()
    elif mode == "title":
        result = txt.title()
    elif mode == "sentence":
        result = ". ".join(s.strip().capitalize() for s in txt.split(".") if s.strip())
    elif mode in ("camel", "camelcase"):
        words = re.findall(r'[a-zA-Z0-9]+', txt)
        result = words[0].lower() + "".join(w.capitalize() for w in words[1:]) if words else ""
    elif mode in ("pascal", "pascalcase"):
        words = re.findall(r'[a-zA-Z0-9]+', txt)
        result = "".join(w.capitalize() for w in words)
    elif mode in ("snake", "snake_case"):
        result = re.sub(r'[^a-zA-Z0-9]+', '_', txt).lower().strip('_')
    elif mode in ("kebab", "kebab-case"):
        result = re.sub(r'[^a-zA-Z0-9]+', '-', txt).lower().strip('-')
    else:
        result = txt

    return {"original": txt[:200], "transformed": result, "mode": mode}


@app.post("/api/transform/encode")
async def transform_encode(request: Request):
    """Encoding/decoding: base64, URL, HTML entities, ROT13, Morse."""
    body = await request.json()
    txt = body.get("text", "")
    mode = body.get("mode", "base64_encode").lower()
    if not txt:
        raise HTTPException(422, "text is required")
    log_usage("transform-encode", len(txt))

    from urllib.parse import quote, unquote
    from html import escape, unescape

    MORSE = {
        'A': '.-', 'B': '-...', 'C': '-.-.', 'D': '-..', 'E': '.', 'F': '..-.',
        'G': '--.', 'H': '....', 'I': '..', 'J': '.---', 'K': '-.-', 'L': '.-..',
        'M': '--', 'N': '-.', 'O': '---', 'P': '.--.', 'Q': '--.-', 'R': '.-.',
        'S': '...', 'T': '-', 'U': '..-', 'V': '...-', 'W': '.--', 'X': '-..-',
        'Y': '-.--', 'Z': '--..', '0': '-----', '1': '.----', '2': '..---',
        '3': '...--', '4': '....-', '5': '.....', '6': '-....', '7': '--...',
        '8': '---..', '9': '----.', ' ': '/',
    }
    MORSE_REV = {v: k for k, v in MORSE.items()}

    if mode == "base64_encode":
        result = base64.b64encode(txt.encode()).decode()
    elif mode == "base64_decode":
        result = base64.b64decode(txt.encode()).decode()
    elif mode == "url_encode":
        result = quote(txt)
    elif mode == "url_decode":
        result = unquote(txt)
    elif mode == "html_encode":
        result = escape(txt)
    elif mode == "html_decode":
        result = unescape(txt)
    elif mode == "rot13":
        result = txt.translate(str.maketrans(
            'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz',
            'NOPQRSTUVWXYZABCDEFGHIJKLMnopqrstuvwxyzabcdefghijklm'))
    elif mode == "morse_encode":
        result = " ".join(MORSE.get(c.upper(), c) for c in txt)
    elif mode == "morse_decode":
        result = "".join(MORSE_REV.get(code, code) for code in txt.split(" "))
    else:
        result = txt

    return {"original": txt[:200], "result": result, "mode": mode}


@app.post("/api/transform/text")
async def transform_text(request: Request):
    """Text operations: sort lines, remove duplicates, trim, reverse, number lines, find-replace."""
    body = await request.json()
    txt = body.get("text", "")
    operation = body.get("operation", "stats").lower()
    if not txt:
        raise HTTPException(422, "text is required")
    log_usage("transform-text", len(txt))

    lines = txt.splitlines()

    if operation == "sort_az":
        result = "\n".join(sorted(lines))
    elif operation == "sort_za":
        result = "\n".join(sorted(lines, reverse=True))
    elif operation == "sort_length":
        result = "\n".join(sorted(lines, key=len))
    elif operation == "reverse_lines":
        result = "\n".join(reversed(lines))
    elif operation == "reverse_text":
        result = txt[::-1]
    elif operation == "remove_duplicates":
        seen = set()
        unique = []
        for line in lines:
            if line not in seen:
                seen.add(line)
                unique.append(line)
        result = "\n".join(unique)
    elif operation == "trim":
        result = "\n".join(line.strip() for line in lines)
    elif operation == "collapse_spaces":
        result = re.sub(r' +', ' ', txt)
    elif operation == "number_lines":
        result = "\n".join(f"{i+1}. {line}" for i, line in enumerate(lines))
    elif operation == "remove_line_numbers":
        result = "\n".join(re.sub(r'^\d+[.):\s]+', '', line) for line in lines)
    elif operation == "find_replace":
        find = body.get("find", "")
        replace = body.get("replace", "")
        use_regex = body.get("regex", False)
        if use_regex:
            result = re.sub(find, replace, txt)
        else:
            result = txt.replace(find, replace)
    elif operation == "stats":
        words = txt.split()
        result = None  # Return stats instead
        return {
            "words": len(words),
            "characters": len(txt),
            "sentences": len(re.split(r'[.!?]+', txt.strip())),
            "lines": len(lines),
            "reading_time_mins": max(1, round(len(words) / 238)),
        }
    else:
        result = txt

    return {"original_lines": len(lines), "result": result, "operation": operation}


@app.post("/api/transform/detect-structure")
async def transform_detect_structure(request: Request):
    """Patent #13: Document Structure Inference — detect implied structure in plain text."""
    body = await request.json()
    txt = body.get("text", "")
    if not txt:
        raise HTTPException(422, "text is required")
    log_usage("transform-detect-structure", len(txt))

    lines = [l.strip() for l in txt.splitlines() if l.strip()]
    suggestions = []

    # Detect lists
    numbered = sum(1 for l in lines if re.match(r'^\d+[.)]\s', l))
    bulleted = sum(1 for l in lines if re.match(r'^[-*•]\s', l))
    if numbered > 2:
        suggestions.append("This looks like a numbered list — format as ordered list?")
    elif bulleted > 2:
        suggestions.append("This looks like a bulleted list — format as unordered list?")
    elif len(lines) > 3 and all(len(l.split()) < 10 for l in lines[:5]):
        suggestions.append("This looks like a list of items — want me to format as bullet points?")

    # Detect table-like data
    tab_lines = sum(1 for l in lines if "\t" in l or l.count(",") >= 2)
    if tab_lines > 2:
        suggestions.append("This looks like tabular data — format as a table?")

    # Detect headings
    short_caps = sum(1 for l in lines if len(l.split()) <= 5 and l[0].isupper() and not l.endswith("."))
    if short_caps > 2:
        suggestions.append("Some lines look like section headings — format with heading hierarchy?")

    # Detect key-value pairs
    kv_lines = sum(1 for l in lines if re.match(r'^[\w\s]+:\s', l))
    if kv_lines > 2:
        suggestions.append("This looks like key-value data — format as definition list or table?")

    detected_type = "unstructured"
    if numbered > 2 or bulleted > 2:
        detected_type = "list"
    elif tab_lines > 2:
        detected_type = "table"
    elif kv_lines > 2:
        detected_type = "key_value"
    elif short_caps > 2:
        detected_type = "document_with_sections"

    return {"detected_structure": detected_type, "suggestions": suggestions, "line_count": len(lines)}


# ─── TOOL U9: Ebook Creator (Patents #14, 15) ────────────────────────────────

STYLE_PROFILES = {
    "business_report": {"font": "Georgia", "size": 11, "heading_size": 16, "line_height": 1.5},
    "children_story": {"font": "Comic Sans MS", "size": 16, "heading_size": 24, "line_height": 2.0},
    "technical_doc": {"font": "Courier New", "size": 10, "heading_size": 14, "line_height": 1.4},
    "novel": {"font": "Palatino", "size": 12, "heading_size": 18, "line_height": 1.8},
    "academic": {"font": "Times New Roman", "size": 12, "heading_size": 14, "line_height": 2.0},
}


def detect_content_style(text_content: str) -> str:
    """Patent #14: Adaptive Document Styling — detect content type."""
    lower = text_content.lower()
    if any(kw in lower for kw in ["executive summary", "quarterly", "revenue", "stakeholder"]):
        return "business_report"
    if any(kw in lower for kw in ["once upon a time", "happily ever after", "chapter one"]):
        return "children_story"
    if any(kw in lower for kw in ["function", "class", "import", "def ", "var ", "const "]):
        return "technical_doc"
    if any(kw in lower for kw in ["abstract", "methodology", "hypothesis", "references", "et al"]):
        return "academic"
    return "novel"


@app.post("/api/ebook/create")
async def ebook_create(request: Request):
    """Create EPUB ebook from text/Markdown. Patents #14, #15."""
    body = await request.json()
    title = body.get("title", "Untitled")
    author = body.get("author", "Unknown")
    description = body.get("description", "")
    content_text = body.get("text", "")
    chapters = body.get("chapters", [])
    cover_base64 = body.get("cover_image_base64", "")
    if not content_text and not chapters:
        raise HTTPException(422, "text or chapters required")
    log_usage("ebook-create", len(content_text) + sum(len(c.get("content", "")) for c in chapters))

    # Patent #14: detect style
    all_content = content_text + " ".join(c.get("content", "") for c in chapters)
    style_name = detect_content_style(all_content)
    style = STYLE_PROFILES[style_name]

    book = epub.EpubBook()
    book.set_identifier(str(uuid.uuid4()))
    book.set_title(title)
    book.set_language("en")
    book.add_author(author)
    if description:
        book.add_metadata("DC", "description", description)

    # Cover image
    if cover_base64:
        try:
            cover_data = base64.b64decode(cover_base64)
            book.set_cover("cover.jpg", cover_data)
        except Exception:
            pass

    # CSS styling based on detected profile
    css_content = f"""
    body {{ font-family: {style['font']}, serif; font-size: {style['size']}pt; line-height: {style['line_height']}; }}
    h1 {{ font-size: {style['heading_size']}pt; margin-bottom: 1em; }}
    h2 {{ font-size: {style['heading_size'] - 2}pt; margin-bottom: 0.8em; }}
    p {{ margin-bottom: 0.5em; text-indent: 1.5em; }}
    code {{ font-family: monospace; background: #f4f4f4; padding: 2px 4px; }}
    """
    style_item = epub.EpubItem(uid="style", file_name="style/default.css",
                                media_type="text/css", content=css_content.encode())
    book.add_item(style_item)

    epub_chapters = []
    toc = []

    if chapters:
        for i, ch in enumerate(chapters):
            ch_title = ch.get("title", f"Chapter {i + 1}")
            ch_content = ch.get("content", "")
            # Patent #15: Convert Markdown preserving semantics
            html_content = md_lib.markdown(ch_content, extensions=["tables", "fenced_code"])
            epub_ch = epub.EpubHtml(title=ch_title, file_name=f"chapter_{i+1}.xhtml", lang="en")
            epub_ch.content = f"<h1>{ch_title}</h1>{html_content}".encode()
            epub_ch.add_item(style_item)
            book.add_item(epub_ch)
            epub_chapters.append(epub_ch)
            toc.append(epub_ch)
    else:
        # Auto-detect chapters from headings
        parts = re.split(r'^(#{1,2}\s+.+)$', content_text, flags=re.MULTILINE)
        if len(parts) > 1:
            ch_idx = 0
            for i in range(0, len(parts), 2):
                if i + 1 < len(parts):
                    ch_title = parts[i + 1].lstrip("#").strip()
                    ch_content = parts[i + 2] if i + 2 < len(parts) else ""
                else:
                    ch_title = f"Chapter {ch_idx + 1}"
                    ch_content = parts[i]
                html_content = md_lib.markdown(ch_content, extensions=["tables", "fenced_code"])
                epub_ch = epub.EpubHtml(title=ch_title, file_name=f"chapter_{ch_idx+1}.xhtml", lang="en")
                epub_ch.content = f"<h1>{ch_title}</h1>{html_content}".encode()
                epub_ch.add_item(style_item)
                book.add_item(epub_ch)
                epub_chapters.append(epub_ch)
                toc.append(epub_ch)
                ch_idx += 1
        else:
            html_content = md_lib.markdown(content_text, extensions=["tables", "fenced_code"])
            epub_ch = epub.EpubHtml(title="Content", file_name="content.xhtml", lang="en")
            epub_ch.content = f"<h1>{title}</h1>{html_content}".encode()
            epub_ch.add_item(style_item)
            book.add_item(epub_ch)
            epub_chapters.append(epub_ch)
            toc.append(epub_ch)

    book.toc = toc
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav"] + epub_chapters

    output = io.BytesIO()
    epub.write_epub(output, book)
    output.seek(0)
    return StreamingResponse(output, media_type="application/epub+zip",
                             headers={"Content-Disposition": f"attachment; filename={title.replace(' ', '_')}.epub"})


@app.post("/api/ebook/import-from-ckwriter")
async def ebook_import_from_ckwriter(request: Request):
    """CK Writer → Ebook Creator handoff endpoint."""
    body = await request.json()
    title = body.get("title", "CK Writer Export")
    author = body.get("author", "Mani Padisetti")
    text_content = body.get("text", "")
    chapters = body.get("chapters", [])
    if not text_content and not chapters:
        raise HTTPException(422, "text or chapters required")
    log_usage("ebook-ckwriter-import", len(text_content))

    # Detect style and return metadata (actual EPUB creation via /api/ebook/create)
    style = detect_content_style(text_content + " ".join(c.get("content", "") for c in chapters))
    return {
        "received": True,
        "title": title,
        "author": author,
        "chapters_count": len(chapters) if chapters else "auto-detect",
        "detected_style": style,
        "next_step": "POST /api/ebook/create with this data to generate EPUB",
    }


# ─── TOOL U10: Image Tools (Patent #18) ──────────────────────────────────────

@app.post("/api/image/resize")
async def image_resize(request: Request):
    """Resize image by pixels, percentage, or preset."""
    form = await request.form()
    upload = form.get("file")
    width = form.get("width")
    height = form.get("height")
    percentage = form.get("percentage")
    preset = form.get("preset", "")
    if not upload:
        raise HTTPException(422, "file field is required")
    content = await upload.read()
    log_usage("image-resize", len(content))
    img = Image.open(io.BytesIO(content))

    presets = {
        "thumbnail": (150, 150), "avatar": (256, 256), "social": (1200, 630),
        "hd": (1920, 1080), "4k": (3840, 2160), "passport": (413, 531),
    }

    if preset in presets:
        new_size = presets[preset]
    elif percentage:
        pct = float(percentage) / 100
        new_size = (int(img.width * pct), int(img.height * pct))
    elif width and height:
        new_size = (int(width), int(height))
    elif width:
        ratio = int(width) / img.width
        new_size = (int(width), int(img.height * ratio))
    elif height:
        ratio = int(height) / img.height
        new_size = (int(img.width * ratio), int(height))
    else:
        new_size = (img.width, img.height)

    img = img.resize(new_size, Image.LANCZOS)
    output = io.BytesIO()
    fmt = img.format or "PNG"
    if fmt == "JPEG" and img.mode == "RGBA":
        img = img.convert("RGB")
    img.save(output, format=fmt)
    output.seek(0)
    return StreamingResponse(output, media_type=f"image/{fmt.lower()}",
                             headers={"Content-Disposition": f"attachment; filename=resized.{fmt.lower()}"})


@app.post("/api/image/filter")
async def image_filter(request: Request):
    """Apply filters: brightness, contrast, grayscale, blur, sharpen, sepia, invert."""
    form = await request.form()
    upload = form.get("file")
    filter_type = form.get("filter", "grayscale")
    intensity = float(form.get("intensity", "1.0"))
    if not upload:
        raise HTTPException(422, "file field is required")
    content = await upload.read()
    log_usage("image-filter", len(content))
    img = Image.open(io.BytesIO(content))

    from PIL import ImageFilter, ImageEnhance, ImageOps

    if filter_type == "grayscale":
        img = ImageOps.grayscale(img)
    elif filter_type == "sepia":
        img = ImageOps.grayscale(img)
        img = ImageOps.colorize(img, "#704214", "#C0A080")
    elif filter_type == "invert":
        if img.mode == "RGBA":
            r, g, b, a = img.split()
            rgb = Image.merge("RGB", (r, g, b))
            rgb = ImageOps.invert(rgb)
            img = Image.merge("RGBA", (*rgb.split(), a))
        else:
            img = ImageOps.invert(img.convert("RGB"))
    elif filter_type == "blur":
        img = img.filter(ImageFilter.GaussianBlur(radius=int(intensity * 3)))
    elif filter_type == "sharpen":
        img = img.filter(ImageFilter.SHARPEN)
    elif filter_type == "brightness":
        img = ImageEnhance.Brightness(img).enhance(intensity)
    elif filter_type == "contrast":
        img = ImageEnhance.Contrast(img).enhance(intensity)
    elif filter_type == "saturation":
        img = ImageEnhance.Color(img).enhance(intensity)

    output = io.BytesIO()
    fmt = "PNG" if img.mode == "RGBA" else "JPEG"
    if fmt == "JPEG" and img.mode != "RGB":
        img = img.convert("RGB")
    img.save(output, format=fmt)
    output.seek(0)
    return StreamingResponse(output, media_type=f"image/{fmt.lower()}",
                             headers={"Content-Disposition": f"attachment; filename=filtered.{fmt.lower()}"})


@app.post("/api/image/analyse")
async def image_analyse(request: Request):
    """Patent #18: Context-Aware Batch Processing — analyse image characteristics."""
    content, filename = await get_upload(request)
    log_usage("image-analyse", len(content))
    img = Image.open(io.BytesIO(content))

    # Detect image type for context-aware processing
    aspect = img.width / max(img.height, 1)
    if 0.6 < aspect < 0.85:
        img_type = "portrait"
        compression_advice = "Use moderate compression, preserve skin tones"
    elif aspect > 1.5:
        img_type = "panorama"
        compression_advice = "Use balanced compression"
    elif aspect > 1.2:
        img_type = "landscape"
        compression_advice = "Standard compression works well"
    else:
        img_type = "square"
        compression_advice = "Standard compression"

    # Check if it looks like a screenshot (high contrast, sharp edges)
    is_screenshot = img.width > 800 and img.mode in ("RGB", "RGBA")
    if is_screenshot:
        grey = img.convert("L")
        histogram = grey.histogram()
        peaks = sum(1 for i, v in enumerate(histogram) if v > img.width * img.height * 0.05)
        if peaks < 10:
            img_type = "screenshot"
            compression_advice = "Use PNG to preserve text sharpness"

    return {
        "filename": filename,
        "width": img.width,
        "height": img.height,
        "aspect_ratio": round(aspect, 2),
        "mode": img.mode,
        "format": img.format,
        "file_size_kb": round(len(content) / 1024, 1),
        "detected_type": img_type,
        "compression_advice": compression_advice,
    }


# ─── TOOL U11: E-Signature (Patent #17) ──────────────────────────────────────

@app.post("/api/signature/save")
async def signature_save(request: Request):
    """Save a signature for reuse."""
    body = await request.json()
    name = body.get("name", "")
    sig_type = body.get("type", "drawn")  # drawn, typed, uploaded
    sig_data = body.get("data", "")  # base64 image data or text
    if not name or not sig_data:
        raise HTTPException(422, "name and data are required")
    log_usage("signature-save", len(sig_data))

    db = SessionLocal()
    try:
        db.execute(text(
            "INSERT INTO signatures (name, signature_type, signature_data) VALUES (:n, :t, :d)"
        ), {"n": name, "t": sig_type, "d": sig_data[:50000]})
        db.commit()
    finally:
        db.close()
    return {"saved": True, "name": name, "type": sig_type}


@app.get("/api/signature/list")
async def signature_list():
    """List saved signatures."""
    db = SessionLocal()
    try:
        rows = db.execute(text(
            "SELECT id, name, signature_type, created_at FROM signatures ORDER BY created_at DESC"
        )).fetchall()
    finally:
        db.close()
    return {"signatures": [{"id": r[0], "name": r[1], "type": r[2],
                            "created_at": r[3].isoformat() if r[3] else None} for r in rows]}


@app.post("/api/signature/detect-fields")
async def signature_detect_fields(request: Request):
    """Patent #17: AI Signature Field Placement — detect where to sign in a PDF."""
    content, filename = await get_upload(request)
    log_usage("signature-detect-fields", len(content))
    reader = PdfReader(io.BytesIO(content))

    fields = []
    for i, page in enumerate(reader.pages):
        txt = (page.extract_text() or "").lower()
        if "signature" in txt or "sign here" in txt or "signed" in txt:
            fields.append({"page": i + 1, "field_type": "signature",
                          "hint": "Signature field detected"})
        if "initial" in txt or "initials" in txt:
            fields.append({"page": i + 1, "field_type": "initials",
                          "hint": "Initials field detected"})
        if "date" in txt and ("sign" in txt or "witness" in txt):
            fields.append({"page": i + 1, "field_type": "date",
                          "hint": "Date field near signature detected"})

    return {
        "filename": filename,
        "pages": len(reader.pages),
        "detected_fields": fields,
        "field_count": len(fields),
    }


# ─── TOOL U12: Markdown Editor (Patent #16) ──────────────────────────────────

@app.post("/api/markdown/preview")
async def markdown_preview(request: Request):
    """Render Markdown to HTML with live preview."""
    body = await request.json()
    md_text = body.get("text", "")
    if not md_text:
        raise HTTPException(422, "text is required")
    log_usage("markdown-preview", len(md_text))
    html = md_lib.markdown(md_text, extensions=["tables", "fenced_code", "toc", "nl2br"])
    words = md_text.split()
    return {
        "html": html,
        "word_count": len(words),
        "reading_time_mins": max(1, round(len(words) / 238)),
    }


@app.post("/api/markdown/export-html")
async def markdown_export_html(request: Request):
    """Export Markdown as standalone HTML file."""
    body = await request.json()
    md_text = body.get("text", "")
    title = body.get("title", "Document")
    if not md_text:
        raise HTTPException(422, "text is required")
    log_usage("markdown-export-html", len(md_text))
    html_body = md_lib.markdown(md_text, extensions=["tables", "fenced_code", "toc"])
    full_html = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>{title}</title>
<style>body{{font-family:Georgia,serif;max-width:800px;margin:2em auto;padding:0 1em;line-height:1.6;}}
code{{background:#f4f4f4;padding:2px 6px;border-radius:3px;font-family:monospace;}}
pre code{{display:block;padding:1em;overflow-x:auto;}}
table{{border-collapse:collapse;width:100%;}}th,td{{border:1px solid #ddd;padding:8px;text-align:left;}}
th{{background:#f4f4f4;}}</style></head>
<body><h1>{title}</h1>{html_body}</body></html>"""
    return Response(content=full_html, media_type="text/html",
                    headers={"Content-Disposition": f"attachment; filename={title.replace(' ', '_')}.html"})


@app.post("/api/markdown/export-docx")
async def markdown_export_docx(request: Request):
    """Patent #16: Semantic Markdown-to-Word Mapping — export as .docx with proper styles."""
    body = await request.json()
    md_text = body.get("text", "")
    title = body.get("title", "Document")
    if not md_text:
        raise HTTPException(422, "text is required")
    log_usage("markdown-export-docx", len(md_text))

    doc = DocxDocument()
    doc.add_heading(title, 0)

    for line in md_text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue

        # Patent #16: Semantic mapping — headings carry proper Word styles
        if stripped.startswith("# "):
            doc.add_heading(stripped[2:], level=1)
        elif stripped.startswith("## "):
            doc.add_heading(stripped[3:], level=2)
        elif stripped.startswith("### "):
            doc.add_heading(stripped[4:], level=3)
        elif stripped.startswith("```"):
            continue  # Skip code fence markers
        elif stripped.startswith("- ") or stripped.startswith("* "):
            doc.add_paragraph(stripped[2:], style="List Bullet")
        elif re.match(r'^\d+[.)]\s', stripped):
            doc.add_paragraph(re.sub(r'^\d+[.)]\s', '', stripped), style="List Number")
        elif stripped.startswith("|") and "|" in stripped[1:]:
            # Table row — simplified
            cells = [c.strip() for c in stripped.split("|") if c.strip() and c.strip() != "---"]
            if cells and not all(set(c) <= {"-", ":"} for c in cells):
                p = doc.add_paragraph()
                p.add_run("  |  ".join(cells)).font.name = "Consolas"
        elif stripped.startswith("> "):
            p = doc.add_paragraph(stripped[2:])
            p.paragraph_format.left_indent = Inches(0.5)
            p.runs[0].font.italic = True
        else:
            p = doc.add_paragraph()
            # Parse inline formatting
            parts = re.split(r'(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)', stripped)
            for part in parts:
                if part.startswith("**") and part.endswith("**"):
                    run = p.add_run(part[2:-2])
                    run.bold = True
                elif part.startswith("*") and part.endswith("*"):
                    run = p.add_run(part[1:-1])
                    run.italic = True
                elif part.startswith("`") and part.endswith("`"):
                    run = p.add_run(part[1:-1])
                    run.font.name = "Consolas"
                    run.font.size = Pt(9)
                else:
                    p.add_run(part)

    output = io.BytesIO()
    doc.save(output)
    output.seek(0)
    return StreamingResponse(output,
                             media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                             headers={"Content-Disposition": f"attachment; filename={title.replace(' ', '_')}.docx"})


# ─── TOOL U13: JSON/CSV Converter ────────────────────────────────────────────

@app.post("/api/json/format")
async def json_format(request: Request):
    """Format, validate, and pretty print JSON."""
    body = await request.json()
    raw = body.get("data", "")
    mode = body.get("mode", "pretty")  # pretty, minify, validate
    if not raw:
        raise HTTPException(422, "data is required")
    log_usage("json-format", len(raw) if isinstance(raw, str) else 0)

    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as e:
            return {"valid": False, "error": str(e), "line": e.lineno, "column": e.colno}
    else:
        parsed = raw

    if mode == "minify":
        result = json.dumps(parsed, separators=(",", ":"), default=str)
    elif mode == "validate":
        return {"valid": True, "type": type(parsed).__name__,
                "keys": list(parsed.keys()) if isinstance(parsed, dict) else None,
                "length": len(parsed) if isinstance(parsed, (list, dict)) else None}
    else:
        result = json.dumps(parsed, indent=2, default=str)

    return {"valid": True, "result": result}


@app.post("/api/json/query")
async def json_query(request: Request):
    """JSON path query — extract nested values."""
    body = await request.json()
    data = body.get("data")
    path = body.get("path", "")
    if data is None:
        raise HTTPException(422, "data is required")
    log_usage("json-query", 0)

    if isinstance(data, str):
        data = json.loads(data)

    # Simple dot-notation path traversal
    current = data
    parts = [p for p in path.split(".") if p]
    for part in parts:
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                current = None
        else:
            current = None
        if current is None:
            break

    return {"path": path, "result": current, "type": type(current).__name__ if current is not None else "null"}


@app.post("/api/json/schema")
async def json_schema_infer(request: Request):
    """Infer schema from JSON data — detect column types."""
    body = await request.json()
    data = body.get("data")
    if data is None:
        raise HTTPException(422, "data is required")
    log_usage("json-schema", 0)

    if isinstance(data, str):
        data = json.loads(data)

    def infer_type(value):
        if value is None:
            return "null"
        if isinstance(value, bool):
            return "boolean"
        if isinstance(value, int):
            return "integer"
        if isinstance(value, float):
            return "number"
        if isinstance(value, str):
            if re.match(r'^\d{4}-\d{2}-\d{2}', value):
                return "date"
            if re.match(r'^[\w.+-]+@[\w-]+\.[\w.]+$', value):
                return "email"
            if re.match(r'^https?://', value):
                return "url"
            return "string"
        if isinstance(value, list):
            return "array"
        if isinstance(value, dict):
            return "object"
        return "unknown"

    schema = {}
    if isinstance(data, list) and data:
        sample = data[0] if isinstance(data[0], dict) else {"value": data[0]}
        for key, value in sample.items():
            schema[key] = infer_type(value)
    elif isinstance(data, dict):
        for key, value in data.items():
            schema[key] = infer_type(value)

    return {"schema": schema, "record_count": len(data) if isinstance(data, list) else 1}


@app.post("/api/csv/to-json")
async def csv_to_json(request: Request):
    """Convert CSV to JSON."""
    body = await request.json()
    csv_data = body.get("data", "")
    if not csv_data:
        raise HTTPException(422, "data is required")
    log_usage("csv-to-json", len(csv_data))
    reader_csv = csv.DictReader(io.StringIO(csv_data))
    records = list(reader_csv)
    return {"records": records, "count": len(records), "columns": list(records[0].keys()) if records else []}


@app.post("/api/json/to-csv")
async def json_to_csv(request: Request):
    """Convert JSON to CSV (flatten nested objects)."""
    body = await request.json()
    data = body.get("data")
    if data is None:
        raise HTTPException(422, "data is required")
    log_usage("json-to-csv", 0)

    if isinstance(data, str):
        data = json.loads(data)
    if isinstance(data, dict):
        data = [data]

    def flatten(obj, prefix=""):
        items = {}
        if isinstance(obj, dict):
            for k, v in obj.items():
                new_key = f"{prefix}{k}" if not prefix else f"{prefix}.{k}"
                if isinstance(v, (dict, list)):
                    items.update(flatten(v, new_key))
                else:
                    items[new_key] = v
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                items.update(flatten(v, f"{prefix}[{i}]"))
        else:
            items[prefix] = obj
        return items

    flat_records = [flatten(record) for record in data]
    if not flat_records:
        return {"csv": "", "records": 0}

    all_keys = list(dict.fromkeys(k for r in flat_records for k in r.keys()))
    output_csv = io.StringIO()
    writer_csv = csv.DictWriter(output_csv, fieldnames=all_keys)
    writer_csv.writeheader()
    writer_csv.writerows(flat_records)
    return {"csv": output_csv.getvalue(), "records": len(flat_records), "columns": all_keys}


# ─── LLM ROUTER (Patents #19-23) ─────────────────────────────────────────────

TASK_COMPLEXITY = {
    "summarise": "simple",
    "translate": "simple",
    "classify": "simple",
    "extract": "simple",
    "format": "simple",
    "analyse": "medium",
    "compare": "medium",
    "explain": "medium",
    "generate": "medium",
    "rewrite": "medium",
    "reason": "complex",
    "code_review": "complex",
    "strategy": "complex",
    "research": "complex",
    "creative": "complex",
}

MODEL_COSTS = {
    "ollama": {"cost_per_1k": 0.0, "quality": 0.7, "speed": "fast"},
    "haiku": {"cost_per_1k": 0.00025, "quality": 0.85, "speed": "fast"},
    "sonnet": {"cost_per_1k": 0.003, "quality": 0.95, "speed": "medium"},
}

_routing_cache = {}  # Patent #22: semantic response cache


@app.post("/api/llm/route")
async def llm_route(request: Request):
    """Patents #19-23: Multi-dimensional LLM routing with adaptive learning."""
    body = await request.json()
    task = body.get("task", "")
    task_type = body.get("task_type", "").lower()
    criticality = body.get("criticality", "normal").lower()  # low, normal, high, critical
    domain = body.get("domain", "general").lower()
    if not task:
        raise HTTPException(422, "task is required")
    log_usage("llm-route", len(task))

    # Patent #19: Multi-Dimensional Task Routing
    complexity = TASK_COMPLEXITY.get(task_type, "medium")

    # Override by criticality
    if criticality in ("high", "critical"):
        complexity = "complex"
    elif criticality == "low" and complexity != "complex":
        complexity = "simple"

    # Patent #20: Check routing history for adaptive improvement
    db = SessionLocal()
    try:
        past = db.execute(text(
            "SELECT model_used, AVG(quality_score) as avg_q FROM llm_routing_log "
            "WHERE task_type = :tt GROUP BY model_used ORDER BY avg_q DESC LIMIT 1"
        ), {"tt": task_type}).fetchone()
        learned_model = past[0] if past and past[1] and past[1] > 0.8 else None
    except Exception:
        learned_model = None
    finally:
        db.close()

    # Patent #23: Quality-Cost Pareto Optimisation
    if complexity == "simple":
        model = "ollama"
    elif complexity == "medium":
        model = "haiku"
    else:
        model = "sonnet"

    # Use learned preference if available
    if learned_model and criticality != "critical":
        model = learned_model

    # Patent #22: Check semantic cache
    cache_key = hashlib.md5(f"{task_type}:{task[:100]}".encode()).hexdigest()
    cached = _routing_cache.get(cache_key)

    cost = MODEL_COSTS[model]

    # Patent #21: Task Decomposition for complex tasks
    sub_tasks = []
    if complexity == "complex":
        if len(task) > 500:
            # Suggest decomposition
            sub_tasks = [
                {"step": 1, "task": "Extract key requirements", "model": "ollama"},
                {"step": 2, "task": "Analyse and reason", "model": "sonnet"},
                {"step": 3, "task": "Format output", "model": "ollama"},
            ]

    # Log routing decision
    db = SessionLocal()
    try:
        db.execute(text(
            "INSERT INTO llm_routing_log (task_type, complexity, model_used, cost_estimate, cached) "
            "VALUES (:tt, :c, :m, :cost, :cached)"
        ), {"tt": task_type, "c": complexity, "m": model, "cost": cost["cost_per_1k"], "cached": bool(cached)})
        db.commit()
    except Exception:
        pass
    finally:
        db.close()

    return {
        "recommended_model": model,
        "complexity": complexity,
        "criticality": criticality,
        "cost_per_1k_tokens": cost["cost_per_1k"],
        "quality_estimate": cost["quality"],
        "speed": cost["speed"],
        "cached_response_available": bool(cached),
        "sub_tasks": sub_tasks if sub_tasks else None,
        "routing_rationale": f"{complexity} task routed to {model} (cost: ${cost['cost_per_1k']}/1k tokens)",
    }


@app.get("/api/llm/stats")
async def llm_stats():
    """LLM routing statistics — Patent #20 adaptive learning data."""
    db = SessionLocal()
    try:
        total = db.execute(text("SELECT COUNT(*) FROM llm_routing_log")).scalar() or 0
        by_model = db.execute(text(
            "SELECT model_used, COUNT(*), AVG(cost_estimate) FROM llm_routing_log "
            "GROUP BY model_used"
        )).fetchall()
        cached = db.execute(text(
            "SELECT COUNT(*) FROM llm_routing_log WHERE cached = TRUE"
        )).scalar() or 0
    finally:
        db.close()

    return {
        "total_routes": total,
        "by_model": {r[0]: {"count": r[1], "avg_cost": round(r[2] or 0, 6)} for r in by_model},
        "cache_hit_rate": round(cached / max(total, 1) * 100, 1),
        "cost_savings_from_routing": f"${round(total * 0.003 - sum((r[1] * (r[2] or 0)) for r in by_model), 4)} saved vs always using Sonnet",
    }


# ─── ELAINE Summary ───

@app.get("/api/elaine/summary")
async def elaine_summary():
    """Summary for ELAINE morning briefing."""
    db = SessionLocal()
    try:
        rows = db.execute(text("""
            SELECT tool_name, COUNT(*) as uses
            FROM tool_usage
            WHERE used_at > NOW() - INTERVAL '7 days'
            GROUP BY tool_name
            ORDER BY uses DESC LIMIT 3
        """)).fetchall()
    finally:
        db.close()
    top = [r[0] for r in rows]
    return {
        "app": "Swiss Army Knife",
        "type": "text_tools",
        "top_tools_this_week": top,
        "most_used": top[0] if top else "none",
        "summary": (
            f"Swiss Army Knife: {top[0]} used most this week."
            if top else "Swiss Army Knife: no usage this week."
        ),
    }


# ─── NGINX Subpath Routes ───

# NGINX subpath routes handled by strip_subpath middleware above


# ─── Stats ───

@app.get("/api/stats")
async def stats():
    db = SessionLocal()
    total = db.query(func.count(ToolUsage.id)).scalar() or 0
    by_tool = db.query(
        ToolUsage.tool_name, func.count(ToolUsage.id)
    ).group_by(ToolUsage.tool_name).all()
    db.close()
    return {
        "total_uses": total,
        "by_tool": {t: c for t, c in by_tool},
    }


# ─── Tools List ───

@app.get("/api/tools")
async def list_tools():
    return {"tools": [
        {"id": 1, "name": "Word Count", "endpoint": "/api/word-count", "description": "Word count, reading time, and text statistics"},
        {"id": 2, "name": "Text to Speech", "endpoint": "/api/text-to-speech", "description": "Convert text to speech via Helsinki"},
        {"id": 3, "name": "Quote Extractor", "endpoint": "/api/quote-extract", "description": "Extract quotes from pasted text"},
        {"id": 4, "name": "Acronym Expander", "endpoint": "/api/acronym-expand", "description": "Find and expand acronyms"},
        {"id": 5, "name": "Readability Scorer", "endpoint": "/api/readability", "description": "Flesch-Kincaid and other readability scores"},
        {"id": 6, "name": "Plagiarism Checker", "endpoint": "/api/plagiarism-check", "description": "Structure analysis for copy-paste detection"},
        {"id": 7, "name": "Cliché Detector", "endpoint": "/api/cliche-detect", "description": "Find overused business clichés"},
        {"id": 8, "name": "Passive Voice", "endpoint": "/api/passive-voice", "description": "Highlight passive voice constructions"},
        {"id": 9, "name": "Sentence Complexity", "endpoint": "/api/sentence-complexity", "description": "Analyse sentence complexity and length"},
        {"id": 10, "name": "Vocabulary Diversity", "endpoint": "/api/vocabulary-score", "description": "Type-token ratio and vocabulary richness"},
        {"id": 11, "name": "Tone Detector", "endpoint": "/api/tone-detect", "description": "Detect formal, informal, aggressive, or neutral tone"},
        {"id": 12, "name": "Oxford Comma", "endpoint": "/api/oxford-comma", "description": "Find and fix missing Oxford commas"},
        {"id": 13, "name": "PDF Master", "endpoint": "/api/pdf/*", "description": "PDF info, merge, split, rotate, extract text, detect PII, watermark"},
        {"id": 14, "name": "Format Converter", "endpoint": "/api/convert/*", "description": "Image and data format conversion with intent suggestion"},
        {"id": 15, "name": "Document Scanner/OCR", "endpoint": "/api/ocr/*", "description": "Text extraction and document type detection"},
        {"id": 16, "name": "File Compressor", "endpoint": "/api/compress/*", "description": "Image compression, preview, intent suggestion, ZIP creation"},
        {"id": 17, "name": "File Comparison", "endpoint": "/api/compare/*", "description": "Text diff with risk scoring, JSON structural diff"},
        {"id": 18, "name": "Clipboard Manager", "endpoint": "/api/clipboard/*", "description": "Save, history, pin, cross-app transform"},
        {"id": 19, "name": "QR Code Generator/Reader", "endpoint": "/api/qr/*", "description": "Generate QR codes (URL, email, WiFi, vCard) and read from images"},
        {"id": 20, "name": "Text Transformer", "endpoint": "/api/transform/*", "description": "Case conversion, encoding, text operations, structure detection"},
        {"id": 21, "name": "Ebook Creator", "endpoint": "/api/ebook/*", "description": "Create EPUB with adaptive styling, CK Writer import"},
        {"id": 22, "name": "Image Tools", "endpoint": "/api/image/*", "description": "Resize, filter, analyse images"},
        {"id": 23, "name": "E-Signature", "endpoint": "/api/signature/*", "description": "Save signatures, detect signature fields in PDFs"},
        {"id": 24, "name": "Markdown Editor", "endpoint": "/api/markdown/*", "description": "Preview, export to HTML, export to DOCX"},
        {"id": 25, "name": "JSON/CSV Converter", "endpoint": "/api/json/* + /api/csv/*", "description": "Format, query, schema, CSV/JSON conversion"},
        {"id": 26, "name": "LLM Router", "endpoint": "/api/llm/*", "description": "Multi-dimensional task routing with quality-cost optimisation"},
    ]}


# ─── Dashboard ───

@app.get("/", response_class=HTMLResponse)
async def dashboard():
    with open("/home/mani/swissarmy/dashboard.html", "r") as f:
        return HTMLResponse(f.read())


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5014)
