# Author: Mani Padisetti
"""Swiss Army Knife — 12 CK Text Tools in One Place."""

import re
import uuid
import math
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from collections import Counter

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import create_engine, Column, String, Integer, DateTime, text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import sessionmaker, declarative_base

import textstat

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

app = FastAPI(title="Swiss Army Knife", version="1.0.0", lifespan=lifespan)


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
        "version": "1.0.0", "timestamp": datetime.now(timezone.utc).isoformat(),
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


# ─── ELAINE Summary ───

@app.get("/swissarmy/api/elaine/summary")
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

@app.get("/swissarmy/health")
@app.get("/swissarmy/api/health")
async def swissarmy_health():
    return await health()


@app.get("/swissarmy/", response_class=HTMLResponse)
async def swissarmy_dashboard():
    return await dashboard()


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
    ]}


# ─── Dashboard ───

@app.get("/", response_class=HTMLResponse)
async def dashboard():
    with open("/home/mani/swissarmy/dashboard.html", "r") as f:
        return HTMLResponse(f.read())


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5014)
