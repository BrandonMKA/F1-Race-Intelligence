// Time-weighted observations; do not bridge missing intervals.
export function analyze(samples, maxGap=1) {
  let observed=0, brakeKnown=0, braking=0, throttleKnown=0, fullThrottle=0, speedKnown=0, speedIntegral=0, peakAcceleration=null, peakDeceleration=null;
  const gears={}; let gearKnown=0;
  const valid=(v,min,max)=>Number.isFinite(v)&&v>=min&&v<=max;
  const speeds=samples.map(p=>p.speed).filter(v=>valid(v,0,500));
  for(let i=1;i<samples.length;i++){
    const a=samples[i-1], b=samples[i], dt=b.t-a.t;
    if(!Number.isFinite(dt)||dt<=0||dt>maxGap)continue;
    observed+=dt;
    if(valid(a.brake,0,100)){brakeKnown+=dt;if(a.brake>0)braking+=dt;}
    if(valid(a.throttle,0,100)){throttleKnown+=dt;if(a.throttle>=95)fullThrottle+=dt;}
    if(Number.isInteger(a.n_gear)&&valid(a.n_gear,0,8)){gearKnown+=dt;gears[a.n_gear]=(gears[a.n_gear]??0)+dt;}
    if(valid(a.speed,0,500)&&valid(b.speed,0,500)){
      speedKnown+=dt;speedIntegral+=(a.speed+b.speed)/2*dt;
      const acceleration=(b.speed-a.speed)/3.6/dt;
      if(dt>=.1){peakAcceleration=Math.max(peakAcceleration??0,acceleration);peakDeceleration=Math.max(peakDeceleration??0,-acceleration);}
    }
  }
  return {observed,brakeKnown,throttleKnown,gearKnown,gears,peakAcceleration,peakDeceleration,topSpeed:speeds.length?Math.max(...speeds):null,meanSpeed:speedKnown?speedIntegral/speedKnown:null,brakeShare:brakeKnown?braking/brakeKnown:null,throttleShare:throttleKnown?fullThrottle/throttleKnown:null};
}
