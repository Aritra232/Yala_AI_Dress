import os
import uuid
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.staticfiles import StaticFiles
from typing import List

from app.services.gemini_service import (
    generate_mannequin_image,
    generate_title_description,
    analyze_outfit_from_images
)

from app.services.fashion_service import get_fashion_products
from app.services.fashion_service import get_grounded_products
from app.services.fashion_service import download_product_reference_images
from app.services.fashion_service import get_single_best_product

app = FastAPI()

OUTPUT_DIR = "app/static/outputs"
UPLOAD_DIR = "app/static/uploads"
REFERENCE_DIR = "app/static/reference_products"

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(REFERENCE_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.post("/generate-mannequin/")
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

        if len(images) < 1:
            return {"error": "At least one image is required"}

        saved_paths = []

        for img in images:
            unique_name = f"{uuid.uuid4()}_{img.filename}"
            path = os.path.join(UPLOAD_DIR, unique_name)

            with open(path, "wb") as f:
                f.write(await img.read())

            saved_paths.append(path)

        output_filename = f"generated_{uuid.uuid4()}.png"
        output_path = os.path.join(OUTPUT_DIR, output_filename)

        outfit_plan = None
        try:
            outfit_plan = analyze_outfit_from_images(saved_paths, prompt, gender, style)
            print("OUTFIT PLAN:", outfit_plan)
        except Exception as analysis_error:
            print("OUTFIT ANALYSIS ERROR:", analysis_error)

        mannequin_prompt = prompt
        if isinstance(outfit_plan, dict):
            mannequin_prompt = (
                f"{prompt}\n\nComplete the look using these missing items: "
                f"{outfit_plan.get('required_accessories', [])} and shoe style {outfit_plan.get('shoe_style', '')}."
            )

        products = get_fashion_products(
            outfit_plan or {},
            gender,
            max_queries_per_category=1,
            max_products_per_query=1
        )
        grounded_products = get_grounded_products(products, max_per_category=1)
        best_product = get_single_best_product(products)
        grounded_reference_paths = download_product_reference_images(
            grounded_products,
            REFERENCE_DIR,
            max_images=3
        )

        if best_product:
            mannequin_prompt = (
                f"{mannequin_prompt}\n\nUse this missing-item product as the closest reference: "
                f"name={best_product.get('name')}, category={best_product.get('category')}, "
                f"query={best_product.get('query')}, link={best_product.get('link')}"
            )

        generate_mannequin_image(
            input_image_paths=saved_paths,
            reference_image_paths=grounded_reference_paths,
            prompt=mannequin_prompt,
            gender=gender,
            style=style,
            output_path=output_path,
            variation_count=variation
        )

        if not os.path.exists(output_path):
            return {"error": "Image generation failed"}

        try:
            text_data = generate_title_description(prompt, gender, style)
        except Exception as title_error:
            print("TITLE GENERATION ERROR:", title_error)
            text_data = {
                "title": "Stylish Outfit Look",
                "description": "Generated outfit based on your uploaded images and prompt."
            }

        selected_products = [best_product] if best_product else []
        fetched_product_image_urls = [
            product.get("image") for product in grounded_products if product.get("image")
        ]

        input_image_urls = [
            f"/static/uploads/{os.path.basename(path)}" for path in saved_paths
        ]
        grounded_reference_urls = [
            f"/static/reference_products/{os.path.basename(path)}" for path in grounded_reference_paths
        ]
        generated_image_url = f"/static/outputs/{output_filename}"
        selected_product_url = best_product.get("link") if best_product else None

        verification_links = {
            "generated_image_url": generated_image_url,
            "selected_product_url": selected_product_url,
            "selected_product_image_url": best_product.get("image") if best_product else None,
            "fetched_product_image_urls": fetched_product_image_urls,
            "input_image_urls": input_image_urls,
            "grounded_reference_urls": grounded_reference_urls,
            "grounding_mode": "image+metadata" if grounded_reference_urls else "metadata-only"
        }

        return {
            "message": "Generation completed",
            "image_url": generated_image_url,
            "title": text_data.get("title"),
            "description": text_data.get("description"),
            "outfit_plan": outfit_plan,
            "products": products,
            "selected_products": selected_products,
            "grounded_products_used": [best_product] if best_product else grounded_products,
            "grounded_reference_count": len(grounded_reference_paths),
            "verification_links": verification_links
        }

    except Exception as e:
        return {"error": str(e)}