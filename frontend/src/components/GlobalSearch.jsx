import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { searchIndex, searchEntries, nextSearchFocus } from '../utils/globalSearch.mjs';
import './globalSearch.css';

export default function GlobalSearch({ events=[] }) {
  const dialog=useRef(null), input=useRef(null), trigger=useRef(null), previous=useRef(null);
  const [query,setQuery]=useState('');
  const [active,setActive]=useState(0);
  const location=useLocation();
  const entries=useMemo(()=>searchIndex(events),[events]);
  const results=useMemo(()=>searchEntries(entries,query),[entries,query]);
  function open() {
    if (!dialog.current || dialog.current.open) return;
    previous.current=document.activeElement;
    setQuery(''); setActive(0);
    dialog.current.showModal(); input.current?.focus();
  }
  function close() { if (dialog.current?.open) dialog.current.close(); }
  useEffect(()=>{
    function shortcut(event) {
      if ((event.metaKey || event.ctrlKey) && !event.altKey && event.key.toLowerCase()==='k') {
        event.preventDefault();
        if (dialog.current?.open) dialog.current.close();
        else {
          previous.current=document.activeElement;
          setQuery(''); setActive(0);
          dialog.current?.showModal(); input.current?.focus();
        }
      }
    }
    document.addEventListener('keydown',shortcut);
    return ()=>document.removeEventListener('keydown',shortcut);
  },[]);
  useEffect(()=>{ if (dialog.current?.open) dialog.current.close(); },[location.pathname]);
  function keyboard(event) {
    if (!results.length || event.isComposing || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const fromInput=event.target===input.current;
    const focused=event.target.closest?.('[data-result]');
    if (!fromInput && !focused) return;
    if (event.key==='ArrowDown'||event.key==='ArrowUp') {
      event.preventDefault();
      const next=nextSearchFocus(results.length,fromInput?null:Number(focused.dataset.result),event.key);
      const link=dialog.current?.querySelector(`[data-result="${next}"]`);
      setActive(next);
      link?.focus({preventScroll:true});
      link?.scrollIntoView({block:'nearest'});
    } else if (event.key==='Enter' && fromInput) {
      event.preventDefault(); dialog.current?.querySelector('[data-result="0"]')?.click();
    }
  }
  return <>
    <button ref={trigger} type="button" className="global-search-trigger" aria-label="Search archive ⌘/Ctrl K" aria-keyshortcuts="Control+k Meta+k" onClick={open} aria-haspopup="dialog"><span aria-hidden="true" className="gs-lens"/><span>Search archive</span><kbd>⌘/Ctrl K</kbd></button>
    <dialog ref={dialog} className="global-search-dialog" aria-labelledby="global-search-title" onClose={()=>{const target=previous.current; if(target?.isConnected)target.focus();else trigger.current?.focus();}} onClick={e=>{if(e.target===dialog.current)close();}} onKeyDown={keyboard}>
      <div className="gs-panel">
        <header><div><span className="gs-kicker">RACE INTELLIGENCE / QUICK ACCESS</span><h2 id="global-search-title">Go anywhere.</h2></div><button type="button" onClick={close} aria-label="Esc · Close search">Esc</button></header>
        <label className="gs-field"><span className="gs-lens" aria-hidden="true"/><input ref={input} type="search" aria-label="Search races, seasons and workspaces" placeholder="Monaco 2024, standings, data coverage…" value={query} onFocus={()=>setActive(0)} onChange={e=>{setQuery(e.target.value);setActive(0);}}/></label>
        <p className="gs-caption" role="status">{query.trim()?`${results.length} shown · up to 12 results`:'Quick destinations · search to find any archived race'}</p>
        <div className="gs-results">{results.map((entry,i)=><Link key={entry.id} data-result={i} className={`gs-result ${i===Math.min(active,results.length-1)?'gs-active':''}`} to={entry.to} onFocus={()=>setActive(i)} onClick={close}><span className="gs-kind">{entry.kind}</span><span className="gs-name"><strong>{entry.title}</strong><small>{entry.detail}</small></span><span aria-hidden="true">↗</span></Link>)}{!results.length&&<p className="gs-empty">No matching destinations. Try a race name, year or round.</p>}</div>
        <footer><span>↑ ↓ Focus results · Enter Open · Esc Close</span><span>Local archive</span></footer>
      </div>
    </dialog>
  </>;
}
