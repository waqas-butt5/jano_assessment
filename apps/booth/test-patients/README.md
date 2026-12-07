# Test patients

Five made-up patients for trying the booth app. Everything here is invented. Never use real patient details.

Each patient has two scripts:

- **Demo mode** (`BOOTH_AI_MODE=demo`): the AI gives scripted questions. It moves to the summary after the third answer, and it also understands three commands typed or spoken as the whole answer: `/measure` (asks for blood pressure), `/alert` (raises an urgent alert) and `/summary` (goes straight to the summary). To confirm a summary, say exactly **"Yes, that's correct"**. Any other reply counts as a correction.
- **Real model** (`BOOTH_AI_MODE=model`): say the answers naturally. The questions will vary, so treat the answers as the patient's story rather than a fixed script.

Read the answers aloud with the Speak button where you can, so the audio and speech-to-text paths get tested too.

---

## 1. Cough and fever (the normal path)

| Detail | Value |
|---|---|
| Age, sex, pregnancy | 34, F, not pregnant |
| Readings at the start | Temperature 37.8 °C, SpO2 97 %, pulse 88 |

**Demo mode:** "I've had a cough for three days and since yesterday I feel feverish." → "It's worse at night and keeps me awake." → "Some yellow phlegm in the morning." → summary appears → "Yes, that's correct" → doctor summary → rate it.

**Real model:** cough 3 days, worse at night, yellow phlegm in the morning, feverish since yesterday, no chest pain, no shortness of breath, no medicines, no allergies, doesn't smoke.

**Check:** session ends `completed`; 3 or more audio files; rating saved.

## 2. Chest pain (urgent alert)

| Detail | Value |
|---|---|
| Age, sex, pregnancy | 58, M, not applicable |
| Readings at the start | BP 150/95, pulse 104 |

**Demo mode:** "My chest feels tight." → `/alert`

**Real model:** "My chest feels tight and it goes down my left arm. It's hard to breathe. It started 20 minutes ago."

**Check:** the urgent alert takes over the screen straight away; the conversation stops; the doctor summary is shown when it's ready; session ends `alert`.

## 3. Pregnant, headache and swollen ankles (readings requested)

| Detail | Value |
|---|---|
| Age, sex, pregnancy | 29, F, pregnant |
| Readings at the start | none (leave them all empty) |

**Demo mode:** "I've had a headache for two days." → `/measure` → enter BP 148/96 → "My ankles are more swollen than usual." → summary → "Yes, that's correct".

**Real model:** 32 weeks pregnant, headache for two days that paracetamol doesn't help, ankles and hands more swollen, sometimes sees spots. When asked for a blood pressure reading, enter 148/96.

**Check:** the readings card appears with the right fields; empty readings are never sent as 0; the readings are in session.json. With the real model this one may also raise an alert, which is fine.

## 4. Corrects the summary

| Detail | Value |
|---|---|
| Age, sex, pregnancy | 41, M, not applicable |
| Readings at the start | Temperature 38.1 °C |

**Demo mode:** "I've had a fever and a sore throat." → "It hurts to swallow." → "No cough." → summary → reply **"No, the fever started yesterday, not three days ago."** → a new summary version appears → "Yes, that's correct".

**Real model:** sore throat 3 days, fever since yesterday, painful swallowing, no cough. When the summary appears, correct the fever onset as above.

**Check:** both summary versions and both replies are saved, each with its version number; the doctor summary reflects the correction (real model) or lists it (demo).

## 5. Taglish, then stopped early

| Detail | Value |
|---|---|
| Age, sex, pregnancy | 23, F, prefer not to say |
| Readings at the start | Pulse 92 |

Set the speech language to Filipino (or English, Philippines).

**Demo mode:** "Masakit po ang tiyan ko since kagabi." → "Medyo nasusuka rin ako." → the doctor presses **Stop session** (reason: patient left).

**Real model:** stomach pain since last night, a bit nauseous, no fever, ate street food yesterday. Answer in Taglish. Stop the session after two or three answers.

**Check:** the heard text is shown and can be edited before sending; the session ends `stopped` with the reason; everything said so far is saved, including audio.
