export type AppSection = 'overview' | 'incidents' | 'alerts' | 'zones' | 'recurrence' | 'analysis' | 'reports';
export type AppPage = AppSection | 'profile' | 'settings';

export const appSectionOptions: { id: AppSection; label: string }[] = [
  { id: 'overview', label: 'Overview' },
  { id: 'analysis', label: 'AI Safety Analysis' },
  { id: 'incidents', label: 'Safety Incidents' },
  { id: 'alerts', label: 'Safety Cases / Alert Register' },
  { id: 'zones', label: 'Zone Analytics' },
  { id: 'recurrence', label: 'Recurrence Analytics' },
  { id: 'reports', label: 'Safety Reports' },
];

export function isAppSection(value: unknown): value is AppSection {
  return typeof value === 'string' && appSectionOptions.some((option) => option.id === value);
}

export function isAppPage(value: unknown): value is AppPage {
  return isAppSection(value) || value === 'profile' || value === 'settings';
}

export function appPageLabel(page: AppPage): string {
  if (page === 'profile') return 'Profile';
  if (page === 'settings') return 'Settings';
  return appSectionOptions.find((option) => option.id === page)?.label ?? 'Overview';
}
