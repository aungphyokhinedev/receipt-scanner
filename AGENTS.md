# Agent Instructions

## Project Purpose

Build and maintain a FastAPI backend that:
- stores uploaded receipt images by UUID
- sends the original color image to Gemini 1.5 Flash and extracts requested fields as strict JSON

## File Responsibilities

- `main.py`: API routes, request/response schemas, HTTP error mapping.
- `ai_processing.py`: Gemini prompting, JSON parsing and validation.
- `.cursor/rules/receipt-api.mdc`: persistent coding and safety guidance.

## Coding Conventions

- Keep endpoint handlers focused on validation and orchestration.
- Move business logic and external SDK calls into helper functions.
- Preserve asynchronous API behavior and isolate blocking calls in threadpools.
- Use explicit, user-safe error messages without leaking secrets.

## Validation Checklist

Before finalizing changes:
- run server with `uvicorn main:app --reload`
- verify `/upload` accepts multipart images and returns `file_id`
- verify `/process` resolves `file_id`, runs Gemini on the image, and returns JSON object
- verify unknown `file_id` returns `404`
- verify invalid uploads/fields return `422`
