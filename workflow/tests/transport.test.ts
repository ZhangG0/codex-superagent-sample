import test from 'node:test';
import assert from 'node:assert/strict';
import {CommandTransport} from '../runtime.ts';
const command=[process.execPath,'-e',`process.stdin.resume();setTimeout(()=>console.log(JSON.stringify({outcome:'completed'})),80)`];
test('execution observation permits a disabled deadline; bounded utility commands still time out',async()=>{
 assert.equal((await new CommandTransport(command,0).invoke({})).outcome,'completed');
 await assert.rejects(new CommandTransport(command,10).invoke({}),/timed out/);
});
