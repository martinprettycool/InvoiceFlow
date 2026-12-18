from unittest.mock import Mock

import httpx2
import pytest
from google.genai.errors import ClientError, ServerError
from pydantic import ValidationError

from invoiceflow.exceptions import ExtractorResponseError, ExtractorUnavailableError
from invoiceflow.gemini_extractor import GeminiExtractor


@pytest.mark.parametrize("error", [
    ServerError(503, {"message": "Unavailable"}),
    httpx2.ConnectTimeout("Connection timed out"),
    httpx2.ReadTimeout("Read timed out"),
    httpx2.ConnectError("Connection refused"),
])
def test_unavailable_error_preserves_original_cause(error):
    client = Mock()
    client.models.generate_content.side_effect = error
    with pytest.raises(ExtractorUnavailableError) as caught:
        GeminiExtractor(client, model="test").extract("Invoice text")
    assert caught.value.__cause__ is error


@pytest.mark.parametrize("error", [
    ServerError(500, {"message": "Internal error"}),
    ClientError(429, {"message": "Rate limited"}),
    httpx2.WriteTimeout("Write timed out"),
    httpx2.PoolTimeout("Connection pool exhausted"),
    httpx2.ReadError("Read failed"),
    OSError("Local I/O failure"),
    ValueError("Invalid argument"),
    TypeError("Unexpected type"),
])
def test_unrelated_errors_propagate(error):
    client = Mock()
    client.models.generate_content.side_effect = error
    with pytest.raises(type(error)) as caught:
        GeminiExtractor(client, model="test").extract("Invoice text")
    assert caught.value is error


@pytest.mark.parametrize("text", ["{}", "invalid JSON"])
def test_invalid_invoice_response_preserves_validation_error(text):
    client = Mock()
    client.models.generate_content.return_value.text = text
    with pytest.raises(ExtractorResponseError) as caught:
        GeminiExtractor(client, model="test").extract("Invoice text")
    assert isinstance(caught.value.__cause__, ValidationError)
