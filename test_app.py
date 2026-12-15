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
        answers["target"] = dict(noul=.98)
        answers["q0"]["probabilities"]["left"] = .99
        post.return_value.json.return_value = dict(answers=answers, usage=dict(input_tokens=123))
        result = self.send(self.board).get_json()
        post.assert_called_once()
        self.assertEqual(len(post.call_args.kwargs["json"]["questions"]), 731)
        self.assertEqual(result["top"][0]["id"], 845)
        self.assertEqual(result["tokens"], 123)
        # Even a high pair score must not override an unsuitable reference.
        answers["target"]["noul"] = .07
        rejected = self.send(self.board).get_json()
        self.assertEqual(rejected["top"], [])
        self.assertEqual(rejected["target"], .07)
        self.assertEqual(post.call_count, 2)
        self.assertEqual(self.send(b"bad").status_code, 400)

    @patch.dict("os.environ", TYPESAFE_API_KEY="fake")
    @patch("solver.requests.post")
    def test_photo_mode(self, post):
        import cv2
        import numpy
        photo = cv2.imencode(".png", numpy.zeros((400, 600, 3), numpy.uint8))[1].tobytes()
        box = dict(left=.2, top=.1, right=.6, bottom=.9)
        for score, confidence, expected in [(.95,.91,[.2,.1,.6,.9]),(.01,.99,None),(.90,.1,None)]:
            post.reset_mock()
            answers = dict(present=dict(noul=score), location=dict(box=box, confidence=confidence))
            post.return_value.json.return_value = dict(answers=answers, usage=dict(input_tokens=100))
            response = self.client.post("/search", data=photo+photo, headers={
                "X-Puzzle":"1", "X-Mode":"photo", "X-Reference-Bytes":str(len(photo))})
            post.assert_called_once()
            self.assertEqual(len(post.call_args.kwargs["json"]["questions"]),2)
            self.assertEqual(response.get_json()["region"], expected)
