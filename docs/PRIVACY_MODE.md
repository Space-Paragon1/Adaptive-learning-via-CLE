# On-device privacy mode

Learners can use the webcam without anything from it leaving their browser. The webcam
panel offers two modes:

- **Keep on this device** is the default, and the only mode for learners who didn't
  consent to sharing webcam data with the study.
- **Share with the study** uploads the numeric webcam features (never images), as before.

## What stays on the device

In on-device mode the session is created with `webcam_on_device`, and never with
`consent_webcam`, so the server refuses any webcam upload for it (`POST /webcam/batch`
answers 403). The browser (`frontend/src/lib/onDevice.ts`) does the rest:

1. Every 3 s it asks for `GET /load/{session}?include_features=true`. That returns the
   model's input features as the server sees them: telemetry only, so every webcam column
   is 0. The server's own estimate from those features is logged and drives its decisions
   as usual.
2. It fills in the 36 webcam columns: blink rate, gaze, head motion and more, over 10 s,
   60 s and 3 min, raw and z-scored. It computes them from the camera, against a baseline
   learned on this device from the learner's first 3 active minutes with the camera on.
3. It runs the production model, fetched once as JSON from `GET /on-device/model`
   (`backend/app/portable_model.py` exports gradient boosting, random forests and ridge
   pipelines), or the heuristic when no exportable model is in production.
4. It shows the estimate to the learner, marked "Estimated on this device".

Nothing derived from the camera is sent, including the estimate and its label. The
tutor's adaptive moves use the server's telemetry-only estimate. An end-to-end test
(`e2e/tests/tutor.spec.ts`, "on-device mode") records every request the page makes and
checks that none carries a webcam measurement.

The baseline and the learner's calibration (below) are kept in `localStorage` under
`alt.onDevice.<user id>`. "Forget what this device learned" in the webcam panel clears
them.

### The browser computes exactly what the server would

Each browser function mirrors its server counterpart, down to Python's compensated
`sum()`, `round(x, 4)` with ties to even, and scikit-learn's float32 tree comparisons.
`backend/scripts/make_on_device_fixture.py` writes
`frontend/src/__tests__/fixtures/on_device.json` from the server code: webcam windows,
z-scores, exported models and the heuristic. Two tests check it:

- `backend/tests/test_on_device.py` re-derives every value from the server code, and
  checks that the device's webcam columns equal what the server computes from the same
  stored rows.
- `frontend/src/__tests__/onDevice.test.ts` checks the browser against the same values,
  for exact equality.

A change on one side that the other doesn't make fails a test.

## Personalization

A rating's "estimate" is the mean of the on-device estimates in the window the rating
covers. Whenever the learner answers an effort probe (Paas 1–9), the browser adds the pair
(that estimate, rating mapped to 0–1) to the device. After 3 ratings it fits a
calibration `score' = a·score + b` and applies it to the estimate.

- It is least squares, shrunk toward the shared calibration by 2 ratings' worth, so a
  few ratings can't swing it.
- `a` is kept in [0.25, 4] and `b` in [−1, 1].
- The calibration never leaves the device.

## Federated calibration (opt in)

"Help improve the estimate for everyone" is off by default. When it is on, after each
rating the browser sends `POST /on-device/calibration` with two numbers, computed like this:

1. Take how far the learner's calibration moved from the shared one: `(a − a₀, b − b₀)`.
2. Clip that to an L2 norm of 0.5.
3. Add Gaussian noise (sd 0.1) to each number, on the device.

The server clips again, so a modified client can't outweigh anyone, and keeps only the
latest update per learner and model version. `GET /on-device/calibration` publishes the
mean, which new learners start from, once 5 learners have contributed. Until then it
publishes the identity.

This is federated averaging of a two-parameter model. The noise blurs any single
contribution, but with so few numbers and so little noise it is **not a formal
differential-privacy guarantee**. The updates are linked to the account so learners can
export and delete them (`GET /me/data`, `DELETE /me/data?include_account=true`). A study
that uses this option should describe it in its protocol.

## Limits

- The server's sequencing and research data see no webcam signal from on-device sessions:
  that is the point. Analyses should treat those sessions as "no webcam".
- The device baseline starts with the first active minutes *with the camera on*, while the
  server's starts with the learner's first active minutes. The two differ when a learner
  turns the camera on later.
- A production model that can't be exported (anything but gradient boosting, random
  forests, a decision tree or a linear/ridge model) falls back to the heuristic on the device.
