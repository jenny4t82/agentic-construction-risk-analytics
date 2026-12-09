import { useId, useState } from 'react';
import { FEEDBACK_COMMENT_MAX, feedbackCategories, submitFeedback, targetLabel, type FeedbackCategory, type FeedbackTarget } from '../api/feedback';

/** Global closed-by-default "Feedback" form in the app shell. Append-only; the active page sets the target. */
export function FeedbackControl({ target }: { target: FeedbackTarget }) {
  const id = useId();
  const [category, setCategory] = useState<FeedbackCategory | null>(null);
  const [comment, setComment] = useState('');
  const [state, setState] = useState<'idle' | 'sending' | 'sent' | 'error'>('idle');
  const [error, setError] = useState('');
  const send = async () => {
    if (!category || state === 'sending') return;
    setState('sending'); setError('');
    try {
      await submitFeedback({ category, target, comment });
      setState('sent'); setCategory(null); setComment('');
    } catch (reason) {
      setState('error'); setError(reason instanceof Error ? reason.message : 'Feedback could not be sent.');
    }
  };
  return <details className="fb-control">
    <summary className="fb-summary">Feedback</summary>
    <form className="fb-form" onSubmit={event => { event.preventDefault(); void send(); }}>
      <fieldset>
        <legend className="fb-legend">How is the {targetLabel(target)} page working for you?</legend>
        <div className="fb-options">{feedbackCategories.map(option => <label key={option.id} className="fb-option">
          <input type="radio" name={`${id}-category`} value={option.id} checked={category === option.id} onChange={() => { setCategory(option.id); if (state !== 'sending') setState('idle'); }} />
          {option.label}
        </label>)}</div>
      </fieldset>
      <label className="fb-comment" htmlFor={`${id}-comment`}>Comment (optional)</label>
      <textarea id={`${id}-comment`} className="auth-input" rows={3} maxLength={FEEDBACK_COMMENT_MAX} value={comment}
        onChange={event => setComment(event.target.value)} aria-describedby={`${id}-count`} />
      <p id={`${id}-count`} className="fb-count">{comment.length}/{FEEDBACK_COMMENT_MAX} characters. Only your user id is stored with it.</p>
      <button type="submit" className="button-primary" disabled={!category || state === 'sending'}>{state === 'sending' ? 'Sending...' : 'Send feedback'}</button>
      <p role="status" className="fb-status">{state === 'sent' ? 'Thanks, your feedback was recorded.' : state === 'error' ? `Not sent: ${error}` : ''}</p>
    </form>
  </details>;
}
