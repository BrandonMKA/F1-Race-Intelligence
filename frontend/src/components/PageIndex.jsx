import { useRef, useState } from 'react';

export default function PageIndex() {
  const dialog = useRef(null);
  const [items, setItems] = useState([]);
  function open() {
    const headings = [...document.querySelectorAll('#main-content h1, #main-content h2')].filter(
      (h) => h.getClientRects().length && h.textContent.trim(),
    );
    setItems(headings);
    dialog.current.showModal();
  }
  function go(el) {
    dialog.current.close();
    if (!el.isConnected) return;
    if (!el.hasAttribute('tabindex')) el.tabIndex = -1;
    el.focus({ preventScroll: true });
    el.scrollIntoView({
      block: 'start',
      behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
    });
  }
  return (
    <>
      <button type="button" className="section-toggle" onClick={open} aria-haspopup="dialog">
        Sections ☰
      </button>
      <dialog
        className="section-index"
        ref={dialog}
        aria-label="On this page"
        onClick={(e) => {
          if (e.target === dialog.current) dialog.current.close();
        }}
      >
        <div>
          <header>
            <strong>On this page</strong>
            <button type="button" onClick={() => dialog.current.close()}>
              Close ×
            </button>
          </header>
          {items.length === 0 && <p>No sections available yet.</p>}
          {items.map((el, i) => (
            <button type="button" key={i} onClick={() => go(el)}>
              <span>{String(i + 1).padStart(2, '0')}</span>
              {el.textContent}
            </button>
          ))}
        </div>
      </dialog>
    </>
  );
}
