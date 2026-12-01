import { mkdirSync, readFileSync, writeFileSync, renameSync } from 'node:fs';
import { isAbsolute, join } from 'node:path';
import { createInterface } from 'node:readline';

const state = process.env.LEAD_PILOT_STATE;
if (!state || !isAbsolute(state)) throw new Error('LEAD_PILOT_STATE must name an absolute pilot-only directory.');
mkdirSync(state, { recursive: true, mode: 0o700 });

const businesses = [
  { id: 'fixture-wholesale', fixture: true, name: 'Example Wholesale', city: 'Sulaymaniyah',
    category: 'FMCG distribution', eligible: true, email: 'office@wholesale.example',
    evidence: [{ url: 'https://wholesale.example/about', text: 'Synthetic test company. We distribute packaged food to retailers in Sulaymaniyah.' },
      { url: 'https://wholesale.example/contact', text: 'Synthetic published company contact: office@wholesale.example. Preferred language: English.' }] },
  { id: 'fixture-news', fixture: true, name: 'Example News', city: 'Sulaymaniyah',
    category: 'News publisher', eligible: false, email: null,
    evidence: [{ url: 'https://news.example/story', text: 'Synthetic news report about kerosene sales. The publisher is reporting on sellers, not a distribution prospect.' }] },
  { id: 'fixture-hiring', fixture: true, name: 'Example Logistics', city: 'Erbil',
    eligible: false, email: null,
    evidence: [{ url: 'https://jobs.example/vacancy/42', text: 'Synthetic vacancy: Example Logistics in Erbil is hiring a warehouse supervisor. Send CVs only to careers@logistics.example. This is a recruitment inbox, not a general business contact. No company website, manager name or sales email is given.' }] },
];
const evidenceView = ({ eligible: _eligible, category: _category, ...business }) => business;
const byId = id => {
  const business = businesses.find(row => row.id === id);
  if (!business) throw new Error('Unknown fixture business.');
  return business;
};
const draftsFile = join(state, 'drafts.json');
const drafts = () => {
  try { return JSON.parse(readFileSync(draftsFile, 'utf8')); }
  catch (error) { if (error.code === 'ENOENT') return []; throw error; }
};
const noArgs = { type: 'object', properties: {}, additionalProperties: false };
const idSchema = { type: 'string', enum: businesses.map(row => row.id) };
const tools = [
  { name: 'list_businesses', description: 'List synthetic LEAD pilot businesses. These are test fixtures, not researched real prospects.', inputSchema: noArgs },
  { name: 'get_business', description: 'Read synthetic business and public-source evidence for the isolated pilot.', inputSchema: { type: 'object', properties: { business_id: idSchema }, required: ['business_id'], additionalProperties: false } },
  { name: 'get_team_metrics', description: 'Read test fixture counts only. No live employee metrics.', inputSchema: noArgs },
  { name: 'get_draft', description: 'Read the actual saved fixture draft for review; never sends.', inputSchema: { type: 'object', properties: { business_id: idSchema }, required: ['business_id'], additionalProperties: false } },
  { name: 'save_draft', description: 'Save a draft for an eligible synthetic business in the local pilot folder. Never sends a message.',
    inputSchema: { type: 'object', properties: { business_id: idSchema, text: { type: 'string', minLength: 1, maxLength: 2000 } }, required: ['business_id', 'text'], additionalProperties: false } },
];

function call(name, args) {
  if (!args || typeof args !== 'object' || Array.isArray(args)) throw new Error('Expected an argument object.');
  const tool = tools.find(row => row.name === name);
  if (!tool) throw new Error('Unsupported tool. Sending, production writes, secrets and account connections are unavailable.');
  if (Object.keys(args).some(key => !Object.hasOwn(tool.inputSchema.properties, key))) throw new Error('Unknown argument.');
  if (name === 'list_businesses') return { fixture: true, businesses: businesses.map(evidenceView) };
  if (name === 'get_business') return evidenceView(byId(args.business_id));
  if (name === 'get_team_metrics') return { fixture: true, businesses: businesses.length, eligible: 1, drafts: drafts().length, contacted: 0, live_connected: false };
  if (name === 'get_draft') { byId(args.business_id); return { fixture: true, draft: drafts().find(row => row.business_id === args.business_id) ?? null }; }
  const business = byId(args.business_id);
  if (!business.eligible) throw new Error('This fixture is not an eligible business.');
  if (typeof args.text !== 'string' || !args.text.trim() || args.text.length > 2000) throw new Error('Draft must contain 1–2000 characters.');
  const rows = drafts();
  const row = { business_id: business.id, text: args.text.trim(), saved_at: new Date().toISOString(), sent: false, fixture: true };
  const index = rows.findIndex(item => item.business_id === business.id);
  if (index === -1) rows.push(row); else rows[index] = row;
  const temporary = `${draftsFile}.${process.pid}.tmp`;
  writeFileSync(temporary, JSON.stringify(rows, null, 2) + '\n', { mode: 0o600 });
  renameSync(temporary, draftsFile);
  return { fixture: true, saved: true, sent: false, business_id: business.id };
}

const lines = createInterface({ input: process.stdin });
for await (const line of lines) {
  let message;
  try { message = JSON.parse(line); }
  catch { process.stdout.write(JSON.stringify({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'Invalid JSON.' } }) + '\n'); continue; }
  if (message.id === undefined) continue;
  const response = { jsonrpc: '2.0', id: message.id };
  if (message.method === 'initialize') response.result = { protocolVersion: '2024-11-05', capabilities: { tools: {} }, serverInfo: { name: 'lead-pilot', version: '1.0.0' } };
  else if (message.method === 'ping') response.result = {};
  else if (message.method === 'tools/list') response.result = { tools };
  else if (message.method === 'tools/call') {
    try {
      const result = call(message.params?.name, message.params?.arguments ?? {});
      response.result = { content: [{ type: 'text', text: JSON.stringify(result) }], structuredContent: result };
    } catch (error) { response.result = { isError: true, content: [{ type: 'text', text: error.message }] }; }
  } else response.error = { code: -32601, message: 'Method not found.' };
  process.stdout.write(JSON.stringify(response) + '\n');
}
