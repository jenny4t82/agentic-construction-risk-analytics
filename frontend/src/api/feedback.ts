import { apiFetch, ApiError } from './client';
import type { AppPage } from '../types/navigation';

export const feedbackCategories = [
  { id: 'satisfied', label: 'Satisfied' },
  { id: 'area_to_improve', label: 'Area to improve' },
  { id: 'not_satisfied', label: 'Not satisfied' },
  { id: 'problem_not_addressed', label: 'Problem not addressed' },
] as const;
export const feedbackTargets = [
  { id: 'overview', label: 'Overview' },
  { id: 'safety_agent', label: 'Safety Agent' },
  { id: 'observations', label: 'Observations' },
  { id: 'cases_and_alerts', label: 'Cases and alerts' },
  { id: 'work_areas', label: 'Work areas' },
  { id: 'recurrence', label: 'Recurrence' },
  { id: 'compliance', label: 'Compliance' },
  { id: 'insurance', label: 'Insurance' },
  { id: 'reporting', label: 'Reporting' },
  { id: 'profile', label: 'Profile' },
  { id: 'settings', label: 'Settings' },
  { id: 'admin', label: 'Admin' },
] as const;
export type FeedbackCategory = typeof feedbackCategories[number]['id'];
export type FeedbackTarget = typeof feedbackTargets[number]['id'];
export const FEEDBACK_COMMENT_MAX = 500;

/** Every app page maps to exactly one stored feedback page name. */
const pageTargets: Record<AppPage, FeedbackTarget> = {
  overview: 'overview', analysis: 'safety_agent', incidents: 'observations', alerts: 'cases_and_alerts',
  zones: 'work_areas', recurrence: 'recurrence', compliance: 'compliance', 'incident-review': 'insurance',
  reports: 'reporting', profile: 'profile', settings: 'settings', admin: 'admin',
};
export const pageFeedbackTarget = (page: AppPage): FeedbackTarget => pageTargets[page];
/** The top-bar Feedback control is for users and Safety Officers; admins read feedback on the Admin overview instead. */
export const showsFeedbackControl = (role: string): boolean => role !== 'admin';

export interface FeedbackEntry { feedback_id: number; user_id: string; category: FeedbackCategory; target: FeedbackTarget; comment: string | null; created_at: string }
export interface AdminFeedbackSummary {
  total: number;
  by_category: Record<FeedbackCategory, number>;
  by_target: Record<FeedbackTarget, number>;
  by_day: { day: string; count: number }[];
  day_window_days: number;
  recent: FeedbackEntry[];
}

export const categoryLabel = (id: string) => feedbackCategories.find(item => item.id === id)?.label ?? 'Unknown category';
export const targetLabel = (id: string) => feedbackTargets.find(item => item.id === id)?.label ?? 'Unknown page';

async function errorMessage(response: Response, fallback: string) {
  try {
    const body = await response.json() as { detail?: unknown };
    return typeof body.detail === 'string' ? body.detail : fallback;
  } catch { return fallback; }
}

export async function submitFeedback(input: { category: FeedbackCategory; target: FeedbackTarget; comment: string }): Promise<FeedbackEntry> {
  const comment = input.comment.trim();
  const response = await apiFetch('/feedback', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ category: input.category, target: input.target, comment: comment || null }),
  });
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response, 'Feedback could not be sent.'));
  return await response.json() as FeedbackEntry;
}

const count = (value: unknown) => typeof value === 'number' && Number.isSafeInteger(value) && value >= 0;

/** Rejects malformed summaries so the page shows "unavailable" rather than invented numbers. */
export function isAdminFeedbackSummary(value: unknown): value is AdminFeedbackSummary {
  if (!value || typeof value !== 'object') return false;
  const s = value as AdminFeedbackSummary;
  return count(s.total)
    && feedbackCategories.every(item => count(s.by_category?.[item.id]))
    && feedbackTargets.every(item => count(s.by_target?.[item.id]))
    && Array.isArray(s.by_day) && s.by_day.every(item => typeof item?.day === 'string' && count(item.count))
    && Array.isArray(s.recent) && s.recent.every(item => typeof item?.user_id === 'string' && typeof item.created_at === 'string');
}

export async function fetchAdminFeedback(): Promise<AdminFeedbackSummary> {
  const response = await apiFetch('/admin/feedback');
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response, 'Feedback summary unavailable.'));
  const data: unknown = await response.json();
  if (!isAdminFeedbackSummary(data)) throw new ApiError(response.status, 'Feedback summary was incomplete.');
  return data;
}
