import { useEffect, useId, useState } from 'react';
import { fetchAdminUsers, filterUsersByEmail, registeredDate, roleDisplayLabel, userGroupCounts, type AdminUsersSummary } from '../api/adminUsers';
import { DataTable } from './ledger';

export type UsersLoad = { state: 'loading' } | { state: 'error'; message: string } | { state: 'ready'; data: AdminUsersSummary };

const columns = [
  { key: 'email', label: 'Email' },
  { key: 'role', label: 'Role' },
  { key: 'registered', label: 'Registered' },
  { key: 'status', label: 'Status' },
];

/** Loads the admin-only, read-only account list. A failure reads "Not available", never zero. */
export function AdminUsersPanel() {
  const [load, setLoad] = useState<UsersLoad>({ state: 'loading' });
  useEffect(() => {
    let active = true;
    fetchAdminUsers()
      .then(data => { if (active) setLoad({ state: 'ready', data }); })
      .catch(reason => { if (active) setLoad({ state: 'error', message: reason instanceof Error ? reason.message : 'User list unavailable.' }); });
    return () => { active = false; };
  }, []);
  return <AdminUsersView load={load} />;
}

export function AdminUsersView({ load, initialSearch = '' }: { load: UsersLoad; initialSearch?: string }) {
  const [search, setSearch] = useState(initialSearch);
  const searchId = useId();
  const data = load.state === 'ready' ? load.data : null;
  const groups = userGroupCounts(data?.by_role);
  const total = data && Number.isSafeInteger(data.total) && data.total >= 0 ? data.total : null;
  const tileValue = (value: number | null) => load.state === 'loading' ? 'Loading...' : value === null ? 'Not available' : String(value);
  const tiles = [
    { key: 'total', label: 'Total users', value: total, counts: data ? `${data.active} active, ${data.inactive} deactivated` : '' },
    { key: 'safety-officers', label: 'Safety officers', value: groups.safetyOfficers, counts: 'All accounts that are not Admin' },
    { key: 'admin', label: 'Admin', value: groups.admin, counts: 'Accounts with the Admin role' },
  ];
  const rows = data ? filterUsersByEmail(data.users, search) : [];

  return <section className="adm-users space-y-4" aria-labelledby="adm-users-title" aria-busy={load.state === 'loading'}>
    <header>
      <h3 id="adm-users-title" className="adm-section-title">Users</h3>
      <p className="adm-note">{load.state === 'error' ? `User list not available, so nothing is shown here (not 0). ${load.message}`
        : load.state === 'loading' ? 'Loading users...' : 'Every account that can sign in, or could before it was deactivated. Read-only.'}</p>
    </header>
    <dl className="adm-tiles">{tiles.map(tile => <div key={tile.key} className="adm-tile">
      <dt>{tile.label}</dt>
      <dd className={load.state !== 'loading' && tile.value === null ? 'adm-value is-missing' : 'adm-value'}>{tileValue(tile.value)}</dd>
      {data && tile.counts && <dd className="adm-counts">{tile.counts}</dd>}
    </div>)}</dl>
    {data && <>
      <label htmlFor={searchId} className="ledger-filter-label adm-users-search">Search by email
        <input id={searchId} type="search" value={search} onChange={event => setSearch(event.target.value)} autoComplete="off" placeholder="name@example.com" />
      </label>
      {data.total === 0 ? <p role="status" className="panel p-5">No user accounts yet. This is a recorded count, not missing data.</p>
        : rows.length === 0 ? <p role="status" className="panel p-5">No accounts match "{search.trim()}".</p>
        : <div className="ledger">
          <DataTable caption={`User accounts (${rows.length} of ${data.total})`} columns={columns} rows={rows.map(row => ({
            key: row.user_id,
            cells: { email: row.email, role: roleDisplayLabel(row.role), registered: registeredDate(row.created_at), status: row.is_active ? 'Active' : 'Deactivated' },
          }))} />
        </div>}
    </>}
  </section>;
}
