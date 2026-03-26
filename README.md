# Mistral + Azure Foundry Document AI Demo

This repo shows how to extract structured data from PDFs with the Mistral OCR endpoint on Azure Foundry.

You can use it as:
- a quick OCR smoke test (`bash` + `curl`)
- a reusable Python service (`MistralDocumentService`)
- a starter template for document-driven AI apps (job parsing, invoice extraction, form ingestion, and more)

## What You Get

- `mistral_service.py`: async service that calls the Azure Foundry Mistral OCR endpoint
- `schema_utils.py`: turns Pydantic models into strict JSON Schema required by `document_annotation_format`
- `mistral_schema.py`: example extraction schemas (`Document`, `DocumentWithJobPostings`)
- `first_api_call.py`: end-to-end Python example with nested structured output
- `test_mistral_ocr.bash`: raw OCR request (no schema)
- `test_mistral_annotation_ocr.bash`: OCR + structured extraction using schema JSON
- `tests/`: unit tests for service and schema conversion logic

## Prerequisites

- Python `3.11+`
- [Poetry](https://python-poetry.org/)
- An Azure Foundry endpoint for Mistral OCR
- API key with access to that endpoint

## 1) Setup

```bash
poetry install
```

Set your environment variables:

```bash
export AZURE_MISTRAL_ENDPOINT="https://<your-resource>.services.ai.azure.com/providers/mistral/azure/ocr"
export AZURE_FOUNDRY_KEY="<your-api-key>"
```

> The Python service accepts any `base_url` string, so you can also pass endpoint/key programmatically.

## 2) Fastest Way to Try It

### Option A: Bash OCR smoke test

Update the file path inside `test_mistral_ocr.bash` if needed, then run:

```bash
bash test_mistral_ocr.bash
```

Output is saved to `ocr_pdf_output.json`.

### Option B: Python structured extraction

`first_api_call.py` reads a PDF, sends it to the endpoint, and parses the response into `DocumentWithJobPostings`:

```bash
AZURE_MISTRAL_ENDPOINT="$AZURE_MISTRAL_ENDPOINT" \
AZURE_FOUNDRY_KEY="$AZURE_FOUNDRY_KEY" \
poetry run python first_api_call.py
```

## 3) Use Your Own Schema (Recommended)

The core pattern is:

1. Define a Pydantic model for the information you want
2. Pass that model to `MistralDocumentService.extract(...)`
3. Get a validated Python object back

Minimal example:

```python
import asyncio
import base64
import os
from pydantic import BaseModel, Field
from mistral_service import MistralDocumentService


class Invoice(BaseModel):
    vendor: str = Field(..., description="Seller name")
    total: float = Field(..., description="Total invoice amount")


async def main() -> None:
    pdf_bytes = open("invoice.pdf", "rb").read()
    b64 = base64.b64encode(pdf_bytes).decode()

    async with MistralDocumentService(
        base_url=os.environ["AZURE_MISTRAL_ENDPOINT"],
        api_key=os.environ["AZURE_FOUNDRY_KEY"],
    ) as svc:
        result = await svc.extract(b64, Invoice)

    print(result.model_dump())


asyncio.run(main())
```

Why this works:
- `schema_utils.py` inlines nested `$ref` schemas and enforces `additionalProperties: false`
- the resulting schema is sent as `document_annotation_format`
- the API returns `document_annotation` JSON string, then the service validates it via Pydantic

## 4) Build AI Projects from This Demo

Use this repo as a blueprint for:

- **Resume parsing**: `Resume(BaseModel)` with skills, years experience, certifications
- **Invoice automation**: `Invoice(BaseModel)` with line items + totals
- **Contract analysis**: `Contract(BaseModel)` with parties, dates, obligations, risks
- **Recruiting workflows**: extend `JobPosting` and feed outputs into ranking/matching pipelines

Suggested production architecture:
- ingestion worker (upload PDF/image, convert to base64)
- extraction service (this repo's `MistralDocumentService`)
- validation layer (Pydantic model + business rules)
- persistence layer (store raw response + normalized fields)
- app/API layer (search, filter, reporting, downstream agents)

## 5) Run Tests

```bash
poetry run pytest
```

## Common Issues

- `401 Unauthorized`: key is wrong, expired, or missing scope
- `404/405`: endpoint URL is incorrect
- `ValidationError`: model does not match extracted shape; adjust fields/descriptions/types
- Large file timeout: increase service timeout in `MistralDocumentService(..., timeout=...)`

## Security Notes

- Never commit secrets (`.env` is gitignored in this repo)
- Keep endpoint keys in environment variables or a secure secret store
- Consider redacting sensitive document content before logging

## Next Steps

- Add new extraction models in `mistral_schema.py` (or split into domain modules)
- Build a small API (`FastAPI`/`Flask`) around `MistralDocumentService`
- Add golden test fixtures with realistic OCR outputs
- Add retry/backoff and structured error handling for production workloads
