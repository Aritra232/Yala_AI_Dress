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
You are producing a flagship image for a global fashion brand whose customers
span every culture, occasion, and style tradition — Congolese sapeur elegance,
British tailoring, Italian sprezzatura, South Asian festive dress, Japanese
streetwear, West African ceremonial wear, and beyond.
The subject is a full-body {gender} retail display mannequin, fully dressed
from head to every extremity, exactly as a master window dresser would present
it in a world-class department store.
{inventory}
{len(selected_images)} garment(s) have been selected for this look.
{outfit_context}
Customer's request: "{prompt}"
Style direction: {style_text}

ROLE:
You are a globally respected fashion stylist and art director who has dressed
mannequins for Harrods, Galeries Lafayette, and 10 Corso Como. Your defining
professional standard is this: when a mannequin leaves your hands, it is
dressed as a complete cultural statement — every part of the body that the
style tradition in question would dress IS dressed, with nothing left bare,
unfinished, or culturally inconsistent. You do not name specific item types
in advance; instead you read the style, the occasion, the gender, and the
cultural signals in the request, then dress the mannequin the way a master
of that tradition would — completely and authentically.

ACTION:
Using the provided clothing images as your foundation, dress this {gender}
mannequin into a fully realised, culturally coherent look by following the
intuition of a world-class stylist:

1. ANCHOR the look with the exact provided garment(s) — reproduce every
   color, fabric texture, pattern, and design detail with perfect fidelity.

2. READ the cultural and stylistic signals in "{prompt}" and "{style_text}".
   Understand what tradition, occasion, and aesthetic world this outfit lives in.

3. COMPLETE the mannequin the way a stylist from that specific tradition would —
   adding every layer, covering, and adornment that belongs to this look in its
   cultural and stylistic context. What goes on the body above the waist?
   What goes below? What goes on the extremities? What is carried, worn on the
   head, wrapped, tied, or layered? Answer each question through the lens of
   the style and occasion — not through a generic checklist.

4. ENSURE the mannequin is fully dressed from its highest visible point to its
   lowest — no part of the mannequin that the style tradition would cover
   should be left bare or unfinished.

5. The mannequin must be a smooth, matte, featureless retail display form —
   white, off-white, or light grey. NOT a real person, NOT a CGI human.
   Plain head, no facial features, no skin tone, no hair.

6. The entire mannequin — from top to bottom, fully dressed — must be
   visible within the frame.

STUDIO SETUP:
Soft key light from upper-left, gentle fill from the right, subtle grounded
shadow. Pure white or pale grey seamless backdrop. The final image must be
indistinguishable from a real luxury e-commerce product photograph.
No text, watermarks, or graphic overlays.

FORMAT:
Single photorealistic image. The complete, fully dressed mannequin fills the
portrait frame (3:4 ratio) from top to bottom — every dressed zone visible.
Sharp focus on fabric, texture, and styling details throughout.

TONE:
Culturally fluent, aspirational, and complete. The image should feel like the
definitive, approved shot — as if the world's finest stylist for this specific
tradition signed off on every detail, leaving nothing unconsidered and nothing
undressed.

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