## AMTL Knowledge Base
Before starting any sprint, read:
  /mnt/nas/amtl-code/AMTL-WHAT-WE-KNOW.md
  /mnt/nas/amtl-code/AMTL-DEFERRED-DECISIONS.md
Check all three for the app name before writing a single line of code.

# Swiss Army Knife — 12 CK Text Tools

**Port:** 5014
**Author:** Mani Padisetti / Almost Magic Tech Lab
**Stack:** FastAPI + PostgreSQL (5433) + Vanilla JS SPA + textstat

## Architecture
- main.py — FastAPI app, all 12 tool endpoints, health, dashboard
- dashboard.html — Locked UI (dark/light theme, 3x4 tool grid)
- beast_test.py — 28 integration tests
- PostgreSQL database: swissarmy on port 5433
- systemd service: amtl-swissarmy
- NGINX subpath: /swissarmy/

## 12 Tools
1. Word Count + Reading Time — /api/word-count
2. Text to Speech (Helsinki stub) — /api/text-to-speech
3. Quote Extractor — /api/quote-extract
4. Acronym Expander — /api/acronym-expand
5. Readability Scorer (Flesch-Kincaid) — /api/readability
6. Plagiarism Checker (structure analysis) — /api/plagiarism-check
7. Cliché Detector — /api/cliche-detect
8. Passive Voice Highlighter — /api/passive-voice
9. Sentence Complexity Analyser — /api/sentence-complexity
10. Vocabulary Diversity Score — /api/vocabulary-score
11. Tone Detector — /api/tone-detect
12. Oxford Comma Enforcer — /api/oxford-comma

## Standards
- Australian English throughout
- Dark mode default (#0A0E14), gold accent (#C9944A)
- NGINX subpath routing: /swissarmy/
- PostgreSQL port 5433, database swissarmy, user amtl
