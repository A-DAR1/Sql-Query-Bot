# Deployment guide

## 1. Create the Supabase database

1. Create a Supabase project and open its SQL Editor.
2. Run [`sql/setup_supabase_movielens.sql`](../sql/setup_supabase_movielens.sql).
3. Copy the transaction-pooler connection string from **Project Settings > Database**. Use the encoded database password and keep TLS enabled.
4. Load MovieLens CSV files with [`scripts/load_supabase_csvs.py`](../scripts/load_supabase_csvs.py).

For a public deployment, create a restricted database user and grant it only `SELECT` on the four MovieLens tables plus the sequence/table access needed for `query_runs`. Application validation is defense in depth, not a substitute for database permissions.

## 2. Configure Groq

Create a Groq API key and keep the configured model consistent with the models available to your Groq account. The application uses Groq's OpenAI-compatible chat-completions endpoint.

## 3. Deploy to Streamlit Community Cloud

1. Push this repository to GitHub.
2. In Streamlit Community Cloud, create an app from the repository and choose `app.py` as the entry point.
3. Paste the values from [`streamlit_secrets.example.toml`](streamlit_secrets.example.toml) into the app's Secrets editor and replace every placeholder.
4. Deploy the app and use **Test SQL Connection** in the sidebar before asking questions.

Never commit `.env` or `.streamlit/secrets.toml`. Both are intentionally ignored by Git.
