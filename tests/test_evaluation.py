from unittest.mock import Mock

import pytest

from evals.evaluator import amounts_match, evaluate_extraction, summarize_results
from evals.runner import evaluate_case, evaluate_dataset
from invoiceflow.exceptions import ExtractorUnavailableError
from invoiceflow.extraction_schemas import ExtractedInvoice
from tests.fakes import FakeExtractor


INVOICE = ExtractedInvoice(id="INV-001", customer="Acme", amount="10.00", status="paid")
CASE = {"case_id": "first", "document": "Invoice text", "expected": INVOICE.model_dump()}
MATCHES = {"id": True, "customer": True, "amount": True, "status": True}


@pytest.mark.parametrize("actual", ["10", "10.0", "010.00"])
def test_equivalent_amounts(actual):
    assert amounts_match("10.00", actual)


@pytest.mark.parametrize("actual", ["10.01", "10.000", "$10", "-10", "", None])
def test_incorrect_or_invalid_amount(actual):
    assert not amounts_match("10.00", actual)


def test_missing_amounts():
    assert amounts_match(None, None)
    assert not amounts_match(None, "0")


@pytest.mark.parametrize("field,value", [
    ("id", "INV-002"), ("customer", None), ("amount", "invalid"), ("status", "unpaid")
])
def test_field_comparisons(field, value):
    actual = INVOICE.model_copy(update={field: value})
    assert evaluate_extraction(INVOICE, actual) == {**MATCHES, field: False}


def test_successful_case():
    result = evaluate_case(CASE, FakeExtractor(INVOICE))
    assert result["latency_seconds"] >= 0
    assert result == {
        "case_id": "first", "status": "completed", "field_matches": MATCHES,
        "exact_match": True, "latency_seconds": result["latency_seconds"],
    }


def test_dataset_continues_after_unavailable_case():
    extractor = Mock(spec=FakeExtractor)
    extractor.extract.side_effect = [ExtractorUnavailableError("offline"), INVOICE]
    first, second = evaluate_dataset([CASE, {**CASE, "case_id": "second"}], extractor)
    assert first["case_id"] == "first"
    assert first["status"] == "unavailable"
    assert first["field_matches"] is None
    assert first["exact_match"] is None
    assert first["latency_seconds"] >= 0
    assert second["case_id"] == "second"
    assert second["status"] == "completed"
    assert second["exact_match"] is True


def test_unexpected_error_propagates():
    extractor = Mock(spec=FakeExtractor)
    extractor.extract.side_effect = RuntimeError("unexpected")
    with pytest.raises(RuntimeError, match="unexpected"):
        evaluate_dataset([CASE], extractor)


SUCCESS = {"status": "completed", "field_matches": MATCHES,
           "exact_match": True, "latency_seconds": 1.0}
UNAVAILABLE = {"status": "unavailable", "field_matches": None,
               "exact_match": None, "latency_seconds": 100.0}


def test_mixed_summary():
    incorrect = {**SUCCESS, "field_matches": {**MATCHES, "amount": False},
                 "exact_match": False, "latency_seconds": 9.0}
    results = [SUCCESS, incorrect, UNAVAILABLE, {**SUCCESS, "latency_seconds": 2.0}]
    assert summarize_results(results) == {
        "total_cases": 4,
        "completed_cases": 3,
        "unavailable_cases": 1,
        "correctly_extracted_documents": 2,
        "field_accuracy": {"id": 1.0, "customer": 1.0, "amount": 2/3, "status": 1.0},
        "overall_field_accuracy": 11/12,
        "exact_match_rate": 2/3,
        "availability_rate": 0.75,
        "end_to_end_success_rate": 0.5,
        "average_latency_seconds": 4.0,
        "median_latency_seconds": 2.0,
    }


def test_all_successful():
    summary = summarize_results([SUCCESS, {**SUCCESS, "latency_seconds": 4.0}])
    assert summary["correctly_extracted_documents"] == 2
    assert summary["unavailable_cases"] == 0
    assert summary["field_accuracy"] == dict.fromkeys(MATCHES, 1.0)
    assert summary["median_latency_seconds"] == 2.5
    for key in ("overall_field_accuracy", "exact_match_rate", "availability_rate",
                "end_to_end_success_rate"):
        assert isinstance(summary[key], float)
        assert summary[key] == 1.0


def test_all_unavailable():
    summary = summarize_results([UNAVAILABLE, UNAVAILABLE])
    assert summary["completed_cases"] == summary["correctly_extracted_documents"] == 0
    assert summary["unavailable_cases"] == summary["total_cases"] == 2
    assert summary["availability_rate"] == summary["end_to_end_success_rate"] == 0.0
    for key in ("field_accuracy", "overall_field_accuracy", "exact_match_rate",
                "average_latency_seconds", "median_latency_seconds"):
        assert summary[key] is None


def test_empty_results():
    with pytest.raises(ValueError):
        summarize_results([])
