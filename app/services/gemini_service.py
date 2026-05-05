import os
from dotenv import load_dotenv
from google import genai
from PIL import Image
from io import BytesIO

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
IMAGE_MODEL = os.getenv("MODEL_NAME", "gemini-3.1-flash-image-preview")
TEXT_MODEL = "gemini-2.5-flash-lite"   # ✅ FIXED


# ---------------- IMAGE GENERATION ---------------- #
def generate_mannequin_image(
    input_image_paths,
    prompt,
    gender,
    style,
    output_path,
    variation_count=0
):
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
    1. Use ALL provided clothing images in the outfit.
    2. Preserve clothing colors and design.
    3. Add missing items (pants, shoes, accessories).
    4. Match the user request.
    5. Keep it fashionable and realistic.
    6. Use a clean studio background.
    7. The mannequin should show its face.

    {variation_text}
    """

    contents = [final_prompt] + images

    response = client.models.generate_content(
        model=IMAGE_MODEL,
        contents=contents
    )

    for part in response.candidates[0].content.parts:
        if hasattr(part, "inline_data") and part.inline_data:
            image_bytes = part.inline_data.data

            generated_image = Image.open(BytesIO(image_bytes))
            generated_image.save(output_path)

            return output_path

    raise Exception("No image returned from Gemini")


# ---------------- TEXT GENERATION ---------------- #
def generate_title_description(prompt, gender, style):
    style_text = style if style else "No specific style preference"

    text_prompt = f"""
    Based on the following fashion request, generate:

    1. A short title (3 to 5 words only)
    2. A detailed description (15 to 20 words in one paragraph)

    User request:
    {prompt}

    Gender:
    {gender}

    Style:
    {style_text}

    Return strictly JSON:
    {{
        "title": "...",
        "description": "..."
    }}
    """

    response = client.models.generate_content(
        model=TEXT_MODEL,
        contents=text_prompt
    )

    import json
    text_output = response.text.strip()

    if text_output.startswith("```"):
        text_output = text_output.replace("```json", "").replace("```", "").strip()

    try:
        return json.loads(text_output)
    except:
        return {
            "title": "Stylish Outfit Look",
            "description": response.text
        }


# ---------------- NEW: OUTFIT ANALYSIS ---------------- #
def analyze_outfit(prompt, gender, style):
    style_text = style if style else "No specific style preference"

    analysis_prompt = f"""
    Based on the outfit request, identify clothing items.

    Prompt: {prompt}
    Gender: {gender}
    Style: {style_text}

    Return STRICT JSON ONLY (no explanation):

    {{
        "shirt": "example",
        "pants": "example",
        "shoes": "example",
        "accessories": "example"
    }}
    """

    response = client.models.generate_content(
        model=TEXT_MODEL,
        contents=analysis_prompt
    )

    import json
    import re

    text = response.text.strip()

    # 🔥 Clean markdown if exists
    if "```" in text:
        text = re.sub(r"```json|```", "", text).strip()

    # 🔥 Extract JSON part only
    match = re.search(r"\{.*\}", text, re.DOTALL)

    if match:
        try:
            return json.loads(match.group())
        except:
            pass

    # 🔥 Fallback (VERY IMPORTANT)
    return {
        "shirt": "formal shirt",
        "pants": "trousers",
        "shoes": "formal shoes",
        "accessories": "watch"
    }