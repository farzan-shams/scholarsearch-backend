# ScholarSearch — Backend

A search engine for academic papers. This repo is the API and data pipeline: it ingests papers from three sources into one PostgreSQL database, resolves duplicates across those sources, and serves full-text search, facets, autocomplete, citation lookups and user accounts over a FastAPI service.

Frontend: [scholarsearch-frontend](https://github.com/farzan-shams/scholarsearch-frontend)

> Status: in active development. See [Roadmap](#roadmap) for what's in progress.

## Corpus

| Metric | Count |
| --- | --- |
| Papers | 3,069,998 |
| Papers from arXiv (Kaggle metadata dump) | 3,064,703 |
| Papers from OpenAlex | 5,020 |
| Papers from Semantic Scholar | 2,359 |
| Papers linked across 2+ sources by the resolver | 2,070 |
| Papers with an open-access PDF | 100% (non-OA papers are excluded by design) |

Numbers come from `python -m scripts.corpus_report`.

## Architecture

```mermaid
flowchart LR
    A[arXiv metadata dump] --> M1[kaggle_arxiv_mapper]
    B[OpenAlex API] --> M2[mapper]
    C[Semantic Scholar API] --> M3[semantic_scholar_mapper]
    M1 --> CW[CanonicalWork]
    M2 --> CW
    M3 --> CW
    CW --> R[Resolver: source ID → DOI → secondary IDs → fuzzy title]
    R --> AR[Author resolution: ORCID → name + shared co-author]
    AR --> PG[(PostgreSQL)]
    PG --> API[FastAPI]
    API --> FE[Next.js frontend]
```

- **Canonical schema.** Each source has a mapper that turns its records into one `CanonicalWork` dataclass, so the ingestion core never sees source-specific formats.
- **Entity resolution.** Before inserting, `app/ingestion/resolver.py` looks for an existing paper in tiers: the same source ID, then DOI, then secondary IDs (for example an arXiv ID reported by another source), then, for records without a DOI, a fuzzy title match. The fuzzy tier uses a `pg_trgm` index to fetch candidates, then requires title similarity ≥ 0.85, years within one of each other, and a matching first-author surname.
- **Author disambiguation.** Authors are matched by ORCID when present. Otherwise a same-name author is reused only if it already shares a co-author with the incoming paper. A Postgres advisory lock on the name prevents parallel workers from creating the same author twice.
- **Parallel ingestion.** `scripts/ingest_kaggle_arxiv_parallel.py` splits the multi-GB arXiv dump into fixed partitions processed by a process pool, with per-partition checkpoint files so an interrupted run resumes where it stopped.

## Search

- Full-text search uses a stored, generated `tsvector` column weighted title (A) > abstract (B) > authors (C), with a GIN index, ranked by `ts_rank`.
- Filters: year range, has DOI, minimum citations, venue. Sorting: relevance, citations or recency. Browse mode (no query) sorts by citations or recency.
- Results collapse near-duplicates (same normalized title, year within one, same first author).
- Facets return the top authors, top venues and a year histogram for the current query and filters.
- Autocomplete suggests titles, prefix matches first.

## Tech stack

Python, FastAPI, PostgreSQL 16 (`tsvector`, GIN, `pg_trgm`), SQLAlchemy 2, Alembic, httpx, PyMuPDF and OpenCV (figure extraction from open-access PDFs), JWT (python-jose) and bcrypt (passlib), Resend (transactional email), Docker Compose.

## API

Interactive docs are at `http://localhost:8000/docs` once the server is running.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/search` | Full-text search with filters, sorting, pagination and dedupe |
| GET | `/search/facets` | Top authors, top venues and year histogram for a query |
| GET | `/suggest` | Title autocomplete |
| GET | `/papers/{id}` | One paper |
| GET | `/papers/{id}/references` | Papers this paper cites |
| GET | `/papers/{id}/cited-by` | Papers citing this paper |
| GET | `/papers/{id}/figures` | Figures extracted from the open-access PDF |
| GET | `/papers/{id}/download` | Proxied open-access PDF download |
| POST | `/auth/signup`, `/auth/login`, `/auth/logout` | Account and session (JWT in an HTTP-only cookie) |
| POST | `/auth/verify-email`, `/auth/forgot-password`, `/auth/reset-password`, `/auth/change-password` | Email verification and password flows |
| GET | `/auth/me` | Current user |
| POST / DELETE | `/papers/{id}/save` | Save or unsave a paper |
| GET | `/me/saved-papers`, `/me/saved-paper-ids` | A user's saved papers |
| GET | `/health` | Health check |

Example:

```bash
curl "http://localhost:8000/search?q=dark+matter&year_min=2018&sort_by=relevance&limit=5"
```

## Running locally

Requirements: Python 3.10+, Docker.

```bash
# 1. Start PostgreSQL
docker compose up -d

# 2. Install dependencies
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env             # then fill in JWT_SECRET_KEY and any API keys

# 4. Create the schema
alembic upgrade head

# 5. Run the API
uvicorn app.main:app --reload
```

## Loading data

A small sample is enough to try the app:

```bash
# A few hundred papers from OpenAlex for one topic
python -m scripts.ingest_openalex "machine learning" --limit 200

# Papers from Semantic Scholar (an S2_API_KEY raises the rate limit)
python -m scripts.ingest_semantic_scholar "machine learning" --limit 200
```

The full arXiv corpus comes from the [arXiv metadata dataset on Kaggle](https://www.kaggle.com/datasets/Cornell-University/arxiv). Download `arxiv-metadata-oai-snapshot.json`, then:

```bash
python -m scripts.ingest_kaggle_arxiv_parallel \
  --file arxiv-metadata-oai-snapshot.json \
  --total-partitions 32 --concurrency 8
```

Keep `--total-partitions` the same across runs; the checkpoint files depend on it. Check the result with `python -m scripts.corpus_report`.

## Project layout

```
app/
  main.py            FastAPI app, search and paper endpoints
  search/            query building, ranking, facets, dedupe
  ingestion/         mappers, canonical schema, resolver, author resolution
  auth/              signup, login, JWT, password reset
  citations/         references and cited-by
  saved_papers/      per-user saved papers
  papers/figures.py  figure extraction from open-access PDFs
  models/            SQLAlchemy models
alembic/versions/    schema migrations
scripts/             ingestion, backfills, diagnostics, corpus report
```

## Design decisions

- **PostgreSQL full-text search instead of Elasticsearch.** One database holds papers, authors, citations and users, so search, filters and joins stay in one transactional store, and there is one less service to run. A weighted generated `tsvector` with a GIN index handles 3M papers; the trade-off is weaker relevance tuning than a dedicated engine.
- **Resolve at ingestion, not at query time.** Merging duplicates when they arrive keeps every query simple. Query-time dedupe remains only as a guard for near-identical titles.
- **Conservative author merging.** Without ORCIDs, same-name authors are merged only with co-author evidence. This splits some real people into several records, which is preferred over merging different people.

## Roadmap

- [ ] Search latency benchmarks on the full corpus, then query and index tuning
- [ ] Citation counts for arXiv papers via the Semantic Scholar API (the arXiv dump has no citation data)
- [ ] Test suite and GitHub Actions CI
- [ ] Hosted demo on a subset of the corpus
