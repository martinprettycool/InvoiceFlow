from time import perf_counter
from invoiceflow.extractor import InvoiceExtractor
from invoiceflow.extraction_schemas import ExtractedInvoice
from evals.evaluator import evaluate_extraction, summarize_results
import json
from dotenv import load_dotenv
import os
from pathlib import Path
from google import genai
from invoiceflow.gemini_extractor import open_gemini_extractor
from google.genai import types
from invoiceflow.exceptions import ExtractorUnavailableError

retry_options = types.HttpRetryOptions(
    attempts=3,
    initial_delay=1.0,
    max_delay=4.0,
    exp_base=2.0,
    jitter=0.5,
    http_status_codes=[503]
)

http_options = types.HttpOptions(
    timeout=15000,
    retry_options=retry_options
)


def main():
    load_dotenv()

    dataset_path = Path(__file__).with_name("dataset.json")
    cases = load_dataset(str(dataset_path))

    with open_gemini_extractor() as extractor:
        results = evaluate_dataset(cases, extractor)

    print(json.dumps({"results": results, "summary": summarize_results(results)}, indent=2))



def load_dataset(path: str) -> list[dict]:
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)

def evaluate_dataset(cases: list[dict], extractor: InvoiceExtractor) -> list[dict]:
    return [evaluate_case(case, extractor) for case in cases]

def evaluate_case(case: dict, extractor: InvoiceExtractor) -> dict:
    document = case["document"]
    
    expected = ExtractedInvoice.model_validate(case["expected"])
    
    start = perf_counter()

    try: 
        extracted_invoice = extractor.extract(document)
    except ExtractorUnavailableError:
        elapsed = perf_counter() - start
        return {
        "case_id": case["case_id"],
        "status": "unavailable",
        "field_matches": None,
        "exact_match": None,
        "latency_seconds": elapsed
        }
    elapsed = perf_counter() - start
    matches = evaluate_extraction(expected, extracted_invoice)

    return {
        "case_id": case["case_id"],
        "status": "completed",
        "field_matches": matches,
        "exact_match": all(matches.values()),
        "latency_seconds": elapsed
    }

if __name__ == "__main__":
    main()
