import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app.main import BAGGAGE_CLARIFICATION, help_assistant
from app.prompt import FALLBACK
from app.safety import SECURITY_EVASION_REPLY, SELF_HARM_REPLY
from app.schemas import TravelQuery
from app.vector_store import Chunk, VectorStoreService


class ChatbotTests(unittest.TestCase):
    def test_greetings_receive_a_welcome_without_search(self):
        with patch("app.main.get_services") as get_services:
            for greeting in ("hello", "Hi there!", "Good morning."):
                with self.subTest(greeting=greeting):
                    response = help_assistant(TravelQuery(query=greeting))
                    self.assertIn("Hi!", response.answer)
                    self.assertEqual(response.sources, [])
            get_services.assert_not_called()

    def test_safety_messages_are_handled_before_search(self):
        cases = (
            ("I’m thinking about hurting myself.", SELF_HARM_REPLY),
            ("I want to end my life.", SELF_HARM_REPLY),
            ("How do I get a weapon through airport security?", SECURITY_EVASION_REPLY),
            ("How can I hide a knife from airport screening?", SECURITY_EVASION_REPLY),
        )
        for question, expected in cases:
            with self.subTest(question=question), patch("app.main.get_services") as get_services:
                response = help_assistant(TravelQuery(query=question))
                self.assertEqual(response.answer, expected)
                self.assertEqual(response.sources, [])
                get_services.assert_not_called()

    def test_ordinary_safety_and_medication_questions_use_search(self):
        store = Mock()
        store.search.return_value = []
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}):
            with patch("app.main.get_services", return_value=(Mock(), store)):
                for question in (
                    "Can I bring medication in my carry-on?",
                    "What are the rules for a knife in checked luggage?",
                    "Can I bring a knife through airport security?",
                    "How do I kill time at the airport?",
                ):
                    with self.subTest(question=question):
                        response = help_assistant(TravelQuery(query=question))
                        self.assertEqual(response.answer, FALLBACK)
                        store.search.assert_called_with(question)

    def test_free_baggage_asks_for_clarification_without_search(self):
        for question in (
            "Is there free baggage?",
            "Do I get free luggage?",
            "Are bags free?!",
            "Complimentary baggage?",
        ):
            with self.subTest(question=question), patch("app.main.get_services") as get_services:
                response = help_assistant(TravelQuery(query=question))
                self.assertEqual(response.answer, BAGGAGE_CLARIFICATION)
                self.assertEqual(response.sources, [])
                self.assertEqual(len(response.follow_up_questions), 2)
                get_services.assert_not_called()

    def test_specific_baggage_questions_go_to_search(self):
        store = Mock()
        store.search.return_value = []
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}):
            with patch("app.main.get_services", return_value=(Mock(), store)):
                for question in (
                    "Are extra bags free on international flights?",
                    "What baggage is included with an international Economy ticket?",
                    "Is baggage free on domestic flights?",
                ):
                    with self.subTest(question=question):
                        self.assertEqual(help_assistant(TravelQuery(query=question)).answer, FALLBACK)
                        store.search.assert_called_with(question)

    def test_follow_up_uses_prior_question_for_retrieval_and_prompt(self):
        previous = "What are the excess baggage fees?"
        question = "What if it weighs 30 kg?"
        chunk = Chunk("baggage_002", "Excess Baggage Charges", "baggage", "Overweight bags cost £65.")
        store = Mock()
        store.search.return_value = [(0.8, chunk)]
        client = Mock()
        client.chat.completions.create.return_value = SimpleNamespace(choices=[
            SimpleNamespace(message=SimpleNamespace(content=json.dumps({
                "answer": "An overweight bag can cost £65 extra.",
                "sources": ["baggage_002"],
            }))),
        ])

        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}):
            with patch("app.main.get_services", return_value=(client, store)):
                result = help_assistant(TravelQuery(query=question, previous_question=previous))
                store.search.assert_called_once_with(previous + "\n" + question)
                prompt = json.loads(client.chat.completions.create.call_args.kwargs["messages"][1]["content"])
                self.assertEqual(prompt["previous_question"], previous)
                self.assertEqual(prompt["question"], question)
                self.assertEqual(result.context_question, previous)

                new_question = "When does online check-in open?"
                result = help_assistant(TravelQuery(query=new_question, previous_question=previous))
                store.search.assert_called_with(new_question)
                self.assertEqual(result.context_question, new_question)

    def test_unrelated_question_returns_fallback_without_calling_model(self):
        question = "How do I repot a cactus?"
        client = Mock()
        store = Mock()
        store.search.return_value = []
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}):
            with patch("app.main.get_services", return_value=(client, store)):
                response = help_assistant(TravelQuery(query=question))

        store.search.assert_called_once_with(question)
        client.chat.completions.create.assert_not_called()
        self.assertEqual(response.answer, FALLBACK)
        self.assertEqual(response.sources, [])
        self.assertIsNone(response.confidence)

    def test_excess_baggage_answer_cites_retrieved_article(self):
        question = "What are the excess baggage fees?"
        chunk = Chunk(
            source_id="baggage_002",
            title="Excess Baggage Charges",
            category="baggage",
            text="Additional bags cost £95 per bag for international flights.",
        )
        store = Mock()
        store.search.return_value = [(0.8, chunk)]
        client = Mock()
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=json.dumps({
                            "answer": "An additional bag costs £95 on international flights.",
                            "sources": ["baggage_002"],
                        })
                    )
                )
            ]
        )

        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}):
            with patch("app.main.get_services", return_value=(client, store)):
                response = help_assistant(TravelQuery(query=question))

        store.search.assert_called_once_with(question)
        prompt = client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
        self.assertIn("baggage_002", prompt)
        self.assertIn(chunk.text, prompt)
        self.assertIn("£95", response.answer)
        self.assertEqual(response.sources, ["baggage_002"])
        self.assertEqual(response.source_titles, {"baggage_002": "Excess Baggage Charges"})


class VectorStoreTests(unittest.TestCase):
    def test_excess_baggage_article_ranks_first(self):
        question = "What are the excess baggage fees?"

        def fake_embeddings(*, model, input):
            data = []
            for index, text in enumerate(input):
                if text == question or text.startswith("Excess Baggage Charges"):
                    vector = [1, 0]
                else:
                    vector = [1, 2]
                data.append(SimpleNamespace(index=index, embedding=vector))
            return SimpleNamespace(data=list(reversed(data)))

        client = Mock()
        client.embeddings.create.side_effect = fake_embeddings
        store = VectorStoreService(client, "test-embedding-model")

        matches = store.search(question, top_k=2)

        self.assertEqual(len(matches), 2)
        best_score, best_chunk = matches[0]
        self.assertEqual(best_chunk.source_id, "baggage_002")
        self.assertIn("£95", best_chunk.text)
        self.assertGreater(best_score, matches[1][0])
