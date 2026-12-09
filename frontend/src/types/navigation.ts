export type AppSection = 'overview' | 'incidents' | 'alerts' | 'zones' | 'recurrence' | 'analysis' | 'reports' | 'compliance' | 'incident-review';
export type AppPage = AppSection | 'profile' | 'settings' | 'admin';

export const appSectionOptions: { id: AppSection; label: string }[] = [
  { id: 'overview', label: 'Dashboard' },
  { id: 'analysis', label: 'AI Safety Analysis' },
  { id: 'incidents', label: 'Safety Observations' },
  { id: 'alerts', label: 'Safety Cases / Alert Register' },
  { id: 'zones', label: 'Zone Analytics' },
  { id: 'recurrence', label: 'Recurrence Analytics' },
  { id: 'reports', label: 'Safety Reports' },
  { id: 'compliance', label: 'Compliance Dashboard' },
  { id: 'incident-review', label: 'Insurance Dashboard' },
];

export function isAppSection(value: unknown): value is AppSection {
  return typeof value === 'string' && appSectionOptions.some((option) => option.id === value);
}

export function isAppPage(value: unknown): value is AppPage {
  return isAppSection(value) || value === 'profile' || value === 'settings' || value === 'admin';
}

export function appPageLabel(page: AppPage): string {
  if (page === 'profile') return 'Profile';
  if (page === 'settings') return 'Settings';
  if (page === 'admin') return 'Admin overview';
  return appSectionOptions.find((option) => option.id === page)?.label ?? 'Overview';
}
