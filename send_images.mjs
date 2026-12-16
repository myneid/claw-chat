// Use the SDK from the same installation as the user's CLI.
import { readFileSync, realpathSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { pathToFileURL } from 'node:url';
const sdk = join(dirname(realpathSync(process.argv[2])), 'dist/plugin-sdk/gateway-runtime.js');
const { callGatewayFromCli } = await import(pathToFileURL(sdk));
if (typeof callGatewayFromCli !== 'function') throw Error('Unsupported Gateway SDK');
if (process.argv[3] !== '--check') {
  const params = JSON.parse(readFileSync(0, 'utf8'));
  const result = await callGatewayFromCli('agent', {json:true, expectFinal:true, timeout:'600000'}, params);
  process.stdout.write(JSON.stringify(result));
}
