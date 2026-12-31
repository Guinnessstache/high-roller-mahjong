import asyncio, sys, json, re
from lib import *
from builtins import open
import numpy as np, cv2
from PIL import Image, ImageFilter
async def patch(ctx):
    async def h(route):
        r=await route.fetch(); s=await r.text(); u=route.request.url
        def rep(a,b):
            nonlocal s
            assert a in s,(u,a); s=s.replace(a,b)
        if 'tileFaces' in u:
            rep("c.width = COLS * CELL_W; c.height = ROWS * CELL_H;","c.width = COLS * CELL_W * 4; c.height = ROWS * CELL_H * 4;")
            rep("x.clearRect(0, 0, c.width, c.height);","x.scale(4, 4);")
            rep("texture.anisotropy = 8","texture.anisotropy = 16")
        elif 'textures' in u:
            rep("ctx.fillText('麻雀', 0, 0);","")
            rep("export function neonTexture(text, color,","export function neonTexture(_t, color,"); rep("  const [c, ctx] = canvas(w, h);\n  ctx.clearRect(0, 0, w, h);","  const text=''; border=false; const [c, ctx] = canvas(w, h);\n  ctx.clearRect(0, 0, w, h);")
        elif 'people' in u:
            rep('pitch = 0.15;','pitch = 0.0;')
        else:
            rep("y: 4.3 + (i % 3) * 0.35","y: (i % 2 ? 2.0 : 2.35) + (i % 3) * 0.28")
        await route.fulfill(response=r,body=s)
    await ctx.route(re.compile(r'/js/scene/(tileFaces|textures|casino|people)\.js'),h)
# hand shown in the art: three each of the dragons, a bird and circles
HAND=[31,31,31,32,32,32,33,33,33,27,27,27,18,18]
POSE="""([hand])=>{const w=__mahjong.world,v=__mahjong.view; v.instant=true; const me=v.mySeat;
 w.controls.enabled=false; w.camMode='x';
 v.seats[me].avatar.group.visible=false; v.seats[me].chair.visible=false;
 const vm=v.vm, s=vm.seats[me]; const ids=[...s.hand]; 
 // extra tiles from the wall fill the hand to 14
 v.seats.forEach(x=>{x.label.obj.visible=false}); w.table.turnBar.visible=false; w.table.dealerMarker.visible=false;}"""
