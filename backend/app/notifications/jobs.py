"""Classify untrusted Gmail metadata. No message text enters a prompt or tool call."""
import re
from datetime import datetime
from dataclasses import dataclass
from enum import StrEnum


class Stage(StrEnum):
    APPLIED = "applied"
    SHORTLIST = "shortlist"
    ASSESSMENT = "assessment"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"


LABELS = {
    Stage.APPLIED: "Application received",
    Stage.SHORTLIST: "Resume shortlisted",
    Stage.ASSESSMENT: "Assessment received",
    Stage.INTERVIEW: "Interview update",
    Stage.OFFER: "Job offer",
    Stage.REJECTED: "Application declined",
}

# Prefer the latest subject over quoted snippets. Negative outcomes take precedence.
RULES = [
    (Stage.REJECTED, r"\b(?:not (?:been )?(?:selected|shortlisted|moving forward|proceeding)|"
                     r"(?:decided not|unable) to (?:move forward|proceed)|other candidates|"
                     r"application (?:was |has been )?(?:unsuccessful|rejected|declined))\b"),
    (Stage.OFFER, r"\b(?:offer letter|job offer|offer (?:you )?(?:the |a )?(?:position|role)|employment offer)\b"),
    (Stage.INTERVIEW, r"\b(?:interview (?:invitation|request|schedule[d]?|confirmation|reminder|with|for|details|rescheduled)|"
                      r"(?:schedule|invite you to|invitation (?:to|for)|arrange|confirm|your) (?:an? |your )?(?:\w+ ){0,2}interview|phone screen)\b"),
    (Stage.ASSESSMENT, r"\b(?:(?:coding|online|technical|skills|hiring|pre-employment) (?:assessment|challenge|test)|"
                       r"assessment (?:link|invitation|received)|take.home assignment|hackerrank test)\b"),
    (Stage.SHORTLIST, r"\b(?:short[\s-]?listed|selected for (?:the )?next (?:round|stage))\b"),
    (Stage.APPLIED, r"\b(?:thank(?:s| you) for (?:applying|your application)|application (?:was |has been )?"
                    r"(?:received|submitted|confirmed)|received your application|application confirmation)\b"),
]


def classify(subject: str, snippet: str) -> Stage | None:
    for value in (subject, snippet):
        value = " ".join(value[:1000].lower().split())
        for stage, pattern in RULES:
            if re.search(pattern, value):
                return stage
    return None


@dataclass(frozen=True)
class JobUpdate:
    message_id: str
    thread_id: str
    received_at: datetime
    stage: Stage
    subject: str
    sender: str
