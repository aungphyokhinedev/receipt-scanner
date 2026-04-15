import asyncio
import os
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from ai_processing import AIProcessingError, process_receipt


BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_PROCESS_TIMEOUT_SEC = 180.0

app = FastAPI(title="Receipt-to-Excel Backend API")


class ProcessRequest(BaseModel):
    file_id: str = Field(..., min_length=1)
    required_fields: list[str] = Field(..., min_length=1)


def _resolve_upload_path(file_id: str) -> Path:
    matches = list(UPLOAD_DIR.glob(f"{file_id}.*"))
    if not matches:
        raise HTTPException(status_code=404, detail="file_id not found.")
    return matches[0]


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/upload")
async def upload_receipt(file: UploadFile = File(...)) -> dict[str, str]:
    if not file.filename:
        raise HTTPException(status_code=422, detail="Uploaded file is missing a filename.")
    if not (file.content_type and file.content_type.startswith("image/")):
        raise HTTPException(status_code=422, detail="Only image uploads are supported.")

    file_id = str(uuid.uuid4())
    suffix = Path(file.filename).suffix.lower() or ".bin"
    file_path = UPLOAD_DIR / f"{file_id}{suffix}"

    payload = await file.read()
    if not payload:
        raise HTTPException(status_code=422, detail="Uploaded file is empty.")

    await run_in_threadpool(file_path.write_bytes, payload)
    return {"file_id": file_id}


@app.post("/process")
async def process_receipt_endpoint(request: ProcessRequest) -> dict[str, Any]:
    upload_path = _resolve_upload_path(request.file_id)

    normalized_fields = [field.strip() for field in request.required_fields if field.strip()]
    if not normalized_fields:
        raise HTTPException(status_code=422, detail="required_fields must include at least one non-empty field.")

    timeout_sec = float(os.getenv("PROCESS_ENDPOINT_TIMEOUT_SECONDS", str(DEFAULT_PROCESS_TIMEOUT_SEC)))
    try:
        result = await asyncio.wait_for(
            run_in_threadpool(process_receipt, str(upload_path), normalized_fields),
            timeout=timeout_sec,
        )
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail=f"Receipt processing timed out after {int(timeout_sec)} seconds.",
        ) from None
    except AIProcessingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Unexpected server error during receipt processing.") from exc

    return result
