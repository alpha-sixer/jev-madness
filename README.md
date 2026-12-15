# Jev Madness 🏆

**[Read the solver](solver.py)** · [Original challenge](https://x.com/prodnotgod/status/2132626327610278035) · [Web app and tests](https://github.com/alpha-sixer/jev-madness/tree/web)

The code separates objects from the background and shuffles them into pairs. Jev compares each pair with the same reference and picks **left, right or neither**. Every matchup is independent, so all of them fit into one request on the original puzzle.

**1,455 candidates · 729 judgments · 1 API call · 3.19 seconds · $0.00892** in one measured run. That’s 728 pairs plus one check for a clear reference. The final unpaired item faces a blank.

## Crowded scenes

If a large outline contains many internal edges, the solver adds overlapping windows sized from the image and reference proportions. The same request scores every pair. When multiple zoom levels support a location, the solver combines the evidence and merges nearby duplicates. It compares each crop with other crops of the same size to limit the advantage of wider views.

A **likely region** is an area worth checking, not an exact detection. Two areas with similar support produce a close call. Support points are relative evidence, not probabilities. Low resolution, lookalikes and a missing target can still mislead the model. The zoom levels, candidate budget and thresholds are heuristics.

## Try it with your own images

Download [solver.py](https://raw.githubusercontent.com/alpha-sixer/jev-madness/main/solver.py). With [uv](https://docs.astral.sh/uv/) installed, run:

```sh
uv run solver.py reference.jpg search.jpg
```

Enter your TypeSafe key at the hidden prompt or set `TYPESAFE_API_KEY`. The request sends the reference and candidate crops to TypeSafe and uses your API credits.

## Follow the code

1. **[Extract](solver.py#L41)** estimates the background from the edges and tries different gaps to group pieces into objects.
2. **[Ask Jev](solver.py#L135)** puts all the comparisons in one request.
3. **[Rank](solver.py#L21)** sorts Jev’s scores and returns a match, two close contenders, or no match. Boxes are measured in pixels from the top left as `[x, y, width, height]`.

Try a playing card among several cards, then remove it and run again. Separated objects on a plain background work best. The scores are relative to each pair, so even a high score can be wrong.
