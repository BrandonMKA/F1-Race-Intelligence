import { useEffect, useState } from 'react';
import { getRace } from '../api/f1Api';
const empty = { event: null, results: [], fastestLaps: [], positionGains: [], constructors: [], stints: [], laps: [] };
export function useEventData(eventId) {
  const [state, setState] = useState({ id: null, data: empty, error: '', isLoading: true });
  const [attempt, setAttempt] = useState(0);
  const retry = () => setAttempt(value => value + 1);
  useEffect(() => {
    if (!eventId) return;
    const controller = new AbortController();
    getRace(eventId, controller.signal).then(data => {
      if (!controller.signal.aborted) setState({ id: eventId, attempt, data, error: '', isLoading: false });
    }).catch(error => {
      if (!controller.signal.aborted) setState({ id: eventId, attempt, data: empty, error: error.message, isLoading: false });
    });
    return () => controller.abort();
  }, [eventId, attempt]);
  return state.id === eventId && state.attempt === attempt ? { ...state.data, error: state.error, isLoading: state.isLoading, retry }
    : { ...empty, error: '', isLoading: Boolean(eventId), retry };
}
