import { describe, expect, it } from 'vitest';
import {
  formatBytes,
  formatConfidence,
  formatMs,
  formatPercent,
  formatTimestamp,
  toDateInputValue,
} from './formatters.js';

describe('formatters', () => {
  it('formats a confidence ratio as a percentage', () => {
    expect(formatPercent(0.9053)).toBe('90.5%');
    expect(formatPercent(1)).toBe('100.0%');
  });

  it('formats confidence with two decimals', () => {
    expect(formatConfidence(0.9)).toBe('0.90');
    expect(formatConfidence(0.9449)).toBe('0.94');
  });

  it('switches from ms to seconds above 1000', () => {
    expect(formatMs(183.456)).toBe('183.5 ms');
    expect(formatMs(1500)).toBe('1.50 s');
  });

  it('formats byte sizes', () => {
    expect(formatBytes(512)).toBe('512 B');
    expect(formatBytes(2048)).toBe('2.0 kB');
    expect(formatBytes(5 * 1024 * 1024)).toBe('5.00 MB');
  });

  it('returns an em dash for missing or invalid values', () => {
    // The zero-detection case: average_confidence is null, so the UI must show
    // a placeholder rather than "0.00".
    expect(formatPercent(null)).toBe('—');
    expect(formatConfidence(null)).toBe('—');
    expect(formatConfidence(undefined)).toBe('—');
    expect(formatMs(null)).toBe('—');
    expect(formatTimestamp(null)).toBe('—');
    expect(formatTimestamp('not-a-date')).toBe('—');
  });

  it('formats a valid timestamp', () => {
    expect(formatTimestamp('2026-10-13T12:00:00Z')).not.toBe('—');
  });

  it('produces an input-friendly date value', () => {
    expect(toDateInputValue(new Date('2026-10-13T12:00:00Z'))).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });
});
