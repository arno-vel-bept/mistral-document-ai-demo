"""Tests for MistralDocumentService — written first (TDD red phase)."""

import json

import httpx
import pytest
from pydantic import BaseModel, Field, ValidationError

from mistral_service import MistralDocumentService


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

BASE_URL = "https://example.azure.com/providers/mistral/azure/ocr"
API_KEY = "test-key"
MODEL = "mistral-document-ai-2505"

RAW_B64 = "JVBERi0xLjQ="  # a small fake base64 string (not a real PDF)
DATA_URL = f"data:application/pdf;base64,{RAW_B64}"


class JobResult(BaseModel):
    title: str = Field(..., description="Job title.")
    salary: int = Field(..., description="Annual salary.")


GOOD_ANNOTATION = json.dumps({"title": "Data Engineer", "salary": 80000})

GOOD_RESPONSE_BODY = {
    "pages": [],
    "model": MODEL,
    "document_annotation": GOOD_ANNOTATION,
    "usage_info": {},
    "content_filter_results": {},
}


def make_service(httpx_mock=None) -> MistralDocumentService:
    """Helper: build a service with an injected client when mocking."""
    if httpx_mock is not None:
        client = httpx.AsyncClient()
        return MistralDocumentService(
            base_url=BASE_URL, api_key=API_KEY, model=MODEL, client=client
        )
    return MistralDocumentService(base_url=BASE_URL, api_key=API_KEY, model=MODEL)


# ---------------------------------------------------------------------------
# Payload / request shape
# ---------------------------------------------------------------------------


async def test_sends_correct_payload(httpx_mock):
    """Service POSTs correct model, document, and annotation format."""
    httpx_mock.add_response(json=GOOD_RESPONSE_BODY)

    async with MistralDocumentService(
        base_url=BASE_URL, api_key=API_KEY, model=MODEL
    ) as svc:
        await svc.extract(RAW_B64, JobResult)

    request = httpx_mock.get_request()
    body = json.loads(request.content)

    assert body["model"] == MODEL
    assert body["document"]["type"] == "document_url"
    assert "document_annotation_format" in body
    assert body["document_annotation_format"]["type"] == "json_schema"


async def test_sends_authorization_header(httpx_mock):
    """Authorization header contains the Bearer token."""
    httpx_mock.add_response(json=GOOD_RESPONSE_BODY)

    async with MistralDocumentService(
        base_url=BASE_URL, api_key=API_KEY, model=MODEL
    ) as svc:
        await svc.extract(RAW_B64, JobResult)

    request = httpx_mock.get_request()
    assert request.headers["Authorization"] == f"Bearer {API_KEY}"


# ---------------------------------------------------------------------------
# Data URL handling
# ---------------------------------------------------------------------------


async def test_wraps_raw_base64_in_data_url(httpx_mock):
    """Plain base64 string gets prefixed with data:application/pdf;base64,"""
    httpx_mock.add_response(json=GOOD_RESPONSE_BODY)

    async with MistralDocumentService(
        base_url=BASE_URL, api_key=API_KEY, model=MODEL
    ) as svc:
        await svc.extract(RAW_B64, JobResult)

    body = json.loads(httpx_mock.get_request().content)
    assert body["document"]["document_url"] == DATA_URL


async def test_passes_through_existing_data_url(httpx_mock):
    """A string that already starts with 'data:' is not double-wrapped."""
    httpx_mock.add_response(json=GOOD_RESPONSE_BODY)

    async with MistralDocumentService(
        base_url=BASE_URL, api_key=API_KEY, model=MODEL
    ) as svc:
        await svc.extract(DATA_URL, JobResult)

    body = json.loads(httpx_mock.get_request().content)
    assert body["document"]["document_url"] == DATA_URL


async def test_custom_mime_type_used(httpx_mock):
    """Custom mime_type is used when wrapping raw base64."""
    httpx_mock.add_response(json=GOOD_RESPONSE_BODY)

    async with MistralDocumentService(
        base_url=BASE_URL, api_key=API_KEY, model=MODEL
    ) as svc:
        await svc.extract(RAW_B64, JobResult, mime_type="image/jpeg")

    body = json.loads(httpx_mock.get_request().content)
    assert body["document"]["document_url"].startswith("data:image/jpeg;base64,")


