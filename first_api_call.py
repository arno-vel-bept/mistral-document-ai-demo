"""Smoke test for MistralDocumentService against the real Azure Foundry endpoint.

Mirrors test_mistral_annotation_ocr.bash — same file, same endpoint, same key —
but uses the richer DocumentWithJobPostings schema (nested JobPosting + TaskData).

Usage:
    AZURE_MISTRAL_ENDPOINT=<url> AZURE_FOUNDRY_KEY=<key> poetry run python first_api_call.py
"""

import asyncio
import base64
import os
from pathlib import Path

from mistral_schema import DocumentWithJobPostings
from mistral_service import MistralDocumentService

PDF_PATH = Path.home() / "Downloads" / "Offres-demploi-completes.pdf"

BASE_URL = os.environ.get(
    "AZURE_MISTRAL_ENDPOINT",
    "https://guillaume-resource.services.ai.azure.com/providers/mistral/azure/ocr",
)
API_KEY = os.environ["AZURE_FOUNDRY_KEY"]


async def main() -> None:
    print(f"Reading PDF: {PDF_PATH}")
    document_base64 = base64.b64encode(PDF_PATH.read_bytes()).decode()

    print(f"Calling endpoint: {BASE_URL}")
    async with MistralDocumentService(base_url=BASE_URL, api_key=API_KEY) as svc:
        result = await svc.extract(document_base64, DocumentWithJobPostings)

    print(f"\nLanguage: {result.language}")
    print(f"Jobs found: {len(result.jobs)}\n")
    for i, job in enumerate(result.jobs, 1):
        print(f"  [{i}] {job.title}  (FTE={job.fte})")
        print(f"      {job.description[:120].strip()}...")
        for task in job.tasks:
            print(f"        - {task.name} ({task.time_allocation}%)")
        print()


if __name__ == "__main__":
    asyncio.run(main())
