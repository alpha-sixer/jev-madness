import unittest
from unittest.mock import patch
from pathlib import Path

from app import app


class SearchTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.board = Path(__file__).with_name("demo").joinpath("puzzle.jpg").read_bytes()

    def send(self, data, query=""):
        return self.client.post("/search"+query, data=data, headers={"X-Puzzle": "1"})

    def test_recording(self):
        result = self.send(self.board, "?replay=1").get_json()
        self.assertEqual(result["count"], 1459)
        self.assertEqual(result["top"][0], dict(id=949, score=.91, box=[1176,599,21,29]))

    @patch.dict("os.environ", TYPESAFE_API_KEY="fake")
    @patch("solver.requests.post")
    def test_live_route(self, post):
        # Force a different winner. No network access or real key needed.
        answers = {f"q{i}": dict(probabilities=dict(left=.1, right=.2)) for i in range(730)}
        answers["q0"]["probabilities"]["left"] = .99
        post.return_value.json.return_value = dict(answers=answers, usage=dict(input_tokens=123))
        result = self.send(self.board).get_json()
        post.assert_called_once()
        self.assertEqual(len(post.call_args.kwargs["json"]["questions"]), 730)
        self.assertEqual(result["top"][0]["id"], 845)
        self.assertEqual(result["tokens"], 123)
        self.assertEqual(self.send(b"bad").status_code, 400)
