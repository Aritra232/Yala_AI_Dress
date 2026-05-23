import os
import json
from dotenv import load_dotenv
from google import genai
from PIL import Image
from io import BytesIO

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
IMAGE_MODEL = os.getenv("MODEL_NAME", "gemini-3.1-flash-image-preview")
TEXT_MODEL = "gemini-2.5-flash"


# ─────────────────────────────────────────────
#  HELPERS
# ─────────────────────────────────────────────

def _load_images(paths: list[str]) -> list[Image.Image]:
    """Open and return PIL images from file paths."""
    return [Image.open(p) for p in paths]


def _build_image_inventory(image_count: int) -> str:
    """
    Describe the uploaded image set in natural language so the model
    understands how many garments it has to work with.
    """
    if image_count == 1:
        return "1 clothing item has been provided."
    elif image_count <= 3:
        return f"{image_count} clothing items have been provided."
    else:
        return (
            f"{image_count} clothing items have been provided. "
            "Some may be alternative options for the same garment category "
            "(e.g., multiple shirts or multiple trousers)."
        )


# ─────────────────────────────────────────────
#  OUTFIT ANALYSIS  (text-only, used when >3 images)
# ─────────────────────────────────────────────

def analyse_best_outfit_combination(
    image_paths: list[str],
    prompt: str,
    gender: str,
    style: str,
) -> dict:
    """
    When many garment images are uploaded, ask the TEXT model (which also
    accepts images) which combination makes the best outfit, then return a
    structured dict with selected indices and reasoning.

    Returns:
        {
            "selected_indices": [0, 3, 5],   # 0-based
            "reasoning": "...",
            "outfit_description": "..."
        }
    """
    images = _load_images(image_paths)
    style_text = style or "No specific style preference"
    inventory = _build_image_inventory(len(image_paths))

    # ── CRAFT prompt ──────────────────────────────────────────────────────
    # C – Context : fashion expert reviewing a wardrobe
    # R – Role    : personal stylist
    # A – Action  : select the best-matching pieces
    # F – Format  : strict JSON
    # T – Tone    : professional, precise, fashion-forward
    # ─────────────────────────────────────────────────────────────────────
    analysis_prompt = f"""
CONTEXT:
You are reviewing a collection of uploaded clothing images for a {gender} customer.
{inventory}
The customer's request: "{prompt}"
Style preference: {style_text}

ROLE:
Act as an expert personal stylist with 15+ years of experience in {gender}'s fashion.
You have deep knowledge of color theory, silhouette pairing, fabric compatibility,
and current style trends.

ACTION:
Examine every uploaded clothing image carefully.
Identify each garment's category (shirt, trouser, jacket, dress, shoes, etc.),
its dominant color(s), pattern, and style.

Then select the BEST possible outfit combination that:
1. Satisfies the customer's explicit request.
2. Follows strong color-coordination and contrast principles.
3. Balances silhouettes (fitted top ↔ relaxed bottom, etc.).
4. Avoids clashing patterns unless intentionally styled.
5. Considers the style preference ({style_text}).

If multiple items belong to the same category (e.g., 3 shirts), choose only ONE
per category — the one that best completes the overall look.

FORMAT:
Return ONLY a valid JSON object — no markdown fences, no extra text:
{{
  "selected_indices": [<0-based index>, ...],
  "garment_summary": [
    {{"index": 0, "category": "...", "color": "...", "why_chosen": "..."}}
  ],
  "reasoning": "<2–3 sentence stylist explanation>",
  "outfit_description": "<15–20 word vivid fashion description of the final look>"
}}

TONE:
Be decisive and fashion-forward. Justify each choice briefly but confidently.
"""

    contents = [analysis_prompt] + images

    response = client.models.generate_content(
        model=TEXT_MODEL,
        contents=contents,
    )

    raw = response.text.strip()
    if raw.startswith("```"):
        raw = raw.replace("```json", "").replace("```", "").strip()

    try:
        return json.loads(raw)
    except Exception:
        # Fallback: use all images
        return {
            "selected_indices": list(range(len(image_paths))),
            "reasoning": "Could not parse stylist analysis; using all provided items.",
            "outfit_description": raw[:200],
        }


