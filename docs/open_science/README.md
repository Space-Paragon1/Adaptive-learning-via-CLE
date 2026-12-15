# Open science

| What | Where |
|---|---|
| Release tooling | `python -m app.cli release --out DIR` (`backend/app/open_data.py`) |
| Datasheet | [DATASHEET.md](DATASHEET.md), copied into every release |
| Model card | [MODEL_CARD.md](MODEL_CARD.md) |
| Reproducible analysis | `ml/reproduce.ipynb`, generated from `ml/reproduce.py` |
| Preregistered RCT analysis | `analysis/primary.py` (`docs/study/preregistration.md`) |

## Making a release

```bash
cd backend
python -m app.cli release --out ../release-2027-01      # refuses < 5 opted-in participants
cd ..
python ml/reproduce.py release-2027-01 --out release-2027-01/results.json
```

Before publishing:

1. Fill in the **[at release]** items in the release's `DATASHEET.md`.
2. Check that the ethics approval covers open sharing.
3. Read through each CSV once.
4. Deposit it with a DOI, for example on OSF or Zenodo.

The reproduction must give the numbers in the paper. `MANIFEST.json` checksums let anyone confirm
they have the same files.

## Checking the pipeline without data

```bash
python ml/reproduce.py --demo --n-boot 100    # a small SYNTHETIC release; never report these numbers
```

After editing `ml/reproduce.py`, run `python ml/make_notebook.py` to regenerate the notebook. CI
fails if they differ.
