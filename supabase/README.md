# Supabase setup

1. Create a Supabase project.
2. Open SQL Editor and run `schema.sql`.
3. In Storage, create a bucket named `linkedin-assets`. Set it to **public** only if you accept that generated post images are publicly viewable by URL. Do not upload private material.
4. Copy the project URL and service-role key from Project Settings → API. Never commit either secret.

## GitHub Actions secrets

Add these repository Actions secrets:

- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`

The pipeline treats Supabase as optional until both are configured, so existing generation and publishing continue if they are absent. Configure both to enable persistent sync.

## Streamlit Community Cloud secrets

Deploy `streamlit_app.py` from the `main` branch, then add these app secrets:

```toml
SUPABASE_URL = "https://YOUR_PROJECT_REF.supabase.co"
SUPABASE_SERVICE_ROLE_KEY = "YOUR_SERVICE_ROLE_KEY"
DASHBOARD_PASSWORD = "choose-a-long-unique-password"
GITHUB_REPOSITORY = "Pratham0145/linkedin-post-agent"
```

Do not put real credentials in this file or GitHub. The dashboard requires a password and uses the service-role key server-side. Anyone who knows the dashboard password can view the dashboard data; use a strong password and keep it private.

## Data and analytics

- Posts, quality reviews, status, URNs and generated image URLs are stored in `linkedin_posts`.
- Metrics entered in the dashboard are stored in `linkedin_manual_metrics` and always labelled as manual.
- Automatic LinkedIn analytics are not enabled. Add them only after LinkedIn grants the required API product and permissions.
- GitHub Actions run history is read from GitHub's public workflow API.
