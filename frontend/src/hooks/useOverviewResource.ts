import { useEffect, useState } from 'react';
import { requestFailure } from '../utils/overview';
export interface OverviewResource<T> { data: T | null; loading: boolean; error: string | null; updatedAt: string | null }
/** Each section owns its lifecycle; stale/aborted responses never commit. */
export function useOverviewResource<T>(key: string, loader: (signal: AbortSignal) => Promise<T>) {
  const [revision, setRevision] = useState(0);
  const requestKey = `${key}:${revision}`;
  const [state, setState] = useState<OverviewResource<T> & { key: string }>({ key: '', data: null, loading: true, error: null, updatedAt: null });
  useEffect(() => {
    let active = true; const controller = new AbortController();
    void loader(controller.signal).then(data => { if (active) setState({ key: requestKey, data, loading: false, error: null, updatedAt: new Date().toISOString() }); })
      .catch(error => { if (active) setState({ key: requestKey, data: null, loading: false, error: requestFailure(error), updatedAt: null }); });
    return () => { active = false; controller.abort(); };
  }, [loader, requestKey]);
  return { ...(state.key === requestKey ? state : { data: null, loading: true, error: null, updatedAt: null }), retry: () => setRevision(n => n + 1) };
}
