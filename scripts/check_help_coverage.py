"""Check one question per help article against a running local chatbot."""
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


CASES = {
    "baggage_001": (
        "How heavy can my checked bag and carry-on be in international Economy?",
        (r"23\s*kg", r"8\s*kg"),
    ),
    "baggage_002": (
        "How much does an extra bag cost on domestic and international flights?",
        (r"£\s*65", r"£\s*95"),
    ),
    "booking_001": (
        "What is the fee to change an Economy flight, excluding the fare difference?",
        (r"£\s*50",),
    ),
    "booking_002": (
        "How soon after buying my ticket can I cancel for a full refund?",
        (r"24\s*hours",),
    ),
    "checkin_001": (
        "When does online check-in open?",
        (r"24\s*hours",),
    ),
    "checkin_002": (
        "When does the airport check-in counter close for an international flight?",
        (r"(?:90\s*minutes|1\.5\s*hours|an hour and a half)",),
    ),
    "seating_001": (
        "How much does an exit-row seat cost?",
        (r"£\s*35",),
    ),
    "meals_001": (
        "How far in advance do I need to request a special meal?",
        (r"48\s*hours|two days|2\s*days",),
    ),
    "assistance_001": (
        "How far ahead should I request wheelchair assistance?",
        (r"48\s*hours|two days|2\s*days",),
    ),
    "loyalty_001": (
        "Which Flying Club tier includes lounge access?",
        (r"\bgold\b",),
    ),
    "contact_001": (
        "Is customer service available around the clock?",
        (r"24\s*/\s*7|around the clock|24 hours a day",),
    ),
    "covid_001": (
        "According to the help article, how often do HEPA filters refresh cabin air?",
        (r"2\s*(?:[-–—]|to)\s*3\s*minutes",),
    ),
}


def evaluate(case):
    source_id, (question, facts) = case
    request = Request(
        "http://127.0.0.1:8001/help-assistant",
        data=json.dumps({"query": question}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=45) as response:
            result = json.load(response)
    except (URLError, ValueError) as error:
        print(f"FAIL {source_id}: {error}", flush=True)
        return False

    answer = result["answer"]
    sources = result["sources"]
    passed = source_id in sources and all(re.search(fact, answer, re.I) for fact in facts)
    print(f"{'PASS' if passed else 'FAIL'} {source_id}: {answer} [sources: {', '.join(sources)}]", flush=True)
    return passed


def main():
    seed_path = Path(__file__).resolve().parents[1] / "app" / "seed_data" / "help_content.json"
    articles = json.loads(seed_path.read_text(encoding="utf-8"))
    article_ids = {article["id"] for article in articles}
    if article_ids != CASES.keys():
        print(f"Missing cases: {sorted(article_ids - CASES.keys())}")
        print(f"Unknown cases: {sorted(CASES.keys() - article_ids)}")
        return 1

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(evaluate, CASES.items()))
    print(f"{sum(results)}/{len(results)} articles passed.")
    return int(not all(results))


if __name__ == "__main__":
    sys.exit(main())
