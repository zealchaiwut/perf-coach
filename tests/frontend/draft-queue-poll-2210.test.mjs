// #2210 — draft-queue poll is capped by elapsed time and treats cancelled as final.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const src = readFileSync(new URL('../../frontend/js/training-plan.js', import.meta.url), 'utf8');
const start = src.indexOf('function _startDraftQueuePoll');
const body = src.slice(start, src.indexOf('function _finishDraftQueueWait', start));

test('cap is elapsed-time based (~2 min), not try count', () => {
  assert.match(body, /DRAFT_QUEUE_POLL_MAX_MS\s*=\s*120000/);
  assert.match(body, /Date\.now\(\)\s*-\s*startedAt\s*>\s*DRAFT_QUEUE_POLL_MAX_MS/);
  assert.doesNotMatch(body, /tries/);
});
test('cancelled is a final status', () => {
  assert.match(body, /st === 'cancelled'/);
  assert.match(body, /result\.active = [^;]*'cancelled'/);
});
test('visibility backoff poller retained', () => {
  assert.match(body, /VisibilityPoller\.create/);
});
