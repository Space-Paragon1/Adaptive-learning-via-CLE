# Paper

`manuscript.md` is the draft write-up of both studies: the load estimator's validity and
the randomized trial. It describes the system and the preregistered method. Every result
is a `{{slot}}`, and no number is typed by hand.

## Filling the numbers

Run the analyses on real data:

```sh
python analysis/primary.py participants.csv --control control --json primary.json   # Study 2
python ml/reproduce.py RELEASE_DIR --out results.json                               # Study 1
curl -b cookie "$API/analytics/anchor?experiment_id=$EXP" > anchor.json              # the anchor
```

Then fill the manuscript:

```sh
python analysis/paper.py docs/paper/manuscript.md \
  --primary primary.json --model results.json --anchor anchor.json \
  --out manuscript.filled.md
```

`paper.py` behaves as follows:

- **Formatting.** p-values are written APA style (`p = .004`, `p < .001`) and negative
  numbers get a typographic minus.
- **Synthetic inputs** (simulated participants, the demo release) are **refused**.
  `--allow-synthetic` renders them anyway, with a banner on top, for checking the template.
- **Missing numbers.** A slot without a number becomes `[[key: missing]]` and the exit
  code is 1 (`--partial` allows it). That happens, for example, when the anchor file is
  not given.
- **Unknown slots.** An unknown slot (a typo in the manuscript) is an error, so the
  manuscript and the script can't drift apart. CI checks every slot is known.

Keep `manuscript.filled.md` out of the repository until the data is public. It holds
results.

## Before submission

- Settle the `[DECIDE]` items in the preregistration and mirror them in Method.
- Write the `[bracketed]` sections: introduction, related work, discussion.
- Cut to the venue's limit (L@S, AIED, EDM or SIGCSE TS) and move into its template.
- Check every reference against the original.
- Describe any deviation from the preregistration, and why.
