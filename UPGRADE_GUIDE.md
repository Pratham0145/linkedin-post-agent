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
