# Submitting the preregistration on OSF

OSF (osf.io, run by the non-profit Center for Open Science) is free. A registration is a
frozen, time-stamped copy of your plan that you can't change afterwards, so reviewers can
see the analysis was decided before the data existed.

**When:** after the pilot (it can change the tests, the learning time and the sample size)
and **before the first main-study participant**. The content is in
`docs/study/preregistration.md`; this guide is about getting it onto OSF.

## 1. Settle the open decisions

Edit `docs/study/preregistration.md` first. The decisions in its section 6, with what the
project recommends:

| Decision | Recommended | Where it comes from |
|---|---|---|
| Arms | Two: control vs adaptive | `docs/study/power_analysis.md` |
| Test length | 12 items per form (done) | KR-20 about .70 in simulation; check the pilot's real value |
| Learning time | 30 minutes minimum | Adjust to the pilot's median time (`analysis/pilot.py`) |
| Retention delay | 7 days | |
| Sample size | 58 per arm, 116 in all | Re-run `analysis/power.py` with the pilot's pre/post correlation r |
| Exclusion rule for rushed post-tests | Post-test under 2 minutes, or every answer the same option | Decide; it must be fixed before data |

Then fill in every `[bracket]` and delete the "Status: draft" note at the top.

## 2. Freeze the code the plan refers to

The plan says "the analysis in `analysis/primary.py`". Pin the exact version, so anyone can
check you ran the registered code:

```
git tag -a prereg-v1 -m "Code and plan as preregistered"
git push origin prereg-v1
git archive --format=zip -o prereg-v1.zip prereg-v1 analysis docs/study backend/app/study_instruments.py
```

Write the tag name and the commit (`git rev-parse prereg-v1`) into the preregistration's
"Analysis plan" before you register. If the repository is private, the zip file is what
you'll upload so OSF has a public, frozen copy.

## 3. Create the OSF project

1. Sign up at osf.io (free), then **Create new project**, titled like the study.
2. Add co-authors under **Contributors**.
3. Upload under **Files** (OSF Storage):
   - `prereg-v1.zip` (code and materials);
   - `docs/study/irb/instruments.md` (the tests and questionnaires, without the key);
   - the experiment config `docs/study/configs/two_arm.json`;
   - the IRB approval letter, if you want it on record. Check with your IRB first.
4. Optional: add a short project description and a licence (CC-BY 4.0 for documents is
   common).

## 4. Fill in the registration form

In the project, open **Registrations**, then **New registration**, and pick the
**OSF Preregistration** template. Copy each section from `preregistration.md`. The field
names below are the template's; check them on screen, since OSF may reword them.

| OSF field | Copy from `preregistration.md` |
|---|---|
| Title | §1 Title |
| Description | One paragraph: the RCT, two arms, the primary outcome. §1 Research questions, shortened |
| Hypotheses | §1 Hypotheses (H1 primary, H2–H4 secondary), exactly as written |
| Study type | "Experiment" |
| Blinding | Participants blind to arm; "personnel who interact directly with participants" blind too (the app never shows the arm) |
| Study design | §2 Arms, Procedure |
| Randomization | §2 Randomization |
| Existing data | "Registration prior to creation of data". In the explanation, mention the pilot: its data exists, is excluded, and was used only to check the instruments and the power assumptions |
| Data collection procedures | §3 Data collection, plus recruitment and compensation |
| Sample size | §3 Sample size |
| Sample size rationale | §3, and attach or cite `docs/study/power_analysis.md` |
| Stopping rule | §3 Stopping rule |
| Manipulated variables | §4 Manipulated |
| Measured variables | §4 Measured |
| Indices | Normalized change formula (Marx & Cummings, 2007); test scores as fraction correct; raw TLX as the mean of six subscales; SUS scoring (Brooke, 1996) |
| Statistical models | §5 H1–H4 |
| Transformations | Pre-test centred for H1; control is the reference level |
| Inference criteria | §5 Inference criteria |
| Data exclusion | §5 Data exclusion |
| Missing data | §5 Missing data |
| Exploratory analysis | §5 Exploratory analyses |
| Other | §6, the code tag and commit from step 2, references |

## 5. Register

1. Choose **embargo** (the registration stays private for up to 4 years, then becomes
   public; reviewers can be given a view-only link) or make it public now. An embargo is
   common while the study runs.
2. Submit. OSF asks the other contributors to approve within 48 hours (or it goes ahead
   automatically). After that it can't be edited.
3. Copy the registration's DOI or link into:
   - `docs/study/preregistration.md` (top);
   - `docs/paper/manuscript.md` (the preregistration slot in the Method);
   - the "Preregistration" item in `docs/ROADMAP.md`, which can then be ticked.

## If something changes later

You can't edit a registration. If you must change something (say, recruitment is slower
and you stop early), write a dated **transparent changes** note in the OSF project and
report every deviation in the paper, with the reason. Don't re-register to hide it.
