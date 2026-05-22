import os
from dotenv import load_dotenv
from google import genai
from PIL import Image
from io import BytesIO
import requests

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
IMAGE_MODEL = os.getenv("MODEL_NAME", "gemini-3.1-flash-image-preview")
TEXT_MODEL = "gemini-2.5-flash-lite"


# ---------------- NEW IMAGE GENERATION USING PRODUCT IMAGES ---------------- #
def generate_mannequin_from_products(
    product_images,
    fallback_images,
    prompt,
    gender,
    style,
    output_path,
    variation_count=0
):
    images = []

    # 🔹 Try product images first
    for img_url in product_images:
        try:
            response = requests.get(img_url, timeout=5)
            images.append(Image.open(BytesIO(response.content)))
        except:
            continue

    # 🔹 Fallback → user uploaded images
    if not images:
        for path in fallback_images:
            try:
                images.append(Image.open(path))
            except:
                continue

    style_text = style if style else "No specific style preference"

    final_prompt = f"""
    Generate a DETAILED, REALISTIC full-body {gender} mannequin wearing a complete outfit.

    CRITICAL REQUIREMENTS:
    ✓ Display the ENTIRE body from HEAD to FEET
    ✓ Include: head/hair, shoulders, chest, arms, torso, waist, hips, legs, and feet
    ✓ Show the complete outfit the user provided
    ✓ Position the mannequin standing naturally in a professional studio background

    User request: {prompt}
    Style: {style_text}

    DETAILED INSTRUCTIONS:
    1. Use provided clothing images as exact reference
    2. Create a realistic, anatomically correct {gender} figure
    3. Combine all outfit pieces into a cohesive look
    4. Maintain perfect color, texture, and fabric consistency
    5. DO NOT add extra items - use ONLY what's shown in images
    6. Ensure the mannequin pose is natural and professional (standing, facing forward)
    7. Add realistic shadows and lighting for depth
    8. Use a clean, neutral studio background (white or light gray)
    9. Make sure arms, legs, and full body are clearly visible
    10. The final image should look like professional fashion photography
    """

    contents = [final_prompt] + images

    response = client.models.generate_content(
        model=IMAGE_MODEL,
        contents=contents
    )

    for part in response.candidates[0].content.parts:
        if hasattr(part, "inline_data") and part.inline_data:
            image_bytes = part.inline_data.data
            Image.open(BytesIO(image_bytes)).save(output_path)
            return output_path

    raise Exception("No image returned")


# ---------------- TEXT GENERATION ---------------- #
def generate_title_description(prompt, gender, style, products=None):
    style_text = style if style else "No specific style preference"
    
    # Build product context with detailed information
    products_text = ""
    if products:
        found_items = []
        for key, item in products.items():
            if item.get("price") != "N/A" and item.get("name"):
                found_items.append(f"{item['name']} (${item['price']})")
        if found_items:
            products_text = f"Found Products: {', '.join(found_items)}"

    text_prompt = f"""
    Generate a DETAILED, PROFESSIONAL title and description for a fashion outfit.

    User Request: {prompt}
    Gender: {gender}
    Style Preference: {style_text}
    {products_text}

    Create:
    1. **Title** (3-6 words, catchy, specific, professional)
    2. **Description** (25-35 words, detailed, mention specific pieces, fabrics, colors, and occasion)

    Requirements:
    - Title should be memorable and describe the outfit style/occasion
    - Description should include key clothing items with colors
    - Mention the occasion/style context from the user request
    - Be specific and detailed, not generic
    - Professional tone suitable for fashion marketing

    Return ONLY valid JSON:
    {{
        "title": "...",
        "description": "..."
    }}
    """

    response = client.models.generate_content(
        model=TEXT_MODEL,
        contents=text_prompt
    )

    import json, re
    text = response.text.strip()

    if "```" in text:
        text = re.sub(r"```json|```", "", text).strip()

    try:
        return json.loads(text)
    except:
        return {
            "title": "Stylish Complete Outfit",
            "description": response.text[:100]  # Return first 100 chars of response
        }


