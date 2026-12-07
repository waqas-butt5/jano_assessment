"""Patient-visible workflow text owned by the service, not test clients."""

import re
from core.interview.summary_presentation import split_patient_topic

SUMMARY_GENERATING = 'The consultation summary is being prepared.'
SUMMARY_CHECK_REQUEST = 'Please check whether this summary is accurate.'
SUMMARY_REVISING = "I'll update the summary."
CLINICIAN_HANDOFF = 'Thank you. Please wait for the clinician to join.'
SUMMARY_CLARIFICATION = 'Is the summary correct, or would you like to change something?'


PATIENT_TOPIC_LABELS = (
    'Current concern', 'Other symptoms checked', 'Health and surgery history',
    'Medicines and self-care', 'Allergies and reactions',
    'Reproductive health and screening', 'Daily life and exposures', 'Family history',
)
PATIENT_TOPIC_ALIASES = dict(zip(PATIENT_TOPIC_LABELS, (
    'Symptoms', 'Symptoms', 'Medical history', 'Medications',
    'Allergies', 'Menstrual and pregnancy history',
    'Social history', 'Family history',
)))


def patient_point_text(text):
    """Normalize legacy labels; retain simple headings and record attribution."""
    labels = '|'.join(re.escape(label) for label in PATIENT_TOPIC_LABELS)
    match = re.match(r'^(?:' + labels + r')(\s+\(from your existing record\))?\s*:\s*', text, flags=re.I)
    if match:
        label = next(label for label in PATIENT_TOPIC_LABELS
                     if text.lower().startswith(label.lower()))
        return (PATIENT_TOPIC_ALIASES[label] + ': '
                + ('Your existing record notes: ' if match[1] else '') + text[match.end():])
    return text


# 功能：保留摘要分点和段落，核对提示单独成段；不可把所有内容压成一段。
def summary_review_text(text):
    text = text.strip().removesuffix(SUMMARY_CHECK_REQUEST).strip()
    sentences = []
    for line in text.splitlines():
        bullet = bool(re.match(r'^\s*(?:[-*•]|\d+[.)])\s+', line))
        sentence = re.sub(r'^\s*(?:[-*•]|\d+[.)])\s+', '', line).strip()
        sentence = patient_point_text(sentence)
        if sentence:
            topic, detail = split_patient_topic(sentence)
            if not sentence.endswith(('.', '?', '!', '。', '？', '！')) and not (topic and not detail):
                sentence += '.'
            sentences.append(('- ' if bullet else '') + sentence)
    return '\n\n'.join([*sentences, SUMMARY_CHECK_REQUEST])
