const {ipcRenderer,contextBridge}=require('electron');
contextBridge.exposeInMainWorld('ccmPanel',{
  request:(operation,ids=[])=>ipcRenderer.invoke('ccm:request',operation,ids),
  close:()=>ipcRenderer.send('ccm:close')
});
