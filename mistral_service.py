"""Async service for the Mistral Document AI endpoint on Azure Foundry.

Usage example::

    async with MistralDocumentService(
        base_url=os.environ["MISTRAL_FOUNDRY_BASE_URL"],
        api_key=os.environ["MISTRAL_FOUNDRY_API_KEY"],
    ) as svc:
        result: JobPosting = await svc.extract(
            document_base64=base64_pdf_string,
            response_model=JobPosting,
        )
"""

from __future__ import annotations

import json
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel

from schema_utils import build_document_annotation_format

T = TypeVar("T", bound=BaseModel)


class MistralDocumentService:
    """Wraps the Mistral Document AI OCR endpoint on Azure Foundry.

    Accepts a Pydantic model class to describe the extraction schema, sends
    the document to the API, and returns a validated Pydantic instance.

    Args:
        base_url: Full Azure Foundry OCR endpoint URL.
        api_key:  Azure API key used as a Bearer token.
        model:    Mistral model identifier (default: ``mistral-document-ai-2505``).
        timeout:  Read/write timeout in seconds for the owned client (default: 120).
                  OCR on large documents can take tens of seconds.  Ignored when
                  an external *client* is supplied.
        client:   Optional pre-built ``httpx.AsyncClient``.  If provided, the
                  caller is responsible for its lifecycle — the service will
                  **not** close it.  If omitted, the service creates and owns
                  its own client (closed on ``__aexit__``).

    Raises:
        httpx.HTTPStatusError:  HTTP 4xx / 5xx from the API.
        KeyError:               ``document_annotation`` field absent in response.
        json.JSONDecodeError:   ``document_annotation`` value is not valid JSON.
        pydantic.ValidationError: Response data does not match *response_model*.
    """

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str = "mistral-document-ai-2505",
        timeout: float = 120.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url
        self._api_key = api_key
        self._model = model
        self._owned_client = client is None
        self._client: httpx.AsyncClient = client or httpx.AsyncClient(timeout=timeout)

    # ------------------------------------------------------------------
    # Async context manager
    # ------------------------------------------------------------------

    async def __aenter__(self) -> "MistralDocumentService":
        return self

    async def __aexit__(self, *_: Any) -> None:
        if self._owned_client:
            await self._client.aclose()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def extract(
        self,
        document_base64: str,
        response_model: type[T],
        mime_type: str = "application/pdf",
        include_image_base64: bool = False,
    ) -> T:
        """Extract structured data from a document using *response_model* as schema.

        Args:
            document_base64:    Raw base64 string **or** a fully-formed data URL
                                (``data:<mime>;base64,<data>``).  Raw base64 is
                                wrapped automatically using *mime_type*.
            response_model:     Pydantic model class describing the fields to
                                extract.  Nested models are supported.
            mime_type:          MIME type used when wrapping a raw base64 string.
                                Ignored if *document_base64* is already a data URL.
            include_image_base64: Forward the ``include_image_base64`` flag to the
                                  API (useful when you also want page images).

        Returns:
            A validated instance of *response_model* populated from the API response.
        """
        document_url = (
            document_base64
            if document_base64.startswith("data:")
            else f"data:{mime_type};base64,{document_base64}"
        )

        annotation_format = build_document_annotation_format(response_model)

        payload: dict[str, Any] = {
            "model": self._model,
            "document": {
                "type": "document_url",
                "document_url": document_url,
            },
            "include_image_base64": include_image_base64,
            "document_annotation_format": annotation_format,
        }

        response = await self._client.post(
            self._base_url,
            json=payload,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
        )
        response.raise_for_status()

        data = response.json()
        annotation_str: str = data["document_annotation"]
        annotation_dict = json.loads(annotation_str)
        return response_model.model_validate(annotation_dict)