async def main(shots):
    async with async_playwright() as p:
        b=await p.chromium.launch(args=ARGS)
        for name,W,H,dpr,cam,look,fov,opt in shots:
            c=await b.new_context(viewport={'width':W,'height':H},device_scale_factor=dpr)
            await patch(c); pg=await c.new_page(); pg.set_default_timeout(600000)
            pg.on('pageerror',lambda e:print('PAGEERR',e))
            await pg.add_init_script(INIT.replace("localStorage.setItem('hr_amb'","localStorage.setItem('mj_corners','0');localStorage.setItem('hr_amb'"))
            await pg.goto('http://localhost:3311/'); await pg.wait_for_function("window.__mahjong && __mahjong.socket.connected")
            await pg.evaluate(SETUP); await pg.fill('#name-input','Jason'); await pg.click('#solo-btn')
            await pg.wait_for_function("__mahjong.app.state && ['turn','claim'].includes(__mahjong.app.state.table.phase) && __mahjong.view.vm && __mahjong.view.seats.every(s=>s.avatar.rig)")
            await pg.wait_for_timeout(3000)
            await pg.evaluate("import('three').then(T=>{window.T3=T;return 1})")
            r=await pg.evaluate("""([hand,cam,look,fov,opt])=>{
              const {world:w,view:v}=__mahjong, me=v.mySeat, a=me*Math.PI/2, V=w.camera.position.constructor, Q=w.camera.quaternion.constructor;
              for(let i=1;i<1000;i++) clearInterval(i);
              const tw=(x,z,y)=>new V(x*Math.cos(a)+z*Math.sin(a),y,-x*Math.sin(a)+z*Math.cos(a));
              snapTiles(); w.camMode='x';
              v.seats[me].avatar.group.visible=false; v.seats[me].chair.visible=false;
              const camPos=tw(cam[0],cam[2],cam[1]);
              v.seats.forEach(s=>{const av=s.avatar;av.name='';av.rigKey='';av.pickRig()});
              (opt.cast||['f020','m008','f014']).forEach((code,i)=>{const s=v.seats[(me+[2,3,1][i])%4], av=s.avatar; for(let k=0;k<800&&av.rigCode!==code;k++){av.name='q'+i+'_'+k; av.rigKey=''; av.pickRig();} if(av.rigCode!==code)console.log('cast fail',code,av.rigCode)});
              step(3);
              for(let i=0;i<80;i++) v.seats.forEach(s=>{s.avatar.t=opt.t??2; s.avatar.lookAt=camPos.clone(); s.avatar.state='idle'; s.avatar.update(.05,w.camera,false)});
              const vm=v.vm,s=vm.seats[me];
              // gather this player's tiles, then borrow face-up discards never seen
              let ids=[...s.hand]; if(s.drawn!==null) ids.push(s.drawn);
              let k=vm.wallFront; const wallIds=[]; while(ids.length<14){ids.push(k);k++;}
              for(const b of vm.seats.flatMap(q=>q.bonus)) v.tiles[b].root.visible=false;
              // clear the stretch of wall between the camera and the felt
              for(let i=vm.wallFront;i<vm.N-vm.wallBack;i++){const q=v.tiles[i].root.position; const lz=q.x*Math.sin(a)+q.z*Math.cos(a); if(lz>.2&&!opt.wall) v.tiles[i].root.visible=false;}
              const stand=new Q().setFromAxisAngle(new V(0,1,0),a).multiply(new Q().setFromAxisAngle(new V(1,0,0),Math.PI/2-(opt.lean||0)));
              const n=hand.length, gap=opt.gap||.0335, z=opt.z??.425, sc=opt.scale||1;
              ids.slice(0,14).forEach((id,i)=>{const t=v.tiles[id]; if(i>=n){t.root.visible=false;return}
                t.setKind(hand[i]); const x=(i-(n-1)/2)*gap+(opt.cx||0);
                t.root.scale.setScalar(sc); t.root.position.copy(tw(x,z,.76+.021*sc*Math.cos(opt.lean||0)+.0115*sc*Math.sin(opt.lean||0))); t.root.quaternion.copy(stand); t.root.visible=true; t.setGlow(false)});
              if(opt.empty) v.seats.forEach(s=>{s.avatar.group.visible=false});
              w.scene.traverse(o=>{if(o.isCSS2DObject)o.visible=false});
              w.table.turnBar.visible=false;
              w.camera.fov=fov; w.camera.aspect=innerWidth/innerHeight; w.camera.updateProjectionMatrix();
              w.camera.position.copy(tw(...[cam[0],cam[2],cam[1]])); w.camera.lookAt(tw(look[0],look[2],look[1])); w.camera.updateMatrixWorld();
              // a soft key light from the camera side for faces and tiles
              const S=w.spot.constructor; const l=new S(0xffe6c4,opt.key??5,8,.9,.8,2); l.position.copy(tw(.5,1.6,1.9)); l.target.position.copy(tw(0,-.2,.95)); w.scene.add(l,l.target);
              const img=()=>w.renderer.domElement.toDataURL('image/png');
              w.renderer.setPixelRatio(devicePixelRatio); w.composer.setPixelRatio(devicePixelRatio);
              w._real(); const color=img();
              // foreground mask: table, tiles, people, chairs
              const near=new Set([w.table.group,...v.tiles.map(t=>t.root),...v.seats.flatMap(s=>[s.chair,s.avatar.group])]);
              const kids=w.scene.children.filter(o=>!o.isLight), vis=new Map(kids.map(o=>[o,o.visible]));
              const Mat=v.tiles[0].glow?.material.constructor; 
              const bg=w.scene.background, fog=w.scene.fog; w.scene.fog=null; const C=bg.constructor;
              w.scene.background=new C(0,0,0);
              kids.forEach(o=>{if(!near.has(o))o.visible=false}); 
              const M=opt._M; 
              const T=T3; w.renderer.setRenderTarget(null); w.scene.overrideMaterial=new T.MeshBasicMaterial({color:0xffffff}); w.renderer.toneMapping=0; w.renderer.render(w.scene,w.camera); return [color,img()];
            }""",[HAND if not opt.get('hand') else opt['hand'],cam,look,fov,opt])
            for d,nm in zip(r,('c','m')): open(f'{name}_{nm}.png','wb').write(base64.b64decode(d.split(',')[1]))
            im=Image.open(f'{name}_c.png').convert('RGB'); m=Image.open(f'{name}_m.png').convert('L')
            rad=opt.get('blur',5)*im.height/1000
            # blur only the background, normalised so foreground colours do not bleed into it
            a=np.asarray(im).astype(np.float32); inv=1-np.asarray(m).astype(np.float32)/255
            def bl(x): return cv2.GaussianBlur(x.astype(np.float32),(0,0),rad)
            den=bl(inv)+1e-3; bgc=np.stack([bl(a[...,i]*inv)/den for i in range(3)],-1)
            ma=(np.asarray(m.filter(ImageFilter.GaussianBlur(1))).astype(np.float32)/255)[...,None]
            Image.fromarray(np.clip(a*ma+bgc*(1-ma),0,255).astype(np.uint8)).save(f'{name}.png')
            print(name,im.size); await c.close()
        await b.close()
