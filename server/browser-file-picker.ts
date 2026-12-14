import { localDevToolsUrl } from './browser-dialogs.ts';
import { connectCdp, type Cdp, type CdpListeners } from './browser-sites.ts';
import { checkUploadPaths } from './browser/cdp/files.ts';

/** agent-browser 0.39 cannot target detached file inputs; Chrome's chooser event supplies their backend node instead. */
export async function uploadThroughPicker(url: unknown, files: string[], click: () => Promise<void>, connect = connectCdp): Promise<void> {
  const local = localDevToolsUrl(url);
  if (!local) throw new Error('This browser did not expose its own local file picker connection.');
  if (files.length < 1 || files.length > 10) throw new Error('Choose one to ten files.');
  checkUploadPaths(files);
  let chosen: { node: number; session: string; multiple: boolean } | null = null;
  let opened: () => void = () => {};
  const picker = new Promise<void>((resolve) => { opened = resolve; });
  const attaching = new Set<Promise<unknown>>();
  const sessions = new Set<string>();
  let cdp: Cdp | null = null;
  const listeners: CdpListeners = {
    event: ({ method, params, sessionId }) => {
      const target = params?.targetInfo as { type?: string } | undefined;
      if (method === 'Target.attachedToTarget' && target?.type === 'page' && typeof params?.sessionId === 'string') {
        const session = params.sessionId;
        sessions.add(session);
        const ready = cdp!.send('Page.enable', {}, session)
          .then(() => cdp!.send('Page.setInterceptFileChooserDialog', { enabled: true }, session));
        attaching.add(ready);
      } else if (method === 'Page.fileChooserOpened' && sessionId && sessions.has(sessionId) && typeof params?.backendNodeId === 'number') {
        chosen = { node: params.backendNodeId, session: sessionId, multiple: params.mode === 'selectMultiple' };
        opened();
      }
    },
  };
  cdp = await connect(local, 5000, listeners);
  let timer: NodeJS.Timeout | undefined;
  let supplied = false;
  try {
    await cdp.send('Target.setAutoAttach', { autoAttach: true, waitForDebuggerOnStart: false, flatten: true });
    await Promise.all(attaching);
    await click();
    await Promise.race([picker, new Promise<void>((resolve) => { timer = setTimeout(resolve, 1500); })]);
    const selected = chosen as { node: number; session: string; multiple: boolean } | null;
    if (!selected) throw new Error('The upload control did not open a file picker. No file was uploaded.');
    if (files.length > 1 && !selected.multiple) throw new Error('This file picker accepts one file.');
    await cdp.send('DOM.setFileInputFiles', { files, backendNodeId: selected.node }, selected.session);
    supplied = true;
  } finally {
    clearTimeout(timer);
    const pending = chosen as { node: number; session: string } | null;
    if (pending && !supplied) await cdp.send('DOM.setFileInputFiles', { files: [], backendNodeId: pending.node }, pending.session).catch(() => undefined);
    await Promise.allSettled([...sessions].map(session => cdp!.send('Page.setInterceptFileChooserDialog', { enabled: false }, session)));
    cdp.close();
  }
}
