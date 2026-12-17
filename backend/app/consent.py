"""Informed-consent document and its version.

Bump CONSENT_VERSION whenever the text or what is collected changes: every
participant is then asked to consent again before they can start a session.
The frontend renders exactly this document, so the text a participant sees is
the text their consent record points to.
"""

CONSENT_VERSION = "2026-12-v4"  # v2: open-data sharing; v3: the AI tutor arm; v4: keep webcam data on device

CONSENT_DOCUMENT: dict = {
    "version": CONSENT_VERSION,
    "title": "Consent to take part in the Adaptive Load Tutor study",
    "sections": [
        {
            "heading": "What this study is",
            "body": (
                "This tutor estimates how hard you are working (your cognitive load) while you solve "
                "programming problems, and adapts what it shows you. Researchers use the data to find out "
                "whether that adaptation helps people learn."
            ),
        },
        {
            "heading": "What we always collect",
            "body": (
                "Your email address and display name (to log you in), the code you submit and whether it "
                "passed, and the effort ratings you choose to give. Submitted code is stored with your "
                "account."
            ),
        },
        {
            "heading": "Interaction telemetry (optional)",
            "body": (
                "Counts and timings of what you do in the editor: typing pauses, how much you delete, "
                "running code, errors, hints opened, and switching away from the tab. We do not record "
                "your keystrokes themselves. Without telemetry the tutor still works, but it cannot "
                "estimate your load."
            ),
        },
        {
            "heading": "Webcam features (optional)",
            "body": (
                "You can switch the webcam on or off at any time. When it is on, your browser computes a "
                "few numbers from the video, such as whether a face is visible, blink rate, gaze direction "
                "and head movement. Video never leaves your computer and is never stored. You choose where "
                "those numbers go. Keep on this device (the default): they stay in your browser, which uses "
                "them to show you your own load estimate. Nothing computed from the camera is sent to us; we "
                "only record that this mode was used. Share with the study: the numbers are sent to us and "
                "used in the research. You can change this choice on the Privacy & data page. If you keep "
                "the numbers on your device, you can also choose to send two blurred numbers about how your "
                "effort ratings differ from the estimate, to make it better for everyone. This is off unless "
                "you turn it on."
            ),
        },
        {
            "heading": "AI tutor (some versions of the tutor)",
            "body": (
                "In some versions of the tutor an AI tutor panel offers hints and explanations written by "
                "an AI model (Claude, made by Anthropic). It is told never to give the full answer, and its "
                "replies are checked before you see them, but it can still be wrong. If you use it, your "
                "current code, the error you got and any question you type are sent to Anthropic to "
                "produce the reply. Your name and email are never sent. Each request and reply is stored "
                "with your session so researchers can check what it said. You never have to use it: the "
                "written hints are always there. Don't type personal information into your questions."
            ),
        },
        {
            "heading": "Open research data (optional)",
            "body": (
                "With your permission, a de-identified copy of your data may be published in an open "
                "research dataset so other researchers can check and build on the results. It would hold "
                "telemetry counts and timings, webcam numbers (if you allowed them), effort ratings, test "
                "scores and which items you solved, under a random code that is different in every "
                "release. It never holds your name, email, the code you wrote, or dates. Once published, "
                "a copy cannot be recalled, but you can withdraw before the next release."
            ),
        },
        {
            "heading": "Your rights",
            "body": (
                "Taking part is voluntary and you can stop at any time. On the Privacy & data page you can "
                "change these choices, download everything we hold about you, and delete your study data "
                "or your whole account. Study data is deleted 12 months after the study ends."
            ),
        },
        {
            "heading": "Risks",
            "body": "Minimal: this is ordinary educational software. There is no deception.",
        },
    ],
    "choices": [
        {"key": "age_confirmed", "label": "I am 18 or older.", "required": True},
        {"key": "participate", "label": "I agree to take part in this study.", "required": True},
        {"key": "telemetry", "label": "Collect interaction telemetry.", "required": False},
        {"key": "webcam", "label": "Allow webcam features (you can still switch the camera on or off later).",
         "required": False},
        {"key": "share_data", "label": "Include my de-identified data in an open research dataset.",
         "required": False},
    ],
}
