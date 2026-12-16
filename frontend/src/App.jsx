import PageIndex from './components/PageIndex';
import { lazy, Suspense, useEffect, useState } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { getEvents, getManifest } from './api/f1Api';
import LoadingState from './components/LoadingState';
import SiteHeader from './components/SiteHeader';
import './App.css';
import './motion.css';
import './cinematic.css';
import { useCinematicNavigation } from './hooks/useCinematicNavigation';
import './pages/command.css';
import './studio.css';
import './components/race-center.css';
import './phase7.css';
import './finish.css';
import {notebook,update} from './utils/notebook.mjs';
const ResearchPage=lazy(()=>import('./pages/ResearchPage'));
const HomePage = lazy(() => import('./pages/HomePage'));
const SeasonPage = lazy(() => import('./pages/SeasonPage'));
const RacePage = lazy(() => import('./pages/RacePage'));
const DriverPage = lazy(() => import('./pages/DriverPage'));
const ConstructorPage = lazy(() => import('./pages/ConstructorPage'));
const CircuitPage = lazy(() => import('./pages/CircuitPage'));
const OperationsPage = lazy(() => import('./pages/OperationsPage'));
export default function App() {
  const [theme, setTheme] = useState(() => window.localStorage.getItem('f1-theme') === 'light' ? 'light' : 'dark');
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const location = useLocation();
  const cinematicNavigate = useCinematicNavigation();
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    window.localStorage.setItem('f1-theme', theme);
  }, [theme]);
  useEffect(() => {
    let active = true;
    Promise.all([getEvents(), getManifest()]).then(([events, manifest]) => {
      if (active) setData({ events, manifest });
    }).catch(err => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [attempt]);
  useEffect(() => { window.scrollTo(0, 0); }, [location.pathname]);
  const events = data?.events ?? [];
  useEffect(()=>{
    const path=location.pathname;
    if(!data||!/^\/(drivers|constructors|circuits)\/.+|^\/seasons\/\d+\/races\/.+/.test(path))return;
    const id=path.split('/').at(-1);
    const race=data.events.find(e=>e.event_id===id);
    let label=id;
    try {label=race?race.season+' · '+race.event_name:decodeURIComponent(id);} catch {return;}
    update({recent:[{path,label},...notebook().recent.filter(item=>item.path!==path)].slice(0,6)});
  },[location.pathname,data]);
  return <div className="app-shell"  onClickCapture={cinematicNavigate}>
    <a className="skip-link" href="#main-content" onClick={e => {e.preventDefault(); document.getElementById('main-content')?.focus();}}>Skip to content</a>
    <SiteHeader events={events} theme={theme} onToggleTheme={() => setTheme(t => t === 'dark' ? 'light' : 'dark')} />
    {data && <div className="snapshot-strip"><strong>Historical archive</strong><span>{events.length} races available</span><span>Snapshot generated {new Date(data.manifest.generated_at).toLocaleDateString()}</span><span>{data.manifest.public_release_authorized ? 'Release snapshot' : 'Local review only'}</span><PageIndex key={location.pathname}/></div>}
    <main id="main-content" tabIndex={-1}>
      {error ? <section className="error-panel" role="alert"><h2>Archive unavailable</h2><p>{error}</p><button type="button" className="theme-toggle" onClick={() => {setError('');setAttempt(a=>a+1);}}>Retry</button></section>
        : !data ? <LoadingState /> : events.length === 0 ? <div className="empty-panel">No races available in this snapshot.</div> :
        <div className="route-stage" key={location.pathname}><Suspense fallback={<LoadingState />}><Routes>
          <Route path="/" element={<HomePage events={events} />} />
          <Route path="/drivers" element={<DriverPage events={events} />} />
          <Route path="/constructors" element={<ConstructorPage events={events} />} />
          <Route path="/circuits" element={<CircuitPage events={events} />} />
          <Route path="/circuits/:venueId" element={<CircuitPage key={location.pathname} events={events} />} />
          <Route path="/constructors/:teamId" element={<ConstructorPage key={location.pathname} events={events} />} />
          <Route path="/drivers/:driverId" element={<DriverPage key={location.pathname} events={events} />} />
          <Route path="/seasons/:season" element={<SeasonPage events={events} />} />
          <Route path="/seasons/:season/races/:eventId" element={<RacePage events={events} />} />
          <Route path="/research" element={<ResearchPage events={events}/>}/>
          <Route path="/operations" element={<OperationsPage events={events} manifest={data.manifest} />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes></Suspense></div>}
    </main>
    <footer className="site-footer">Race Intelligence · Independent motorsport research project. Historical data, not live timing. Not affiliated with Formula 1.</footer>
  </div>;
}
