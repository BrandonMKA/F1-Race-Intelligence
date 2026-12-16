// R09: decimal MB; every observed response counted, even repeated requests.
export function evaluateBudget(resources, lcpMs) {
  if (!Array.isArray(resources) || !resources.length || resources.some(r=>!Number.isSafeInteger(r.gzipEstimateBytes)||r.gzipEstimateBytes<0||!Number.isSafeInteger(r.decodedBytes)||r.decodedBytes<0)) throw new Error('Missing or invalid response measurements');
  const decodedBytes=resources.reduce((sum,r)=>sum+r.decodedBytes,0);
  const gzipEstimateBytes=resources.reduce((sum,r)=>sum+r.gzipEstimateBytes,0);
  const payloadPassed=gzipEstimateBytes<=2_000_000;
  const lcpPassed=Number.isFinite(lcpMs)&&lcpMs>0&&lcpMs<=2500;
  return {decodedBytes,gzipEstimateBytes,payloadPassed,lcpPassed,withinBudget:payloadPassed&&lcpPassed};
}
