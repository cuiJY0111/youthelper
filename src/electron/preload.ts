/** 预加载脚本：把主进程的能力安全地暴露给界面。 */

import { contextBridge, ipcRenderer } from 'electron';

contextBridge.exposeInMainWorld('yhNative', {
  platform: 'electron',
  tts: (text: string, voice: string) => ipcRenderer.invoke('yh:tts', text, voice),
  systemTts: (text: string) => ipcRenderer.invoke('yh:system-tts', text),
  config: {
    read: () => ipcRenderer.invoke('yh:config:read'),
    write: (data: any) => ipcRenderer.invoke('yh:config:write', data),
    clear: () => ipcRenderer.invoke('yh:config:clear'),
  },
  cache: {
    read: () => ipcRenderer.invoke('yh:cache:read'),
    write: (entries: any[]) => ipcRenderer.invoke('yh:cache:write', entries),
    clear: () => ipcRenderer.invoke('yh:cache:clear'),
  },
  autostart: (enable: boolean) => ipcRenderer.invoke('yh:autostart', enable),
  autostartGet: () => ipcRenderer.invoke('yh:autostart:get'),
  quit: () => ipcRenderer.invoke('yh:quit'),
  openExternal: (url: string) => ipcRenderer.invoke('yh:open-external', url),
  clipboardWrite: (text: string) => ipcRenderer.invoke('yh:clipboard:write', text),
});
