# Free Hugging Face ZeroGPU image generation

This project can use a Hugging Face Gradio Space for topic-specific artwork.
The local pipeline still works without it: `IMAGE_PROVIDER=template` keeps the
existing Playwright infographic renderer. The offline test does not call HF.

## 1. Create your free Space

1. Create/sign in to a Hugging Face account: https://huggingface.co/
2. Create a new Space.
3. Select **Gradio** as SDK and **ZeroGPU** (`zero-a10g`) as hardware.
4. Accept the FLUX.1-schnell model terms if Hugging Face requests it:
   https://huggingface.co/black-forest-labs/FLUX.1-schnell
5. Upload the two files from `hf_zero_gpu_space/` (`app.py`, `requirements.txt`).
6. Wait for the Space to build. It may take several minutes to download model weights.
7. Open the Space's **Use via API** section. Confirm the endpoint is `/generate`.

The ZeroGPU free-account allowance is currently 5 minutes of GPU time per day.
That quota is finite and queue times vary; one or two 4-step images may or may
not fit depending on hardware allocation and load. This is not an unlimited
guarantee. See https://huggingface.co/docs/hub/spaces-zerogpu

## 2. Create a Hugging Face access token

Create a token with read access at https://huggingface.co/settings/tokens.
Keep it private. Do not paste it into chat or commit it to Git.

## 3. Add these values to your local `.env`

```env
IMAGE_PROVIDER=huggingface_space
HF_IMAGE_SPACE=YOUR_USERNAME/YOUR_SPACE_NAME
HF_IMAGE_API=/generate
HF_TOKEN=hf_your_read_token
IMAGE_FALLBACK=template
```

Keep your existing Groq and LinkedIn variables unchanged.

## 4. Install dependencies

```cmd
pip install -r requirements.txt
```

## 5. Run one draft

```cmd
python -m src.pipeline
```

If the Space succeeds, `queue/<date>-<topic>/` contains:
- `artwork.png`: original AI-generated artwork without text
- `card.png`: final 1080x1350 LinkedIn image with readable copy
- `post.txt`, `meta.json`, `claims.json`, `visual.json`

If the Space is unavailable or the free quota is exhausted, the pipeline
uses the existing template renderer because `IMAGE_FALLBACK=template`.

## 6. Offline test

The offline test uses the original template renderer by default if
`IMAGE_PROVIDER` is not set to `huggingface_space` in the test environment.
Run:

```cmd
python tests/test_offline.py
```

## Notes

- The AI artwork is generated from the source title and Groq's topic-specific
  visual brief. It is not asked to draw text; Pillow adds accurate text.
- The Space uses FLUX.1-schnell with four inference steps.
- This is a free-quota experiment, not a promise of permanent free availability.
- GitHub Actions should be added only after local image generation, fallback,
  topic discovery and duplicate prevention have been tested.
