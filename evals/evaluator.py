from statistics import mean, median

from invoiceflow.money import to_cents
from invoiceflow.extraction_schemas import ExtractedInvoice

def amounts_match(expected: str | None, actual: str | None) -> bool:

    if expected is None or actual is None:
        return expected is None and actual is None
    
    expected_cetns = to_cents(expected)

    try:
        actual_cents = to_cents(actual)
    except ValueError:
        return False

    return actual_cents == expected_cetns


def evaluate_extraction(expected: ExtractedInvoice, actual: ExtractedInvoice) -> dict[str, bool]:
    return {
        "id": expected.id == actual.id,
        "customer": expected.customer == actual.customer,
        "amount": amounts_match(expected.amount, actual.amount),
        "status": expected.status == actual.status
    }


def summarize_results(results: list[dict]) -> dict:
    if not results:
        raise ValueError("Cannot summarize empty results")

    total = len(results)
    completed = [result for result in results if result["status"] == "completed"]
    count = len(completed)
    correct = sum(result["exact_match"] for result in completed)
    latencies = [result["latency_seconds"] for result in completed]
    field_counts = {
        field: sum(result["field_matches"][field] for result in completed)
        for field in ExtractedInvoice.model_fields
    }

    return {
        "total_cases": total,
        "completed_cases": count,
        "unavailable_cases": total - count,
        "correctly_extracted_documents": correct,
        "field_accuracy": {
            field: matches / count for field, matches in field_counts.items()
        } if count else None,
        "overall_field_accuracy": (
            sum(field_counts.values()) / (count * len(field_counts)) if count else None
        ),
        "exact_match_rate": correct / count if count else None,
        "availability_rate": count / total,
        "end_to_end_success_rate": correct / total,
        "average_latency_seconds": mean(latencies) if count else None,
        "median_latency_seconds": median(latencies) if count else None,
    }
