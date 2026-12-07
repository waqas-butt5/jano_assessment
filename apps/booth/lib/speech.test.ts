import { describe, expect, it } from 'vitest';
import { applySpeechEvent } from './speech';

describe('applySpeechEvent', () => {
  it('appends final chunks and clears interim', () => {
    let state = { raw: '', interim: '' };
    state = applySpeechEvent(state, { final: false, text: 'Cough' });
    expect(state).toEqual({ raw: '', interim: 'Cough' });
    state = applySpeechEvent(state, { final: true, text: 'for three days' });
    expect(state).toEqual({ raw: 'for three days', interim: '' });
    state = applySpeechEvent(state, { final: false, text: 'and fever' });
    expect(state.interim).toBe('and fever');
    state = applySpeechEvent(state, { final: true, text: 'since yesterday' });
    expect(state).toEqual({ raw: 'for three days since yesterday', interim: '' });
  });
});