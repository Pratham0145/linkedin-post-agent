"""Generate artwork through the configured Hugging Face Gradio Space."""
import os
import shutil
from pathlib import Path
from gradio_client import Client

def generate_image(prompt: str, output_path: str) -> str:
    if not prompt or len(prompt.strip()) < 30:
        raise ValueError("Image prompt is empty or too short.")
    space = os.getenv("HF_IMAGE_SPACE", "").strip()
    if not space:
        raise RuntimeError("HF_IMAGE_SPACE is missing (example: username/space-name).")
    token = os.getenv("HF_TOKEN", "").strip() or None
    # Gradio Client expects the api_name declared in the Space (e.g. "generate"),
    # not the HTTP-style route ("/generate").
    endpoint = os.getenv("HF_IMAGE_API", "generate").strip().strip("/")
    if not endpoint:
        endpoint = "generate"
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"[image] Connecting to Hugging Face Space: {space} (API: {endpoint})")
    client = Client(space, token=token)
    result = client.predict(prompt, api_name=endpoint)
    # Gradio image outputs can be a path, a file-data dict, or a tuple/list.
    while isinstance(result, (list, tuple)) and result:
        result = result[0]
    if isinstance(result, dict):
        result = result.get("path") or result.get("name") or result.get("image")
    if not isinstance(result, str) or not Path(result).is_file():
        raise RuntimeError(f"Hugging Face returned an unexpected image result: {result!r}")
    shutil.copyfile(result, target)
    if target.stat().st_size < 1024:
        raise RuntimeError("Hugging Face returned an image file that is unexpectedly small.")
    print(f"[image] Hugging Face artwork saved: {target}")
    return str(target)
