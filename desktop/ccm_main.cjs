const {app, BrowserWindow, WebContentsView, ipcMain} = require('electron');
const {join,resolve} = require('node:path');
const {execFile} = require('node:child_process');
const root=resolve(__dirname,'../codex_ccm');
const owner=new Map(),panels=new Map();
const uuid=/(?:^|[:/])([a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12})$/i;
if(process.env.CCM_TEST_MODE==='1')ipcMain.on('ccm:ready',e=>console.log('CCM bridge ready',e.sender.id));
app.on('session-created',ses=>{
  ses.registerPreloadScript({type:'frame',filePath:join(__dirname,'ccm_ring.cjs')});
});
function close(item){
 if(!item||owner.get(item.winId)!==item)return;
 owner.delete(item.winId);
 const {win,view,resize}=item;
 panels.delete(item.panelId);
 win.off('resize',resize);
 win.off('closed',item.dispose);
 if(!win.isDestroyed())win.webContents.off('did-start-loading',item.dispose);
 if(!win.isDestroyed()){
   win.contentView.removeChildView(view);
   if(!win.webContents.isDestroyed())win.webContents.send('ccm:closed');
 }
 if(!view.webContents.isDestroyed())view.webContents.close();
}
function toggle(win,id){
 const old=owner.get(win.id);
 if(old){close(old);if(old.id===id)return}
 const view=new WebContentsView({webPreferences:{partition:'ccm-panel',sandbox:true,contextIsolation:true,nodeIntegration:false,preload:join(__dirname,'ccm_panel.cjs')}});
 const wc=view.webContents;
 wc.setWindowOpenHandler(()=>({action:'deny'}));
 wc.on('will-navigate',e=>e.preventDefault());
 wc.session.setPermissionRequestHandler((wc,p,cb)=>cb(false));
 const resize=()=>{
   if(win.isDestroyed())return;
   const [w,h]=win.getContentSize(),width=Math.min(w,Math.max(400,Math.min(560,Math.round(w*.4))));
   win.webContents.send('ccm:layout',id,w-width>=680?width:0);
   view.setBounds({x:w-width,y:44,width,height:Math.max(1,h-44)});
 };
 const item={win,id,view,resize,winId:win.id,panelId:wc.id,dispose:()=>close(item)};
 owner.set(win.id,item);panels.set(wc.id,item);
 win.contentView.addChildView(view);
 win.webContents.once('did-start-loading',item.dispose);
 wc.once('render-process-gone',item.dispose);
 win.on('resize',resize);win.once('closed',item.dispose);resize();
 wc.loadFile(join(root,'usage.html')).catch(()=>close(item));
}
ipcMain.on('ccm:toggle',(e,value)=>{
 const win=BrowserWindow.fromWebContents(e.sender);
 if(!win||win.webContents!==e.sender||e.senderFrame!==e.sender.mainFrame||!e.sender.getURL().startsWith('app://-/'))return;
 const id=typeof value==='string' && value.match(uuid)?.[1];
 if(id)toggle(win,id);
});
ipcMain.on('ccm:leave',e=>{
 const win=BrowserWindow.fromWebContents(e.sender);
 if(win?.webContents===e.sender)close(owner.get(win.id));
});
ipcMain.on('ccm:close',e=>close(panels.get(e.sender.id)));
ipcMain.handle('ccm:request',async(e,op,ids)=>{
 const item=panels.get(e.sender.id);
 if(!item||e.senderFrame!==e.sender.mainFrame||!['status','limits','enable','disable','preview','hide','restore','cancel'].includes(op)
   ||!Array.isArray(ids)||ids.length>100||ids.some(id=>typeof id!=='string'||!/^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,180}$/.test(id)))throw Error('Invalid CCM request');
 const env={...process.env,CODEX_THREAD_ID:item.id,CCM_LAST_TAG:item.tag||''};
 if(op!=='status'&&op!=='limits'){
   if(!item.revision||item.writing)return {error:'Обновите список перед изменением.'};
   env.CCM_REVISION=item.revision;
   item.writing=true;
 }

 return new Promise(resolve=>{
   execFile(process.env.CCM_PYTHON||'python',['-X','utf8','-I','-m','codex_ccm.panel',op,...ids],
     {env,cwd:root,windowsHide:true,timeout:30000,maxBuffer:8*1024*1024},(err,out)=>{
       if(op!=='status'&&op!=='limits')item.writing=false;
       if(err)return resolve({error:'Не удалось получить данные сессии.'});
       try{
         const value=JSON.parse(out);
         if(op==='status'&&value.tag){item.tag=value.tag;item.revision=value.revision}
         if(value.ok||value.error)item.tag='';
         resolve(value);
       }catch{return resolve({error:'Ответ CCM не распознан.'})}
     });
 });
});
