export function standings(archive, mode) {
  return archive.frames.map((frame) => {
    const rows = archive[mode]
      .filter((row) => Object.hasOwn(frame[mode], row.key))
      .map((row) => ({ ...row, points: frame[mode][row.key] }))
      .sort((a, b) => b.points - a.points || a.name.localeCompare(b.name));
    let rank = 1;
    for (const [index, row] of rows.entries()) {
      if (index && rows[index - 1].points !== row.points) rank = index + 1;
      row.rank = rank;
    }
    return { round: frame.round, rows, gap: rows.length > 1 ? rows[0].points - rows[1].points : null };
  });
}
export function battleSeries(frames, a, b) {
  return frames.map(({ round, rows }) => {
    const left = rows.find((r) => r.key === a),
      right = rows.find((r) => r.key === b);
    return { round, gap: left && right ? left.points - right.points : null };
  });
}
export function seasonSummary(frames) {
  const valid = frames.filter((f) => f.gap != null);
  return {
    leaders: new Set(frames.flatMap((f) => f.rows.filter((r) => r.rank === 1).map((r) => r.key))).size,
    close: valid.length ? Math.min(...valid.map((f) => f.gap)) : null,
    last: frames.at(-1)?.gap ?? null,
  };
}
export function finishHistory(rows) {
  const races = new Map();
  for (const r of rows) {
    if (!races.has(r.event_id)) races.set(r.event_id, { ...r, entries: [] });
    races.get(r.event_id).entries.push(r);
  }
  return [...races.values()]
    .sort((a, b) => a.season - b.season || a.round_number - b.round_number)
    .map((r) => {
      const best = (field) => {
        const values = r.entries.map((e) => e[field]).filter((n) => Number.isInteger(n) && n > 0);
        return values.length ? Math.min(...values) : null;
      };
      return { ...r, grid: best('grid_position'), finish: best('finish_position') };
    });
}
