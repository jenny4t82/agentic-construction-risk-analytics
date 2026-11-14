import { useCallback, useState } from 'react';
import { isAppSection, type AppSection } from '../types/navigation';

export interface UserPreferences {
  version: 1;
  sidebarCollapsed: boolean;
  defaultLandingPage: AppSection;
}

export const defaultUserPreferences: UserPreferences = {
  version: 1,
  sidebarCollapsed: false,
  defaultLandingPage: 'overview',
};

function storageKey(userId: string): string {
  return `safesite.user-preferences.v1.${encodeURIComponent(userId)}`;
}

function readPreferences(userId: string): { preferences: UserPreferences; available: boolean } {
  try {
    const raw = window.localStorage.getItem(storageKey(userId));
    if (!raw) return { preferences: defaultUserPreferences, available: true };
    const value: unknown = JSON.parse(raw);
    if (!value || typeof value !== 'object') return { preferences: defaultUserPreferences, available: true };
    const record = value as Record<string, unknown>;
    if (record.version !== 1) return { preferences: defaultUserPreferences, available: true };
    return {
      preferences: {
        version: 1,
        sidebarCollapsed: typeof record.sidebarCollapsed === 'boolean' ? record.sidebarCollapsed : false,
        defaultLandingPage: isAppSection(record.defaultLandingPage) ? record.defaultLandingPage : 'overview',
      },
      available: true,
    };
  } catch {
    return { preferences: defaultUserPreferences, available: false };
  }
}

function writePreferences(userId: string, preferences: UserPreferences): boolean {
  try {
    window.localStorage.setItem(storageKey(userId), JSON.stringify(preferences));
    return true;
  } catch {
    return false;
  }
}

export function loadUserPreferences(userId: string): { preferences: UserPreferences; available: boolean } {
  if (typeof window === 'undefined' || !userId) return { preferences: defaultUserPreferences, available: false };
  return readPreferences(userId);
}

export function useUserPreferences(userId: string) {
  const [preferences, setPreferences] = useState(() => loadUserPreferences(userId).preferences);
  const [storageAvailable, setStorageAvailable] = useState(() => loadUserPreferences(userId).available);

  const update = useCallback((next: UserPreferences) => {
    setPreferences(next);
    setStorageAvailable(writePreferences(userId, next));
  }, [userId]);

  const setSidebarCollapsed = useCallback((sidebarCollapsed: boolean) => {
    update({ ...preferences, sidebarCollapsed });
  }, [preferences, update]);

  const setDefaultLandingPage = useCallback((defaultLandingPage: AppSection) => {
    update({ ...preferences, defaultLandingPage });
  }, [preferences, update]);

  const reset = useCallback(() => update(defaultUserPreferences), [update]);

  return { preferences, storageAvailable, setSidebarCollapsed, setDefaultLandingPage, reset };
}