# ---------------------------------------------------------------------------
# Response parsing
# ---------------------------------------------------------------------------


async def test_parses_annotation_to_model(httpx_mock):
    """document_annotation JSON string is parsed into the correct Pydantic model."""
    httpx_mock.add_response(json=GOOD_RESPONSE_BODY)

    async with MistralDocumentService(
        base_url=BASE_URL, api_key=API_KEY, model=MODEL
    ) as svc:
        result = await svc.extract(RAW_B64, JobResult)

    assert isinstance(result, JobResult)
    assert result.title == "Data Engineer"
    assert result.salary == 80000


async def test_include_image_base64_forwarded(httpx_mock):
    """include_image_base64 flag is forwarded to the request body."""
    httpx_mock.add_response(json=GOOD_RESPONSE_BODY)

    async with MistralDocumentService(
        base_url=BASE_URL, api_key=API_KEY, model=MODEL
    ) as svc:
        await svc.extract(RAW_B64, JobResult, include_image_base64=True)

    body = json.loads(httpx_mock.get_request().content)
    assert body["include_image_base64"] is True


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------


async def test_raises_on_http_error(httpx_mock):
    """HTTP 4xx/5xx raises httpx.HTTPStatusError."""
    httpx_mock.add_response(status_code=401)

    async with MistralDocumentService(
        base_url=BASE_URL, api_key=API_KEY, model=MODEL
    ) as svc:
        with pytest.raises(httpx.HTTPStatusError):
            await svc.extract(RAW_B64, JobResult)


async def test_raises_on_missing_annotation(httpx_mock):
    """Response without document_annotation raises KeyError."""
    httpx_mock.add_response(json={"pages": [], "model": MODEL})

    async with MistralDocumentService(
        base_url=BASE_URL, api_key=API_KEY, model=MODEL
    ) as svc:
        with pytest.raises(KeyError):
            await svc.extract(RAW_B64, JobResult)


async def test_raises_on_invalid_json_annotation(httpx_mock):
    """Malformed JSON in document_annotation raises json.JSONDecodeError."""
    bad_body = {**GOOD_RESPONSE_BODY, "document_annotation": "not-valid-json{{{"}
    httpx_mock.add_response(json=bad_body)

    async with MistralDocumentService(
        base_url=BASE_URL, api_key=API_KEY, model=MODEL
    ) as svc:
        with pytest.raises(json.JSONDecodeError):
            await svc.extract(RAW_B64, JobResult)


async def test_raises_on_validation_error(httpx_mock):
    """Data that doesn't match the model schema raises pydantic.ValidationError."""
    bad_annotation = json.dumps({"wrong_field": "oops"})
    bad_body = {**GOOD_RESPONSE_BODY, "document_annotation": bad_annotation}
    httpx_mock.add_response(json=bad_body)

    async with MistralDocumentService(
        base_url=BASE_URL, api_key=API_KEY, model=MODEL
    ) as svc:
        with pytest.raises(ValidationError):
            await svc.extract(RAW_B64, JobResult)


# ---------------------------------------------------------------------------
# Context manager / client ownership
# ---------------------------------------------------------------------------


async def test_context_manager_closes_owned_client():
    """Service created without an injected client closes it on __aexit__."""
    svc = MistralDocumentService(base_url=BASE_URL, api_key=API_KEY, model=MODEL)
    async with svc:
        client = svc._client
        assert not client.is_closed
    assert client.is_closed


async def test_context_manager_leaves_injected_client_open():
    """Service with an injected client does NOT close it on __aexit__."""
    injected = httpx.AsyncClient()
    svc = MistralDocumentService(
        base_url=BASE_URL, api_key=API_KEY, model=MODEL, client=injected
    )
    async with svc:
        pass
    assert not injected.is_closed
    await injected.aclose()


async def test_service_usable_without_context_manager(httpx_mock):
    """Service can be used without async-with when a client is injected."""
    httpx_mock.add_response(json=GOOD_RESPONSE_BODY)

    client = httpx.AsyncClient()
    svc = MistralDocumentService(
        base_url=BASE_URL, api_key=API_KEY, model=MODEL, client=client
    )
    result = await svc.extract(RAW_B64, JobResult)
    assert isinstance(result, JobResult)
    await client.aclose()
