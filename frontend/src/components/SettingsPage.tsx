import { appSectionOptions } from '../types/navigation';
import type { AppSection } from '../types/navigation';
import type { UserPreferences } from '../hooks/useUserPreferences';

interface SettingsPageProps {
  preferences: UserPreferences;
  storageAvailable: boolean;
  onSidebarCollapsedChange: (collapsed: boolean) => void;
  onDefaultLandingPageChange: (page: AppSection) => void;
  onReset: () => void;
}

export function SettingsPage({ preferences, storageAvailable, onSidebarCollapsedChange, onDefaultLandingPageChange, onReset }: SettingsPageProps) {
  return <div className="mx-auto max-w-3xl space-y-6">
    <header><p className="page-kicker text-teal-700">Workspace</p><h2 className="page-title text-slate-900">Settings</h2><p className="page-description text-slate-600">Choose how SafeSite opens and how the workspace navigation appears.</p></header>
    <p className="rounded-xl border border-teal-100 bg-teal-50 p-4 text-sm leading-6 text-teal-900">These preferences are stored in this browser for the signed-in account. They are not synchronized across devices and do not change account permissions or safety records.</p>
    {!storageAvailable && <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">Browser storage is unavailable. Changes apply for this session but may not persist after you leave.</p>}
    <section className="panel p-6 sm:p-8" aria-labelledby="navigation-settings-heading">
      <h3 id="navigation-settings-heading" className="panel-heading">Navigation</h3>
      <div className="mt-5 space-y-6">
        <div>
          <label htmlFor="default-landing-page" className="block text-sm font-semibold text-slate-800">Default landing page</label>
          <p id="default-landing-help" className="mt-1 text-sm leading-5 text-slate-600">Used when SafeSite opens without an explicit page in the address. A direct link always takes priority.</p>
          <select id="default-landing-page" aria-describedby="default-landing-help" value={preferences.defaultLandingPage} onChange={(event) => onDefaultLandingPageChange(event.target.value as AppSection)} className="mt-3 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:outline-hidden focus:ring-2 focus:ring-teal-600 sm:max-w-md">
            {appSectionOptions.map((option) => <option key={option.id} value={option.id}>{option.label}</option>)}
          </select>
        </div>
        <div className="border-t border-slate-100 pt-5">
          <label className="flex cursor-pointer items-start gap-3">
            <input type="checkbox" checked={preferences.sidebarCollapsed} onChange={(event) => onSidebarCollapsedChange(event.target.checked)} className="mt-1 h-4 w-4 rounded border-slate-300 text-teal-700 focus:ring-teal-600" />
            <span><span className="block text-sm font-semibold text-slate-800">Keep the desktop sidebar collapsed</span><span className="mt-1 block text-sm leading-5 text-slate-600">The mobile navigation continues to open and close normally; its temporary open state is never saved.</span></span>
          </label>
        </div>
      </div>
      <div className="mt-6 flex flex-wrap items-center gap-4 border-t border-slate-100 pt-5">
        <button type="button" onClick={onReset} className="min-h-10 rounded-lg border border-slate-300 px-4 text-sm font-semibold text-slate-700 hover:bg-slate-50 focus:outline-hidden focus:ring-2 focus:ring-teal-600">Reset preferences</button>
        <span role="status" aria-live="polite" className="text-sm text-slate-600">{storageAvailable ? 'Preference saved in this browser.' : 'Preference updated for this session.'}</span>
      </div>
    </section>
  </div>;
}
