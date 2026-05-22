import os
import uuid
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.staticfiles import StaticFiles
from typing import List

from app.services.gemini_service import (
    generate_title_description,
    analyze_outfit,
    generate_mannequin_from_products
)

from app.services.fashion_service import get_fashion_products

app = FastAPI()

OUTPUT_DIR = "app/static/outputs"
UPLOAD_DIR = "app/static/uploads"

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.post("/generate-mannequin")
async def generate_mannequin(
    images: List[UploadFile] = File(...),
    prompt: str = Form(...),
    gender: str = Form(...),
    style: str = Form(""),
    variation: int = Form(0)
):
    try:
        if not prompt.strip():
            return {"error": "Prompt is required"}

        if gender.lower() not in ["male", "female"]:
            return {"error": "gender must be male or female"}

        saved_paths = []

        # 🔹 Save uploaded images
        for img in images:
            unique_name = f"{uuid.uuid4()}_{img.filename}"
            path = os.path.join(UPLOAD_DIR, unique_name)

            with open(path, "wb") as f:
                f.write(await img.read())

            saved_paths.append(path)

        # 🔹 Step 1: Analyze outfit (extract exact colors and styles from uploaded images)
        outfit = analyze_outfit(prompt, gender, style, saved_paths)

        # 🔹 Step 2: Fetch products (based on analyzed outfit with exact colors)
        products = get_fashion_products(outfit, gender)

        # 🔹 Step 3: Generate mannequin (PRIMARY: use user uploads | SECONDARY: only if needed)
        output_filename = f"generated_{uuid.uuid4()}.png"
        output_path = os.path.join(OUTPUT_DIR, output_filename)
        
        # Use USER UPLOADED IMAGES as primary for mannequin (they match the actual outfit)
        # This ensures the mannequin shows exactly what user uploaded, not mismatched products
        generate_mannequin_from_products(
            product_images=[],  # Don't use product images for mannequin generation
            fallback_images=saved_paths,  # Use user uploads as primary source
            prompt=prompt,
            gender=gender,
            style=style,
            output_path=output_path,
            variation_count=variation
        )
        
        # Track product search success
        products_found = sum(1 for item in products.values() if item.get("price") != "N/A")

        if not os.path.exists(output_path):
            return {"error": "Image generation failed"}

        # 🔹 Step 5: Title + description (using product context)
        text_data = generate_title_description(prompt, gender, style, products)

        return {
            "message": "Generation completed",
            "image_url": f"/static/outputs/{output_filename}",
            "title": text_data.get("title"),
            "description": text_data.get("description"),
            "products": products,
            "metadata": {
                "products_found": products_found,
                "total_categories": len(products),
                "mannequin_source": "user_uploads",
                "note": "Mannequin generated from user-uploaded images to ensure accuracy. Products shown are recommendations based on image analysis.",
                "outfit_analysis": outfit
            }
        }

    except Exception as e:
        return {"error": str(e)}