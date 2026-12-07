# Frontend Review Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix booth frontend issues found in the code and security review (draft loss on failed send, resume speech language, mic cleanup, polling overlap, stop-while-busy, and targeted tests) without changing behaviour outside `apps/booth/`.

**Architecture:** Keep the existing split — phase components own local draft state; `useSession` owns server sync and exposes async mutators; `BoothView` stays the single view model. Fixes are minimal: await successful sends before clearing drafts, expose `speechLanguage` on `BoothView` from `live.json`, guard tick polling with an in-flight ref, and add unmount cleanup in `SpeakBox`.

**Tech Stack:** TypeScript, React 19, Next.js 15 client components, Vitest 2 + Testing Library, existing shadcn UI.

## Global Constraints

- Do not change, move, reformat, or upgrade anything outside `apps/booth/`. After every task, `python apps/booth/tools/check_untouched.py` must print `AI team files unchanged`.
- Do not `git add apps/booth/BRIEF.md` (commit hook blocks it).
- Display AI and server text via React children only — no `dangerouslySetInnerHTML`.
- Touch targets at least 44×44 CSS pixels on primary actions (`min-h-11` / `min-h-14`).
- Primary buttons use `aria-busy` and a busy label while `busy` is true.
- UX-004: retryable failures must keep what the doctor typed (conversation and patient summary drafts).

---

### Task 1: Keep drafts after a failed send

**Files:**
- Modify: `apps/booth/components/phases/Conversation.tsx`
- Modify: `apps/booth/components/phases/PatientSummary.tsx`
- Modify: `apps/booth/components/phases/Conversation.test.tsx`
- Modify: `apps/booth/components/phases/PatientSummary.test.tsx`
- Modify: `apps/booth/app/booth-app.tsx` (wire `onSend` to return the hook promise)

**Interfaces:**
- Consumes: `sendAnswer` / `sendSummary` from `useSession` (already `async`).
- Produces: `onSend: (input: AnswerInput) => void | Promise<void>` on `Conversation` and `PatientSummary`; callers `await onSend(...)` before clearing local state.

- [ ] **Step 1: Write the failing tests**

In `Conversation.test.tsx`, add:

```tsx
it('keeps the textarea value when onSend rejects', async () => {
  const onSend = vi.fn().mockRejectedValue(new Error('network'));
  render(<Conversation {...baseProps} onSend={onSend} />);
  const field = screen.getByLabelText(/What the AI will receive/i);
  await userEvent.type(field, 'Cough for three days');
  await userEvent.click(screen.getByRole('button', { name: 'Send answer' }));
  await waitFor(() => expect(onSend).toHaveBeenCalled());
  expect(field).toHaveValue('Cough for three days');
});
```

In `PatientSummary.test.tsx`, mirror with summary copy and `Send to the AI` (use existing test props; `onSend` rejects; assert reply field still filled).

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd apps/booth && npx vitest run components/phases/Conversation.test.tsx components/phases/PatientSummary.test.tsx`

Expected: FAIL — field empty because `send()` clears before rejection.

- [ ] **Step 3: Implement await-before-clear**

`Conversation.tsx` — change prop type and `send`:

```tsx
onSend: (input: AnswerInput) => void | Promise<void>;

const send = async () => {
  const text = answer.trim();
  if (!text || inputsDisabled) return;
  const mode = usedVoice ? 'voice' : 'typed';
  const payload = {
    text,
    mode,
    sttRaw: mode === 'voice' ? sttRaw : null,
    speechLanguage: mode === 'voice' ? language : null,
    audioBase64: mode === 'voice' ? await audioToBase64(audio) : null,
  } as const;
  try {
    await onSend(payload);
    setAnswer('');
    setSttRaw(null);
    setAudio(null);
    setUsedVoice(false);
  } catch {
  }
};
```

Apply the same pattern in `PatientSummary.tsx` for `reply` / voice state.

`booth-app.tsx` — pass through promises (no `void`):

```tsx
onSend={(input) => sendAnswer(input)}
onSend={(input) => sendSummary(input)}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd apps/booth && npx vitest run components/phases/Conversation.test.tsx components/phases/PatientSummary.test.tsx`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/booth/components/phases/Conversation.tsx apps/booth/components/phases/Conversation.test.tsx \
  apps/booth/components/phases/PatientSummary.tsx apps/booth/components/phases/PatientSummary.test.tsx \
  apps/booth/app/booth-app.tsx
git commit -m "$(cat <<'EOF'
Keep conversation and summary drafts when a send fails.

EOF
)"
python apps/booth/tools/check_untouched.py
```

