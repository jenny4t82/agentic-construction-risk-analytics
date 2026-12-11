import { apiFetch, ApiError } from './client';

/** The three stored roles, exactly as the API returns them. Used to validate responses. */
export const userRoles = [
  { id: 'user', label: 'User' },
  { id: 'safety_officer', label: 'Safety Officer' },
  { id: 'admin', label: 'Admin' },
] as const;
export type UserRole = typeof userRoles[number]['id'];

/** Safe account fields only: the API never sends password hashes or tokens. */
export interface AdminUserRow { user_id: string; email: string; role: UserRole; is_active: boolean; created_at: string | null }
export interface AdminUsersSummary {
  total: number;
  active: number;
  inactive: number;
  by_role: Record<UserRole, number>;
  users: AdminUserRow[];
}

/**
 * Display grouping for the Users tab only: stored roles user and safety_officer are shown together
 * as "Safety Officer". Stored roles and permissions are unchanged.
 */
export function roleDisplayLabel(role: string): string {
  if (role === 'user' || role === 'safety_officer') return 'Safety Officer';
  if (role === 'admin') return 'Admin';
  return 'Unknown role';
}

const count = (value: unknown): value is number => typeof value === 'number' && Number.isSafeInteger(value) && value >= 0;

/**
 * Group counts from the API's by_role. A group is null ("Not available", never 0)
 * unless every role it combines has a valid count.
 */
export function userGroupCounts(byRole: Partial<Record<UserRole, unknown>> | null | undefined): { safetyOfficers: number | null; admin: number | null } {
  const user = byRole?.user;
  const officer = byRole?.safety_officer;
  const admin = byRole?.admin;
  return {
    safetyOfficers: count(user) && count(officer) ? user + officer : null,
    admin: count(admin) ? admin : null,
  };
}

const isRole = (value: unknown): value is UserRole => userRoles.some(item => item.id === value);

/** Rejects malformed summaries so the page shows "Not available" rather than invented numbers. */
export function isAdminUsersSummary(value: unknown): value is AdminUsersSummary {
  if (!value || typeof value !== 'object') return false;
  const s = value as AdminUsersSummary;
  return count(s.total) && count(s.active) && count(s.inactive) && s.active + s.inactive === s.total
    && userRoles.every(item => count(s.by_role?.[item.id]))
    && userRoles.reduce((sum, item) => sum + s.by_role[item.id], 0) === s.total
    && Array.isArray(s.users) && s.users.every(row => typeof row?.user_id === 'string' && typeof row.email === 'string'
      && isRole(row.role) && typeof row.is_active === 'boolean' && (row.created_at === null || typeof row.created_at === 'string'));
}

async function errorMessage(response: Response, fallback: string) {
  try {
    const body = await response.json() as { detail?: unknown };
    return typeof body.detail === 'string' ? body.detail : fallback;
  } catch { return fallback; }
}

export async function fetchAdminUsers(): Promise<AdminUsersSummary> {
  const response = await apiFetch('/admin/users');
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response, 'User list unavailable.'));
  const data: unknown = await response.json();
  if (!isAdminUsersSummary(data)) throw new ApiError(response.status, 'User list was incomplete.');
  return data;
}

/** Case-insensitive email match; a blank search keeps every row. */
export function filterUsersByEmail(users: AdminUserRow[], search: string): AdminUserRow[] {
  const term = search.trim().toLowerCase();
  return term ? users.filter(row => row.email.toLowerCase().includes(term)) : users;
}

/** Registered date as YYYY-MM-DD (UTC); a missing or unreadable date reads "Not available". */
export function registeredDate(value: string | null): string {
  if (!value) return 'Not available';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Not available' : date.toISOString().slice(0, 10);
}
