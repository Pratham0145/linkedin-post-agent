LinkedIn automation quality + pacing update

The project now uses the verified Hugging Face Space endpoint /generate_image, then composes a readable 1080x1350 poster locally with Pillow. The artwork prompt explicitly avoids collages, grids, screenshots and generated text.

The writer now produces a complete post without [MY TAKE] placeholders. It validates factual quotes, numbers, exactly three final hashtags, visual brief lengths and source-grounded image facts. It can retry up to four times with waits.

Default pacing is randomized between 10 and 20 seconds after major steps and LLM responses. Configure in .env:
PIPELINE_WAIT_MIN=10
PIPELINE_WAIT_MAX=20

To disable waits temporarily for offline testing only:
PIPELINE_WAIT_MIN=0
PIPELINE_WAIT_MAX=0

Image settings:
IMAGE_PROVIDER=huggingface_space
IMAGE_FALLBACK=error
HF_IMAGE_SPACE=pratham007/linkedin-topic-image-generator
HF_IMAGE_API=/generate_image
HF_TOKEN=your_huggingface_read_token

Run:
pip install -r requirements.txt
python -m src.pipeline

Draft generation does not publish. LinkedIn publishing remains a separate command. First-comment publishing has been removed.
