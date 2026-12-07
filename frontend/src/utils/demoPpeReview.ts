export type SessionReviewChoice = 'confirmed_missing_ppe' | 'rejected_ai_finding' | 'needs_review';

export interface SessionReviewSummary {
  potentialViolationCount: number;
  confirmedCount: number;
  rejectedCount: number;
  stillNeedsReviewCount: number;
}

export function sessionReviewKey(observationId: string, detectedHazardId: number): string {
  return `${observationId}:${detectedHazardId}`;
}

export function sessionFindingStatus(choice: SessionReviewChoice | undefined, initialStatus: string): string {
  if (choice === 'confirmed_missing_ppe') return 'Human-confirmed finding';
  if (choice === 'rejected_ai_finding') return 'Rejected — false positive';
  return initialStatus;
}

export function summarizeSessionReviews(
  observationId: string,
  detectedHazardIds: number[],
  reviews: Record<string, SessionReviewChoice>,
): SessionReviewSummary {
  const uniqueIds = [...new Set(detectedHazardIds)];
  const choices = uniqueIds.map(id => reviews[sessionReviewKey(observationId, id)]);
  const rejectedCount = choices.filter(choice => choice === 'rejected_ai_finding').length;
  return {
    potentialViolationCount: uniqueIds.length - rejectedCount,
    confirmedCount: choices.filter(choice => choice === 'confirmed_missing_ppe').length,
    rejectedCount,
    stillNeedsReviewCount: choices.filter(choice => !choice || choice === 'needs_review').length,
  };
}

export function sessionReviewNoteError(choice: SessionReviewChoice, note: string): string | null {
  return choice !== 'needs_review' && note.trim().length < 3
    ? 'Add a short note of at least 3 characters to confirm or reject this finding.'
    : null;
}
