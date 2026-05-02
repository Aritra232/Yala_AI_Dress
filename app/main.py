import os
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.staticfiles import StaticFiles
from app.services.gemini_service import generate_mannequin_image

app = FastAPI()

OUTPUT_DIR = "app/static/outputs"
UPLOAD_DIR = "app/static/uploads"

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.post("/generate-mannequin")
async def generate_mannequin(
    image: UploadFile = File(...),
    occasion: str = Form(...),
    gender: str = Form(...),
    prompt: str = Form("")
):
    try:
        if gender.lower() not in ["male", "female"]:
            return {"error": "gender must be male or female"}

        input_path = os.path.join(UPLOAD_DIR, image.filename)
        output_filename = f"generated_{image.filename}"
        output_path = os.path.join(OUTPUT_DIR, output_filename)

        with open(input_path, "wb") as f:
            f.write(await image.read())

        generate_mannequin_image(
            input_image_path=input_path,
            occasion=occasion,
            gender=gender,
            custom_prompt=prompt,
            output_path=output_path
        )

        return {
            "message": "Generation completed",
            "image_url": f"/static/outputs/{output_filename}"
        }

    except Exception as e:
        return {"error": str(e)}