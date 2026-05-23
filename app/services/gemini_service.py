import os
import time
from dotenv import load_dotenv
from google import genai
from PIL import Image
from io import BytesIO
import json
import re

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
IMAGE_MODEL = os.getenv("MODEL_NAME", "gemini-2.5-flash-image")
TEXT_MODEL = os.getenv("TEXT_MODEL", "gemini-2.5-flash")
ANALYSIS_MODEL = os.getenv("ANALYSIS_MODEL", "gemini-2.5-flash")
IMAGE_MODEL_FALLBACKS = [
    IMAGE_MODEL,
    "gemini-3.1-flash-image-preview",
    "gemini-3-pro-image-preview",
    "gemini-2.5-flash-image",
]


def _clean_json_text(text):
    cleaned = text.strip()
    if "```" in cleaned:
        cleaned = re.sub(r"```json|```", "", cleaned).strip()
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    return match.group() if match else cleaned


def _prepare_images(input_image_paths, max_images=3, max_size=(768, 768)):
    prepared_images = []

    for path in input_image_paths[:max_images]:
        with Image.open(path) as image:
            if image.mode not in ("RGB", "RGBA"):
                image = image.convert("RGB")
            if image.mode == "RGBA":
                image = image.convert("RGB")

            image.thumbnail(max_size)

            buffer = BytesIO()
            image.save(buffer, format="JPEG", quality=75, optimize=True)
            buffer.seek(0)

            prepared_image = Image.open(buffer)
            prepared_image.load()
            prepared_images.append(prepared_image.copy())
            buffer.close()

    return prepared_images


def _looks_like_unavailable_error(error):
    error_text = str(error)
    return "503" in error_text or "UNAVAILABLE" in error_text or "high demand" in error_text.lower()


def _retry_delays():
    return (1, 2, 4)


def _generate_content_with_retry(model_name, contents):
    last_error = None

    for attempt, delay_seconds in enumerate((0, *_retry_delays()), start=1):
        if delay_seconds:
            time.sleep(delay_seconds)

        try:
            return client.models.generate_content(model=model_name, contents=contents)
        except Exception as error:
            last_error = error
            if not _looks_like_unavailable_error(error):
                raise

    raise last_error if last_error else Exception("Gemini request failed")


def _generate_image_with_fallbacks(contents):
    last_error = None

    for model_name in IMAGE_MODEL_FALLBACKS:
        try:
            response = _generate_content_with_retry(model_name, contents)
            return response
        except Exception as error:
            last_error = error
            if not _looks_like_unavailable_error(error):
                raise

    raise last_error if last_error else Exception("No image model responded")


# ---------------- IMAGE GENERATION ---------------- #
def generate_mannequin_image(
    input_image_paths,
    reference_image_paths,
    prompt,
    gender,
    style,
    output_path,
    variation_count=0
):
    user_images = _prepare_images(input_image_paths, max_images=3)
    reference_images = _prepare_images(reference_image_paths or [], max_images=4)
    reference_rules = ""
    if reference_images:
        reference_rules = """
    2. Use the second set of images as product references for missing items only.
    3. For missing items, match the product reference type, color family, and silhouette as closely as possible.
    8. Do not invent a different dress type when a reference item exists.
        """
    else:
        reference_rules = """
    2. No product reference images were provided. Keep added items minimal and aligned to the prompt.
    3. Do not alter or replace the user-uploaded garments.
        """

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
    1. Use the first set of images as the user-uploaded clothing items. Do not change those garments.
    {reference_rules}
    4. Add only the missing items needed to complete the outfit.
    5. Follow the user request closely.
    6. Keep it fashionable and realistic.
    7. Use a clean studio background.
    8. The mannequin should show its face.

    {variation_text}
    """

    contents = [final_prompt] + user_images + reference_images

    response = _generate_image_with_fallbacks(contents)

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

    response = _generate_content_with_retry(TEXT_MODEL, text_prompt)
    text_output = response.text.strip()

    text_output = _clean_json_text(text_output)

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

    response = _generate_content_with_retry(ANALYSIS_MODEL, analysis_prompt)
    text = _clean_json_text(response.text)

    if text:
        try:
            return json.loads(text)
        except:
            pass

    return {
        "shirt": "formal shirt",
        "pants": "trousers",
        "shoes": "formal shoes",
        "accessories": "watch"
    }


def analyze_outfit_from_images(input_image_paths, prompt, gender, style):
    style_text = style if style else "No specific style preference"
    images = _prepare_images(input_image_paths)

    analysis_prompt = f"""
    You are a fashion stylist. Analyze the uploaded clothing images and the user's request.

    User request:
    {prompt}

    Gender:
    {gender}

    Style:
    {style_text}

    Rules:
    1. Use only the uploaded images as the base wardrobe evidence.
    2. Infer the outfit direction from the images and request.
    3. List only the missing items needed to finish the look.
    4. Keep the output practical and suitable for shopping.
    5. If the prompt mentions a cultural style, blend it with the provided clothing without inventing unseen garments.

    Return STRICT JSON ONLY with this schema:
    {{
        "look_summary": "short summary",
        "occasion": "birthday party",
        "style_direction": "congolese / italian / british / modern",
        "base_garments": ["item 1", "item 2"],
        "missing_items": ["item 1", "item 2"],
        "required_accessories": ["item 1", "item 2"],
        "shoe_style": "shoe type",
        "color_palette": ["color 1", "color 2"],
        "shopping_queries": {{
            "base_garments": ["search phrase"],
            "required_accessories": ["search phrase"],
            "shoes": ["search phrase"]
        }}
    }}
    """

    contents = [analysis_prompt] + images

    response = _generate_content_with_retry(ANALYSIS_MODEL, contents)

    text = _clean_json_text(response.text)

    if text:
        try:
            return json.loads(text)
        except:
            pass

    return {
        "look_summary": "A polished outfit based on the uploaded images and prompt.",
        "occasion": "birthday party",
        "style_direction": style_text,
        "base_garments": ["top", "bottom"],
        "missing_items": ["watch", "belt"],
        "required_accessories": ["watch", "belt"],
        "shoe_style": "formal shoes",
        "color_palette": ["neutral"],
        "shopping_queries": {
            "base_garments": [f"{gender} outfit {style_text}"],
            "required_accessories": [f"{gender} accessories {style_text}"],
            "shoes": [f"{gender} formal shoes {style_text}"]
        }
    }