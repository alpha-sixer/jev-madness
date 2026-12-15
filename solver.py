"""One TypeSafe logo search. No saved coordinates, score tables or second round."""
import base64
import random
from pathlib import Path

import cv2 as cv
import numpy as np
import requests

REFERENCE = Path(__file__).with_name("reference.jpg")
URL = "https://api.typesafe.ai/v1/systemone"


def extract(image):
    pink = (image[:, :, 2] > 100).astype("uint8")

    def groups(size):
        # Temporarily grow each piece right and down to bridge tiny gaps.
        mask = cv.dilate(pink, np.ones((size, size), np.uint8), anchor=(size-1, size-1))
        count, _, stats, _ = cv.connectedComponentsWithStats(mask)
        if count > 12000:
            raise ValueError("Too many fragments. Use the original black-background puzzle.")
        return stats[1:, :4] - [0, 0, size-1, size-1]

    boxes = groups(3)
    boxes = boxes[boxes[:, 2:].max(axis=1) >= 10]
    if not 1 <= len(boxes) <= 1600:
        raise ValueError("Use a board with 1–1,600 separated pink symbols on black.")
    start = boxes[:, :2]
    end = start + boxes[:, 2:]
    inside = (start[:, None] >= start).all(2) & (end[:, None] <= end).all(2)
    tight = {}
    result = []
    for x, y, w, h in boxes[inside.sum(1) == 1]:
        if max(w, h) >= 39:
            for k in (2, 1):
                if k not in tight:
                    tight[k] = groups(k)
                a, b, u, v = tight[k].T
                pieces = tight[k][(a >= x) & (b >= y) & (a+u <= x+w) &
                                  (b+v <= y+h) & (u >= 12) & (v >= 12)]
                if len(pieces) == 2:
                    result.extend(pieces)
                    break
            else:
                result.append((x, y, w, h))
        else:
            result.append((x, y, w, h))
    if not result or len(result) > 1600:
        raise ValueError("This board does not fit the one-call search.")
    return np.asarray(result).tolist()


def panel(*icons):
    canvas = np.zeros((280, 280, 3), np.uint8)
    for center, icon in zip([140] if len(icons) == 1 else [70, 210], icons):
        scale = 124 / max(icon.shape[:2])
        tile = cv.resize(icon, None, fx=scale, fy=scale, interpolation=cv.INTER_NEAREST)
        h, w = tile.shape[:2]
        x, y = center - w//2, 140 - h//2
        canvas[y:y+h, x:x+w] = tile
    png = cv.imencode(".png", canvas, [cv.IMWRITE_PNG_COMPRESSION, 6])[1]
    return dict(type="image", format="png", data_base64=base64.b64encode(png).decode())


def png_asset(image):
    data = cv.imencode(".png", image)[1]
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
    random.Random(20261214).shuffle(order)  # Reproduce the first live draw.
    questions = {"target": dict(
        type="noul",
        instructions=("Is the main subject of the reference a single distinct logo, icon or "
                      "graphic symbol, possibly accompanied by lettering? Ignore incidental "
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
            instructions=f"Which symbol, if any, is the same design as the reference, allowing for blur? {name}",
            criteria=dict(left="Left symbol", right="Right symbol", neither="Neither is a match"))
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


def photo_request(image, reference):
    """Locate one visually matching object. A box alone is never proof of presence."""
    scene = png_asset(image)
    ref = reference_asset(reference)
    target = "the same distinctive subject shown in `reference` (object, face, card or design)"
    return dict(
        model="jev-1.14.0", assets={"photo-cd2049": scene, "ref-8bc571ab": ref},
        state={"scene": "photo-cd2049", "reference": "ref-8bc571ab"},
        questions={
            "present": dict(type="noul", instructions=f"Does `scene` visibly contain {target}? "
                            "Require matching distinctive details, not just the same category."),
            "location": dict(type="box", instructions=f"Locate {target} in `scene`. Box only the matching subject."),
        })


def photo_result(answers):
    score = answers["present"]["noul"]
    location = answers["location"]
    region = None
    if score >= .75 and location["confidence"] >= .5:
        left, top, right, bottom = [location["box"][k] for k in ("left", "top", "right", "bottom")]
        if 0 <= left < right <= 1 and 0 <= top < bottom <= 1:
            region = [left, top, right, bottom]
    return dict(scene=True, score=score, region=region)
