import { useSyncExternalStore } from 'react';
import { subscribe, notebook } from '../utils/notebook.mjs';

export function useNotebook() {
  return useSyncExternalStore(subscribe, notebook);
}
