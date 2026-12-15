"""One visual search. No saved coordinates, score tables or second round."""
import base64
import random

import cv2 as cv
import numpy as np
import requests

URL = "https://api.typesafe.ai/v1/systemone"


def extract(image, shape):
    # Estimate the backdrop from the most common color family along the edges.
    edge = np.vstack((image[0], image[-1], image[:,0], image[:,-1]))
    bins = (edge // 16) @ np.array([256,16,1])
    bg = np.median(edge[bins == np.bincount(bins).argmax()], axis=0)
    delta = cv.absdiff(image, tuple(map(float, bg)))
    distance = np.maximum.reduce(cv.split(delta))
    _, mask = cv.threshold(distance, 0, 255, cv.THRESH_BINARY | cv.THRESH_OTSU)
    if not mask.any():
        return [], False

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
    boxes = boxes[inside.sum(1)==1].tolist()
    return windows(boxes, mask, shape)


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


def panel(*icons, dense=False):
    canvas = np.zeros((280, 280, 3), np.uint8)
    for center, icon in zip([70, 210], icons):
        scale = 124 / max(icon.shape[:2])
        dims = tuple(max(1, round(v*scale)) for v in icon.shape[1::-1])
        tile = cv.resize(icon, dims, interpolation=cv.INTER_CUBIC if dense else cv.INTER_NEAREST)
        h, w = tile.shape[:2]
        x, y = center - w//2, 140 - h//2
        canvas[y:y+h, x:x+w] = tile
    # Compress textured scenes to keep the batch within the upload limit.
    if dense:
        jpeg = cv.imencode(".jpg", canvas, [cv.IMWRITE_JPEG_QUALITY, 90])[1]
        return dict(type="image", format="jpg", data_base64=base64.b64encode(jpeg).decode())
    return png_asset(canvas)


def png_asset(image):
    data = cv.imencode(".png", image, [cv.IMWRITE_PNG_COMPRESSION, 6])[1]
    return dict(type="image", format="png", data_base64=base64.b64encode(data).decode())


def reference_asset(photo):
    h, w = photo.shape[:2]
    if max(h,w) > 1568:
        scale = 1568 / max(h,w)
        photo = cv.resize(photo, (max(1,round(w*scale)), max(1,round(h*scale))), interpolation=cv.INTER_AREA)
    h, w = photo.shape[:2]
    dy, dx = max(0,280-h), max(0,280-w)
    photo = cv.copyMakeBorder(photo, dy//2, dy-dy//2, dx//2, dx-dx//2, cv.BORDER_CONSTANT)
    return png_asset(photo)


def build(image, boxes, reference, dense):
    assets = {"ref-8bc571ab": reference_asset(reference)}
    order = list(range(len(boxes)))
    random.Random(20261214).shuffle(order)  # Repeatable pairings for comparisons.
    questions = {"target": dict(
        type="noul",
        instructions=("Is there one clear, isolated visual target in the reference, such as a logo, card, face, or "
                      "object, possibly with text? Reject general scenes without a clear target. Ignore incidental "
                      "icons in a scene, photograph of equipment, or interface."))}
    prompt = ("Which side shows the same specific subject as the reference? Look for matching colors, "
              "distinctive patterns and details. Reject lookalikes." if dense else
              "Which item, if any, matches the reference design, allowing for blur? Require distinctive details.")
    for i in range(0, len(order), 2):
        icons = [image[y:y+h, x:x+w] for x, y, w, h in
                 (boxes[j] for j in order[i:i+2])]
        name = f"img-e743-{i//2:05}"
        assets[name] = panel(*icons, dense=dense)
        questions[f"q{i//2}"] = dict(
            type="choice",
            instructions=f"{prompt} {name}",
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
