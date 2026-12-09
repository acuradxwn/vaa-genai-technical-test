from fastapi import HTTPException
from pydantic import ValidationError

from .main import BAGGAGE_OPTIONS, help_assistant
from .schemas import TravelQuery


BAGGAGE_CHOICES = {str(number): question for number, question in enumerate(BAGGAGE_OPTIONS, 1)}


def main() -> None:
    awaiting_baggage_choice = False
    previous_question = None
    print("Travel Help Assistant. Type /exit to quit.")
    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return

        if question.lower() == "/exit":
            return
        if not question:
            continue

        if awaiting_baggage_choice:
            reply = question.lower().rstrip(".!?")
            if reply in {"yes", "y", "yeah", "yep"}:
                print("Assistant: Please choose 1 for included baggage or 2 for extra bag fees.")
                continue
            question = BAGGAGE_CHOICES.get(reply, question)

        try:
            response = help_assistant(
                TravelQuery(query=question, previous_question=previous_question)
            )
        except ValidationError:
            print("Please enter a question of 2,000 characters or fewer.")
        except HTTPException as error:
            print(f"Assistant: {error.detail}")
        else:
            print(f"Assistant: {response.answer}")
            awaiting_baggage_choice = bool(response.follow_up_questions)
            previous_question = response.context_question
            if awaiting_baggage_choice:
                print("1. Included baggage")
                print("2. Extra bag fees")
            if response.sources:
                print("Sources: " + ", ".join(response.sources))


if __name__ == "__main__":
    main()
