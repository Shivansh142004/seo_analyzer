# Scanline — Custom SEO Audit Engine

A self-built, Woorank-style SEO analysis tool. **No Woorank API and no paid third-party SEO API is used anywhere** — every check is implemented from scratch on top of `requests` + `BeautifulSoup` (both free, open-source).

Stack: **Django + Django REST Framework** (backend/API), **SQLite** (default DB, swappable to Postgres), **vanilla HTML/CSS/JS** (frontend), **Docker** (containerized deployment).

---

## 1. Backend Architecture

```
Browser (index.html)
      │  fetch()
      ▼
Django REST Framework API  ──────────────►  AnalysisJob (SQL model)
      │  POST /api/analyze/                     id, url, status,
      │  spawns background thread                4 category scores,
      │                                          full JSON report
      ▼
analyzer/tasks.py (async runner)
      │
      ▼
analyzer/crawler.py  ──► fetches HTML, robots.txt, sitemap.xml
      │                  parses with BeautifulSoup
      ▼
analyzer/scoring.py  ──► converts raw report into 4 category scores
      │                  + weighted overall score
      ▼
AnalysisJob.report saved, status → "completed"
      │
      ▼
GET /api/results/:id/  ──► polled by frontend every 1s until done
```

**Why threading instead of Celery?** The `POST /api/analyze/` endpoint must return
immediately with a job ID (per the spec) while the actual crawl runs in the
background. A daemon `threading.Thread` gives real async behavior without
requiring a Redis broker + worker process, which keeps the app deployable as a
single free-tier web service on Render/Railway. The `AnalysisJob` model is the
job queue itself (status: `pending → running → completed/failed`). For
higher-throughput production use, `tasks.py` is a single, isolated file that
can be swapped for a Celery task with the exact same function signature — no
other code changes needed.

### Data flow / files
| File | Responsibility |
|---|---|
| `analyzer/models.py` | `AnalysisJob` — the job/results record (SQL) |
| `analyzer/crawler.py` | All crawling + raw data extraction (no scoring logic) |
| `analyzer/scoring.py` | Pure functions: raw report → 4 scores + overall score |
| `analyzer/tasks.py` | Background thread orchestration |
| `analyzer/views.py` | `AnalyzeView`, `ResultsView`, `JobListView` (DRF `APIView`s) |
| `templates/index.html` | Single-page frontend (fetch + poll, no framework needed) |

---

## 2. API Documentation

### `POST /api/analyze/`
Starts a new analysis job. Returns immediately (HTTP 202) — does not wait for the crawl to finish.

**Request body**
```json
{ "url": "example.com" }
```

**Response `202 Accepted`**
```json
{ "id": "7feb69ba-44ca-4f6c-8c9b-f172cf7ede03", "status": "pending", "url": "example.com" }
```

### `GET /api/results/:id/`
Returns the job's current status. Poll this until `status` is `completed` or `failed`.

**Response while running**
```json
{ "id": "...", "status": "running", "report": null }
```

**Response when completed** — `report` contains the full structured audit: `meta`, `headings`, `images`, `links`, `robots_txt`, `sitemap`, `structured_data`, `social_meta`, `content`, `performance`, and `scores` (see below).

### `GET /api/jobs/`
Lists the 25 most recent jobs (id, url, status, overall_score) — powers the "recent scans" panel in the UI.

---

## 3. SEO Scoring Explanation

Four category scores (each 0–100), combined into a weighted overall score:

| Category | Weight | What it checks |
|---|---|---|
| Technical | 30% | HTTPS, robots.txt, sitemap.xml, canonical tag, indexability (`noindex`), mobile viewport meta, structured data |
| On-Page | 30% | Title length (10–60 chars), meta description length (50–160 chars), single H1, subheading usage, image alt-text coverage, internal/external link presence |
| Performance | 20% | Response time, page weight (KB), compression (gzip/br), HTTP status |
| Content | 20% | Word count, top-keyword density (flags stuffing >3.5%), Flesch Reading Ease |

`Overall = 0.30×Technical + 0.30×OnPage + 0.20×Performance + 0.20×Content`

Every individual rule and its point value is documented inline in
`analyzer/scoring.py`, and the full breakdown (which checks passed/failed) is
returned in `report.scores.score_breakdown` for transparency — nothing is a
black box.

**Note on Performance:** this uses response-time + page-weight as a proxy for
speed (real, measurable, and free). A true Lighthouse/Core Web Vitals run
requires headless Chrome; see section 6 for how to plug that in.

---

## 4. Local Setup

```bash
git clone <your-repo-url>
cd seo_analyzer
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py runserver
```
Visit `http://localhost:8000`.

## 5. Docker

```bash
docker compose up --build
```
Visit `http://localhost:8000`.

## 6. Deployment (Render — matches free-tier web service model)

1. Push this repo to GitHub.
2. Render → New → Web Service → connect the repo.
3. Build command: `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate`
4. Start command: `gunicorn seo_analyzer.wsgi:application --bind 0.0.0.0:$PORT`
5. Environment variables: `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS=<your-render-domain>`.
6. (Optional, recommended for production) Add a free Render Postgres instance and set `DATABASE_URL` — SQLite works but isn't ideal for concurrent writes across dynos.

**Optional: real Lighthouse integration.** If your host supports installing
Node + Chrome (e.g. a Docker-based Render service), you can add a
`analyzer/lighthouse_runner.py` that shells out to
`npx lighthouse <url> --output=json` via `subprocess`, parse the Core Web
Vitals from its JSON output, and merge them into `performance_score` in
`scoring.py`. This was left as an optional extension since free hosting tiers
often don't ship headless Chrome by default.

---

## 7. Restrictions Compliance

- ❌ No Woorank API used.
- ❌ No paid SEO API used.
- ✅ Only free/open-source: Django, DRF, `requests`, `beautifulsoup4`, `lxml`, `textstat`.
- ✅ All crawling and scoring logic is custom-written (see `crawler.py`, `scoring.py`).
