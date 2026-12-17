# Context-aware LinkedIn image prompt update

## Install

Copy `src/ai_art.py` into your project's `src/ai_art.py`, replacing the existing file.

No changes to `writer.py`, `llm.py`, `image_generator.py`, research, or publishing are required.

## Pipeline call

Your pipeline already passes `post_text=post`. The updated function accepts that argument.
If your current pipeline has access to the researched source text, optionally pass it too:

```python
render_ai_image(
    result["image"], topic["title"], topic["url"],
    folder / "card.png",
    post_text=post,
    source_text=source,
)
```

`source_text` is optional. The post is used only by the LLM to understand the topic and produce a separate visual prompt. Only that generated prompt is sent to the Hugging Face image API. The prompt is saved as `image_prompt.txt` next to the draft for debugging.

## Validation

Syntax checked with Python. Live Groq/Hugging Face generation was not run in this environment.