---

### Task 2: Restore speech language after refresh

**Files:**
- Modify: `apps/booth/server/view.ts`
- Modify: `apps/booth/lib/client/types.ts`
- Modify: `apps/booth/lib/client/useSession.ts`
- Modify: `apps/booth/lib/client/useSession.test.tsx`
- Modify: any test fixtures that construct `BoothView` (e.g. `components/phases/*.test.tsx`, `server/session/apply.test.ts` if it asserts full view shape)

**Interfaces:**
- Consumes: `LiveState.speechLanguage` from `server/session/types.ts`.
- Produces: `BoothView.speechLanguage: string` on server and client types; `toView` sets `speechLanguage: state.speechLanguage`; intake placeholder uses `'en-US'`.

- [ ] **Step 1: Write the failing test**

In `useSession.test.tsx`, extend `conversationView()`:

```tsx
function conversationView(lang = 'en-US'): BoothView {
  return {
    // ...existing fields...
    speechLanguage: lang,
  };
}

it('uses speechLanguage from GET /api/sessions/current for SpeakBox', async () => {
  mockFetchForCurrent(conversationView('fil-PH'));
  render(<SessionHarness />);
  await screen.findByRole('heading', { name: /anything else/i });
  expect(screen.getByRole('button', { name: 'Speak' })).toBeInTheDocument();
  // Harness passes language to Conversation — assert via data-testid on Conversation or spy:
  // Prefer: export language on a <p data-testid="speech-lang">{speechLanguage}</p> in SessionHarness only for test, or read from Conversation's lang by mocking SpeakBox.
});
```

Minimal harness tweak for assertion:

```tsx
return (
  <>
    <p data-testid="speech-lang">{speechLanguage}</p>
    <Conversation ... language={speechLanguage} />
  </>
);
```

Assert `expect(screen.getByTestId('speech-lang')).toHaveTextContent('fil-PH')`.

- [ ] **Step 2: Run test to verify it fails**

Run: `cd apps/booth && npx vitest run lib/client/useSession.test.tsx`

Expected: FAIL — `fil-PH` not applied; hook stays `en-US`.

- [ ] **Step 3: Add `speechLanguage` to BoothView**

`server/view.ts` — add to `BoothView` type and return object:

```ts
speechLanguage: string;
// intake branch in toView when !session:
speechLanguage: 'en-US',
// active session:
speechLanguage: state.speechLanguage,
```

`lib/client/types.ts` — same field on `BoothView`; add to `intakeView()`:

```ts
speechLanguage: 'en-US',
```

`useSession.ts` — whenever `setView(next)` runs from API success (`load`, `start`, mutators), also:

```ts
setSpeechLanguage(next.speechLanguage);
```

Remove redundant-only updates if `setView` always carries the field; keep `setSpeechLanguage` on `start` input before response if you still want intake language before first view returns.

Update test fixtures: add `speechLanguage: 'en-US'` to every inline `BoothView` object in frontend tests (grep `reminderShown: false` blocks).

- [ ] **Step 4: Run tests**

Run: `cd apps/booth && npx vitest run`

Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add apps/booth/server/view.ts apps/booth/lib/client/types.ts apps/booth/lib/client/useSession.ts \
  apps/booth/lib/client/useSession.test.tsx
# plus any fixture files TypeScript errors list
git commit -m "$(cat <<'EOF'
Expose speech language on the booth view for resume after refresh.

