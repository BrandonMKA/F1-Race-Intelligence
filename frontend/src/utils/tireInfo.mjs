const known={SOFT:['soft','S','Soft'],MEDIUM:['medium','M','Medium'],HARD:['hard','H','Hard'],INTERMEDIATE:['intermediate','I','Intermediate'],WET:['wet','W','Wet'],SUPERSOFT:['soft','SS','Supersoft'],ULTRASOFT:['historic','US','Ultrasoft'],HYPERSOFT:['historic','HS','Hypersoft'],SUPERHARD:['hard','SH','Superhard']};
export function tireInfo(value){
  const normalized=typeof value==='string'?value.trim().toUpperCase():'';
  const entry=Object.hasOwn(known,normalized)?known[normalized]:['unknown','—','Unknown'];
  return {key:entry[0],symbol:entry[1],label:entry[2]};
}
