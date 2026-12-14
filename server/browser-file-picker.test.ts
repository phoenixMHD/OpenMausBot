import { mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { uploadThroughPicker } from './browser-file-picker.ts';
import type { Cdp, CdpListeners } from './browser-sites.ts';

const folders: string[] = [];
afterEach(() => { for (const folder of folders.splice(0)) rmSync(folder, { recursive: true, force: true }); });
function file() { const folder = mkdtempSync(join(tmpdir(), 'picker-')); folders.push(folder); const path = join(folder, 'approved.png'); writeFileSync(path, 'fixture'); return path; }
function fixture() {
  let events: CdpListeners = {};
  const calls: Array<{ method: string; params?: Record<string, unknown>; session?: string }> = [];
  const cdp: Cdp = { close: vi.fn(), send: vi.fn(async (method, params, session) => {
    calls.push({ method, params, session });
    if (method === 'Target.setAutoAttach') events.event?.({ method: 'Target.attachedToTarget', params: { targetInfo: { type: 'page' }, sessionId: 'own-page' } });
    return {};
  }) };
  const connect = async (_url: string, _timeout?: number, listeners?: CdpListeners) => { events = listeners ?? {}; return cdp; };
  const choose = () => events.event?.({ method: 'Page.fileChooserOpened', params: { backendNodeId: 27, mode: 'selectSingle' }, sessionId: 'own-page' });
  return { connect, choose, cdp, calls };
}

describe('detached upload pickers', () => {
  it('refuses a remote browser connection before clicking', async () => {
    const click = vi.fn();
    await expect(uploadThroughPicker('ws://another-host/devtools/browser/x', [file()], click)).rejects.toThrow('own local');
    expect(click).not.toHaveBeenCalled();
  });
  it('arms interception before one click and sends files only to the chooser page', async () => {
    const f = fixture(), path = file();
    const click = vi.fn(async () => {
      expect(f.calls).toContainEqual({ method: 'Page.setInterceptFileChooserDialog', params: { enabled: true }, session: 'own-page' });
      f.choose();
    });
    await uploadThroughPicker('ws://127.0.0.1:9222/devtools/browser/x', [path], click, f.connect);
    expect(click).toHaveBeenCalledTimes(1);
    expect(f.calls).toContainEqual({ method: 'DOM.setFileInputFiles', params: { files: [path], backendNodeId: 27 }, session: 'own-page' });
    expect(f.calls.at(-1)).toEqual({ method: 'Page.setInterceptFileChooserDialog', params: { enabled: false }, session: 'own-page' });
    expect(f.cdp.close).toHaveBeenCalledOnce();
  });
  it('cleans up a failed click without repeating it or uploading', async () => {
    const f = fixture(), click = vi.fn(async () => { throw Error('button unavailable'); });
    await expect(uploadThroughPicker('ws://127.0.0.1:9222/devtools/browser/x', [file()], click, f.connect)).rejects.toThrow('button unavailable');
    expect(click).toHaveBeenCalledTimes(1);
    expect(f.calls.some(call => call.method === 'DOM.setFileInputFiles')).toBe(false);
    expect(f.cdp.close).toHaveBeenCalledOnce();
  });
  it('cancels an opened single-file picker when given too many files', async () => {
    const f = fixture(), click = vi.fn(async () => { f.choose(); });
    await expect(uploadThroughPicker('ws://127.0.0.1:9222/devtools/browser/x', [file(), file()], click, f.connect)).rejects.toThrow('accepts one file');
    expect(click).toHaveBeenCalledTimes(1);
    expect(f.calls.filter(call => call.method === 'DOM.setFileInputFiles')).toEqual([
      { method: 'DOM.setFileInputFiles', params: { files: [], backendNodeId: 27 }, session: 'own-page' },
    ]);
    expect(f.cdp.close).toHaveBeenCalledOnce();
  });

});
