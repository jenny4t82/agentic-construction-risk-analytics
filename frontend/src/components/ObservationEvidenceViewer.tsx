import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useModalFocus } from '../utils/useModalFocus';
import { CameraOff, Maximize2, X } from 'lucide-react';
import { fetchObservationImage } from '../api/client';
import { captureAvailability, evidenceStatusLabel, loadEvidenceSession } from '../utils/evidenceSession';
import type { EvidenceFailure, EvidenceVariant } from '../utils/evidenceSession';

interface Props {
  observationId: string;
  capturedAvailability?: { original?: boolean; annotated?: boolean };
}

export function ObservationEvidenceViewer({ observationId, capturedAvailability }: Props) {
  if (!observationId) return <p className="text-sm text-slate-600">No linked evidence: this record has no linked observation.</p>;
  return <ObservationEvidenceSession key={observationId} observationId={observationId} capturedAvailability={capturedAvailability} />;
}

function ObservationEvidenceSession({ observationId, capturedAvailability }: Props) {
  const [images, setImages] = useState<{ original?: string; annotated?: string }>({});
  const [states, setStates] = useState<Record<EvidenceVariant, EvidenceFailure['state'] | 'loading' | 'decoding' | 'available'>>({ original: 'loading', annotated: 'loading' });
  const liveImages = useRef<Partial<Record<EvidenceVariant, string>>>({});
  const [modalImage, setModalImage] = useState<{ url: string; title: string } | null>(null);
  const modalRef = useRef<HTMLDivElement>(null);
  const closeModal = useCallback(() => setModalImage(null), []);
  useModalFocus(!!modalImage, modalRef, closeModal);
  const markUnavailable = (variant: 'original' | 'annotated') => {
    const failedUrl = images[variant];
    if (!failedUrl || liveImages.current[variant] !== failedUrl) return;
    setStates(current => ({ ...current, [variant]: 'unavailable' }));
    setImages((current) => {
      const remaining = { ...current };
      delete remaining[variant];
      return remaining;
    });
    if (modalImage?.url === failedUrl) setModalImage(null);
  };

  useEffect(() => {
    const dispose = loadEvidenceSession(observationId, fetchObservationImage,
      (variant, url) => {
        liveImages.current[variant] = url;
        setImages(prev => ({ ...prev, [variant]: url }));
        setStates(current => ({ ...current, [variant]: 'decoding' }));
      },
      () => {}, url => URL.revokeObjectURL(url),
      (variant, failure) => setStates(current => ({ ...current, [variant]: failure.state })));
    return () => { liveImages.current = {}; dispose(); };
  }, [observationId]);

  const markRendered = (variant: EvidenceVariant, image: HTMLImageElement) => {
    if (liveImages.current[variant] !== image.src) return;
    if (!image.naturalWidth || !image.naturalHeight) { markUnavailable(variant); return; }
    setStates(current => ({ ...current, [variant]: 'available' }));
  };

  const status = (variant: EvidenceVariant) => <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600" role="status">
    <strong>{variant === 'original' ? 'Original image' : 'Annotated image'}</strong>
    <p>At capture: {captureAvailability(capturedAvailability?.[variant])}</p>
    <p>Current retrieval: {evidenceStatusLabel(states[variant])}</p>
    {states[variant] === 'unavailable' && <CameraOff size={18} aria-hidden="true" />}
  </div>;

  return (
    <div>
      <h5 className="font-bold text-slate-700 mb-2.5 uppercase tracking-wider text-[11px] flex items-center justify-between">
        <span>Image Evidence & Detections</span>
        <span className="text-slate-400 font-normal lowercase">Authenticated evidence</span>
      </h5>

      <p className="mb-3 text-xs text-slate-500">Capture status is historical metadata, not an image archive. Current images use shared authenticated observation access.</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="space-y-2">{status('original')}
          {images.original && (
            <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-2xs group flex flex-col">
              <div className="px-3 py-2 bg-slate-50 border-b border-slate-100 flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-700">Original Upload</span>
                <button
                  type="button"
                  disabled={states.original !== 'available'}
                  onClick={() => setModalImage({ url: images.original!, title: `Original Image · Observation ${observationId}` })}
                  className="p-1 rounded text-slate-400 hover:text-slate-700 hover:bg-slate-200/50 transition-colors"
                  title="Enlarge original image"
                  aria-label="Enlarge original image"
                >
                  <Maximize2 size={13} />
                </button>
              </div>
              <button type="button" disabled={states.original !== 'available'} aria-label="Preview original image" onClick={() => setModalImage({ url: images.original!, title: `Original Image · Observation ${observationId}` })} className="bg-slate-950 p-1 flex items-center justify-center min-h-[180px] max-h-[280px]">
                <img
                  src={images.original}
                  alt={`Original upload for observation ${observationId}`}
                  className="max-h-[260px] w-auto max-w-full object-contain cursor-zoom-in"
                  onLoad={event => markRendered('original', event.currentTarget)}
                  onError={() => markUnavailable('original')}
                  loading="lazy"
                />
              </button>
            </div>
          )}
          </div><div className="space-y-2">{status('annotated')}
          {images.annotated && (
            <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-2xs group flex flex-col">
              <div className="px-3 py-2 bg-slate-50 border-b border-slate-100 flex items-center justify-between">
                <span className="text-xs font-semibold text-teal-800 flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-teal-500 animate-pulse" />
                  <span>Detection Overlay</span>
                </span>
                <button
                  type="button"
                  disabled={states.annotated !== 'available'}
                  onClick={() => setModalImage({ url: images.annotated!, title: `Detection Overlay · Observation ${observationId}` })}
                  className="p-1 rounded text-slate-400 hover:text-slate-700 hover:bg-slate-200/50 transition-colors"
                  title="Enlarge detection overlay"
                  aria-label="Enlarge detection overlay"
                >
                  <Maximize2 size={13} />
                </button>
              </div>
              <button type="button" disabled={states.annotated !== 'available'} aria-label="Preview detection overlay" onClick={() => setModalImage({ url: images.annotated!, title: `Detection Overlay · Observation ${observationId}` })} className="bg-slate-950 p-1 flex items-center justify-center min-h-[180px] max-h-[280px]">
                <img
                  src={images.annotated}
                  alt={`Detection overlay for observation ${observationId}`}
                  className="max-h-[260px] w-auto max-w-full object-contain cursor-zoom-in"
                  onLoad={event => markRendered('annotated', event.currentTarget)}
                  onError={() => markUnavailable('annotated')}
                  loading="lazy"
                />
              </button>
            </div>
          )}
          </div>
        </div>

      {/* Full-view Modal */}
      {modalImage && createPortal(
        <div
          ref={modalRef}
          tabIndex={-1}
          role="dialog"
          aria-modal="true"
          aria-label={modalImage.title}
          className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-xs flex items-center justify-center p-4"
          onClick={() => setModalImage(null)}
        >
          <div
            className="relative bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden max-w-5xl max-h-[90vh] flex flex-col"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="px-4 py-3 bg-slate-800/90 border-b border-slate-700/80 flex items-center justify-between text-white">
              <span className="text-xs font-semibold">{modalImage.title}</span>
              <button
                type="button"
                onClick={() => setModalImage(null)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-700 transition-colors"
                aria-label="Close modal"
              >
                <X size={18} />
              </button>
            </div>
            <div className="p-2 flex items-center justify-center overflow-auto max-h-[calc(90vh-60px)]">
              <img
                src={modalImage.url}
                alt={modalImage.title}
                className="max-h-[80vh] max-w-full object-contain"
                onError={() => markUnavailable(modalImage.url === images.original ? 'original' : 'annotated')}
              />
            </div>
          </div>
        </div>, document.body
      )}
    </div>
  );
}
