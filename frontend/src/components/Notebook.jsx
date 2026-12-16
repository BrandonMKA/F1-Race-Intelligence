import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { update, download } from '../utils/notebook.mjs';

import { useNotebook } from '../hooks/useNotebook';
export function Pin({ label }) {
  const { pathname } = useLocation();
  const { pins } = useNotebook();
  const active = pins.some((p) => p.path === pathname);
  const [error, setError] = useState(false);
  return (
    <button
      className="lab-button"
      aria-pressed={active}
      onClick={() => {
        const next = active
          ? pins.filter((p) => p.path !== pathname)
          : [{ label, path: pathname }, ...pins];
        setError(!update({ pins: next }));
      }}
    >
      {error ? 'Storage unavailable' : active ? '★ Pinned' : '☆ Pin to home'}
    </button>
  );
}
export function Shortcuts({ home = false }) {
  const { pins, recent } = useNotebook();
  if (home && !pins.length) return null;
  return (
    <section className="shortcuts">
      {[[home ? 'Pinned' : 'Favorites', pins], ...(home ? [] : [['Recently viewed', recent]])].map(
        ([name, items]) => (
          <div key={name}>
            <strong>{name}</strong>
            {items.length ? (
              items.map((p) => (
                <Link key={p.path} to={p.path}>
                  {p.label}
                </Link>
              ))
            ) : (
              <span>Open a race or profile to get started.</span>
            )}
          </div>
        ),
      )}
    </section>
  );
}
export function Notes() {
  const data = useNotebook();
  const [text, setText] = useState(data.notes),
    [status, setStatus] = useState('');
  return (
    <section className="lab-section">
      <small>On this browser</small>
      <h2>Research notebook</h2>
      <Shortcuts />
      <label>
        Notes
        <textarea
          rows="5"
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setStatus('Unsaved changes');
          }}
        />
      </label>
      <div className="lab-tools">
        <button
          onClick={() =>
            setStatus(update({ notes: text }) ? 'Saved on this browser' : 'Storage unavailable')
          }
        >
          Save notes
        </button>
        <button
          onClick={() =>
            download('race-notebook.json', JSON.stringify({ ...data, notes: text }, null, 2))
          }
        >
          Export notebook
        </button>
        <span role="status">{status}</span>
      </div>
      {data.plans.length > 0 && (
        <>
          <h3>Saved strategies</h3>
          {data.plans.map((plan) => (
            <div className="lab-line" key={plan.id}>
              <Link to={plan.path + '?strategy=' + encodeURIComponent(plan.id)}>{plan.label} ↗</Link>
              <button onClick={() => update({ plans: data.plans.filter((p) => p.id !== plan.id) })}>
                Remove
              </button>
            </div>
          ))}
        </>
      )}
      <p>
        Notes, selections, plans and recent routes stay in local storage for this site. Export a copy
        before clearing browser data.
      </p>
    </section>
  );
}
