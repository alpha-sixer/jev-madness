# Jev Madness

Find the TypeSafe mark in [Zach’s puzzle](https://x.com/prodnotgod/status/2132626327610278035) with one Jev request. An independent experiment. Works best on the original pink-on-black artwork at its original scale.

## Try it locally

Use Python 3.12. On macOS or Linux, run these commands from this folder.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open http://127.0.0.1:5164 and press **Replay saved run**. This uses the original draw's recorded scores, with no network request to Jev. Click a result to locate it.

For live uploads, stop the server and run this instead. Paste a fresh TypeSafe key at the hidden terminal prompt. It stays in the server process.

```sh
.venv/bin/python -c 'import os,getpass; os.environ["TYPESAFE_API_KEY"]=getpass.getpass("TypeSafe key: "); from app import app; app.run(port=5164)'
```

Upload a JPG or PNG of the puzzle (up to 5 MiB and 4 megapixels). Use **Upload reference** for a full photo, or keep the default TypeSafe mark. A custom reference always uses live scoring, including on the original board. Uploading even the sample file through **Upload puzzle** runs a billable search. No images are written to disk by the search route. TypeSafe receives the crops. Run offline checks with `.venv/bin/python -m unittest`.

## How it works

1. **solver.py** finds bright components, connects gaps of two pixels and filters out fragments and nested boxes. It tries smaller gaps again on large candidates. These are puzzle-specific settings. Shrinking the board or changing colors can break extraction.
2. It shuffles the boxes with a repeatable seed. Each picture holds two symbols, with a blank for the odd one out. The default reference comes from [TypeSafe’s profile image](https://pbs.twimg.com/profile_images/2100293691227447296/bVoZ2u00_200x200.jpg).
3. One [Jev request](https://docs.typesafe.ai/images) asks an independent left, right or neither question per pair. The server sorts the individual left and right probabilities and returns the top three rectangles. A score is local to that pair. The highest score can be a false positive even if the logo is absent.
4. **app.py** handles uploads and keeps the key server-side. **index.html** displays results. The demo directory contains the original puzzle and recorded scores, checked against the original image hash. Live submissions never read these scores.

On the original draw, 1,459 entries produced 730 questions. The recorded run used 212,175 input tokens and picked #949. Latency and results can vary. Requests can exceed model limits even below the upload cap.

## When there is no winner

The page uses the scores already returned by the single request. A candidate advances only if its score beats 50%, meaning it outweighs the other symbol and “neither” combined. Zero survivors means **No match found**. One is highlighted. With multiple survivors the page shows **Uncertain** and lets you inspect up to three candidates. The top three suffice to distinguish these cases. A score of exactly 50% does not qualify.

This rule is provisional. A low score can miss a real logo and a false positive can clear 50%. The three original successful draws had top scores of 91%, 86% and 62%. Run `node test_decision.js` to check the display rule without calling Jev.

## Before publishing

Keep the key in your host’s secret settings. Publish only this folder. The puzzle and logo belong to their respective creators. Confirm permission for redistribution or replace the demo assets before publishing. A static GitHub Pages site alone cannot run the Python server. Use a Python web host with a production server, upload limits, rate limiting and a daily spend cap before accepting public traffic. This local prototype has no account system or public spending controls.
