# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.5.5", "opencv-python-headless==5.1.0.95", "requests==2.34.2"]
# ///
"""Run with uv run solver.py reference.jpg search.jpg"""
import base64, getpass, json, os, random, sys
import cv2 as cv
import numpy as np
import requests


def solve(reference, image):
    boxes = extract(image)
    if not boxes:
        return {"result": "no match", "candidates": 0}
    order = list(range(len(boxes)))
    random.Random(20261214).shuffle(order)  # Reproducible draw, independent of the target.
    answers = ask_jev(reference, image, [boxes[i] for i in order])

    # Jev scores each side. Ignore the blank side of an odd final pair.
    ranked = []
    for i, index in enumerate(order):
        side = "left" if i % 2 == 0 else "right"
        score = answers[f"q{i // 2}"]["probabilities"][side]
        ranked.append(dict(id=index + 1, box=boxes[index], score=score))
    ranked.sort(key=lambda item: item["score"], reverse=True)
    if answers["target"]["noul"] <= .5 or ranked[0]["score"] <= .5:
        return {"result": "no match", "candidates": len(boxes)}
    if len(ranked) > 1 and int(100 * ranked[0]["score"] + .5) - int(100 * ranked[1]["score"] + .5) < 15:
        return {"result": "uncertain", "candidates": len(boxes), "top": ranked[:2]}
    return {"result": "match", "candidates": len(boxes), **ranked[0]}


def extract(image):
    # Estimate the background from the most common color family along the edges.
    edge = np.vstack((image[0], image[-1], image[:, 0], image[:, -1]))
    bins = (edge // 16) @ np.array([256, 16, 1])
    background = np.median(edge[bins == np.bincount(bins).argmax()], axis=0)
    contrast = cv.absdiff(image, tuple(map(float, background))).max(axis=2)
    _, mask = cv.threshold(contrast, 0, 255, cv.THRESH_BINARY | cv.THRESH_OTSU)
    if not mask.any():
        return []

    # Bridge progressively wider gaps. Prefer a stable count before neighbors merge.
    trials = []
    for gap in range(1 + min(24, round(min(mask.shape) ** .5))):
        kernel = np.ones((gap + 1, gap + 1), np.uint8)
        grown = cv.dilate(mask, kernel, anchor=(gap, gap))
        n, _, stats, _ = cv.connectedComponentsWithStats(grown)
        if n > 30000:
            continue
        boxes = stats[1:, :4] - [0, 0, gap, gap]
        spans = boxes[:, 2:].max(axis=1)
        size = np.percentile(spans, 75)
        trials.append(boxes[spans >= size * .35])
        if len(trials[-1]) <= 1 or gap >= size / 4 or (len(trials) > 2 and len(trials[-1]) < len(trials[-2]) * .75):
            break
    if not trials:
        raise ValueError("Too many fragments. Try a simpler background.")
    counts = np.array(list(map(len, trials)))
    drift = abs(counts[2:] - counts[:-2]) / np.maximum(counts[1:-1], 1)
    boxes = trials[1 + drift.argmin()] if drift.size else trials[0]
    if len(boxes) > 1600:
        raise ValueError("Too many candidates for one request.")
    # Ignore shapes entirely inside another object, such as a suit on a card.
    start, end = boxes[:, :2], boxes[:, :2] + boxes[:, 2:]
    inside = (start[:, None] >= start).all(2) & (end[:, None] <= end).all(2)
    return boxes[inside.sum(1) == 1].tolist()


def pair(image, boxes):
    panel = np.zeros((280, 280, 3), np.uint8)
    for center, (x, y, w, h) in zip((70, 210), boxes):
        scale = 124 / max(w, h)
        a, b = max(1, round(w * scale)), max(1, round(h * scale))
        tile = cv.resize(image[y:y+h, x:x+w], (a, b), interpolation=cv.INTER_NEAREST)
        left, top = center - a // 2, 140 - b // 2
        panel[top:top+b, left:left+a] = tile
    return panel


def asset(image):
    h, w = image.shape[:2]
    if max(w, h) > 1568:
        scale = 1568 / max(w, h)
        image = cv.resize(image, (max(1, round(w*scale)), max(1, round(h*scale))), interpolation=cv.INTER_AREA)
    h, w = image.shape[:2]
    dy, dx = max(0, 280-h), max(0, 280-w)
    image = cv.copyMakeBorder(image, dy//2, dy-dy//2, dx//2, dx-dx//2, cv.BORDER_CONSTANT)
    png = cv.imencode(".png", image, [cv.IMWRITE_PNG_COMPRESSION, 6])[1]
    return dict(type="image", format="png", data_base64=base64.b64encode(png).decode())


def ask_jev(reference, image, boxes):
    assets = {"ref-8bc571ab": asset(reference)}
    questions = {"target": dict(type="noul", instructions=(
        "Is there one clear, isolated visual target in the reference, such as a logo, card, face, or "
        "object, possibly with text? Reject general scenes without a clear target. Ignore incidental "
        "icons in a scene, photograph of equipment, or interface."))}
    for i in range(0, len(boxes), 2):
        name = f"img-e743-{i//2:05}"
        assets[name] = asset(pair(image, boxes[i:i+2]))
        questions[f"q{i//2}"] = dict(
            type="choice",
            instructions=f"Which item, if any, matches the reference design, allowing for blur? Require distinctive details. {name}",
            criteria=dict(left="Left item", right="Right item", neither="Neither is a match"))
    key = os.getenv("TYPESAFE_API_KEY") or getpass.getpass("TypeSafe API key: ")
    response = requests.post("https://api.typesafe.ai/v1/systemone", timeout=(10, 90), allow_redirects=False,
        headers={"Authorization": f"Bearer {key}", "TypeSafe-Danger-Zone-Images": "true",
                 "TypeSafe-Danger-Zone-Long-Context": "true"},
        json=dict(model="jev-1.14.0", state={"reference": "ref-8bc571ab"}, questions=questions, assets=assets))
    response.raise_for_status()
    return response.json()["answers"]


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: uv run solver.py reference.jpg search.jpg")
    ref, board = map(cv.imread, sys.argv[1:])
    if ref is None or board is None:
        sys.exit("Could not read both images.")
    print(json.dumps(solve(ref, board), indent=2))
