import assert from 'node:assert/strict';
import test from 'node:test';
import { sessionFindingStatus, sessionReviewKey, sessionReviewNoteError, summarizeSessionReviews } from '../src/utils/demoPpeReview.ts';

test('session review changes the prominent finding label while retaining the initial AI result separately', () => {
  assert.equal(sessionFindingStatus('confirmed_missing_ppe', 'Needs Review'), 'Human-confirmed finding');
  assert.equal(sessionFindingStatus('rejected_ai_finding', 'Potential violation'), 'Rejected — false positive');
  assert.equal(sessionFindingStatus('needs_review', 'Needs Review'), 'Needs Review');
  assert.equal(sessionFindingStatus(undefined, 'Potential violation'), 'Potential violation');
});

test('session summary counts each saved finding once and separates review decisions', () => {
  const reviews = {
    [sessionReviewKey('obs-a', 1)]: 'confirmed_missing_ppe',
    [sessionReviewKey('obs-a', 2)]: 'rejected_ai_finding',
    [sessionReviewKey('obs-a', 3)]: 'needs_review',
    [sessionReviewKey('obs-b', 4)]: 'confirmed_missing_ppe',
  };
  assert.deepEqual(summarizeSessionReviews('obs-a', [1, 1, 2, 3], reviews), {
    potentialViolationCount: 2,
    confirmedCount: 1,
    rejectedCount: 1,
    stillNeedsReviewCount: 1,
  });
});

test('session summary defaults unreviewed findings to review and scopes choices by observation', () => {
  const reviews = { [sessionReviewKey('obs-a', 1)]: 'confirmed_missing_ppe' };
  assert.deepEqual(summarizeSessionReviews('obs-b', [1, 2], reviews), {
    potentialViolationCount: 2,
    confirmedCount: 0,
    rejectedCount: 0,
    stillNeedsReviewCount: 2,
  });
});

test('only confirm and reject require a short reviewer note', () => {
  assert.ok(sessionReviewNoteError('confirmed_missing_ppe', '  '));
  assert.ok(sessionReviewNoteError('rejected_ai_finding', 'no'));
  assert.equal(sessionReviewNoteError('confirmed_missing_ppe', 'Image reviewed'), null);
  assert.equal(sessionReviewNoteError('needs_review', ''), null);
});