# ─────────────────────────────────────────────
#  IMAGE GENERATION
# ─────────────────────────────────────────────

def generate_mannequin_image(
    input_image_paths: list[str],
    prompt: str,
    gender: str,
    style: str,
    output_path: str,
    variation_count: int = 0,
    smart_select: bool = True,
) -> dict:
    """
    Generate a studio-quality mannequin image.

    When smart_select=True AND more than 3 images are supplied, the function
    first calls the text model to pick the best outfit combination, then
    passes only those images to the image-generation model.

    Returns:
        {
            "image_path": str,
            "selected_indices": list[int],   # which originals were used
            "reasoning": str,
            "outfit_description": str,
        }
    """
    all_images = _load_images(input_image_paths)
    style_text = style or "No specific style preference"
    inventory = _build_image_inventory(len(input_image_paths))

    # ── Step 1: Smart outfit selection (multi-image scenario) ──────────────
    selection_info = {
        "selected_indices": list(range(len(input_image_paths))),
        "reasoning": "",
        "outfit_description": "",
    }

    if smart_select and len(input_image_paths) > 3:
        selection_info = analyse_best_outfit_combination(
            input_image_paths, prompt, gender, style
        )

    selected_indices = selection_info.get(
        "selected_indices", list(range(len(input_image_paths)))
    )
    selected_images = [all_images[i] for i in selected_indices
                       if i < len(all_images)]

    # ── Step 2: Build the image-gen prompt (CRAFT) ─────────────────────────
    # C – Context : studio fashion shoot
    # R – Role    : AI fashion photographer / art director
    # A – Action  : render the mannequin wearing the selected outfit
    # F – Format  : photorealistic studio image, described constraints
    # T – Tone    : editorial, high-fashion, precise
    # ─────────────────────────────────────────────────────────────────────

    variation_note = ""
    if variation_count > 0:
        variation_note = f"""
VARIATION DIRECTIVE (attempt #{variation_count}):
Generate a distinctly different pose, lighting setup, or accessory combination
compared to any previous generation. Do not repeat the same visual outcome.
"""

    outfit_context = ""
    if selection_info.get("outfit_description"):
        outfit_context = f"""
Selected outfit summary from stylist analysis:
"{selection_info['outfit_description']}"
"""

    final_prompt = f"""
CONTEXT:
You are rendering images for a high-end fashion brand's digital lookbook.
{inventory}
{len(selected_images)} garment(s) have been selected by a stylist for this look.
{outfit_context}

ROLE:
Act as a world-class AI fashion art director specialising in mannequin-based
lookbook photography for high-end retail brands.

ACTION:
Generate a realistic, full-body studio image of a {gender} TAILOR'S MANNEQUIN
(dress form / display mannequin) wearing EXACTLY the clothing items shown in
the provided images.

CRITICAL — MANNEQUIN RULES (never break these):
- The figure MUST be a mannequin — a smooth, featureless, department-store-style
  display form. NOT a real human being, NOT a CGI person, NOT an illustration.
- The mannequin body should be matte white, off-white, beige, or light grey —
  the classic retail display finish.
- No human face, no skin, no hair, no eyes. The head (if shown) is a plain
  oval mannequin head with no facial features.
- The mannequin MUST have full legs and feet — use a full-body mannequin form,
  NOT a torso-only or half-body form.
- The full figure from head to toe must be visible in the frame.

CRITICAL — SHOE RULES (never break these):
- Shoes MUST be worn ON the mannequin's feet — fitted on, exactly as they
  would appear on a dressed display mannequin in a retail store.
- Do NOT place shoes on the floor, beside the mannequin, or floating nearby.
- Both shoes must be visible, worn on the feet, laced/buckled/fitted correctly.
- If no shoe image is provided, add matching complementary shoes ON the feet.

CLOTHING RULES:
1. USE ONLY the provided {len(selected_images)} selected garment image(s) —
   preserve their exact colors, patterns, textures, and design details perfectly.
2. Honour the customer's request: "{prompt}"
3. Apply the style preference: {style_text}
4. Complete the outfit with any missing accessories (shoe, belt, bag, watch, etc.)
   that naturally complement the selected pieces.
5. Every garment and shoe must be worn ON the mannequin — nothing displayed off-body.
6. Clothes must drape and fit naturally on the mannequin form.

STUDIO RULES:
6. Apply professional studio lighting: soft key light, subtle fill, clean cast shadow.
7. Background: pure white or very light grey seamless studio backdrop.
8. The result must look like a real fashion e-commerce product photograph.
9. No text, watermarks, or graphics overlaid on the image.

FORMAT:
Single photorealistic image. Full-body mannequin — head to toe, feet and shoes
fully visible in frame. Portrait orientation (3:4 ratio).
Sharp focus on clothing and shoe details. Clean retail-display aesthetic.

TONE:
Editorial, aspirational, precise. The outfit on the mannequin should look
intentionally curated — exactly as it would appear in a luxury retail store window.

{variation_note}
"""

    contents = [final_prompt] + selected_images

    # ── Step 3: Call the image model ───────────────────────────────────────
    response = client.models.generate_content(
        model=IMAGE_MODEL,
        contents=contents,
    )

    for part in response.candidates[0].content.parts:
        if hasattr(part, "inline_data") and part.inline_data:
            generated_image = Image.open(BytesIO(part.inline_data.data))
            generated_image.save(output_path)

            return {
                "image_path": output_path,
                "selected_indices": selected_indices,
                "reasoning": selection_info.get("reasoning", ""),
                "outfit_description": selection_info.get("outfit_description", ""),
            }

    raise Exception("No image returned from Gemini image model.")


