import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { useModalFocus } from '../utils/useModalFocus';
import { BrandLockup } from "./BrandLockup";
import { Bell, ChevronLeft, FileText, LayoutDashboard, LogOut, Menu, ShieldAlert, Sparkles, MapPinned, Repeat2, X, UserRound, Settings, ClipboardCheck, GitBranch, Gauge } from 'lucide-react';
import type { AuthUser } from '../types';
import { appPageLabel, type AppPage } from '../types/navigation';
import { pageFeedbackTarget, showsFeedbackControl } from '../api/feedback';
import { FeedbackControl } from './FeedbackControl';
import '../styles/ledger.css';
import '../styles/ledgerShell.css';
export type { AppSection } from '../types/navigation';
interface AppShellProps { activeSection: AppPage; onNavigate: (section: AppPage) => void; user: AuthUser; isSidebarCollapsed: boolean; onSidebarCollapsedChange: (collapsed: boolean) => void; onLogout: () => void; children: ReactNode }
const groups = [
  { title: 'Overview', items: [{ id: 'overview', label: 'Overview', icon: LayoutDashboard }] },
  { title: 'Safety & Site Risk', items: [{ id: 'analysis', label: 'Safety Agent', icon: Sparkles }, { id: 'incidents', label: 'Observations', icon: ShieldAlert }, { id: 'alerts', label: 'Cases and alerts', icon: Bell }, { id: 'zones', label: 'Work areas', icon: MapPinned }, { id: 'recurrence', label: 'Recurrence', icon: Repeat2 }] },
  { title: 'Compliance', items: [{ id: 'compliance', label: 'Compliance', icon: ClipboardCheck }] },
  { title: 'Insurance', items: [{ id: 'incident-review', label: 'Insurance', icon: GitBranch }] },
  { title: 'Reporting', items: [{ id: 'reports', label: 'Reporting', icon: FileText }] },
  { title: 'Account', items: [{ id: 'profile', label: 'Profile', icon: UserRound }, { id: 'settings', label: 'Settings', icon: Settings }] },
] as const;
// Shown only to the admin role. Backend endpoints enforce access independently.
const adminGroup = { title: 'Administration', items: [{ id: 'admin', label: 'Admin overview', icon: Gauge }] } as const;
export function AppShell({ activeSection, onNavigate, user, isSidebarCollapsed, onSidebarCollapsedChange, onLogout, children }: AppShellProps) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [desktop, setDesktop] = useState(() => window.matchMedia('(min-width: 1024px)').matches);
  const sidebarRef = useRef<HTMLElement>(null);
  const closeSidebar = useCallback(() => setSidebarOpen(false), []);
  useModalFocus(sidebarOpen && !desktop, sidebarRef, closeSidebar);
  useEffect(() => { const media = window.matchMedia('(min-width: 1024px)'); const changed = () => { setDesktop(media.matches); setSidebarOpen(false); }; media.addEventListener('change', changed); return () => media.removeEventListener('change', changed); }, []);
  const role = user.role === 'safety_officer' ? 'Safety Officer' : user.role === 'admin' ? 'Administrator' : 'User';
  const restricted = (id: string) => user.role === 'user' && (id === 'compliance' || id === 'incident-review');
  return <div className={`ledger-shell ${activeSection === 'overview' ? 'is-overview' : ''} ${isSidebarCollapsed ? 'is-collapsed' : ''}`}>
    {sidebarOpen && <button type="button" className="ledger-shell-backdrop" data-modal-backdrop tabIndex={-1} aria-label="Close navigation" onClick={closeSidebar} />}
    <aside ref={sidebarRef} id="workspace-navigation" inert={!desktop && !sidebarOpen} role={!desktop && sidebarOpen ? 'dialog' : undefined} aria-modal={!desktop && sidebarOpen ? true : undefined} aria-label="Workspace navigation" tabIndex={-1} className={`ledger ledger-sidebar ${sidebarOpen ? 'is-open' : ''}`}>
      <div className="ledger-brand"><button type="button" className="ledger-brand-link" onClick={() => { onNavigate('overview'); closeSidebar(); }} aria-label="SafeSite Overview"><BrandLockup compact iconOnly={isSidebarCollapsed && desktop} /></button><button type="button" className="ledger-mobile-only" aria-label="Close menu" onClick={closeSidebar}><X size={20} aria-hidden="true" /></button></div>
      <div className="ledger-sidebar-scroll">{(user.role === 'admin' ? [...groups, adminGroup] : groups).map(group => <section key={group.title}><h2 className="ledger-nav-group ledger-nav-text">{group.title}</h2><nav aria-label={group.title}>{group.items.map(({ id, label, icon: Icon }) => <button key={id} type="button" className="ledger-nav-item" title={restricted(id) ? `${label} — Officer / Admin access required` : label} aria-label={label} aria-current={activeSection === id ? 'page' : undefined} onClick={() => { onNavigate(id); closeSidebar(); }}><Icon size={19} aria-hidden="true" /><span className="ledger-nav-text">{label}{restricted(id) && <small>Restricted</small>}</span></button>)}</nav></section>)}</div>
    </aside>
    <div className="ledger-shell-body"><header className="ledger ledger-topbar"><div><button type="button" className="ledger-mobile-only" aria-label="Open navigation" aria-expanded={sidebarOpen} aria-controls="workspace-navigation" onClick={() => setSidebarOpen(true)}><Menu size={20} aria-hidden="true" /></button><button type="button" className="ledger-desktop-only" aria-label={isSidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'} aria-expanded={!isSidebarCollapsed} onClick={() => onSidebarCollapsedChange(!isSidebarCollapsed)}>{isSidebarCollapsed ? <Menu size={20} aria-hidden="true" /> : <ChevronLeft size={20} aria-hidden="true" />}</button><div><p className="ledger-kicker">SafeSite workspace</p><h1>{appPageLabel(activeSection)}</h1></div></div><div>{showsFeedbackControl(user.role) && <FeedbackControl key={activeSection} target={pageFeedbackTarget(activeSection)} />}<div className="ledger-account"><strong title={user.email}>{user.email}</strong><span>{role}</span></div><button type="button" onClick={onLogout} aria-label="Sign out" title="Sign out"><LogOut size={18} aria-hidden="true" /></button></div></header>
      <main className="max-w-[1500px] w-full mx-auto p-5 sm:p-8 flex-1">{children}</main>
    </div>
  </div>;
}
