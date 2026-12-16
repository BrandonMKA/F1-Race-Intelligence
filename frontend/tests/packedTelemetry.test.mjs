import test from 'node:test';
import assert from 'node:assert/strict';
import {expandColumns} from '../src/utils/packedTelemetry.mjs';
const record={encoding:'columns-v1',duration:10,columns:{t:[0,1],speed:[100,110],throttle:[null,80],brake:[0,0],n_gear:[3,4],rpm:[5000,6000]}};
test('round trip columns',()=>assert.equal(expandColumns(record).samples[0].throttle,null));
test('reject unequal lengths',()=>assert.throws(()=>expandColumns({...record,columns:{...record.columns,t:[0]}})));
