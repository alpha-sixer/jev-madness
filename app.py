import os
import time
os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", "4000000")
from pathlib import Path

import cv2 as cv
import numpy as np
import requests
from flask import Flask, request, send_file

from solver import ask, build, extract, rank

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

@app.get("/reference")
def reference_image():
    return send_file(Path(__file__).parent / "reference.jpg")


@app.get("/sample")
def sample():
    return send_file(Path(__file__).parent / "demo/puzzle.jpg")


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
    if not data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
        return {"error": "Choose a JPG or PNG."}, 400
    try:
        image = cv.imdecode(np.frombuffer(data, np.uint8), cv.IMREAD_COLOR | cv.IMREAD_IGNORE_ORIENTATION)
        if image is None or image.shape[0] * image.shape[1] > 4000000:
            raise ValueError("Use a valid image up to 4 megapixels.")
        boxes = extract(image)
        if not boxes:
            return dict(top=[], count=0, tokens=0, seconds=time.perf_counter()-start)
        key = os.getenv("TYPESAFE_API_KEY")
        if not key:
            return {"error": "Live search needs a TypeSafe key on the server."}, 503
        order, payload = build(image, boxes, reference)
        result = ask(payload, key)
        answers = result["answers"]
        target = answers["target"]["noul"]
        top = rank(boxes, order, answers)[:3] if target > 0.5 else []
        return dict(top=top, target=target, count=len(boxes), seconds=time.perf_counter()-start,
                    tokens=result["usage"]["input_tokens"])
    except ValueError as e:
        return {"error": str(e)}, 400
    except cv.error:
        return {"error": "Try a smaller image with a clear background."}, 400
    except (requests.RequestException, KeyError):
        return {"error": "Jev could not score this board. Check server access and request limits."}, 502


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5164)
