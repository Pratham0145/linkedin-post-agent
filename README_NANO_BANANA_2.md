# Google Nano Banana 2 integration

This patch replaces the Hugging Face image backend with Google's Gemini image API. It keeps the existing context-to-image-prompt generation in `src/ai_art.py`, Pillow full-bleed composition, small headline, handle overlay, and queue/draft saving. It does not change Groq writing, research, LinkedIn publishing, or the manual-review workflow.

## Files

- `src/image_generator.py` — new Google Nano Banana 2 backend; no Hugging Face fallback.
- `src/ai_art.py` — context-aware prompt generation and existing full-bleed composition.
- `PIPELINE_CHANGE.txt` — one-line provider condition change needed in your current pipeline.

## 1. Copy files

Back up your current `src/ai_art.py` and `src/image_generator.py`, then copy the two files from this patch into your project's `src` folder.

## 2. Install SDK

```cmd
pip install -U google-genai Pillow
```

## 3. Configure `.env`

Add or update these values in the existing local `.env` file:

```env
IMAGE_PROVIDER=google
GOOGLE_API_KEY=your_gemini_api_key
GOOGLE_IMAGE_MODEL=gemini-3.1-flash-image
GOOGLE_IMAGE_ASPECT_RATIO=4:5
GOOGLE_IMAGE_SIZE=1K
AUTHOR_HANDLE=@prathamesh-m-patil
```

Get the API key from https://aistudio.google.com/apikey. Do not commit `.env` or share the key.

## 4. Update one condition in `src/pipeline.py`

Find the existing image-provider branch:

```python
if provider == "huggingface_space":
```

Change only that line to:

```python
if provider in {"huggingface_space", "google"}:
```

Keep the body of that branch unchanged. This makes `IMAGE_PROVIDER=google` call the same `render_ai_image(...)` function, which now sends the generated visual prompt to Nano Banana 2. Do not replace your entire pipeline.py; that preserves your current LangGraph/topic-discovery changes.

## 5. Run

```cmd
python -m src.pipeline --topic "OpenAI Skydive: Jarvis-like voice AI assistant"
```

Your current pipeline's topic argument should remain as it is. The generated draft folder should include `image_prompt.txt`, `artwork.png`, and `card.png` alongside the existing post/metadata files.

## Behaviour and limitations

- Groq still creates the LinkedIn post and the context-derived image prompt.
- The complete post is used as context by the prompt generator; only the resulting visual prompt is sent to Nano Banana 2.
- Nano Banana 2 creates the clean artwork. Pillow adds the small headline and `@prathamesh-m-patil` overlay.
- The backend is Google-only by request. If Google's API fails or quota is unavailable, the image stage raises an error; it does not silently switch to Hugging Face or a template.
- Google API image generation may require an eligible paid API tier/billing and is subject to project/model quotas. A Google AI Studio web subscription does not automatically mean API image generation is free.
- Publishing remains manual. This patch does not call LinkedIn publishing APIs.

## Validation

The Python files in this patch were syntax-checked. A live image-generation call was not run because your Google API key and project quota are private to your environment.
