'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, LOAD_ERROR, getCurrent, getHealth, retrySession, startSession } from './api';
import { intakeView, type BoothView, type HealthStatus, type StartInput } from './types';

function isAbort(error: unknown) {
  return error instanceof Error && error.name === 'AbortError';
}

export function useSession() {
  const [view, setView] = useState<BoothView>(intakeView);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const viewRef = useRef(view);
  const startBody = useRef<StartInput | null>(null);
  const life = useRef<AbortController | null>(null);
  const generation = useRef(0);
  viewRef.current = view;

  const applyFailure = useCallback((error: unknown) => {
    const message = error instanceof Error ? error.message : 'The request could not be completed.';
    const retryable = error instanceof ApiError ? error.retryable : true;
    setView((prev) => ({ ...prev, error: { message, retryable } }));
  }, []);

  const load = useCallback(async (signal: AbortSignal, ticket: number) => {
    const [healthResult, currentResult] = await Promise.allSettled([getHealth(signal), getCurrent(signal)]);
    if (signal.aborted || generation.current !== ticket) return;
    if (healthResult.status === 'fulfilled') setHealth(healthResult.value);
    if (currentResult.status === 'fulfilled') {
      setView(currentResult.value);
      return;
    }
    setView((prev) => ({ ...prev, error: { message: LOAD_ERROR, retryable: true } }));
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    life.current = controller;
    const ticket = ++generation.current;
    void load(controller.signal, ticket);
    return () => controller.abort();
  }, [load]);

  const start = useCallback(
    async (input: StartInput) => {
      const ticket = ++generation.current;
      startBody.current = input;
      setBusy(true);
      try {
        const next = await startSession(input, life.current?.signal);
        if (generation.current !== ticket) return;
        if (next.error) {
          setView((prev) => ({
            ...prev,
            consultationId: next.consultationId ?? prev.consultationId,
            error: next.error,
          }));
          return;
        }
        startBody.current = null;
        setView(next);
      } catch (error) {
        if (life.current?.signal.aborted || generation.current !== ticket) return;
        if (isAbort(error)) {
          applyFailure(new ApiError('The booth did not answer in time. Try again.', true));
          return;
        }
        applyFailure(error);
      } finally {
        if (generation.current === ticket) setBusy(false);
      }
    },
    [applyFailure],
  );

  const reload = useCallback(async () => {
    const ticket = ++generation.current;
    const signal = life.current?.signal;
    if (!signal || signal.aborted) return;
    setBusy(true);
    try {
      await load(signal, ticket);
    } finally {
      if (generation.current === ticket) setBusy(false);
    }
  }, [load]);

  const retry = useCallback(async () => {
    const current = viewRef.current;
    if (!current.consultationId) {
      if (startBody.current) {
        await start(startBody.current);
        return;
      }
      await reload();
      return;
    }
    const ticket = ++generation.current;
    setBusy(true);
    try {
      const next = await retrySession(current.consultationId, life.current?.signal);
      if (generation.current !== ticket) return;
      if (next.error) {
        setView((prev) => ({ ...prev, consultationId: next.consultationId ?? prev.consultationId, error: next.error }));
        return;
      }
      startBody.current = null;
      setView(next);
    } catch (error) {
      if (life.current?.signal.aborted || generation.current !== ticket) return;
      if (isAbort(error)) {
        applyFailure(new ApiError('The booth did not answer in time. Try again.', true));
        return;
      }
      applyFailure(error);
    } finally {
      if (generation.current === ticket) setBusy(false);
    }
  }, [applyFailure, reload, start]);

  return { view, health, busy, start, retry };
}
