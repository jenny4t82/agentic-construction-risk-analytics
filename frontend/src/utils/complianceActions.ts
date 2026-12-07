/** Retain a pending action's key until its full acknowledgement/reload succeeds. */
export class PendingComplianceActions {
  private running = false;
  private pending = new Map<string, { fingerprint: string; key: string }>();
  private storage?: Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;
  constructor(storage?: Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>) { this.storage = storage; }

  get busy() { return this.running; }

  cancel(scope: string) {
    this.pending.delete(scope);
    try { this.storage?.removeItem(`safesite.compliance.pending:${scope}`); } catch { /* Memory fallback. */ }
  }

  async run<T>(scope: string, payload: unknown, submit: (key: string) => Promise<T>): Promise<T> {
    if (this.running) throw new Error('A compliance action is already in progress.');
    this.running = true;
    try {
      const bytes = new TextEncoder().encode(JSON.stringify(payload));
      const digest = await crypto.subtle.digest('SHA-256', bytes);
      const fingerprint = Array.from(new Uint8Array(digest), n => n.toString(16).padStart(2, '0')).join('');
      let pending = this.pending.get(scope);
      if (!pending) {
        try { pending = JSON.parse(this.storage?.getItem(`safesite.compliance.pending:${scope}`) ?? 'null') ?? undefined; } catch { /* Ignore unavailable or malformed storage. */ }
      }
      if (!pending || pending.fingerprint !== fingerprint || typeof pending.key !== 'string' || !/^compliance:[a-f0-9-]{36}$/.test(pending.key)) {
        pending = { fingerprint, key: `compliance:${crypto.randomUUID()}` };
      }
      this.pending.set(scope, pending);
      // Store hashes and request keys only, never notes or evidence contents.
      try { this.storage?.setItem(`safesite.compliance.pending:${scope}`, JSON.stringify(pending)); } catch { /* Memory fallback. */ }
      const result = await submit(pending.key);
      this.cancel(scope);
      return result;
    } finally { this.running = false; }
  }
}

export const complianceDraftKey = (observationId: string, resultId: number | undefined, checkId: string) =>
  JSON.stringify([observationId, resultId ?? null, checkId]);
