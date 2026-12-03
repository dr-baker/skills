import assert from 'node:assert/strict'
import test from 'node:test'
import { readCsv } from '../src/csv.js'

test('CSV preserves a quoted name, a negative measurement, a true zero and an unreported value', () => {
  const rows = readCsv('name,hours\r\n"North, Field",-4\r\nSouth,0\r\nWest, ', { numbers: ['hours'] })
  assert.deepEqual(rows, [{name:'North, Field',hours:-4},{name:'South',hours:0},{name:'West',hours:null}])
  assert.throws(() => readCsv('name,hours\nWest,unknown', { numbers: ['hours'] }), /Invalid hours/)
})