# ─────────────────────────────────────────────
#  TEXT GENERATION  (title + description)
# ─────────────────────────────────────────────

def generate_title_description(
    prompt: str,
    gender: str,
    style: str,
    outfit_description: str = "",
) -> dict:
    """
    Generate a catchy title and rich fashion description for the outfit.

    outfit_description: optional stylist summary injected for richer output.
    """
    style_text = style or "No specific style preference"
    stylist_context = (
        f'\nStylist\'s outfit summary: "{outfit_description}"'
        if outfit_description else ""
    )

    # ── CRAFT prompt ──────────────────────────────────────────────────────
    text_prompt = f"""
CONTEXT:
A fashion AI has just generated an outfit look for a {gender} customer.
Customer's request: "{prompt}"
Style preference: {style_text}{stylist_context}

ROLE:
You are a senior fashion copywriter for a luxury e-commerce brand.

ACTION:
Write the following copy for this outfit:
1. A SHORT TITLE — exactly 3 to 5 words, catchy and fashion-forward.
2. A DESCRIPTION — exactly 15 to 20 words in one flowing sentence,
   rich with style vocabulary and visual detail.

FORMAT:
Return ONLY a valid JSON object — no markdown, no extra text:
{{
    "title": "...",
    "description": "..."
}}

TONE:
Confident, editorial, aspirational. Avoid generic phrases like
"stylish look" or "great outfit". Be specific and evocative.
"""

    response = client.models.generate_content(
        model=TEXT_MODEL,
        contents=text_prompt,
    )

    raw = response.text.strip()
    if raw.startswith("```"):
        raw = raw.replace("```json", "").replace("```", "").strip()

    try:
        return json.loads(raw)
    except Exception:
        return {
            "title": "Curated Style Look",
            "description": response.text,
        }