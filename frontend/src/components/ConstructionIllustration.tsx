/** Original local line-art family. Decorative: adjacent copy carries the meaning. */
export type ConstructionMotif = 'incidents' | 'assessment' | 'evidence' | 'unlinked' | 'finance' | 'report' | 'review';
export function ConstructionIllustration({ motif, className = '' }: { motif: ConstructionMotif; className?: string }) {
  return <svg className={`construction-illustration ${className}`} viewBox="0 0 180 128" fill="none" aria-hidden="true" focusable="false" style={{ color: 'var(--ss-jade)' }}>
    <ellipse cx="90" cy="113" rx="66" ry="6" fill="var(--ss-pale-sage)" />
    <g stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
      {motif === 'incidents' ? <><path d="M54 43q-4-6 2-10l57-4q8 0 9 8l5 64q0 7-8 8l-57 1q-8 0-8-8z" fill="var(--ss-ivory)"/><path d="M75 31v-5q0-5 5-5h18q5 0 5 5v5z" fill="var(--ss-sage-highlight)"/><path d="M42 80q1-29 31-30 31 1 32 30M37 82q0-4 5-4h64q5 0 5 5v5H37z" fill="var(--ss-sage-highlight)"/><path d="M67 52v19m13-19v19M75 95h30m-29 6h19"/></> : motif === 'evidence' ? <><path d="M34 35q0-6 7-6l94 2q7 0 7 7l-2 63q0 6-7 6l-96-2q-6 0-6-7z" fill="var(--ss-ivory)"/><path d="m40 88 26-23 18 14 17-20 28 31M107 45h.1"/><circle cx="108" cy="46" r="6"/><path d="M47 51q1-17 18-17 16 0 17 17M43 52h43v6H43z" fill="var(--ss-sage-highlight)"/></> : motif === 'unlinked' ? <><path d="M40 104V46h42v58m0-74h43v74M34 105h98M47 55h9m9 0h9m-27 15h9m9 0h9m-27 15h9m9 0h9m16-43h9m9 0h9m-27 16h9m9 0h9m-27 16h9m9 0h9"/><path d="M132 70q30 8 17 26" stroke="var(--ss-soft-teal)" strokeDasharray="3 6"/></> : <><path d="M62 24q0-5 6-5h44l21 21v65q0 5-6 5H66q-6 0-6-6z" fill="var(--ss-ivory)"/><path d="m112 19-1 22 22-1M76 55h39m-39 13h28m-28 13h34"/>{motif === 'finance' ? <><path d="M43 42v59l7-4 7 4 7-4 7 4V42z" fill="var(--ss-sage-highlight)"/><path d="M49 54h15m-15 12h10m-10 12h14"/><circle cx="120" cy="90" r="16" fill="var(--ss-sage-highlight)"/><path d="M115 88q0-4 5-4 5 0 5 4t-5 4q-5 0-5 4m5-16v20"/></> : motif === 'report' ? <><path d="M43 36h11m-16 10h16m-9 10h9M76 93h32"/><path d="m120 95 6 4 10-12" stroke="var(--ss-soft-teal)"/></> : <><path d="m43 62 24-8 24 8v19q-2 22-24 29-22-7-24-29z" fill="var(--ss-sage-highlight)"/>{motif === 'review' ? <path d="m56 81 8 9 15-19"/> : <path d="M67 70v14m0 10h.1"/>}</>}</>}
      <path d="m29 22 2-5m-9 12-5-1m128-9 3 4m7 4 5-2" stroke="var(--ss-soft-teal)"/>
    </g>
  </svg>;
}

export function ConstructionEmpty({ motif, title, children }: { motif: ConstructionMotif; title: string; children?: import('react').ReactNode }) {
  return <div className="insurance-empty" role="status"><ConstructionIllustration motif={motif}/><div><h4>{title}</h4>{children && <div>{children}</div>}</div></div>;
}
