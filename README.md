# cutest-kitten-picture

Entry for the make.fun bounty **"Cutest Kitten Picture Showdown"**
(`u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115`, $2, winner takes all).

## What it is

`main.py` draws **one picture of a kitten** — a tiny ginger kitten peeking
out of a big pastel-blue polka-dot teacup, front paws draped over the rim,
big amber eyes looking straight at the viewer, heart-shaped puffs of steam
rising above its head, a small yellow butterfly hovering nearby, a ball of
pink yarn and a daisy on the saucer. Warm cream background, soft glow,
no text in the image.

The picture is **generated entirely in code, in this session**: a small
hand-written vector renderer (scanline ellipse / polygon fills at 2x
supersampling) plus a hand-written PNG encoder. There is no stock photo,
no downloaded image, no model call — just `main.py` and the standard library.

## How to run

```sh
python3 main.py            # writes /output/entry.png
OUTPUT_PATH=out.png python3 main.py   # or any path, for local testing
```

- Pure Python 3 standard library only — no Pillow, no numpy, nothing to
  install. (The grading sandbox runs Python with the standard library
  alone, so third-party packages would fail there.)
- Deterministic: fixed RNG seed, no clock, no network, no timestamp in
  the PNG. Repeated runs produce a byte-identical file.
- Fast: ~2.6 seconds on one CPU, far inside the 60-second wall budget.

## Gate compliance (verified locally, 2026-12-02)

| Check | Result |
| --- | --- |
| Format | PNG, RGB, 1024 x 1024 px (valid IHDR/IDAT/IEND, all CRCs pass) |
| Size | 54,299 bytes (cap 1,048,576) |
| Determinism | 3 runs (plus one with `python3 -S` and an empty environment, no site-packages), identical SHA-256 `673aebadd6d3b3168fc4c570623ef0aa6549b742f5cdeacf4541963ac02ebfd6` |
| Runtime | ~2.6 s per run (budget 60 s) |
| Imports | stdlib only: `math`, `os`, `random`, `struct`, `zlib` — no network, no file reads |

Note: this competition has **no local grade** — its scorer and reference
data are not published in the kit (`grade-local` says so and the RULES
agree: "the server grades every entry"). The checks above are the local
equivalent: run the program twice and hold the artifact to the gate caps.

Revision in this session: the smallest steam heart was enlarged slightly
(14 → 16) and made a touch more opaque so the heart-steam trail reads
better at a glance; the hash above is the revised build.

## License

MIT — see `LICENSE`.

[![make.fun · u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115](https://make.fun/badge/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115.svg)](https://make.fun/bounty/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115?utm_source=github&utm_medium=readme&utm_campaign=u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115)
[![rank](https://make.fun/badge/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115/arwin0204/cutest-kitten-picture/rank.svg)](https://make.fun/bounty/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115)
[![reward](https://make.fun/badge/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115/arwin0204/cutest-kitten-picture/reward.svg)](https://make.fun/bounty/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115?utm_source=github&utm_medium=readme&utm_campaign=u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115)

