import os

from .main import get_services


def main():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit("Set OPENAI_API_KEY before building the help index.")
    _, store = get_services(api_key)
    chunks, embedded = store.build_disk_index()
    print(f"Help index saved. {chunks} chunks indexed, {embedded} newly embedded.")


if __name__ == "__main__":
    main()
