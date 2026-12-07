Status: accepted

# Booth intake experience

Laptop-first, calm, and readable by two people. One primary action per screen. The turn banner always says whose turn it is.

## UX-001 Intake empty
No session. Consent unchecked, fields empty, readings blank with placeholder "Not taken". Play is disabled. Copy: "Nothing is recorded until consent is confirmed."

## UX-002 Intake validation
Missing consent, doctor name, age, sex, or pregnancy keeps the typed values and shows the message under that field. Male patients see pregnancy fixed as "Not applicable". A single blood-pressure number is an error. Zero is an error.

## UX-003 Intake loading
Play stays the same size, shows "Starting…", and is disabled until the server returns.

## UX-004 Intake and call errors
A failed call shows a human sentence and, when retryable, a Retry button. The form is not cleared. No stack trace.

## UX-005 Conversation
The AI question is an h1. Transcript sits beside it. Primary action is Send answer. Speak is the secondary press-to-talk control.

## UX-006 Listening
Speak becomes "Stop listening", aria-pressed true. Interim words appear in the answer box. The doctor can edit before send.

## UX-007 Waiting
The question stays visible. A polite live region says the AI action message, or "The AI is working." After 5 seconds add "This can take up to a couple of minutes." Buttons in that panel are disabled.

## UX-008 System error
Banner with the server message and Retry when retryable. Transcript and the current question remain.

## UX-009 Readings
Show the AI reason and one field per requested metric. Blank means not taken and requires a reason. Submitting does not wipe typed values on error.

## UX-010 Alert
The alert replaces the conversation. Heading "Stop and attend to the patient." Show level and the alert message. The doctor's summary area loads underneath without returning to the question.

## UX-011 Patient summary
Show the latest text with line breaks preserved. The patient confirms or corrects by voice or typing. A clarification message from the AI is shown and the same summary stays up. A correction waits for the next version, then shows it.

## UX-012 Doctor review
Plain-text physician summary, line breaks preserved, markdown headings become headings via text nodes. Rating accuracy 1–5, what's missing, what's wrong, notes, who rated. First Next without a rating opens a dialog reminder. Second Next saves rating null.

## UX-013 Stop session
Dialog with three reasons: Patient left, Consent withdrawn, Staff stopped. Cancelling returns focus to the Stop session button.

## UX-014 Permission
Play cannot run until both consent statements are checked. The screen does not mention a consultation id that was never created. A 401 says to check AI_SERVICE_TOKEN and does not show the token.

## UX-015 Partial failure
If readings fail to save, the transcript remains. If the summary poll fails, the last question and answers remain, with Retry.

## UX-016 Saved
After Next, return to the empty intake screen. The header can show "Session saved".
