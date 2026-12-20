const {contextBridge,ipcRenderer,webFrame} = require('electron');
if (process.isMainFrame && location.protocol==='app:' && location.hostname==='-') {
  ipcRenderer.send('ccm:ready');
  let opened,offset=0,previous='';
  const ring=()=>Array.from(document.querySelectorAll('[data-ccm-thread]')).find(e=>e.dataset.ccmThread===opened);
  function layout(width){
    const root=document.getElementById('root');
    if(!root)return;
    if(!offset)previous=root.style.maxWidth;
    offset=width;
    root.style.maxWidth=width?'calc(100% - '+Math.ceil(width/webFrame.getZoomFactor())+'px)':previous;
  }
  contextBridge.exposeInMainWorld('ccmShell',{toggle(id){
    if(typeof id==='string'&&id.length<=160)ipcRenderer.send('ccm:toggle',id);
  }});
  ipcRenderer.on('ccm:layout',(_,id,width)=>{
    opened=id;
    ring()?.setAttribute('aria-expanded','true');
    layout(width);
  });
  ipcRenderer.on('ccm:closed',()=>{
    ring()?.setAttribute('aria-expanded','false');
    opened=null;
    layout(0);
  });
  window.addEventListener('keydown',e=>{
    if(opened&&e.key==='Escape'){e.preventDefault();e.stopPropagation();ipcRenderer.send('ccm:leave')}
  },true);
  const watch=new MutationObserver(()=>{
    if(!opened)return;
    const current=ring();
    if(!current){ipcRenderer.send('ccm:leave');opened=null}
    else if(current.getAttribute('aria-expanded')!=='true')current.setAttribute('aria-expanded','true');
  });
  window.addEventListener('DOMContentLoaded',()=>watch.observe(document.documentElement,{subtree:true,childList:true,attributes:true,attributeFilter:['data-ccm-thread']}));
}
