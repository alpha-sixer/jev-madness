import os
import time
os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", "4000000")
from pathlib import Path

import cv2 as cv
import numpy as np
import requests
from flask import Flask, request

from solver import ask, build, extract, rank, photo_request, photo_result

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

@app.get("/reference")
def reference_image():
    from flask import send_file
    return send_file(Path(__file__).parent / "reference.jpg")


@app.get("/sample")
def sample():
    from flask import send_file
    return send_file(Path(__file__).parent / "demo/puzzle.jpg")


def replay(data, boxes):
    import hashlib
    import json
    saved = json.loads((Path(__file__).parent / "demo/scores.json").read_text())
    if hashlib.sha256(data).hexdigest() != saved["sha256"]:
        return {"error": "Replay requires the original puzzle."}, 400
    order, _ = build(cv.imdecode(np.frombuffer(data, np.uint8), 1), boxes)
    answers = {f"q{i}": {"probabilities": dict(zip(("left", "right"), scores))}
               for i, scores in enumerate(saved["scores"])}
    return dict(top=rank(boxes, order, answers)[:3], count=len(boxes), replay=True)



@app.get("/")
def home():
    return Path(__file__).with_name("index.html").read_text()


@app.post("/search")
def search():
    start = time.perf_counter()
    if request.headers.get("X-Puzzle") != "1":
        return {"error": "Use the upload page."}, 400
    data = request.get_data()
    size = request.headers.get("X-Reference-Bytes", 0, type=int)
    if size is None or not 0 <= size <= 5242880 or not 0 < len(data)-size <= 5242880:
        return {"error": "Choose two files under 5 MB each."}, 400
    reference, data = data[:size], data[size:]
    if reference and request.args.get("replay") == "1":
        return {"error": "Custom references require a live search."}, 400
    if not data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
        return {"error": "Choose a JPG or PNG."}, 400
    try:
        image = cv.imdecode(np.frombuffer(data, np.uint8), cv.IMREAD_COLOR | cv.IMREAD_IGNORE_ORIENTATION)
        if image is None or image.shape[0] * image.shape[1] > 4000000:
            raise ValueError("Use a valid puzzle up to 4 megapixels.")
        photo = request.headers.get("X-Mode") == "photo"
        if request.args.get("replay") == "1":
            return replay(data, extract(image))
        key = os.getenv("TYPESAFE_API_KEY")
        if not key:
            return {"error": "Live search needs a TypeSafe key on the server."}, 503
        if photo:
            if min(image.shape[:2]) < 280 or max(image.shape[:2]) > 1568:
                return {"error": "Use a photo between 280 and 1568 pixels per side."}, 400
            payload = photo_request(image, reference)
        else:
            boxes = extract(image)
            order, payload = build(image, boxes, reference)
        result = ask(payload, key)
        answers = result["answers"]
        if photo:
            output = photo_result(answers)
        else:
            target = answers["target"]["noul"]
            top = rank(boxes, order, answers)[:3] if target > 0.5 else []
            output = dict(top=top, target=target, count=len(boxes))
        return dict(**output, seconds=time.perf_counter()-start, tokens=result["usage"]["input_tokens"])
    except ValueError as e:
        return {"error": str(e)}, 400
    except cv.error:
        return {"error": "Use a smaller, clear image of the original puzzle."}, 400
    except (requests.RequestException, KeyError):
        return {"error": "Jev could not score this board. Check server access and request limits."}, 502


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5164)
