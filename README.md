# Jev Madness

[Play on Cloudflare](https://jev-madness.pages.dev/) · [Standalone Python solver](https://github.com/alpha-sixer/jev-madness/tree/main)

The live site runs on Cloudflare Pages. Visitors’ browsers prepare the pairs locally, the Pages Function makes one Jev request, and D1 tracks the shared and hourly quotas. The Python server is optional. See the [Cloudflare deployment notes](cloudflare/README.md).

One reference image, one search image, one Jev request. Built for [Zach’s visual search challenge](https://x.com/prodnotgod/status/2132626327610278035).

**Try your own images, too.** Upload a picture of what you want to find, then a picture of where to look. We tried the seven of hearts among three playing cards. Jev found it. When we swapped it out, the app returned **No match found**. For best results, leave a little space between objects on a plain background.

## How the tournament fits into one call

The code separates the objects and pairs them up. Jev compares each pair with the same reference and picks left, right, or neither. Since no matchup depends on another game’s winner, all the pairs go into one request. The app ranks the objects by Jev’s scores and highlights a winner only when there’s a clear lead.

## Crowded scenes

If a large outline contains many internal edges, the solver adds overlapping windows sized from the image and reference proportions. The same request scores every pair. When multiple zoom levels support a location, the solver combines the evidence and merges nearby duplicates. It compares each crop with other crops of the same size to limit the advantage of wider views.

A **likely region** is an area worth checking, not an exact detection. Two areas with similar support produce a close call. Support points are relative evidence, not probabilities. Low resolution, lookalikes and a missing target can still mislead the model. The zoom levels, candidate budget and thresholds are heuristics.

## Try it locally

Use Python 3.12 on macOS or Linux. Enter your TypeSafe key at the hidden prompt. Keep it out of source control.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c 'import os,getpass; os.environ["TYPESAFE_API_KEY"]=getpass.getpass("TypeSafe key: "); from app import app; app.run(port=5164)'
```

Open http://127.0.0.1:5164. Upload a reference and a search image to enable Find with Jev. Clear either image with ×. Each live search sends the full reference and detected candidate crops to TypeSafe. Uploads are processed in memory. Avoid sensitive images.

## One search path

1. Estimate the background from the most common color family around the edges. Otsu’s method separates foreground from background by contrast.
2. Try increasing gap sizes. Favor a stable object count and remove small fragments relative to the typical object span. Ignore boxes nested inside other objects.
3. Shuffle the candidates reproducibly. Show Jev two at a time with a blank beside an odd final candidate. A single request asks left, right or neither per pair plus one question about whether the reference has a clear subject. Empty images skip the API.
4. Require a reference score above 50%, a candidate above 50% and a lead of at least 15 displayed percentage points. Close calls show two alternatives without a highlight. Scores are local to each pair. These provisional thresholds can miss matches and produce false positives.

The original puzzle yielded 1,455 candidates and 729 questions in testing. IDs depend on extraction order. Inverting colors, swapping red and blue, and resizing to 70% preserved the winning location in live tests. These are single runs, not a general accuracy guarantee.

## Limits

Works best on separated objects against a consistent background. Touching objects or busy scenes can be grouped incorrectly. No identity verification. The server caps each image at 5 MiB, decoded images at 4 megapixels and candidates at 1,600. A request can still exceed Jev’s input limits. Use authentication, rate limits and a spending cap before exposing a key-backed server publicly.

Offline checks: `.venv/bin/python -m unittest` and `node test_decision.js`.

## Limited public demo on a Mac

The optional Mac server uses Waitress on loopback behind a Cloudflare Tunnel. Use a dedicated TypeSafe key at the hidden prompt. Keep the database outside the repository. Initialize it once and use the same absolute path and tunnel hostname across restarts.

```sh
python mac/public.py "$HOME/jev-quota.sqlite" init
python mac/public.py "$HOME/jev-quota.sqlite" your-hostname.example 5188
```

Only use that listener behind the configured tunnel. The service expects HTTPS browser requests from the configured origin and a Cloudflare client address. It limits dispatches to five per network address per rolling hour and 100 in total. A slot is reserved before contacting Jev. Failed upstream requests count. The total does not reset automatically. Missing or unavailable quota storage blocks searches. The counter stores timestamps and keyed hashes of network addresses, without uploaded images.

The Mac worker uses the macOS sandbox interface to restrict the image process before reading uploads. The public service is for short demos. It does not provide human verification or guaranteed uptime. Stop the serving process to pause it. Run the extra tests on macOS with `python -m unittest mac.test_public`.

### Tournament view

The web branch displays upload, preparation and scoring status while a search runs. Progress is scoped to a random per-search ID and discarded when that request finishes. Quick searches may finish before a status refresh. The public Mac server combines extraction and pairing into one preparation stage.

The opening draw shows the actual pairs, scores and neither outcomes. The bracket seeds up to 16 candidates by individual score, including runners-up. In crowded scenes it seeds distinct areas by support instead. Its later games illustrate that ranking and never call Jev. The original match, close-call and no-match rules determine the result. The result appears immediately above the bracket. It opens on the final when available. Use Previous and Next to browse rounds manually.

**All pairs** opens the entire original draw, including rejected pairs and the blank slot in odd draws. Scroll or enter a pair number or candidate ID. The list draws only the visible rows plus a small buffer. Browsing is local and never uses another search.
