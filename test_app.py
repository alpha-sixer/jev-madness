import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from app import app
from solver import extract


class SearchTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.board = Path(__file__).with_name("demo").joinpath("puzzle.jpg").read_bytes()

    def send(self, data):
        return self.client.post("/search", data=data, headers={"X-Puzzle": "1"})

    def test_puzzle_changes(self):
        img = cv2.imdecode(np.frombuffer(self.board, np.uint8), 1)
        for scene in [img, 255-img, img[:,:,::-1].copy(), cv2.resize(img, None, fx=.7, fy=.7)]:
            boxes = extract(scene)
            self.assertTrue(1400 < len(boxes) < 1500)
            # Check the known location in tests only, independent of candidate numbering.
            px, py = 1186*scene.shape[1]/1671, 613*scene.shape[0]/941
            hits = [w for x,y,w,h in boxes if x<=px<x+w and y<=py<y+h]
            self.assertEqual(len(hits), 1)
            self.assertLess(hits[0], .03*scene.shape[1])

    @patch.dict("os.environ", TYPESAFE_API_KEY="fake")
    @patch("solver.requests.post")
    def test_one_path(self, post):
        for n in [3, 6]:
            image = np.full((400, 1200, 3), (150,90,0), np.uint8)
            for i in range(n):
                image[50:350, 20+i*200:180+i*200] = 255
            data = cv2.imencode(".png",image)[1].tobytes()
            answers = {f"q{i}":dict(probabilities=dict(left=.1,right=.2)) for i in range((n+1)//2)}
            answers["q0"]["probabilities"]["left"] = .8
            for validity in [.98, .07]:
                answers["target"] = dict(noul=validity)
                post.reset_mock()
                post.return_value.json.return_value = dict(answers=answers,usage=dict(input_tokens=123))
                result = self.send(data).get_json()
                post.assert_called_once()
                self.assertEqual(len(post.call_args.kwargs["json"]["questions"]), (n+1)//2+1)
                self.assertEqual(result["count"], n)
                self.assertEqual(bool(result["top"]), validity > .5)

    @patch("solver.requests.post")
    def test_empty(self, post):
        self.assertEqual(self.send(b"bad").status_code,400)
        blank = cv2.imencode(".png",np.zeros((400,400,3),np.uint8))[1].tobytes()
        self.assertEqual(self.send(blank).get_json()["top"],[])
        post.assert_not_called()
