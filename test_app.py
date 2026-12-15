import unittest
from unittest.mock import patch

import cv2
import numpy as np

from app import app
from solver import extract


class SearchTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        image = np.zeros((400, 600, 3), np.uint8)
        for x in [50,250,450]:
            image[100:300,x:x+100,0] = 255
        self.reference = cv2.imencode(".png",image[:, :200])[1].tobytes()

    def send(self, data):
        return self.client.post("/search", data=self.reference+data, headers={
            "X-Puzzle":"1", "X-Reference-Bytes":str(len(self.reference))})

    def test_color_and_scale(self):
        image = cv2.imdecode(np.frombuffer(self.reference,np.uint8),1)
        for scene in [image, 255-image, image[:,:,::-1].copy(), cv2.resize(image,None,fx=.7,fy=.7)]:
            self.assertEqual(len(extract(scene)),1)

    def test_missing_uploads(self):
        for size in (0, len(self.reference)):
            result = self.client.post("/search", data=self.reference, headers={
                "X-Puzzle":"1", "X-Reference-Bytes":str(size)})
            self.assertEqual(result.status_code,400)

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
