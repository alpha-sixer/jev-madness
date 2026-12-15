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
    boxes, dense = extract(image, reference.shape)
    if not boxes:
        return {"result": "no match", "candidates": 0}
    order = list(range(len(boxes)))
    random.Random(20261214).shuffle(order)  # Reproducible draw, independent of the target.
    answers = ask_jev(reference, image, [boxes[i] for i in order], dense)

    # Jev scores each side. Ignore the blank side of an odd final pair.
    ranked = []
    for i, index in enumerate(order):
        side = "left" if i % 2 == 0 else "right"
        score = answers[f"q{i // 2}"]["probabilities"][side]
        ranked.append(dict(id=index + 1, box=boxes[index], score=score))
    ranked.sort(key=lambda item: item["score"], reverse=True)
    if answers["target"]["noul"] <= .5 or ranked[0]["score"] <= .5:
        return {"result": "no match", "candidates": len(boxes)}
    if dense:
        places = consensus(ranked)
        if not places:
            return {"result": "no match", "candidates": len(boxes)}
        close = len(places) > 1 and places[1]["support"] >= .8 * places[0]["support"]
        return {"result": "uncertain" if close else "likely region", "candidates": len(boxes),
                "top": places[:2 if close else 1]}
    if len(ranked) > 1 and int(100 * ranked[0]["score"] + .5) - int(100 * ranked[1]["score"] + .5) < 15:
        return {"result": "uncertain", "candidates": len(boxes), "top": ranked[:2]}
    return {"result": "match", "candidates": len(boxes), **ranked[0]}


def extract(image, shape):
    # Estimate the background from the most common color family along the edges.
    edge = np.vstack((image[0], image[-1], image[:, 0], image[:, -1]))
    bins = (edge // 16) @ np.array([256, 16, 1])
    background = np.median(edge[bins == np.bincount(bins).argmax()], axis=0)
    contrast = cv.absdiff(image, tuple(map(float, background))).max(axis=2)
    _, mask = cv.threshold(contrast, 0, 255, cv.THRESH_BINARY | cv.THRESH_OTSU)
    if not mask.any():
        return [], False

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
    return windows(boxes[inside.sum(1) == 1].tolist(), mask, shape)


def windows(boxes, mask, shape):
    """Add overlapping views only when an outline contains many internal edges."""
    views = list(boxes)
    ratio = np.clip((shape[0] / shape[1]) ** .5, .67, 1.5)
    for x, y, w, h in boxes:
        if w*h < mask.size / 16:
            continue
        patch = mask[y:y+h, x:x+w]
        edges = sum(np.count_nonzero(np.diff(patch, axis=k)) for k in (0, 1))
        detail = edges / (w+h)
        # Use the target proportions with some context. Cover borders at every scale.
        first = len(views)
        if detail < 36:
            continue  # Need enough detail for at least two scales.
        for zoom in ((4, 6, 10) if detail >= 60 else (4, 6)):
            a = min(w, round(min(w, h/ratio) / zoom))
            b = min(h, round(a*ratio))
            if min(a, b) < 12:
                break
            cols, rows = round(2*w/a)-1, round(2*h/b)-1
            if len(views)+rows*cols > 1200:
                break
            views.extend([x+round(i*(w-a)/(cols-1)), y+round(j*(h-b)/(rows-1)), a,b]
                         for j in range(rows) for i in range(cols))
        # One scale alone cannot corroborate a location.
        if len(views) > first and views[first][2:] == views[-1][2:]:
            del views[first:]
    return views, len(views) > len(boxes)


def pair(image, boxes, dense):
    interpolation = cv.INTER_CUBIC if dense else cv.INTER_NEAREST
    panel = np.zeros((280, 280, 3), np.uint8)
    for center, (x, y, w, h) in zip((70, 210), boxes):
        scale = 124 / max(w, h)
        a, b = max(1, round(w * scale)), max(1, round(h * scale))
        tile = cv.resize(image[y:y+h, x:x+w], (a, b), interpolation=interpolation)
        left, top = center - a // 2, 140 - b // 2
        panel[top:top+b, left:left+a] = tile
    if dense:
        jpeg = cv.imencode(".jpg", panel, [cv.IMWRITE_JPEG_QUALITY, 90])[1]
        return dict(type="image", format="jpg", data_base64=base64.b64encode(jpeg).decode())
    return asset(panel)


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


def ask_jev(reference, image, boxes, dense):
    assets = {"ref-8bc571ab": asset(reference)}
    questions = {"target": dict(type="noul", instructions=(
        "Is there one clear, isolated visual target in the reference, such as a logo, card, face, or "
        "object, possibly with text? Reject general scenes without a clear target. Ignore incidental "
        "icons in a scene, photograph of equipment, or interface."))}
    prompt = ("Which side shows the same specific subject as the reference? Look for matching colors, "
              "distinctive patterns and details. Reject lookalikes." if dense else
              "Which item, if any, matches the reference design, allowing for blur? Require distinctive details.")
    for i in range(0, len(boxes), 2):
        name = f"img-e743-{i//2:05}"
        assets[name] = pair(image, boxes[i:i+2], dense)
        questions[f"q{i//2}"] = dict(
            type="choice",
            instructions=f"{prompt} {name}",
            criteria=dict(left="Left item", right="Right item", neither="Neither is a match"))
    key = os.getenv("TYPESAFE_API_KEY") or getpass.getpass("TypeSafe API key: ")
    response = requests.post("https://api.typesafe.ai/v1/systemone", timeout=(10, 90), allow_redirects=False,
        headers={"Authorization": f"Bearer {key}", "TypeSafe-Danger-Zone-Images": "true",
                 "TypeSafe-Danger-Zone-Long-Context": "true"},
        json=dict(model="jev-1.14.0", state={"reference": "ref-8bc571ab"}, questions=questions, assets=assets))
    response.raise_for_status()
    return response.json()["answers"]


def consensus(ranked):
    """Find distinct locations supported by overlapping crops at different scales."""
    boxes = np.array([r["box"] for r in ranked])
    size = boxes[:, 2:]
    center = boxes[:, :2] + size / 2
    scores = np.array([r["score"] for r in ranked])
    # Wider views often get higher scores. Compare each with its own zoom level.
    votes = np.zeros(len(scores))
    for dims in np.unique(size, axis=0):
        group = (size == dims).all(1)
        values = scores[group]
        votes[group] = np.maximum(0, (values-values.mean()) / (values.std()+.01))
    peaks = []
    for i in np.flatnonzero(scores > .5):
        near = (np.abs(center-center[i]) <= size/2).all(1)
        support = float(votes[near].sum())
        if support > 0 and (near & (scores > .5) & (size != size[i]).any(1)).any():
            peaks.append((support, i))
    keep = []
    for support, i in sorted(peaks, reverse=True):
        if all((np.abs(center[i]-center[j]) > (size[i]+size[j])/2).any() for j in keep):
            keep.append(i)
            ranked[i]["support"] = round(support, 2)
        if len(keep) == 16:
            break
    return [ranked[i] for i in keep]


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: uv run solver.py reference.jpg search.jpg")
    ref, board = map(cv.imread, sys.argv[1:])
    if ref is None or board is None:
        sys.exit("Could not read both images.")
    print(json.dumps(solve(ref, board), indent=2))
