# LinkedIn Autopilot — upgraded operations

## Daily automation

The GitHub Actions workflow runs at 11:00 AM Asia/Kolkata (05:30 UTC).
Scheduled runs publish automatically only after the post passes the quality reviewer and
the image is available. Hugging Face gets a 600-second HTTP timeout and one retry;
the existing template renderer is used if the Space still fails.

Manual workflow runs remain draft-only unless the `publish` input is explicitly set to true.

## Quality gate

Every generated post is checked before image generation:
- Static checks for empty text, placeholders, source URL, minimum research context,
  length and excessive list formatting.
- An independent Groq review checks factual support against the retrieved source text,
  clarity, usefulness, originality and professional tone.
- A score of at least 80/100 and explicit reviewer approval are required.
- The publisher independently checks the saved quality record and refuses drafts
  without approval. LinkedIn post creation is never automatically retried because that
  could create duplicate posts.

The quality review is stored in each draft's `meta.json`.

## Local dashboard

Install dependencies and launch:

```bash
python -m pip install -r requirements.txt
streamlit run dashboard.py
```

The dashboard displays local queue drafts, generated images, quality results and
publication URNs. Engagement metrics can be entered manually from LinkedIn analytics
and are saved to `data/engagement.csv`.

**Important:** automatic LinkedIn impression/reaction/comment retrieval is not included.
The current repository does not configure the required LinkedIn analytics permissions
or an analytics API integration. The dashboard does not invent metrics.

## Environment additions

Optional local settings:

```env
HF_IMAGE_TIMEOUT_SECONDS=600
HF_IMAGE_RETRIES=1
```

The GitHub Actions workflow sets these values for scheduled runs.

## Current architecture

Topic discovery → LangGraph/Tavily research → Groq writer → deterministic checks →
Groq editorial/factual review → Hugging Face image generation (template fallback) →
LinkedIn publishing → published URN/topic history.

## Operational checks

After each run, inspect the Actions log for:
- `[quality] score=... approved=True`
- `[image] Hugging Face artwork saved` or the template fallback message
- `[publish] LinkedIn accepted post: urn:li:share:...`

A successful job is not proof of publication unless the publish step succeeds and
the LinkedIn URN is recorded in `data/published.json`.

## Hosted Streamlit dashboard (Supabase)

The hosted dashboard entry point is `streamlit_app.py` (the original `dashboard.py` remains available for local CSV-based viewing). The online app reads posts and manually entered insights from Supabase and shows recent GitHub Actions runs.

### Configure Supabase

1. Create a Supabase project.
2. Run `supabase/schema.sql` in the Supabase SQL Editor.
3. Add GitHub Actions repository secrets `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`.
4. Deploy `streamlit_app.py` from this repository using Streamlit Community Cloud.
5. Add `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `DASHBOARD_PASSWORD`, and `GITHUB_REPOSITORY = "Pratham0145/linkedin-post-agent"` to the Streamlit app secrets.

See `supabase/README.md` for exact setup and security notes. Supabase sync is best-effort: a temporary Supabase or Storage failure logs a warning and does not stop content generation or LinkedIn publishing.

**LinkedIn analytics:** Community Management API is not connected or assumed approved. Metrics entered in the dashboard are stored as manual entries and visibly labelled as manual. Automatic insights must only be enabled after LinkedIn grants the required API access.
