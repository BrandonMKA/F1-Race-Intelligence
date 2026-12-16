import {tireInfo} from '../utils/tireInfo.mjs';
export default function TireBadge({compound,lap}) {
  const tire=tireInfo(compound);
  const label=`${tire.label}${Number.isInteger(lap)?` · recorded lap ${lap}`:''}`;
  return <span className={`replay-tire replay-tire-${tire.key}`} title={label} aria-label={label}><span className="replay-tire-ring" aria-hidden="true">{tire.symbol}</span><span className="replay-tire-name">{tire.label}</span></span>;
}
