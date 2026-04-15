import json
import mimetypes
import os
from pathlib import Path
import time
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
import httpx


load_dotenv()

DEFAULT_GEMINI_MODEL = "gemini-1.5-flash"
DEFAULT_GEMINI_TIMEOUT_SEC = 120.0
DEFAULT_GEMINI_CONNECT_TIMEOUT_SEC = 20.0
DEFAULT_GEMINI_RETRY_ATTEMPTS = 2
DEFAULT_GEMINI_RETRY_DELAY_SEC = 1.0
DEFAULT_GEMINI_TRUST_ENV = False


class AIProcessingError(Exception):
    """Raised when Gemini extraction fails."""


def _mime_type_for_image_path(image_path: str) -> str:
    mime, _ = mimetypes.guess_type(image_path)
    if mime and mime.startswith("image/"):
        return mime
    return "image/jpeg"


def _extract_json_from_text(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines:
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AIProcessingError("Gemini response was not valid JSON.") from exc

    if not isinstance(parsed, dict):
        raise AIProcessingError("Gemini response must be a JSON object.")
    return parsed


def _is_transient_timeout_error(exc: Exception) -> bool:
    timeout_markers = (
        "timed out",
        "timeout",
        "handshake operation timed out",
        "_ssl.c:",
    )
    visited: set[int] = set()
    current: Exception | None = exc
    while current is not None and id(current) not in visited:
        visited.add(id(current))
        message = str(current).lower()
        class_name = current.__class__.__name__.lower()
        if isinstance(current, TimeoutError) or "timeout" in class_name:
            return True
        if any(marker in message for marker in timeout_markers):
            return True
        current = current.__cause__ or current.__context__
    return False


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def extract_receipt_with_gemini(
    image_path: str,
    required_fields: list[str],
) -> dict[str, Any]:
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise AIProcessingError("Missing GOOGLE_API_KEY in environment.")

    model_name = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)

    path = Path(image_path)
    if not path.is_file():
        raise AIProcessingError(f"Image file not found: {image_path}")

    if path.stat().st_size == 0:
        raise AIProcessingError("Image file is empty.")

    image_bytes = path.read_bytes()
    if not image_bytes:
        raise AIProcessingError("Image file is empty.")

    mime_type = _mime_type_for_image_path(str(path))
    image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)

    fields_str = ", ".join(required_fields)
    prompt = f"""
Look at the image very carefully. It contains Myanmar text.

The Myanmar text might be in Zawgyi or Unicode; please convert everything to Standard Unicode.

Use your internal Myanmar dictionary and food/retail context to correct any misread characters (e.g., if you see 'oက္ခာ', it is likely 'ဝက်သား').

Pay close attention to Myanmar 'subscripts' (Sint-ဆင့်) and 'medials' (Ya-pin, Ya-yit).

You are extracting structured data from this receipt image (original color). Return the result in a clean JSON format.

Task:
- Read the receipt and extract ONLY these fields: {fields_str}
- Return exactly one JSON object (valid JSON; all string values must be plain Unicode text in standard Myanmar script where applicable).
- Do not return markdown, code fences, or explanations outside the JSON.
- If a field is unavailable, set its value to null.
- For "items", return an array of line-item objects when possible.
""".strip()

    response: Any = None
    timeout_sec = float(os.getenv("GEMINI_TIMEOUT_SECONDS", str(DEFAULT_GEMINI_TIMEOUT_SEC)))
    connect_timeout_sec = float(
        os.getenv("GEMINI_CONNECT_TIMEOUT_SECONDS", str(DEFAULT_GEMINI_CONNECT_TIMEOUT_SEC))
    )
    retry_attempts = max(1, int(os.getenv("GEMINI_RETRY_ATTEMPTS", str(DEFAULT_GEMINI_RETRY_ATTEMPTS))))
    retry_delay_sec = max(0.0, float(os.getenv("GEMINI_RETRY_DELAY_SECONDS", str(DEFAULT_GEMINI_RETRY_DELAY_SEC))))
    trust_env = _env_bool("GEMINI_TRUST_ENV", DEFAULT_GEMINI_TRUST_ENV)
    last_exc: Exception | None = None
    http_timeout = httpx.Timeout(
        connect=max(1.0, min(connect_timeout_sec, timeout_sec)),
        read=timeout_sec,
        write=timeout_sec,
        pool=max(1.0, min(connect_timeout_sec, timeout_sec)),
    )

    for attempt in range(1, retry_attempts + 1):
        try:
            with httpx.Client(
                timeout=http_timeout,
                trust_env=trust_env,
                http2=False,
            ) as http_client, genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(httpx_client=http_client),
            ) as client:
                response = client.models.generate_content(
                    model=model_name,
                    contents=[prompt, image_part],
                    config=types.GenerateContentConfig(
                        temperature=0,
                        response_mime_type="application/json",
                    ),
                )
            break
        except Exception as exc:
            last_exc = exc
            if attempt >= retry_attempts or not _is_transient_timeout_error(exc):
                raise AIProcessingError(f"Gemini request failed: {exc}") from exc
            time.sleep(retry_delay_sec)

    if response is None and last_exc is not None:
        raise AIProcessingError(f"Gemini request failed: {last_exc}") from last_exc

    if response is None:
        raise AIProcessingError("Gemini request did not return a response.")

    if not getattr(response, "candidates", None):
        raise AIProcessingError(
            "Gemini returned no candidates (blocked, unsupported, or empty response)."
        )

    response_text = (getattr(response, "text", None) or "").strip()
    if not response_text:
        raise AIProcessingError("Gemini returned an empty response.")
    return _extract_json_from_text(response_text)


def process_receipt(image_path: str, required_fields: list[str]) -> dict[str, Any]:
    structured = extract_receipt_with_gemini(
        image_path=image_path,
        required_fields=required_fields,
    )
    for field in required_fields:
        structured.setdefault(field, None)
    return structured
