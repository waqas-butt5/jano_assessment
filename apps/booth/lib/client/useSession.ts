'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import {
  DEFAULT_REQUEST_ERROR,
  DEFAULT_SPEECH_LANGUAGE,
  HEALTH_POLL_INTERVAL_MS,
  LOAD_ERROR,
  TICK_POLL_INTERVAL_MS,
  TIMEOUT_ERROR_MESSAGE,
} from '@/constants';
import type { AnswerInput, BoothView, CloseReason, FinishInput, HealthStatus, ReadingInput, StartInput } from '@/types';
import {
  ApiError,
  closeSession,
  getCurrent,
  getHealth,
  postAnswer,
  postFinish,
  postMeasurements,
  postSummaryReply,
  postTick,
  retrySession,
  startSession,
} from './api';
import { intakeView } from './types';

function isAbort(error: unknown) {
  const name = typeof error === 'object' && error !== null && 'name' in error ? (error as { name?: unknown }).name : null;
  return name === 'AbortError' || name === 'TimeoutError';
}

export function useSession() {
  const [view, setView] = useState<BoothView>(intakeView);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const viewRef = useRef(view);
  const startBody = useRef<StartInput | null>(null);
  const [speechLanguage, setSpeechLanguage] = useState(DEFAULT_SPEECH_LANGUAGE);
  const [savedNotice, setSavedNotice] = useState(false);
  const [sessionReady, setSessionReady] = useState(false);
  const life = useRef<AbortController | null>(null);
  const generation = useRef(0);
  const tickInFlight = useRef(false);
  viewRef.current = view;

  const adoptView = useCallback((next: BoothView) => {
    setView(next);
    setSpeechLanguage(next.speechLanguage);
  }, []);

  const refreshHealth = useCallback(async () => {
    const signal = life.current?.signal;
    if (signal?.aborted) return;
    try {
      const nextHealth = await getHealth(signal);
      if (!signal?.aborted) setHealth(nextHealth);
    } catch {
      // Ignore transient health probe errors
    }
  }, []);

  const applyFailure = useCallback((error: unknown) => {
    const message = error instanceof Error ? error.message : DEFAULT_REQUEST_ERROR;
    const retryable = error instanceof ApiError ? error.retryable : true;
    setView((prev) => ({ ...prev, error: { message, retryable } }));
    if (retryable) void refreshHealth();
  }, [refreshHealth]);

  const load = useCallback(async (signal: AbortSignal, ticket: number) => {
    const [healthResult, currentResult] = await Promise.allSettled([getHealth(signal), getCurrent(signal)]);
    if (signal.aborted || generation.current !== ticket) return;
    if (healthResult.status === 'fulfilled') setHealth(healthResult.value);
    if (currentResult.status === 'fulfilled') {
      adoptView(currentResult.value);
      setSessionReady(true);
      return;
    }
    setView((prev) => ({ ...prev, error: { message: LOAD_ERROR, retryable: true } }));
    setSessionReady(true);
  }, [adoptView]);

  useEffect(() => {
    const controller = new AbortController();
    life.current = controller;
    const ticket = ++generation.current;
    void load(controller.signal, ticket);
    const healthTimer = window.setInterval(() => {
      void refreshHealth();
    }, HEALTH_POLL_INTERVAL_MS);
    return () => {
      window.clearInterval(healthTimer);
      controller.abort();
    };
  }, [load, refreshHealth]);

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
          adoptView(next);
        } catch (error) {
          if (life.current?.signal.aborted || viewRef.current.consultationId !== consultationId) return;
          if (isAbort(error)) return;
          applyFailure(error);
        } finally {
          tickInFlight.current = false;
        }
      })();
    }, TICK_POLL_INTERVAL_MS);
    return () => {
      window.clearInterval(interval);
      tickInFlight.current = false;
    };
  }, [view.polling, view.consultationId, adoptView, applyFailure]);

  const start = useCallback(
    async (input: StartInput) => {
      const ticket = ++generation.current;
      startBody.current = input;
      setSpeechLanguage(input.speechLanguage);
      setSavedNotice(false);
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
        adoptView(next);
      } catch (error) {
        if (life.current?.signal.aborted || generation.current !== ticket) return;
        if (isAbort(error)) {
          applyFailure(new ApiError(TIMEOUT_ERROR_MESSAGE, true));
          return;
        }
        applyFailure(error);
      } finally {
        if (generation.current === ticket) setBusy(false);
      }
    },
    [adoptView, applyFailure],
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
      adoptView(next);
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
  }, [adoptView, applyFailure, reload, start]);

  const sendAnswer = useCallback(
    async (input: AnswerInput) => {
      const current = viewRef.current;
      if (!current.consultationId) return;
      const ticket = ++generation.current;
      setBusy(true);
      try {
        const next = await postAnswer(current.consultationId, input, life.current?.signal);
        if (generation.current !== ticket) return;
        if (next.error) {
          setView((prev) => ({ ...prev, consultationId: next.consultationId ?? prev.consultationId, error: next.error }));
          throw new ApiError(next.error.message, next.error.retryable);
        }
        adoptView(next);
      } catch (error) {
        if (life.current?.signal.aborted || generation.current !== ticket) return;
        if (isAbort(error)) {
          applyFailure(new ApiError(TIMEOUT_ERROR_MESSAGE, true));
          throw error;
        }
        applyFailure(error);
        throw error;
      } finally {
        if (generation.current === ticket) setBusy(false);
      }
    },
    [adoptView, applyFailure],
  );

  const stopSession = useCallback(
    async (reason: CloseReason) => {
      const current = viewRef.current;
      if (!current.consultationId) return;
      const ticket = ++generation.current;
      setBusy(true);
      try {
        const next = await closeSession(current.consultationId, reason, life.current?.signal);
        if (generation.current !== ticket) return;
        adoptView(next);
      } catch (error) {
        if (life.current?.signal.aborted || generation.current !== ticket) return;
        if (isAbort(error)) {
          applyFailure(new ApiError(TIMEOUT_ERROR_MESSAGE, true));
          return;
        }
        applyFailure(error);
      } finally {
        if (generation.current === ticket) setBusy(false);
      }
    },
    [adoptView, applyFailure],
  );

  const acknowledgeStop = useCallback(() => {
    const next = intakeView(viewRef.current.mode);
    setView(next);
    setSpeechLanguage(next.speechLanguage);
    startBody.current = null;
  }, []);

  const submitReadings = useCallback(
    async (readings: ReadingInput[], failureReason: string | null) => {
      const current = viewRef.current;
      if (!current.consultationId) return;
      const ticket = ++generation.current;
      setBusy(true);
      try {
        const next = await postMeasurements(
          current.consultationId,
          { readings, failureReason },
          life.current?.signal,
        );
        if (generation.current !== ticket) return;
        if (next.error) {
          setView((prev) => ({ ...prev, consultationId: next.consultationId ?? prev.consultationId, error: next.error }));
          return;
        }
        adoptView(next);
      } catch (error) {
        if (life.current?.signal.aborted || generation.current !== ticket) return;
        if (isAbort(error)) {
          applyFailure(new ApiError(TIMEOUT_ERROR_MESSAGE, true));
          return;
        }
        applyFailure(error);
      } finally {
        if (generation.current === ticket) setBusy(false);
      }
    },
    [adoptView, applyFailure],
  );

  const finish = useCallback(
    async (input: FinishInput) => {
      const current = viewRef.current;
      if (!current.consultationId) return;
      const ticket = ++generation.current;
      setBusy(true);
      try {
        const next = await postFinish(current.consultationId, input, life.current?.signal);
        if (generation.current !== ticket) return;
        if (next.error) {
          setView((prev) => ({ ...prev, consultationId: next.consultationId ?? prev.consultationId, error: next.error }));
          return;
        }
        startBody.current = null;
        setSavedNotice(true);
        const intake = intakeView(current.mode);
        setView(intake);
        setSpeechLanguage(intake.speechLanguage);
      } catch (error) {
        if (life.current?.signal.aborted || generation.current !== ticket) return;
        if (isAbort(error)) {
          applyFailure(new ApiError(TIMEOUT_ERROR_MESSAGE, true));
          return;
        }
        if (error instanceof ApiError && error.reminder) {
          setView((prev) => ({
            ...prev,
            reminderShown: true,
            error: { message: error.message, retryable: false },
          }));
          return;
        }
        applyFailure(error);
      } finally {
        if (generation.current === ticket) setBusy(false);
      }
    },
    [applyFailure],
  );

  const sendSummary = useCallback(
    async (input: AnswerInput) => {
      const current = viewRef.current;
      if (!current.consultationId) return;
      const ticket = ++generation.current;
      setBusy(true);
      try {
        const next = await postSummaryReply(current.consultationId, input, life.current?.signal);
        if (generation.current !== ticket) return;
        if (next.error) {
          setView((prev) => ({ ...prev, consultationId: next.consultationId ?? prev.consultationId, error: next.error }));
          throw new ApiError(next.error.message, next.error.retryable);
        }
        adoptView(next);
      } catch (error) {
        if (life.current?.signal.aborted || generation.current !== ticket) return;
        if (isAbort(error)) {
          applyFailure(new ApiError(TIMEOUT_ERROR_MESSAGE, true));
          throw error;
        }
        applyFailure(error);
        throw error;
      } finally {
        if (generation.current === ticket) setBusy(false);
      }
    },
    [adoptView, applyFailure],
  );

  return {
    view,
    health,
    sessionReady,
    busy,
    savedNotice,
    start,
    retry,
    sendAnswer,
    sendSummary,
    finish,
    submitReadings,
    stopSession,
    acknowledgeStop,
    speechLanguage,
  };
}
