import os
from dotenv import load_dotenv
from google import genai
from PIL import Image
from io import BytesIO

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL_NAME = os.getenv("MODEL_NAME", "gemini-3-pro-image-preview")


def generate_mannequin_image(input_image_path, occasion, gender, custom_prompt, output_path):
    """
    Generate mannequin image and save it locally.
    """

    image = Image.open(input_image_path)

    final_prompt = f"""
        Generate a realistic studio-quality full-body {gender} mannequin wearing the clothing shown in this image.

        Rules:
        1. Preserve the uploaded clothing exactly in color and style.
        2. Add matching pants, shoes, and accessories.
        3. Style the outfit appropriately for this occasion: {occasion}
        4. Ensure the styling suits a {gender}.
        5. Apply these user preferences: {custom_prompt}
        6. Use a clean studio background.
        7. Make the outfit realistic, stylish, and fashion-consistent.
    """

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=[final_prompt, image]
    )

    # Extract generated image bytes
    for part in response.candidates[0].content.parts:
        if hasattr(part, "inline_data") and part.inline_data:
            image_bytes = part.inline_data.data

            generated_image = Image.open(BytesIO(image_bytes))
            generated_image.save(output_path)

            return output_path

    raise Exception("No image returned from Gemini")