# ---------------- OUTFIT ANALYSIS ---------------- #
def analyze_outfit(prompt, gender, style, image_paths=None):
    style_text = style if style else "No specific style preference"
    
    # Analyze uploaded images if provided - Extract EXACT colors, fabrics, styles
    image_descriptions = []
    if image_paths:
        for path in image_paths:
            try:
                img = Image.open(path)
                vision_prompt = f"""DETAILED OUTFIT ANALYSIS for {gender} - Extract maximum detail:

1. **EXACT COLOR** - Very specific (e.g., 'navy blue', 'cream white', 'charcoal gray', 'burgundy')
2. **ITEM TYPE** - Exact clothing type (e.g., 'Oxford cotton shirt', 'slim-fit denim jeans')
3. **FABRIC/MATERIAL** - What it's made of (e.g., '100% cotton', 'silk blend', 'genuine leather')
4. **FIT/CUT** - How it fits (e.g., 'slim fit', 'relaxed', 'tailored', 'oversized')
5. **PATTERN/DESIGN** - Details (e.g., 'solid', 'striped', 'checked', 'embroidered')
6. **CONDITION** - Professional/casual quality
it
Return ONLY as detailed JSON:
{{
    "upper_wear": "FULL DETAIL (e.g., navy blue 100% cotton slim-fit Oxford shirt)",
    "lower_wear": "FULL DETAIL (e.g., dark indigo slim-fit denim jeans)",
    "footwear": "FULL DETAIL (e.g., brown leather loafers) or 'not visible'",
    "accessories": "FULL DETAIL (e.g., silver watch, brown belt) or 'none'"
}}

Be HYPER-SPECIFIC with every detail."""
                response = client.models.generate_content(
                    model=IMAGE_MODEL,
                    contents=[vision_prompt, img]
                )
                image_descriptions.append(response.text.strip())
            except Exception as e:
                print(f"Error analyzing image {path}: {e}")
                continue
    
    image_context = "\n".join(image_descriptions) if image_descriptions else "No uploaded images provided."

    analysis_prompt = f"""
    You are an EXPERT fashion AI analyzer with extensive clothing knowledge.

    ANALYZE this outfit request with MAXIMUM PRECISION and DETAIL.

    User Request: {prompt}
    Gender: {gender}
    Style Preference: {style_text}
    Uploaded Image Detailed Analysis: {image_context}

    Return ONLY valid JSON (no markdown, no explanation):

    {{
        "upper_wear": "specific detailed clothing item with color and fabric",
        "lower_wear": "specific detailed clothing item with color and fabric", 
        "footwear": "specific detailed clothing item with color and material",
        "accessories": "specific detailed items with colors or 'none'"
    }}

    CRITICAL RULES - MUST FOLLOW:
    ✓ MUST match uploaded image colors/styles EXACTLY - NEVER contradict images
    ✓ Hyper-specific colors: 'navy blue', 'cream', 'charcoal' (NOT vague 'blue' or 'white')
    ✓ If images uploaded, PRIORITIZE image details 100% - they override everything
    ✓ Include color, fabric, and fit in EVERY item description
    ✓ Similar Products Rule: If searching for shoes, search for SHOES not shirts
    ✓ NEVER suggest opposite categories - keep each category specific
    ✓ NEVER use generic words like 'stylish', 'modern', 'fashionable'
    ✓ Be DETAILED and SPECIFIC - include material, fit, and style
    ✓ JSON only - no backticks, no markdown, no explanation
    ✓ Return valid JSON that can be parsed
    """

    response = client.models.generate_content(
        model=TEXT_MODEL,
        contents=analysis_prompt
    )

    import json, re
    text = response.text.strip()

    if "```" in text:
        text = re.sub(r"```json|```", "", text).strip()

    match = re.search(r"\{.*\}", text, re.DOTALL)

    if match:
        try:
            return json.loads(match.group())
        except:
            pass

    # fallback
    return {
        "upper_wear": "tailored blazer",
        "lower_wear": "formal trousers",
        "footwear": "leather shoes",
        "accessories": "wrist watch"
    }