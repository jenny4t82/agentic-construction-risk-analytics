import type { AuthUser } from '../types';

function roleLabel(role: AuthUser['role']): string {
  return role === 'safety_officer' ? 'Safety Officer' : role === 'admin' ? 'Administrator' : 'User';
}

export function ProfilePage({ user }: { user: AuthUser | null }) {
  if (!user) return <section role="status" className="panel p-6"><h2 className="panel-heading">Profile unavailable</h2><p className="mt-2 text-sm text-slate-600">SafeSite could not load the authenticated account information.</p></section>;

  return <div className="mx-auto max-w-3xl space-y-6">
    <header><p className="page-kicker text-teal-700">Account</p><h2 className="page-title text-slate-900">Profile</h2><p className="page-description text-slate-600">Your account information from the authenticated SafeSite session.</p></header>
    <section className="panel p-6 sm:p-8" aria-labelledby="profile-details-heading">
      <h3 id="profile-details-heading" className="panel-heading">Account details</h3>
      <dl className="mt-5 divide-y divide-slate-100">
        <div className="grid gap-1 py-4 sm:grid-cols-[12rem_1fr] sm:gap-4"><dt className="text-sm font-semibold text-slate-500">Email</dt><dd className="break-all text-sm font-medium text-slate-900">{user.email}</dd></div>
        <div className="grid gap-1 py-4 sm:grid-cols-[12rem_1fr] sm:gap-4"><dt className="text-sm font-semibold text-slate-500">Role</dt><dd><span className="inline-flex rounded-full bg-teal-50 px-3 py-1 text-sm font-semibold text-teal-800">{roleLabel(user.role)}</span></dd></div>
        <div className="grid gap-1 py-4 sm:grid-cols-[12rem_1fr] sm:gap-4"><dt className="text-sm font-semibold text-slate-500">Account identifier</dt><dd className="break-all font-mono text-xs text-slate-700">{user.user_id}</dd></div>
      </dl>
      <p className="mt-4 border-t border-slate-100 pt-4 text-sm leading-6 text-slate-600">Your role determines which review actions are available. Permissions are checked by SafeSite services; this page does not change account access or credentials.</p>
    </section>
  </div>;
}