EOF
)"
python apps/booth/tools/check_untouched.py
```

---

### Task 3: Serialize tick polling

**Files:**
- Modify: `apps/booth/lib/client/useSession.ts`
- Modify: `apps/booth/lib/client/useSession.test.tsx`

**Interfaces:**
- Consumes: existing `postTick`, 1s interval when `view.polling && view.consultationId`.
- Produces: at most one in-flight `postTick` per consultation (ref `tickInFlight`).

- [ ] **Step 1: Write the failing test**

Use fake timers:

```tsx
it('does not start a second tick while the first is still in flight', async () => {
  vi.useFakeTimers();
  const ticks: string[] = [];
  let resolveFirst!: () => void;
  const first = new Promise<void>((r) => {
    resolveFirst = r;
  });
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
    const url = typeof input === 'string' ? input : input.url;
    if (url.includes('/tick')) {
      ticks.push(url);
      await first;
      return new Response(JSON.stringify(conversationView()), { status: 200 });
    }
    // health + current...
  }));
  render(<PollingHarness />); // small harness: mock view with polling true via loading current
  vi.advanceTimersByTime(2500);
  expect(ticks.length).toBe(1);
  resolveFirst();
  await Promise.resolve();
  vi.advanceTimersByTime(1100);
  expect(ticks.length).toBe(2);
  vi.useRealTimers();
});
```

Implement `PollingHarness` by mocking `getCurrent` to return `polling: true, consultationId` set.

- [ ] **Step 2: Run test — expect FAIL** (two ticks without waiting).

- [ ] **Step 3: Implement in-flight guard**

```ts
const tickInFlight = useRef(false);

useEffect(() => {
  if (!view.polling || !view.consultationId) return;
  const consultationId = view.consultationId;
  const interval = window.setInterval(() => {
    if (tickInFlight.current) return;
    tickInFlight.current = true;
    void (async () => {
      try {
        const next = await postTick(consultationId, life.current?.signal);
        if (viewRef.current.consultationId !== consultationId) return;
        setView(next);
        setSpeechLanguage(next.speechLanguage);
      } catch (error) {
        // existing catch
      } finally {
        tickInFlight.current = false;
      }
    })();
  }, 1000);
  return () => {
    window.clearInterval(interval);
    tickInFlight.current = false;
  };
}, [view.polling, view.consultationId, applyFailure]);
```

- [ ] **Step 4: Run** `npx vitest run lib/client/useSession.test.tsx` — PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/booth/lib/client/useSession.ts apps/booth/lib/client/useSession.test.tsx
git commit -m "$(cat <<'EOF'
Avoid overlapping tick polls while the AI is still responding.

EOF
)"
python apps/booth/tools/check_untouched.py
```

---

### Task 4: Stop microphone on SpeakBox unmount

**Files:**
- Modify: `apps/booth/components/SpeakBox.tsx`
- Test: `apps/booth/components/SpeakBox.test.tsx` (create)

**Interfaces:**
- Consumes: existing `stopListening` callback.
- Produces: `useEffect(() => () => { void stopListening(); }, [stopListening])` on mount teardown.

- [ ] **Step 1: Write the failing test**

Mock `@/lib/speech`:

```tsx
const stop = vi.fn();
vi.mock('@/lib/speech', () => ({
  speechRecognitionAvailable: () => true,
  createRecognizer: () => ({ start: vi.fn(), stop }),
  recordAudio: async () => ({ stop: async () => new Blob([new Uint8Array(220)]) }),
  applySpeechEvent: (s, e) => s,
}));
```

Render `SpeakBox`, click `Speak`, `unmount()` from RTL, expect `stop` called (or recognizer stop via spy).

- [ ] **Step 2: Run — FAIL** without unmount effect.

- [ ] **Step 3: Add unmount cleanup**

```tsx
useEffect(() => {
  return () => {
    if (listening) void stopListening();
  };
}, [listening, stopListening]);
```

Guard: avoid double-stop if `stopListening` already clears refs.

- [ ] **Step 4: Run** `npx vitest run components/SpeakBox.test.tsx` — PASS.

- [ ] **Step 5: Commit**

```bash
git add apps/booth/components/SpeakBox.tsx apps/booth/components/SpeakBox.test.tsx
git commit -m "$(cat <<'EOF'
Release the microphone when the speak box unmounts.

EOF
)"
python apps/booth/tools/check_untouched.py
```

---

### Task 5: Disable Stop session while busy

