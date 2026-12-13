import { spawn } from 'node:child_process';
import { createServer } from 'node:net';
import { join } from 'node:path';
import { setup, pilotDir, ports, root } from './setup.mjs';

setup();
for (const port of Object.values(ports)) {
  await new Promise((resolve, reject) => {
    const probe = createServer();
    probe.once('error', () => reject(new Error(`Pilot port ${port} is already occupied. No service was stopped.`)));
    probe.listen(port, '127.0.0.1', () => probe.close(resolve));
  });
}
const env = Object.fromEntries(['PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'TMPDIR', 'LANG'].flatMap(key => process.env[key] ? [[key, process.env[key]]] : []));
Object.assign(env, { OMB_DATA_DIR: pilotDir, OMB_PORT: String(ports.server), OMB_UI_PORT: String(ports.ui),
  OMB_WEBHOOK_PORT: String(ports.webhook), OMB_HELPER_INSTANCE: '', TZ: 'Asia/Baghdad' });
const children = [];
let stopping = false;
function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  process.exitCode = code;
  for (const child of children) if (child.exitCode === null) child.kill('SIGTERM');
}
for (const args of [['server/dev-server.ts'], [join('node_modules', 'vite', 'bin', 'vite.js'), '--strictPort']]) {
  const child = spawn(process.execPath, args, { cwd: root, env, stdio: 'inherit' });
  children.push(child);
  child.once('error', error => { console.error(error.message); stop(1); });
  child.once('exit', code => { if (!stopping) stop(code || 1); });
}
process.on('SIGINT', () => stop());
process.on('SIGTERM', () => stop());
console.log(`LEAD Company Pilot: http://127.0.0.1:${ports.ui}`);
console.log('Ctrl-C stops only this interface. Daily automation stays with the separate LEAD Employees worker.');
