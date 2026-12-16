import { useNavigate } from 'react-router-dom';
import { flushSync } from 'react-dom';
export function useCinematicNavigation() {
  const navigate = useNavigate();
  return event => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || !document.startViewTransition || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const link = event.target.closest?.('a[href]');
    if (!link || link.target || link.hasAttribute('download')) return;
    const url = new URL(link.href, window.location.href);
    if (url.origin !== location.origin || url.pathname !== location.pathname || !url.hash.startsWith('#/') || url.hash === location.hash) return;
    event.preventDefault();
    document.startViewTransition(() => { flushSync(() => navigate(url.hash.slice(1))); });
  };
}
