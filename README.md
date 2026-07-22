# Iqlytics Query Bot

Iqlytics is a natural-language analytics assistant for the MovieLens dataset. It turns plain-English questions into validated, read-only PostgreSQL, executes them against Supabase, and returns both a concise explanation and the underlying result set.

The project combines schema-aware prompting, lightweight named entity recognition, retrieval-augmented generation, SQL safety checks, and query observability in a Streamlit interface.

## Architecture

```text
User question
    -> named entity extraction
    -> schema and domain-context retrieval
    -> Qwen SQL generation
    -> read-only SQL validation and repair
    -> Supabase Postgres execution
    -> result summarization and audit logging
```

The recommended hosted stack is:

```text
Streamlit Community Cloud -> Groq-hosted Qwen -> Supabase Postgres
```

## Features

- Natural-language questions over MovieLens movies, ratings, tags, and links
- Rule-based entity extraction for genres, years, metrics, limits, tables, and columns
- RAG over domain documentation, a JSON schema graph, and curated query examples
- Schema-aware SQL generation with one automatic repair attempt
- Read-only SQL guardrails with table and column allowlists
- Configurable query timeout and result-size limits
- Query, answer, SQL, status, retrieved context, and token-usage logging
- Local JSONL audit logs and optional Supabase `query_runs` persistence
- Streamlit chat UI with generated SQL and tabular results

## Project Structure

```text
.
|-- app.py                         # Streamlit entry point
|-- pyproject.toml                 # Installable Python package metadata
|-- src/iqlytics/
|   |-- query_engine.py            # End-to-end orchestration
|   |-- ner.py                     # Named entity extraction
|   |-- rag.py                     # Context chunking, embedding, and retrieval
|   |-- sql_guardrails.py          # Read-only SQL validation
|   |-- audit.py                   # JSONL and Postgres audit logging
|   |-- db/postgres.py             # Supabase/Postgres access
|   `-- llm/                       # Qwen and OpenAI-compatible adapters
|-- docs/
|   |-- domain_context.md          # MovieLens business context
|   |-- schema_graph.json          # Tables, columns, and relationships
|   `-- query_examples.md          # Retrieval examples
|-- sql/setup_supabase_movielens.sql
|-- scripts/load_supabase_csvs.py
`-- tests/
```

## Quick Start

Python 3.11 or newer is recommended.

```bash
python -m venv .venv
```

Activate the virtual environment using the command for your platform:

```bash
# macOS or Linux
source .venv/bin/activate

# Windows PowerShell
.\.venv\Scripts\Activate.ps1

python -m pip install -r requirements.txt
python -m pip install -e . --no-deps
```

Then create a local configuration file:

```bash
cp .env.example .env
```

On Windows PowerShell, use `Copy-Item .env.example .env` instead.

Set the following values in `.env`:

```dotenv
DATABASE_URL=your_supabase_postgres_connection_string
GROQ_API_KEY=your_groq_api_key
```

Create the database schema by running [sql/setup_supabase_movielens.sql](sql/setup_supabase_movielens.sql) in the Supabase SQL Editor.

To bulk-load MovieLens CSV files, keep `movies.csv`, `ratings.csv`, `tags.csv`, and `links.csv` in one directory and run:

```bash
python scripts/load_supabase_csvs.py --data-dir "/path/to/ml-32m"
```

The loader also accepts `chunks/ratings_*.csv` and `chunks/tags_*.csv` for smaller staged imports. The amount of data that can be loaded depends on the storage limits of the selected Supabase plan.

Start the application:

```bash
streamlit run app.py
```

## Configuration

The most important environment variables are documented in [.env.example](.env.example).

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Supabase Postgres pooler connection string |
| `LLM_PROVIDER` | LLM backend, such as `groq` |
| `LLM_MODEL` | Model used for SQL generation and summaries |
| `GROQ_API_KEY` | Groq API credential |
| `RAG_ENABLED` | Enables or disables context retrieval |
| `RAG_CONTEXT_PATHS` | Comma-separated context files |
| `MAX_RESULT_ROWS` | Maximum rows returned to the UI |
| `QUERY_TIMEOUT_SECONDS` | Database statement timeout |
| `AUDIT_SQL_ENABLED` | Writes audit records to Supabase when enabled |

RAG embeddings are created at application startup, kept in memory, and generated with a deterministic lightweight hashing embedder. No external vector database is required.

## Testing

```bash
python -m unittest discover -s tests
```

## Deployment

The application can be deployed directly from this repository using Streamlit Community Cloud. Add the values from [docs/streamlit_secrets.example.toml](docs/streamlit_secrets.example.toml) to the app's secret settings and set `app.py` as the entry point.

See [docs/deployment.md](docs/deployment.md) for the complete Supabase, Groq, and Streamlit setup.

## Security Notes

- Generated SQL must be a single `SELECT` or `WITH` query.
- Mutating statements, comments, multiple statements, and unapproved tables are rejected.
- Secrets, virtual environments, logs, and imported datasets are excluded from version control.
- Application guardrails are defense in depth, not a replacement for database permissions. A restricted, read-only Postgres role is recommended for public deployments.

## Example Questions

- What are the top-rated movies with at least 50 ratings?
- Which genres have the highest average rating?
- What are the most commonly used tags?
- Which users have rated the most movies?
- How many ratings were submitted each year?
