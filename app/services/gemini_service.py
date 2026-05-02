import os
from dotenv import load_dotenv
from google import genai
from PIL import Image
from io import BytesIO

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL_NAME = os.getenv("MODEL_NAME", "gemini-3.1-flash-image-preview")


def generate_mannequin_image(
    input_image_paths,
    prompt,
    gender,
    style,
    output_path,
    variation_count=0
):
    """
    Generate mannequin image from multiple clothing images.
    """

    images = [Image.open(path) for path in input_image_paths]

    style_text = style if style else "No specific style preference"

    variation_text = ""
    if variation_count > 0:
        variation_text = f"""
        IMPORTANT:
        Generate a completely different variation of the outfit.
        Do not repeat previous combinations.
        This is variation attempt number {variation_count}.
        """

    final_prompt = f"""
    Generate a realistic studio-quality full-body {gender} mannequin.

    User request:
    {prompt}

    Style preferences:
    {style_text}

    Rules:
    1. Use ALL provided clothing images in the outfit (combine them intelligently).
    2. Preserve each clothing item's color and design.
    3. Create a complete outfit (add missing items like pants, shoes, accessories if needed).
    4. Ensure the outfit matches the user request.
    5. Make the outfit fashionable and realistic.
    6. Use a clean studio background.

    {variation_text}
    """

    # Combine prompt + multiple images
    contents = [final_prompt] + images

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=contents
    )

    # Extract generated image
    for part in response.candidates[0].content.parts:
        if hasattr(part, "inline_data") and part.inline_data:
            image_bytes = part.inline_data.data

            generated_image = Image.open(BytesIO(image_bytes))
            generated_image.save(output_path)

            return output_path

    raise Exception("No image returned from Gemini")