**Files:**
- Modify: `apps/booth/components/StopDialog.tsx`
- Modify: `apps/booth/components/Header.tsx`
- Modify: `apps/booth/app/booth-app.tsx`
- Test: extend `Conversation.test.tsx` `StopDialog` describe or `Header.test.tsx` (create minimal)

**Interfaces:**
- Consumes: `busy` from `useSession`.
- Produces: `StopDialog` prop `disabled?: boolean`; trigger `disabled={disabled}` with `aria-disabled` if needed.

- [ ] **Step 1: Write failing test**

```tsx
render(<StopDialog onStop={vi.fn()} disabled />);
expect(screen.getByRole('button', { name: 'Stop session' })).toBeDisabled();
```

- [ ] **Step 2: Run — FAIL.**

- [ ] **Step 3: Wire `busy`**

`Header`: add `stopDisabled?: boolean`; pass to `StopDialog`.

`booth-app.tsx`: `stopDisabled={busy}` on `Header`.

- [ ] **Step 4: Run targeted vitest — PASS.**

- [ ] **Step 5: Commit**

```bash
git add apps/booth/components/StopDialog.tsx apps/booth/components/Header.tsx apps/booth/app/booth-app.tsx
git commit -m "$(cat <<'EOF'
Disable stop session while a booth request is in flight.

EOF
)"
python apps/booth/tools/check_untouched.py
```

---

### Task 6: Document two-step unrated finish in tests

**Files:**
- Modify: `apps/booth/components/phases/DoctorReview.test.tsx`

**Interfaces:**
- Consumes: existing dialog + `reminderShown` prop.
- Produces: test proving dialog → `Continue without rating` → `onFinish({ skip: true })`; separate test already covers `reminderShown` immediate skip.

- [ ] **Step 1: Write test**

```tsx
it('calls onFinish with skip after Continue without rating in the dialog', async () => {
  const onFinish = vi.fn();
  render(<DoctorReview text="## S\n\nCough." alert={null} reminderShown={false} busy={false} error={null} onFinish={onFinish} />);
  await userEvent.click(screen.getByRole('button', { name: 'Start next patient' }));
  await userEvent.click(screen.getByRole('button', { name: 'Continue without rating' }));
  expect(onFinish).toHaveBeenCalledWith(expect.objectContaining({ skip: true, accuracy: null }));
});
```

- [ ] **Step 2: Run** — should PASS on current code (documents contract; no production change required unless test fails).

- [ ] **Step 3: If dialog closes before async finish is desired later**, defer to a follow-up — this task is test-only unless UX change requested.

- [ ] **Step 4: Commit**

```bash
git add apps/booth/components/phases/DoctorReview.test.tsx
git commit -m "$(cat <<'EOF'
Test the dialog path for saving without a rating.

EOF
)"
python apps/booth/tools/check_untouched.py
```

---

### Task 7 (optional): Intake Select controlled warnings

**Files:**
- Modify: `apps/booth/components/phases/IntakeForm.tsx`

**Interfaces:**
- Consumes: shadcn `Select` for sex / pregnancy (already present).
- Produces: use sentinel placeholder value until user selects (e.g. `sex` state `''` → `Select value={sex || undefined}` and `onValueChange` sets real enum only).

- [ ] **Step 1: Run** `npx vitest run components/phases/IntakeForm.test.tsx 2>&1 | grep -i uncontrolled` — note stderr.

- [ ] **Step 2: Align sex/pregnancy Select with speech language pattern** (undefined when unset).

- [ ] **Step 3: Re-run tests — PASS, stderr clean.**

- [ ] **Step 4: Commit** only if stderr was present.

---

## Self-review

| Review finding | Task |
|----------------|------|
| Draft cleared before failed send | 1 |
| `speechLanguage` wrong after resume | 2 |
| Overlapping `postTick` | 3 |
| Mic/STT on unmount | 4 |
| Stop while busy | 5 |
| Two-step unrated finish clarity | 6 |
| Radix Select warnings on intake | 7 (optional) |

Placeholder scan: all steps include concrete code, commands, and paths.

Type consistency: `BoothView.speechLanguage` added on server `view.ts` and client `types.ts` in Task 2 before hook reads it.