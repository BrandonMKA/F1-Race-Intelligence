import { useActiveTab } from '../hooks/useActiveTab';
import { useRef } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { seasonList } from '../utils/seasonStats.mjs';
import GlobalSearch from './GlobalSearch';

const icons = {
  Research:'M3 3v18h18M7 15l4-6 4 3 6-8M17 4h4v4',
  Overview:'M3 3h7v8H3z M14 3h7v5h-7z M3 15h7v6H3z M14 12h7v9h-7z',
  Seasons:'M3 6h18v15H3z M7 3v6 M17 3v6 M3 11h18 M7 16h3 M14 16h3',
  Drivers:'M3 16v-4a9 9 0 0 1 18 0v6l-7 3H5z M3 12h13l-3 5H4',
  Constructors:'M2 16l2-5 4-1 3-4h6l2 5 3 2v4h-2 M14 17H9 M3 17a3 3 0 1 0 6 0a3 3 0 1 0-6 0 M14 17a3 3 0 1 0 6 0a3 3 0 1 0-6 0',
  Circuits:'M3 17 7 5Q8 2 11 4l9 6q3 2 0 5l-3 4q-2 2-4-1l-2-4q-1-2-3 1l-2 4q-4 3-3-2Z',
  'Data operations':'M3 6a9 3 0 1 0 18 0a9 3 0 1 0-18 0 M3 6v12a9 3 0 0 0 18 0V6 M3 12a9 3 0 0 0 18 0',
};
export default function SiteHeader({theme,onToggleTheme,events=[]}) {
  const seasons=seasonList(events);
  const nav=useRef(null);
  const {pathname}=useLocation();
  useActiveTab(nav, '[aria-current="page"]', pathname, seasons.length);
  const links=[['Overview','/'],['Seasons',seasons.length?`/seasons/${seasons[0]}`:null],
    ['Circuits','/circuits'],['Drivers','/drivers'],['Constructors','/constructors'],['Research','/research'],['Data operations','/operations']];
  return <header className="command-rail">
    <Link to="/" className="rail-brand"><span aria-hidden="true">RI<span> /</span></span><strong>RACE<br/>INTELLIGENCE</strong></Link>
    <GlobalSearch events={events}/>
    <nav ref={nav} aria-label="Primary navigation"><small>Workspace</small>
      {links.map(([label,to])=>to&&<NavLink key={label} to={to} end={to==='/'}>
        <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinejoin="round" strokeLinecap="round"><path d={icons[label]}/></svg>
        <span>{label}</span>
      </NavLink>)}
      <small>Past seasons</small>
      {seasons.slice(1).map(s=><NavLink className="past-year" key={s} to={`/seasons/${s}`}>{s} Season</NavLink>)}
    </nav>
    <div className="rail-bottom">
      <button type="button" className="theme-toggle" onClick={onToggleTheme} aria-label={theme==='dark'?'Light mode':'Dark mode'}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
          {theme==='dark'?<><circle cx="12" cy="12" r="4"/><path d="M12 1v4m0 14v4M1 12h4m14 0h4M4 4l3 3m10 10 3 3M4 20l3-3M17 7l3-3"/></>:<path d="M9 3a9.4 9.4 0 1 0 12 12A10 10 0 0 1 9 3Z"/>}
        </svg><span>{theme==='dark'?'Light mode':'Dark mode'}</span>
      </button>
    </div>
  </header>;
}
