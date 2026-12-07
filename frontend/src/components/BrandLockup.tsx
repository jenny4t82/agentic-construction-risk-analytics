/** Crane and building mark shared by navigation and sign-in. */
export function BrandMark() {
  return <svg viewBox="0 0 48 48" fill="none" aria-hidden="true" focusable="false"><g stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><path d="M7 40h34M14 40V10l5-5 5 5v30M7 13h34L19 5M14 20l10 7-10 7M24 13l-10 7M36 13v10m-3 0q0 6 5 3"/><path d="M29 40V30h11v10M30 34h3m4 0h2"/></g></svg>;
}
export function BrandLockup({ compact = false, iconOnly = false }: { compact?: boolean; iconOnly?: boolean }) {
  return <div className={"safesite-brand flex items-center gap-3 " + (compact ? "text-base" : "text-xl")}><span className="safesite-brand-mark"><BrandMark /></span>{!iconOnly && <span><span className="block font-bold tracking-tight leading-tight">SafeSite</span><span className="block text-[11px] tracking-wide opacity-80">Risk Intelligence</span></span>}</div>;
}