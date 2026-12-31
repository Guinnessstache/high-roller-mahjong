import asyncio, json, urllib.request, collections, sys
from lib import *
SNAP="""([view,cam,look])=>{const w=__mahjong.world,v=__mahjong.view; if(v.camView!==view) v.setCameraView(view);
 snapTiles();
 if(view==='orbit'){const a=v.mySeat*Math.PI/2,V=w.camera.position.constructor; const tw=(x,y,z)=>new V(x*Math.cos(a)+z*Math.sin(a),y,-x*Math.sin(a)+z*Math.cos(a)); w.controls.enableDamping=false; w.camera.position.copy(tw(...cam)); w.controls.target.copy(tw(...look)); w.controls.update();}
 else {w.camera.position.copy(w.camGoal.pos); w.camLook.copy(w.camGoal.look);}
 step(25,.05); still(); document.querySelectorAll('#cam-seg button').forEach(b=>b.classList.toggle('active',b.dataset.cam===(view==='orbit'?'orbit':view)))}"""
async def snap(pg,path,view='seat',cam=None,look=None):
    await pg.evaluate(SNAP,[view,cam,look]); await pg.wait_for_timeout(500); await pg.evaluate("still()"); await pg.screenshot(path=path); print('shot',path,flush=True)
def ask(code,seat): return json.loads(urllib.request.urlopen(f'http://localhost:3312/?code={code}&seat={seat}').read())
VIEWS={'free1':('orbit',(0,1.62,1.12),(0,.98,0)),'free2':('orbit',(1.25,1.62,1.35),(-.1,.92,-.1)),'wide':('orbit',(1.9,2.3,2.2),(0,1.0,-.2))}
async def main():
    async with async_playwright() as p:
        b,pg=await open(p,1920,1080)
        await pg.fill('#name-input','Jason'); await pg.click('#solo-btn')
        n=collections.Counter(); best=0
        t0=time.time()
        while time.time()-t0<560 and not (best>=2 and n['mid']>=2 and n['hint']>=1):
            await pg.wait_for_timeout(100)
            st=await pg.evaluate("(()=>{const s=__mahjong.app.state;return s&&{l:s.you.legal,code:__mahjong.app.code,seat:s.you.seat,ph:s.table.phase,h:s.table.handNumber,n:s.table.seats.reduce((a,x)=>a+(x?x.discards.length:0),0),m:s.table.seats.reduce((a,x)=>a+(x?x.melds.length:0),0),busy:__mahjong.view.processing||__mahjong.view.queue.length,r:s.table.result||s.table.lastResult||null}})()")
            if not st or st['busy']: continue
            if st['ph']=='over' and n['h%d'%st['h']]==0:
                n['h%d'%st['h']]=1
                title=await pg.evaluate("(()=>{const e=document.getElementById('results');return e.classList.contains('hidden')?'':e.innerText})()")
                if not title: n['h%d'%st['h']]=0; continue
                print(st['h'],title.replace('\n',' | ')[:200],flush=True)
                if 'win' in title.lower(): 
                    mine='You' in title.split('\n')[0] or 'Jason' in title.split('\n')[0]
                    await snap(pg,f"res_{'me' if mine else 'bot'}_{st['h']}.png") if mine else None; best+=mine
                continue
            l=st['l']
            if not l or st['ph']=='over': continue
            if l['type']=='turn':
                hint=await pg.evaluate("document.querySelectorAll('#my-hand .ready, #my-hand .hint, #my-hand [class*=ready]').length")
                if hint and n['hint']<2: n['hint']+=1; await snap(pg,f"hint{n['hint']}.png")
                if st['n']>=26 and st['m']>=2 and n['mid']<2 and n['midh']!=st['h']:
                    n['midh']=st['h']; n['mid']+=1; k=n['mid']
                    await snap(pg,f'mid{k}.png')
                    await snap(pg,f'over{k}.png','overhead')
                    for nm,(vw,c,lk) in VIEWS.items(): await snap(pg,f'{nm}_{k}.png',vw,c,lk)
                    await pg.evaluate("__mahjong.view.setCameraView('seat')")
            elif st['n']>=8 and l.get('pung') and n['claim']<3:
                n['claim']+=1; await snap(pg,f"claim{n['claim']}.png")
            d=ask(st['code'],st['seat'])
            if d and 'action' in d:
                x=d.get('data') or {}
                await pg.evaluate("([a,x])=>__mahjong.socket.emit('act',{action:a,...x})",[d['action'],x])
                await pg.wait_for_timeout(120)
        print(dict(n)); await b.close()
asyncio.run(main())
