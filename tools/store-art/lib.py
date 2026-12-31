import asyncio, base64, time
from playwright.async_api import async_playwright
ARGS=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']
# stop the render loop; the game logic then only advances when we call step()/still()
INIT="""try{localStorage.setItem('hr_quality','high');localStorage.setItem('hr_people','1');localStorage.setItem('hr_amb','0');localStorage.setItem('hr_sfx','0');localStorage.setItem('hr_name','Jason')}catch(e){}"""
SETUP="""()=>{const w=__mahjong.world,v=__mahjong.view; v.instant=true; w.slowSecs=-1e9;
 w.renderer.setAnimationLoop(null);
 w._real=w.composer.render.bind(w.composer);
 window.step=(n=1,dt=0.05)=>{for(let i=0;i<n;i++){w.time+=dt; w.updateCamera(dt); w.casino.update(w.time,dt); for(const f of w.updaters) f(dt,w.time);} };
 window.snapTiles=()=>{for(const t of v.tiles) t.setTarget(t.target.pos,t.target.quat,true)};
 window.still=()=>{w.renderer.setPixelRatio(window.devicePixelRatio);w.composer.setPixelRatio(window.devicePixelRatio);w._real();w.labelRenderer.render(w.scene,w.camera)};
 setInterval(()=>step(1,0.05),100);}"""
open_=open
async def open(p,w,h,dpr=1,url='http://localhost:3311/'):
    b=await p.chromium.launch(args=ARGS)
    c=await b.new_context(viewport={'width':w,'height':h},device_scale_factor=dpr)
    pg=await c.new_page(); pg.set_default_timeout(600000)
    pg.on('pageerror',lambda e:print('PAGEERR',e))
    await pg.add_init_script(INIT); await pg.goto(url)
    await pg.wait_for_function("window.__mahjong && __mahjong.socket.connected")
    await pg.evaluate(SETUP)
    return b,pg
async def grab(pg,path):
    t=time.time(); 
    d=await pg.evaluate("()=>{step(1,0.0001);still();return __mahjong.world.renderer.domElement.toDataURL('image/png')}")
    import builtins
    with builtins.open(path,'wb') as f: f.write(base64.b64decode(d.split(',')[1]))
    print(path,round(time.time()-t,1),'s')
