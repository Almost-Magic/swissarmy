# Swiss Army Knife — Almost Brilliant Open-Source Utility Suite

> Free, open-source (MIT Licence) everyday text and utility tools packaged under **Almost Brilliant** by Almost Magic Tech Lab (AMTL).
**Author:** Mani Padisetti
**Organisation:** Almost Magic Tech Lab (AMTL)
**Port:** 5014
**Version:** 1.0.0

## What It Does
12 text analysis tools accessible via API and dashboard:
- Word Count — words, chars, sentences, paragraphs, reading/speaking time
- Text-to-Speech — stub for Helsinki integration
- Quote Extract — pull quoted text from content
- Acronym Expand — 40+ acronyms including AU-specific (ABN, GST, ATO, BAS)
- Readability — Flesch, Gunning Fog, Coleman-Liau, Dale-Chall and more
- Plagiarism Check — structural analysis (uniformity, repeated phrases)
- Cliche Detect — 38 business cliches with density scoring
- Passive Voice — regex detection of passive constructions
- Sentence Complexity — per-sentence word and clause counts
- Vocabulary Score — type-token ratio, hapax legomena
- Tone Detect — formal/informal/aggressive/neutral + sentiment
- Oxford Comma — find and fix missing Oxford commas

## Stack
- Python 3.12 / FastAPI
- textstat for readability scoring
- No database required
- No external API calls

## Start
```bash
cd /home/mani/swissarmy
uvicorn main:app --host 0.0.0.0 --port 5014
```

## Test
```bash
python3 -m pytest beast_test.py -v --tb=short
```

## Endpoints
- `GET /health` — health check
- `GET /` — dashboard HTML
- `POST /api/{tool}` — each of the 12 tools

## Deployment
- systemd: `amtl-swissarmy`
- NGINX: `/swissarmy/` → `localhost:5014`
