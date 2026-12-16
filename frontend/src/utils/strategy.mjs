// Deterministic scenario model, not a race prediction. All times in seconds.
export function baseline(laps, code) {
  const times = laps
    .filter(
      (l) =>
        l.driver_code === code &&
        l.pit_in === false &&
        l.pit_out === false &&
        Number.isFinite(l.lap_time_ms) &&
        l.lap_time_ms > 0,
    )
    .map((l) => l.lap_time_ms / 1000)
    .sort((a, b) => a - b);
  const mid = Math.floor(times.length / 2);
  return {
    count: times.length,
    seconds: times.length ? (times[mid] + times[Math.floor((times.length - 1) / 2)]) / 2 : null,
  };
}
export function simulate({ distance, base, loss, stints, compounds }) {
  if (
    !Number.isInteger(distance) ||
    distance < 2 ||
    distance > 300 ||
    !Number.isFinite(base) ||
    base <= 0 ||
    !Number.isFinite(loss) ||
    loss < 0
  )
    throw new Error('Invalid race assumptions');
  if (
    !Array.isArray(stints) ||
    !stints.length ||
    stints[0].start !== 1 ||
    stints.some(
      (s, i) =>
        !Number.isInteger(s.start) ||
        s.start > distance ||
        (i > 0 && s.start <= stints[i - 1].start) ||
        !Object.hasOwn(compounds, s.compound),
    )
  )
    throw new Error('Invalid stint boundaries');
  let total = 0,
    stint = 0;
  const rows = [];
  for (let lap = 1; lap <= distance; lap++) {
    const pit = stint + 1 < stints.length && stints[stint + 1].start === lap;
    if (pit) stint++;
    const current = stints[stint],
      tire = compounds[current.compound],
      age = lap - current.start;
    if (!Number.isFinite(tire.offset) || !Number.isFinite(tire.degradation) || tire.degradation < 0)
      throw new Error('Invalid tire assumptions');
    const pace = base + tire.offset + age * tire.degradation;
    if (pace <= 0) throw new Error('Invalid modeled pace');
    const seconds = pace + (pit ? loss : 0);
    total += seconds;
    rows.push({ lap, compound: current.compound, age, pit, pace, seconds, total });
  }
  return { rows, total, stops: stints.length - 1 };
}

// Sum the arithmetic pace series directly. Keep the best second stop
// for each first stop so the entire window is cheap to inspect.
export function pitWindow({ distance, base, loss, stints, compounds }, wear = 1) {
  if (![2, 3].includes(stints.length) || !Number.isFinite(wear) || wear < 0)
    throw Error('Invalid window');
  simulate({ distance, base, loss, stints, compounds });
  const cost = (i, n) => {
    const t = compounds[stints[i].compound];
    return n * (base + t.offset) + (wear * t.degradation * n * (n - 1)) / 2;
  };
  const choices = [];
  for (let first = 2; first <= distance - (stints.length - 2); first++) {
    const initial = cost(0, first - 1) + loss;
    let best = null;
    if (stints.length === 2) best = { first, total: initial + cost(1, distance - first + 1) };
    else
      for (let second = first + 1; second <= distance; second++) {
        const total = initial + cost(1, second - first) + loss + cost(2, distance - second + 1);
        if (!best || total < best.total) best = { first, second, total };
      }
    choices.push(best);
  }
  const best = choices.reduce((a, b) => (a.total <= b.total ? a : b));
  return { choices, best, near: choices.filter((c) => c.total - best.total <= 1 + 1e-9) };
}

export function stopDuel(plan, shift, gap) {
  const rival = plan.stints[1].start + shift;
  if (rival < 2 || rival > plan.distance || !Number.isInteger(shift) || !Number.isFinite(gap))
    return null;
  const lap = Math.max(rival, plan.stints[1].start);
  const original = simulate(plan).rows[lap - 1];
  const challenger = simulate({ ...plan, stints: [plan.stints[0], { ...plan.stints[1], start: rival }] })
    .rows[lap - 1];
  return { lap, rival, delta: gap + challenger.total - original.total };
}
