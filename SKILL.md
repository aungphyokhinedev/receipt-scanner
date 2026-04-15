---
name: receipt-gemini-json-extraction
description: Extract receipt data using Gemini multimodal input (original color image) and structured JSON output. Use when implementing or troubleshooting receipt upload, Myanmar text handling, field extraction, and strict JSON validation in FastAPI backends.
---

# Receipt Image To JSON Workflow

## Use Cases

Apply this workflow when:
- creating receipt upload and processing endpoints
- debugging extraction quality or Myanmar (Zawgyi vs Unicode) normalization
- enforcing strict JSON output from Gemini

## Steps

1. Validate input contract:
   - ensure `file_id` exists
   - ensure `required_fields` is a non-empty string list
2. Read original image bytes from disk; send color image to Gemini 1.5 Flash with `GOOGLE_API_KEY`
3. Require JSON-only output and nulls for missing fields
4. Parse and validate JSON:
   - reject non-JSON and non-object outputs
   - ensure every requested field exists in final response
5. Return stable API result:
   - use explicit HTTP status mapping for input/file/AI errors

## Error Mapping

- `404`: upload not found for `file_id`
- `422`: invalid upload or malformed request fields
- `502`: Gemini processing failure
- `504`: overall processing timeout
- `500`: unexpected server-side failure

## Troubleshooting

- If Gemini fails, confirm `GOOGLE_API_KEY` and `GEMINI_MODEL`.
- If parsing fails, harden prompt and retain strict JSON parsing in code.
- API key billing is tied to the Google Cloud project where the key was created.
