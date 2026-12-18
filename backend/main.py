from pathlib import Path
from io import BytesIO
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError

from backend.config import MAX_IMAGE_BYTES, UPLOAD_DIR, OUTPUT_DIR
from backend.database import (
    init_db,
    save_analysis,
    get_analysis,
    save_verification,
    list_analyses,
)
from backend.schemas import HumanVerification, VerificationRequest
from backend.vision import analyze_image
from backend.documentation import write_markdown, write_pdf

app = FastAPI(title="VisioAI", description="AI Visual Interpretation Assistant", version="1.0.0")

@app.on_event("startup")
def startup():
    Path(UPLOAD_DIR).mkdir(exist_ok=True)
    Path(OUTPUT_DIR).mkdir(exist_ok=True)
    init_db()

@app.get("/")
def home():
    return {"name": "VisioAI", "status": "running", "docs": "/docs"}

@app.post("/analyze")
async def analyze(file: UploadFile = File(...), prompt_type: str = Form("complete")):
    if prompt_type not in {"identification", "relationships", "complete"}:
        raise HTTPException(400, "prompt_type must be identification, relationships, or complete")
    data = await file.read()
    if not data:
        raise HTTPException(400, "Uploaded file is empty")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, f"Image exceeds {MAX_IMAGE_BYTES // (1024*1024)} MB limit")
    try:
        image = Image.open(BytesIO(data))
        image.verify()
        image = Image.open(BytesIO(data))
        if image.format not in {"PNG", "JPEG"}:
            raise HTTPException(415, "Only PNG and JPEG images are supported")
        mime_type = "image/png" if image.format == "PNG" else "image/jpeg"
    except (UnidentifiedImageError, OSError):
        raise HTTPException(415, "File is not a valid PNG or JPEG image")

    safe_name = Path(file.filename or "upload").name
    try:
        result = analyze_image(data, mime_type, prompt_type)
        analysis_id = save_analysis(safe_name, prompt_type, result)
        verification = HumanVerification()
        write_markdown(analysis_id, safe_name, prompt_type, result, verification)
        write_pdf(analysis_id, safe_name, prompt_type, result, verification)
        return {
            "analysis_id": analysis_id,
            "filename": safe_name,
            "prompt_type": prompt_type,
            "analysis": result.model_dump(),
            "verification": verification.model_dump(),
            "reports": {
                "pdf": f"/reports/{analysis_id}/pdf",
                "markdown": f"/reports/{analysis_id}/md"
            }
        }
    except Exception as exc:
        raise HTTPException(502, f"Analysis failed: {str(exc)}")

@app.get("/analyses/{analysis_id}")
def read_analysis(analysis_id: int):
    record = get_analysis(analysis_id)
    if not record:
        raise HTTPException(404, "Analysis not found")
    return {
        "analysis_id": record["analysis_id"],
        "filename": record["filename"],
        "prompt_type": record["prompt_type"],
        "analysis": record["analysis"].model_dump(),
        "verification": record["verification"].model_dump(),
        "reports": {
            "pdf": f"/reports/{analysis_id}/pdf",
            "markdown": f"/reports/{analysis_id}/md",
        },
        "created_at": record["created_at"],
    }

@app.post("/analyses/{analysis_id}/verify")
def verify_analysis(analysis_id: int, body: VerificationRequest):
    record = save_verification(analysis_id, body)
    if not record:
        raise HTTPException(404, "Analysis not found")
    write_markdown(
        analysis_id,
        record["filename"],
        record["prompt_type"],
        record["analysis"],
        record["verification"],
    )
    write_pdf(
        analysis_id,
        record["filename"],
        record["prompt_type"],
        record["analysis"],
        record["verification"],
    )
    return {
        "analysis_id": analysis_id,
        "verification": record["verification"].model_dump(),
    }

@app.get("/history")
def history():
    return {"items": list_analyses()}

@app.get("/reports/{analysis_id}/{format}")
def download_report(analysis_id: int, format: str):
    if format not in {"pdf", "md"}:
        raise HTTPException(400, "format must be pdf or md")
    path = Path(OUTPUT_DIR) / f"analysis_{analysis_id}.{format}"
    if not path.exists():
        raise HTTPException(404, "Report not found")
    return FileResponse(path, filename=path.name)
