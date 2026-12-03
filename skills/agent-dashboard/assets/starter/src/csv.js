import { csvParseRows } from 'd3-dsv';

export function readCsv(source, { numbers = [], required = [] } = {}) {
  const [headers, ...records] = csvParseRows(source.replace(/^\uFEFF/, ''));
  if (!headers?.length || headers.some(h => !h) || new Set(headers).size !== headers.length)
    throw new Error('CSV needs unique, nonempty column names.');
  for (const key of [...numbers, ...required]) {
    if (!headers.includes(key)) throw new Error('Missing CSV column: ' + key);
  }
  const numeric = new Set(numbers);
  return records.flatMap((cells, index) => {
    if (cells.length === 1 && cells[0] === '') return [];
    if (cells.length !== headers.length) throw new Error('Wrong field count in record ' + (index + 2));
    return [Object.fromEntries(headers.map((key, i) => {
      const raw = cells[i];
      if (!numeric.has(key)) return [key, raw];
      const value = raw.trim() === '' ? null : Number(raw);
      if (value !== null && !Number.isFinite(value))
        throw new Error('Invalid ' + key + ' in record ' + (index + 2));
      return [key, value];
    }))];
  });
}
