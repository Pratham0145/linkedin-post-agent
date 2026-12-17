
from src.image_generator import generate_image

prompt = """
A cinematic 3D visualization of an enterprise AI
agent autonomously orchestrating multiple software
systems, connected APIs, data streams and cloud
infrastructure. Professional technology editorial
photography, realistic lighting, sophisticated
composition, deep navy and electric blue accents.
No text, no logos, no watermark.
"""

image_path = generate_image(
    prompt=prompt,
    output_path="tests/hf_generated_image.png"
)

print("SUCCESS:", image_path)
