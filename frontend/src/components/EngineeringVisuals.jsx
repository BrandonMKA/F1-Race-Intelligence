import {useState} from 'react';
import {nearestSample,stintAt} from '../utils/engineeringVisuals.mjs';
import './engineering-visuals.css';
const channels=[['speed','Speed','km/h'],['throttle','Throttle','%'],['brake','Brake signal','raw'],['n_gear','Gear',''],['rpm','Engine','rpm']];
const tireColors={SOFT:'#fa5966',MEDIUM:'#ebc44d',HARD:'#d1d5db'};
function display(value){return Number.isFinite(value)?Math.round(value).toLocaleString():'—';}
export function CarInstrument({records,cursor}){
  const [driver,setDriver]=useState('');
  const [channel,setChannel]=useState('speed');
  const record=records.find(r=>r.driver_code===driver)??records[0];
  if(!record)return null;
  const sample=cursor<=record.duration?nearestSample(record.samples,cursor):null;
  const active=key=>channel===key?'#ff5963':'#596777';
  return <section className="ev-panel"><header><div><p className="command-label">ENGINEERING / RECORDED SIGNALS</p><h2>Inside the car</h2></div><label>Driver <select value={record.driver_code} onChange={e=>setDriver(e.target.value)}>{records.map(r=><option key={r.driver_code}>{r.driver_code}</option>)}</select></label></header>
    <div className="ev-instrument"><div className="ev-car"><svg viewBox="0 0 480 620" role="img" aria-label="Illustrative modern open-wheel race car, top view; selected telemetry system highlighted">
<defs>
 <linearGradient id="rv-body" x1="0" x2="1" y1="0" y2="0"><stop stopColor="#181c23"/><stop offset=".23" stopColor="#626c79"/><stop offset=".48" stopColor="#b4bdc5"/><stop offset=".65" stopColor="#48525f"/><stop offset="1" stopColor="#151a20"/></linearGradient>
 <linearGradient id="rv-rubber" x1="0" x2="1"><stop stopColor="#07090c"/><stop offset=".22" stopColor="#262b32"/><stop offset=".55" stopColor="#111419"/><stop offset=".85" stopColor="#30343b"/><stop offset="1" stopColor="#080a0c"/></linearGradient>
 <linearGradient id="rv-wing" x1="0" y1="0" x2="0" y2="1"><stop stopColor="#535e6b"/><stop offset=".32" stopColor="#171d25"/><stop offset=".7" stopColor="#070a0e"/><stop offset="1" stopColor="#414b57"/></linearGradient>
 <radialGradient id="rv-cockpit"><stop stopColor="#080a0e"/><stop offset="1" stopColor="#303743"/></radialGradient>
 <pattern id="rv-carbon" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="8" height="8" fill="#171b22"/><path d="M0 0h4v4H0zM4 4h4v4H4z" fill="#333b45" opacity=".65"/></pattern>
 <filter id="rv-shadow" x="-30%" y="-20%" width="160%" height="150%"><feDropShadow dx="0" dy="12" stdDeviation="12" floodColor="#000" floodOpacity=".65"/></filter>
</defs>
<g opacity=".22" stroke="#748195" strokeWidth=".7"><path d="M240 12V608" strokeDasharray="3 7"/>{[65,155,300,445,555].map(y=><path key={y} d={`M40 ${y}H440`} strokeDasharray="2 7"/>)}</g>
<g filter="url(#rv-shadow)">
 {/* Sculpted underfloor and exposed suspension. */}
 <path d="M204 155Q188 192 155 226L112 245 108 395 139 467 191 519H289L341 467 372 395 368 245 325 226Q292 192 276 155Z" fill="url(#rv-carbon)" stroke="#68727e" strokeWidth="1.4"/>
 {[0,1].map(i=><g key={i} transform={i?'translate(480 0) scale(-1 1)':undefined}>
 <path d="M122 125L218 155 124 183 208 202M120 457L198 429 121 513 208 482" fill="none" stroke="#070a0e" strokeWidth="11" strokeLinejoin="round"/><path d="M122 125L218 155 124 183 208 202M120 457L198 429 121 513 208 482" fill="none" stroke="#687380" strokeWidth="2.5"/>
 {[108,441].map((y,j)=><g key={y}><rect x={j?46:57} y={y} width={j?82:69} height={j?105:91} rx="15" fill="url(#rv-rubber)" stroke="#3d434b"/><path d={`M${j?57:67} ${y+13}V${y+(j?92:78)} M${j?116:116} ${y+13}V${y+(j?92:78)}`} stroke="#6f7781" opacity=".3"/><rect x="109" y={y+22} width="17" height="48" rx="5" fill="#171d24" stroke="#727e8d"/><path d={`M113 ${y+29}v34`} stroke={active('brake')} strokeWidth="5" strokeLinecap="round"/></g>)}
 <path d="M167 224Q137 239 132 267L143 350 179 415 208 443 207 277Z" fill="url(#rv-body)" stroke="#87929e"/><path d="M170 232Q146 247 145 269L165 279 194 262 197 237Z" fill="#080b10" stroke="#626d7a"/><path d="M149 293Q160 355 187 392" stroke="#b1bac2" opacity=".4" fill="none" strokeWidth="2"/><path d="M121 318L119 392 145 459" stroke="#9da8b3" opacity=".4" fill="none"/>
 </g>)}
 {/* Multi-element front wing, tapered nose and monocoque. */}
 <path d="M45 51Q240 77 435 51L428 94Q240 117 52 94Z" fill="url(#rv-wing)" stroke="#75808c"/><path d="M48 64Q240 90 432 64M53 82Q240 103 427 82" fill="none" stroke="#77828e" strokeWidth="2"/><path d="M45 47L57 51 63 101 48 98Z M435 47L423 51 417 101 432 98Z" fill="url(#rv-carbon)" stroke="#818a95"/>
 <path d="M226 67Q240 58 254 67L263 147Q268 189 288 220L290 302Q283 354 267 405L262 480 252 524H228L218 480 213 405Q197 354 190 302L192 220Q212 189 217 147Z" fill="url(#rv-body)" stroke="#b1bac2" strokeWidth="1.1"/>
 <path d="M240 82L240 189" stroke="#e0e6ed" opacity=".5" strokeWidth="1.5"/><path d="M224 100L220 157M256 100L260 157" stroke="#1c252f" fill="none" strokeWidth="2"/>
 <path d="M210 225Q240 205 270 225L268 288Q240 318 212 288Z" fill="url(#rv-cockpit)" stroke="#77818e" strokeWidth="2"/><ellipse cx="240" cy="255" rx="17" ry="22" fill="#636f7f" stroke="#d0d7de"/><path d="M226 249Q240 241 254 249L252 258H228Z" fill="#10151c"/>
 <path d="M213 290Q195 271 201 242Q211 218 240 218Q269 218 279 242Q285 271 267 290M240 218V196" fill="none" stroke="#0b0f15" strokeWidth="10" strokeLinecap="round"/><path d="M213 290Q195 271 201 242Q211 218 240 218Q269 218 279 242Q285 271 267 290M240 218V196" fill="none" stroke="#909ba7" strokeWidth="2"/>
 <path d="M224 310Q240 298 256 310L253 345H227Z" fill="#10151c" stroke="#8995a2"/><path d="M217 353Q240 337 263 353L260 411 249 449H231L220 411Z" fill="url(#rv-body)" stroke="#939da8"/><path d="M240 351V438" stroke="#c3ccd4" opacity=".55"/>
 <path d="M220 453H260L257 503H223Z" fill="url(#rv-carbon)" stroke="#77828f"/><path d="M210 508H270L294 544H186Z" fill="url(#rv-carbon)" stroke="#616e7c"/>
 <path d="M126 532H354V573H126Z" fill="url(#rv-wing)" stroke="#9aa4af"/><path d="M130 541H350M130 558H350" stroke="#77828e" strokeWidth="2"/><path d="M121 526H133V579H121Z M347 526H359V579H347Z" fill="url(#rv-carbon)" stroke="#919ca7"/>
 <rect x="232" y="514" width="16" height="7" rx="2" fill="#a83440"/>
</g>
{/* Highlights are locations of illustrative subsystems, not estimated forces. */}
<g fill="none" stroke="#fa626d" strokeWidth="2" className="rv-highlight" opacity={channel==='speed'?1:0}><path d="M48 54Q240 79 432 54M130 533H350"/></g>
<g fill="none" stroke="#fa626d" strokeWidth="2" className="rv-highlight" opacity={channel==='throttle'?1:0}><path d="M226 204H254"/><circle cx="240" cy="204" r="15"/></g>
<g fill="none" stroke="#fa626d" strokeWidth="2" className="rv-highlight" opacity={channel==='rpm'?1:0}><path d="M217 353Q240 337 263 353L260 411 249 449H231L220 411Z"/></g>
<g fill="none" stroke="#fa626d" strokeWidth="2" className="rv-highlight" opacity={channel==='n_gear'?1:0}><rect x="218" y="450" width="44" height="55" rx="5"/></g>
<g fill="none" stroke="#fa626d" strokeWidth="1.8" className="rv-highlight" opacity={channel==='brake'?1:0}>{[153,490].flatMap(y=>[117,363].map(x=><circle key={`${x}-${y}`} cx={x} cy={y} r="19"/>))}</g>
<g fill="#a8b2bf" fontSize="9" letterSpacing="2"><text x="22" y="22">FRONT / 01</text><text x="22" y="605">REAR / 02</text><text x="458" y="605" textAnchor="end">ILLUSTRATIVE</text></g>
</svg><div className="ev-readout"><small>{channels.find(c=>c[0]===channel)[1]}</small><strong>{display(sample?.[channel])}</strong><small>{channels.find(c=>c[0]===channel)[2]}</small></div></div>
    <div className="ev-channels">{channels.map(([key,label,unit])=><button key={key} type="button" aria-pressed={channel===key} onClick={()=>setChannel(key)}><span>{label}</span><strong>{display(sample?.[key])} <small>{unit}</small></strong></button>)}</div></div><p className="rc-muted">Lap {record.lap} · {cursor>record.duration?'Beyond selected interval':`${(cursor+record.offset).toFixed(2)} s from lap start`} · {sample?'Nearest observed sample within 0.5 s.':'No nearby observation.'} Schematic only; no inferred forces, temperatures or pedal pressure.</p></section>;
}
export function PitInstrument({models,cursor}){
  return <section className="ev-panel"><p className="command-label">STRATEGY / PIT WALL</p><h2>Stint state · lap {cursor}</h2><div className="ev-strategies">{models.map((model,i)=>{const row=stintAt(model.rows,cursor);if(!row)return null;return <article key={i} className="ev-stint"><div className="ev-tire" style={{'--tire-color':tireColors[row.compound]??'#64748b'}}><strong>{row.compound[0]}</strong></div><div><small>Scenario {i?'B':'A'} · {row.compound}</small><h3>{row.pit?'Modeled pit stop':'Running stint'}</h3><p>Tire age {row.age} laps · {row.remaining} laps before stint end</p><strong>{row.seconds.toFixed(2)} s modeled lap</strong></div></article>})}</div><p className="rc-muted">Hypothetical model, not recorded pit crew activity or measured tire wear. Age starts at zero.</p></section>;
}
