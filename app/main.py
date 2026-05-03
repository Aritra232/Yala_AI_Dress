import os
import uuid
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.staticfiles import StaticFiles
from typing import List
from app.services.gemini_service import (
    generate_mannequin_image,
    generate_title_description
)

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
        # ✅ Validation
        if not prompt.strip():
            return {"error": "Prompt is required"}

        if gender.lower() not in ["male", "female"]:
            return {"error": "gender must be male or female"}

        if len(images) == 0:
            return {"error": "At least one image is required"}

        saved_paths = []

        # ✅ Save uploaded images
        for img in images:
            unique_name = f"{uuid.uuid4()}_{img.filename}"
            path = os.path.join(UPLOAD_DIR, unique_name)

            with open(path, "wb") as f:
                f.write(await img.read())

            saved_paths.append(path)

        # ✅ Output image
        output_filename = f"generated_{uuid.uuid4()}.png"
        output_path = os.path.join(OUTPUT_DIR, output_filename)

        generate_mannequin_image(
            input_image_paths=saved_paths,
            prompt=prompt,
            gender=gender,
            style=style,
            output_path=output_path,
            variation_count=variation
        )

        # ✅ Generate title & description
        text_data = generate_title_description(prompt, gender, style)

        return {
            "message": "Generation completed",
            "image_url": f"/static/outputs/{output_filename}",
            "title": text_data.get("title"),
            "description": text_data.get("description")
        }

    except Exception as e:
        return {"error": str(e)}