# IRB submission packet

What to send your university's ethics board (IRB, REB or ethics committee), and how.
Everything here is a draft for you to adapt to your institution's own forms; the board
decides the review category and the final wording. **No real participant data may be
collected until the study is approved.**

Submitting costs nothing, but approval often takes 2–8 weeks, so start early. The pilot
needs approval too: ask for one protocol that covers both the pilot and the main study.

## Steps

1. **Find your institution's process.** Search your university website for "IRB" or
   "research ethics", or ask your supervisor. Note:
   - the online system or form they use;
   - the required training (often CITI "Human Subjects Research", free through your
     university), which every person on the protocol must finish first;
   - whether a student needs a faculty member as principal investigator (usually yes).
2. **Fill in the gaps marked with brackets** in the documents below: names, dates,
   compensation, recruitment channel, data storage.
3. **Answer the form's questions from `docs/study/irb_protocol.md`.** Its sections map to
   what almost every form asks (see the table below).
4. **Attach** the documents in the list below.
5. **Submit, then answer the board's questions.** Changes they ask for in the consent
   text go into `backend/app/consent.py`; bump `CONSENT_VERSION` so everyone is asked again.
6. **When approved:** note the approval number and expiry date in
   `docs/study/irb_protocol.md`, and check the final consent text in the app matches the
   approved version word for word.

## Where the form's questions are answered

| Typical form section | Answer from |
|---|---|
| Purpose, background, research questions | `docs/study/preregistration.md` §1 |
| Procedures, duration, what participants do | `docs/study/irb_protocol.md` §1; session length below |
| Participants: who, how many, inclusion/exclusion | below |
| Recruitment | `recruitment.md` |
| Consent process | `docs/study/irb_protocol.md` §2; the text in `backend/app/consent.py` |
| Deception | None; participants aren't told their arm. See `debriefing.md` |
| Data collected, storage, security, access | `docs/study/irb_protocol.md` §3–4 |
| Third parties (AI tutor) | §4; only if the study includes the AI tutor arm. The recommended two-arm study (`docs/study/configs/two_arm.json`) does **not**, so nothing is sent to a third party |
| Risks and benefits | §7 |
| Withdrawal, data rights | §5 |
| Retention and destruction | §6 |
| Compensation | [to decide] |
| Debriefing | `debriefing.md` |

**Participants.** Adults (18+) who are beginners or early learners in programming, for
example students in an introductory programming course. Exclusion: under 18; people who
took part in the pilot can't take part in the main study. Numbers: pilot 8–12; main study
116 randomized (58 per arm), from `docs/study/power_analysis.md`.

**Session length.** About 60–75 minutes: consent and a 12-question pre-test (15), the
learning phase (30 minimum), the workload questionnaire, the 12-question post-test and
the usability questionnaire (20), debrief (5–10). Retention test after 7 days: about 10
minutes, online.

**Where it runs.** Pilot: on the researcher's laptop in a room on campus
(`docs/study/PILOT_ON_A_LAPTOP.md`), nothing on the internet. Main study: either the same
in-person setup or the hosted version (`docs/DEPLOYMENT.md`); fill in the storage line in
§4 for whichever you use.

**Review category.** Studies like this (normal educational practice, minimal risk,
adults) are often eligible for expedited or exempt review in the US. Webcam features and
course-based recruitment can change that. Let the board decide; don't claim a category.

## Attachments

- [ ] Protocol: `docs/study/irb_protocol.md` (with brackets filled in)
- [ ] Consent form: the text from the app. Print it from the consent screen, or copy it
      from `backend/app/consent.py`. Version `2026-12-v3` at the time of writing
- [ ] Recruitment texts: `recruitment.md` (only the ones you'll use)
- [ ] Debriefing sheet: `debriefing.md`
- [ ] Instruments: `instruments.md` in this folder has every question participants see:
      the three 12-item knowledge-test forms, NASA-TLX, SUS and the mental-effort question.
      It has no answer key. If the board wants the key, make a copy with
      `cd backend && python -m app.cli instruments --answers --out key.md` and send it
      separately (don't leave it anywhere participants could see it)
- [ ] Screenshots of the main screens (consent, tutor, effort question, privacy page)
- [ ] Training certificates of everyone on the protocol
- [ ] Course or instructor permission letter, if you recruit in a course

## Before approval: checklist (from the protocol)

- [ ] Section 4's storage line filled in for where the study runs.
- [ ] Consent text reviewed; `CONSENT_VERSION` bumped after any change.
- [ ] Who runs the retention purge, and when (§6).
- [ ] Who has the researcher role: list them with
      `deploy/pilot/pilot.sh cli staff` (laptop) or
      `fly ssh console -a adaptive-tutor-api -C "python -m app.cli staff"` (hosted).
- [ ] The pilot covered by this approval.
