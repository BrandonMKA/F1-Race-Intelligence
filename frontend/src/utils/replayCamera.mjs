// Presentation palette, not official year-specific team liveries.
const teams=[
  [/mclaren/i,'#ff8700'],[/ferrari/i,'#e80020'],[/mercedes/i,'#27cbb7'],
  [/red bull/i,'#5079e0'],[/aston martin/i,'#229971'],[/alpine/i,'#e98ac2'],
  [/williams/i,'#64a4ff'],[/haas/i,'#b6b8c0'],
  [/racing bulls|alpha\s*tauri|toro rosso|^rb$/i,'#7794ed'],
  [/audi|sauber|alfa romeo/i,'#bdde52'],[/cadillac/i,'#d1b37d'],
];
export function teamColor(name){
  return typeof name==='string'?(teams.find(([pattern])=>pattern.test(name.trim()))?.[1]??'#9ca3af'):'#9ca3af';
}
export function cameraBox(point){
  if(!Array.isArray(point)||point.length!==2||!point.every(Number.isFinite))return '0 0 760 440';
  const width=380,height=220;
  const x=Math.max(0,Math.min(760-width,point[0]-width/2));
  const y=Math.max(0,Math.min(440-height,point[1]-height/2));
  return `${x} ${y} ${width} ${height}`;
}
