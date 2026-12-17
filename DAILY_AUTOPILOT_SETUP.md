# Daily LinkedIn Autopilot — setup

## Schedule
The workflow `.github/workflows/daily-linkedin.yml` runs daily at **11:00 AM Asia/Kolkata** (05:30 UTC). `workflow_dispatch` allows a manual test.

## What it does
1. Collects recent AI/ML, GenAI, LLM, agents, data, developer-tool and engineering stories from Google News RSS and Hacker News.
2. Filters previously published topics and asks the configured Groq model to choose one strong story.
3. Runs the existing LangGraph/Tavily research flow.
4. Writes a LinkedIn post, creates a visual prompt from the complete `post.txt`, and generates artwork through the configured Hugging Face Gradio Space.
5. Validates the post and image, uploads the image to LinkedIn and publishes the post.
6. Records the post URN and topic history to prevent repeats.
7. Uploads the generated queue as a 14-day GitHub Actions artifact.

## Required GitHub repository secrets
In GitHub: **Settings → Secrets and variables → Actions → New repository secret**.

Required:
- `LLM_BASE_URL` — e.g. `https://api.groq.com/openai/v1`
- `LLM_MODEL` — the Groq model name currently used by the local project
- `LLM_API_KEY` — fallback Groq API key, or configure `GROQ_API_KEY_1` etc.
- `TAVILY_API_KEY`
- `HF_TOKEN`
- `HF_IMAGE_SPACE` — e.g. `username/space-name`
- `HF_IMAGE_API` — `/generate` for the supplied Space's `api_name="generate"`
- `LINKEDIN_ACCESS_TOKEN`
- `LINKEDIN_PERSON_ID` — the numeric member ID, not the full URN
- `LINKEDIN_VERSION` — the supported YYYYMM version for your LinkedIn app

Optional:
- `GROQ_API_KEY_1` through `GROQ_API_KEY_4` (if using key rotation; add the keys you actually have)
- `LINKEDIN_VISIBILITY` — keep the existing tested value, e.g. `CONNECTIONS` or `PUBLIC`.

Repository variables (Settings → Secrets and variables → Actions → Variables):
- `AUTHOR_NAME`
- `AUTHOR_TITLE`
- `AUTHOR_HANDLE`

Do not add `.env` to GitHub or upload it as an artifact. Do not put secrets in workflow YAML.

## Before enabling automatic publishing
1. Rotate any API keys, LinkedIn client secret/access token, or Hugging Face token that may have been included in a shared ZIP or committed to Git.
2. Add the replacement credentials as GitHub Actions secrets.
3. Confirm the LinkedIn app still has `w_member_social` and the access token is valid.
4. Confirm the Hugging Face Space is awake and the endpoint is `/generate`.
5. Run the workflow manually once from **Actions → Daily LinkedIn Autopilot → Run workflow**. Check the generated artifact and LinkedIn post.
6. Once the manual run succeeds, the daily 11:00 AM schedule is active.

## Important
- This workflow publishes automatically. It does not wait for human approval.
- The workflow does not add a first comment.
- The workflow never retries the final LinkedIn post-creation request, to avoid duplicate posts.
- A GitHub Actions schedule is best-effort and can start a little later than the exact minute.
- Hugging Face ZeroGPU quotas and queue availability can cause a run to fail. With `IMAGE_FALLBACK=error`, no image means no LinkedIn post.
- Keep the repository's `data/topics.json` and `data/published.json` tracked so duplicate prevention persists between runs.
