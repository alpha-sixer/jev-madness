"""One visual search. No saved coordinates, score tables or second round."""
import base64
import random
from pathlib import Path

import cv2 as cv
import numpy as np
import requests

REFERENCE = Path(__file__).with_name("reference.jpg")
URL = "https://api.typesafe.ai/v1/systemone"


def extract(image):
    # Estimate the backdrop from the most common color family along the edges.
    edge = np.vstack((image[0], image[-1], image[:,0], image[:,-1]))
    bins = (edge // 16) @ np.array([256,16,1])
    bg = np.median(edge[bins == np.bincount(bins).argmax()], axis=0)
    delta = cv.absdiff(image, tuple(map(float, bg)))
    distance = np.maximum.reduce(cv.split(delta))
    _, mask = cv.threshold(distance, 0, 255, cv.THRESH_BINARY | cv.THRESH_OTSU)
    if not mask.any():
        return []

    # Sweep gap widths until adjacent objects begin merging. Prefer a stable count.
    trials = []
    for gap in range(1 + min(24, round(min(mask.shape)**.5))):
        grown = cv.dilate(mask, np.ones((gap+1, gap+1), np.uint8), anchor=(gap,gap))
        n, _, stats, _ = cv.connectedComponentsWithStats(grown)
        if n > 30000:
            continue
        boxes = stats[1:,:4] - [0,0,gap,gap]
        span = boxes[:,2:].max(axis=1)
        size = np.percentile(span, 75)
        keep = boxes[span >= size * .35]
        trials.append(keep)
        if len(keep) <= 1 or gap >= size / 4 or (len(trials)>2 and len(keep)<len(trials[-2])*.75):
            break
    if not trials:
        raise ValueError("Too many fragments. Try a cleaner background.")
    counts = np.array([len(t) for t in trials])
    if len(trials)>2:
        drift = abs(counts[2:]-counts[:-2])/np.maximum(counts[1:-1],1)
        boxes = trials[1+drift.argmin()]
    else:
        boxes = trials[0]
    if len(boxes)>1600:
        raise ValueError("Too many objects for one request. Try a smaller section.")
    # A design inside a card or an outline belongs to that object.
    start = boxes[:,:2]
    end = start + boxes[:,2:]
    inside = (start[:,None]>=start).all(2) & (end[:,None]<=end).all(2)
    return boxes[inside.sum(1)==1].tolist()


def panel(*icons):
    canvas = np.zeros((280, 280, 3), np.uint8)
    for center, icon in zip([70, 210], icons):
        scale = 124 / max(icon.shape[:2])
        tile = cv.resize(icon, tuple(max(1, round(v*scale)) for v in icon.shape[1::-1]), interpolation=cv.INTER_NEAREST)
        h, w = tile.shape[:2]
        x, y = center - w//2, 140 - h//2
        canvas[y:y+h, x:x+w] = tile
    return png_asset(canvas)


def png_asset(image):
    data = cv.imencode(".png", image, [cv.IMWRITE_PNG_COMPRESSION, 6])[1]
    return dict(type="image", format="png", data_base64=base64.b64encode(data).decode())


def reference_asset(reference):
    if reference:
        photo = cv.imdecode(np.frombuffer(reference, np.uint8), cv.IMREAD_COLOR)
        if photo is None or not reference.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
            raise ValueError("Choose a JPG or PNG reference.")
        h, w = photo.shape[:2]
        if max(h,w) > 1568:
            scale = 1568 / max(h,w)
            photo = cv.resize(photo, (max(1,round(w*scale)), max(1,round(h*scale))), interpolation=cv.INTER_AREA)
        h, w = photo.shape[:2]
        dy, dx = max(0,280-h), max(0,280-w)
        photo = cv.copyMakeBorder(photo, dy//2, dy-dy//2, dx//2, dx-dx//2, cv.BORDER_CONSTANT)
        return png_asset(photo)
    return reference_asset(REFERENCE.read_bytes())


def build(image, boxes, reference=None):
    assets = {"ref-8bc571ab": reference_asset(reference)}
    order = list(range(len(boxes)))
    random.Random(20261214).shuffle(order)  # Repeatable pairings for comparisons.
    questions = {"target": dict(
        type="noul",
        instructions=("Is there one clear, isolated visual target in the reference, such as a logo, card, face, or "
                      "object, possibly with text? Reject general scenes without a clear target. Ignore incidental "
                      "icons in a scene, photograph of equipment, or interface."))}
    for i in range(0, len(order), 2):
        icons = [image[y:y+h, x:x+w] for x, y, w, h in
                 (boxes[j] for j in order[i:i+2])]
        if len(icons) == 1:
            icons.append(np.zeros((1, 1, 3), np.uint8))
        name = f"img-e743-{i//2:05}"
        assets[name] = panel(*icons)
        questions[f"q{i//2}"] = dict(
            type="choice",
            instructions=f"Which item, if any, matches the reference design, allowing for blur? Require distinctive details. {name}",
            criteria=dict(left="Left item", right="Right item", neither="Neither is a match"))
    return order, dict(model="jev-1.14.0", state={"reference": "ref-8bc571ab"},
                       questions=questions, assets=assets)


def ask(payload, key):
    headers = {"Authorization": f"Bearer {key}", "TypeSafe-Danger-Zone-Images": "true",
               "TypeSafe-Danger-Zone-Long-Context": "true"}
    response = requests.post(URL, headers=headers, json=payload, timeout=(10, 90),
                             allow_redirects=False)
    response.raise_for_status()
    return response.json()


def rank(boxes, order, answers):
    scores = [answers[f"q{i//2}"]["probabilities"][("left", "right")[i % 2]]
              for i in range(len(order))]
    return sorted([dict(id=j+1, box=boxes[j], score=score)
                   for j, score in zip(order, scores)], key=lambda r: -r["score"])
