import spaces
import torch
import gradio as gr
from diffusers import FluxPipeline

MODEL_ID = "black-forest-labs/FLUX.1-schnell"
# Load weights once; ZeroGPU allocates the actual GPU only while generate() runs.
pipe = FluxPipeline.from_pretrained(
    MODEL_ID,
    torch_dtype=torch.bfloat16,
)

@spaces.GPU(duration=120)
def generate(prompt: str):
    if not prompt or len(prompt.strip()) < 20:
        raise gr.Error("Please provide a detailed image prompt.")
    pipe.to("cuda")
    try:
        image = pipe(
            prompt=prompt,
            num_inference_steps=4,
            guidance_scale=0.0,
            height=1024,
            width=768,
            max_sequence_length=256,
        ).images[0]
        return image
    finally:
        pipe.to("cpu")
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

demo = gr.Interface(
    fn=generate,
    inputs=gr.Textbox(label="Image prompt", lines=6),
    outputs=gr.Image(label="Generated artwork", type="filepath"),
    api_name="generate",
    title="LinkedIn Topic Artwork Generator",
    description="Generates text-free editorial technology artwork using FLUX.1-schnell."
)

if __name__ == "__main__":
    demo.launch()
