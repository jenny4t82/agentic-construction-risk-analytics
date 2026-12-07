export type EvidenceVariant = 'original' | 'annotated';
export type EvidenceFailure = { state: 'authentication_required' | 'access_denied' | 'unavailable'; status?: number };

export function evidenceFailure(reason: unknown): EvidenceFailure {
  // The image client throws ApiError with the actual HTTP response status.
  const status = reason instanceof Error && 'status' in reason && typeof reason.status === 'number' ? reason.status : undefined;
  return { state: status === 401 ? 'authentication_required' : status === 403 ? 'access_denied' : 'unavailable', status };
}

export function captureAvailability(value: unknown): string {
  return value === true ? 'Captured as available' : value === false ? 'Not captured as available' : 'Capture status unknown';
}

export function evidenceStatusLabel(state: EvidenceFailure['state'] | 'loading' | 'decoding' | 'available'): string {
  return state === 'authentication_required' ? 'Authentication required or session expired (401)'
    : state === 'access_denied' ? 'Access denied (403)'
      : state === 'available' ? 'Available now'
        : state === 'loading' ? 'Loading current image...'
          : state === 'decoding' ? 'Checking image rendering...'
            : 'Image unavailable now; the cause may be unknown.';
}

/** One authenticated evidence request lifetime; disposal rejects all late deliveries. */
export function loadEvidenceSession(
  observationId: string,
  fetchImage: (id: string, variant: EvidenceVariant, signal?: AbortSignal) => Promise<string>,
  deliver: (variant: 'original' | 'annotated', url: string) => void,
  complete: () => void,
  revoke: (url: string) => void,
  failed?: (variant: EvidenceVariant, outcome: EvidenceFailure) => void,
) {
  let active = true;
  const controller = new AbortController();
  const urls = new Set<string>();
  const load = async (variant: 'original' | 'annotated') => {
    try {
      const url = await fetchImage(observationId, variant, controller.signal);
      if (!active) { revoke(url); return; }
      urls.add(url);
      deliver(variant, url);
    } catch (reason) {
      if (active) failed?.(variant, evidenceFailure(reason));
    }
  };
  void Promise.allSettled([load('original'), load('annotated')]).then(() => {
    if (active) complete();
  });
  return () => { active = false; controller.abort(); urls.forEach(revoke); urls.clear(); };
}
