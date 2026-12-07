"""Patient summary headings shared by generation and API rendering."""
import re


def patient_clause_text(text):
    """Fix patient-directed grammar without rewriting quantities or family subjects."""
    text = re.sub(r'^(?:Reports|States|Says) (?:she|he|they) is\b', 'You report that you are', text)
    for old,new in ((r'^(?:The )?[Pp]atient reports\b','You report'),
                    (r'^Takes\b','You take'), (r'^Hasn[\'’]t\b',"You haven't"),
                    (r'^Doesn[\'’]t\b',"You don't"), (r'^Has\b','You have'),
                    (r'^Had\b','You had'), (r'^Asks\b','You ask'),
                    (r'^Able to\b','You are able to')):
        text = re.sub(old,new,text)
    if text.startswith('You take '):
        text = re.sub(r'\bbut doesn[\'’]t\b', "but you don't", text)
    return text


def record_patient_clause_text(text):
    """Remove simple duplicate source wrappers only under an outer record label.

    Dated, disputed or qualified source wording is not stripped. Keep clinical
    negation, family subjects, quantities and case-sensitive units unchanged.
    """
    prefix = re.compile(
        r'^(?:(?:your|the)\s+)?(?:(?:existing|previous|medical)\s+)?records?'
        r'(?:\s+(?:notes?|shows?|indicates?|states?|documents?|says?)(?:\s+that)?'
        r'(?:\s*:\s*|\s+)|\s*:\s*)',re.I)
    sentences = []
    for sentence in re.split(r'(?<=[.!?])\s+',text.strip()):
        value = sentence
        # Removing a "lists you as" wrapper also needs its copula. Do not
        # strip arbitrary lists of family members or ambiguous noun phrases.
        value = re.sub(r'^(?:(?:your|the)\s+)?records? lists? you as\s+',
                       'You are ',value,flags=re.I)
        while True:
            stripped = prefix.sub('',value,count=1)
            if stripped==value:
                break
            value = stripped
        value = re.sub(r'^(you|your|no|a|an|the)\b',
                       lambda match: match[1][0].upper()+match[1][1:],value)
        sentences.append(patient_clause_text(value))
    return ' '.join(sentences)


def without_closing_filler(text):
    """Remove only whole conversational closing sentences, never symptom denials.

    This is a narrow display safeguard, not a clinical classifier. Mixed or
    unfamiliar wording is retained; primary evidence is never modified.
    """
    result = []
    for sentence in re.split(r'(?<=[.!?])\s+', text.strip()):
        value = sentence.strip().rstrip('.!?').lower().replace('’', "'")
        value = re.sub(r'^(?:the )?patient (?:reports|reported|states|stated|says|said)(?: that)?\s+', '', value)
        value = re.sub(r'^you (?:said|reported)(?: that)?\s+', '', value)
        closing = (re.fullmatch(r'(?:you|i|he|she|they)(?:\s+(?:have|has|had))? nothing (?:else|more) to add(?: today| right now| at this time)?', value)
                   or re.fullmatch(r'there (?:is|was) nothing (?:else|more)(?: that)? (?:you|i|he|she|they) (?:would like|want|wants|wanted) (?:to add|the clinician to know about)(?: today| right now| at this time)?', value)
                   or re.fullmatch(r'nothing (?:else|more) to add(?: today| right now| at this time)?', value))
        if sentence and not closing:
            result.append(sentence)
    return ' '.join(result)


def is_generic_safety_placeholder(text):
    """Recognize a whole boilerplate notice, never a concrete safety statement."""
    value = ' '.join(str(text).strip().rstrip('.!?').lower().split())
    value = re.sub(r'^information to check:\s*', '', value)
    return bool(re.fullmatch(
        r'some safety information is still unclear(?: and has been recorded for the clinician)?',
        value))


def is_empty_record_placeholder(text):
    """Conservatively identify pure absence-of-documentation, not clinical negatives.

    All clauses must be record-availability statements. Mixed or unfamiliar
    wording stays visible so a known history/medicine is never silently lost.
    This affects patient presentation only; raw facts and sources are unchanged.
    """
    value = ' '.join(str(text).lower().replace('’', "'").split()).strip()
    value = re.sub(r'^your existing record notes:\s*', '', value)
    value = re.sub(r'\brecord(?:s)? (?:indicates?|shows?|notes?|states?|documents?)\s+(?:that\s+)?', '', value)
    clauses = [part.strip().strip('.!?') for part in re.split(r'[;\n]|(?<=[.!?])\s+|[()]',value) if part.strip().strip('.!?')]
    if not clauses:
        return False
    for clause in clauses:
        # Reject positive predicates within a purported metadata subject. For
        # example, do not hide "Father has cancer but its date is not recorded".
        match = re.fullmatch(
            r"(?P<topic>[a-z][a-z\s'/-]*?)\s+(?:(?:has|have|had)\s+not\s+been|(?:is|are|was|were)\s+not)\s+"
            r"(?:recorded|documented|asked|provided|available|obtained|collected)(?:\s+(?:in|on)\s+(?:the |your )?(?:record|records|file))?",
            clause)
        if not match:
            match = re.fullmatch(
                r"(?P<topic>[a-z][a-z\s'/-]*?)\s*(?::\s*|\s+)not\s+"
                r"(?:recorded|documented|asked|provided|available|obtained|collected)",clause)
        if match:
            if ("'s" in match['topic'] or re.search(
                    r'\b(?:takes?|taking|uses?|using|reports?|reported|denies|denied|has|have|had|is|are|was|were|includes?|including|diagnosed|developed|but|and)\b',
                    match['topic'])):
                return False
            continue
        missing = re.fullmatch(
                r"no\s+(?P<topic>[a-z][a-z\s'/-]*?)\s+(?:(?:is|are|was|were)\s+)?"
                r"(?:recorded|documented|available|on (?:record|file)|in (?:the |your )?(?:record|records|file))",
                clause)
        if missing and re.search(r'\b(?:data|information|details|documentation|records?|entries)\b',missing['topic']):
            continue
        return False
    return True


PATIENT_TOPIC_ORDER = (
    'Patient information', 'Symptoms', 'Medical history', 'Medications', 'Allergies',
    'Social history', 'Menstrual and pregnancy history', 'Family history',
    'Measurements', 'Information to check',
)


def split_patient_topic(text):
    for topic in PATIENT_TOPIC_ORDER:
        if text.lower().startswith(topic.lower() + ':'):
            return topic, text[len(topic) + 1:].strip()
    return None, text
