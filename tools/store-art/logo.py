import asyncio
from playwright.async_api import async_playwright
from PIL import Image
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); pg=await b.new_page(viewport={'width':3200,'height':1200})
        await pg.goto('http://localhost:3311/'); 
        await pg.set_content(open('logo.html').read())
        for n,rows in {'l1':['Mahjong Night Live'],'l2':['Mahjong','Night Live'],'l3':['Mahjong','Night','Live']}.items():
            await pg.evaluate("async r=>{l.innerHTML=r.map(x=>`<span class=r>${x}</span>`).join('');await document.fonts.load('900 200px Cz');await document.fonts.ready}",rows)
            await pg.wait_for_timeout(300)
            print(await pg.evaluate("document.fonts.check('900 200px Cz')"))
            await pg.locator('#l').screenshot(path=n+'.png',omit_background=True)
            i=Image.open(n+'.png'); i=i.crop(i.getbbox()); i.save(n+'.png'); print(n,i.size)
        await b.close()
asyncio.run(main())
