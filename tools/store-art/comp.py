from PIL import Image, ImageFilter, ImageEnhance, ImageDraw
import numpy as np
def shade(im,y0,amt,vig=.35):
    a=np.asarray(im.convert('RGB')).astype(np.float32); h,w=a.shape[:2]
    y=np.linspace(0,1,h)[:,None]; x=np.linspace(-1,1,w)[None]
    g=1-amt*np.clip((y-y0)/(1-y0),0,1)**.8
    v=1-vig*np.clip((x**2*.6+(2*y-1)**2*.4),0,1)**2
    return Image.fromarray(np.clip(a*(g*v)[...,None],0,255).astype(np.uint8))
def put(bg,logo,wfrac,cy,out,size,glow=.5):
    W,H=bg.size; l=Image.open(logo); w=int(W*wfrac); l=l.resize((w,round(l.height*w/l.width)),Image.LANCZOS)
    x=(W-w)//2; y=int(H*cy-l.height/2)
    m=Image.new('L',(W,H),0); m.paste(l.getchannel('A'),(x,y)); r=H*.035
    m=m.filter(ImageFilter.GaussianBlur(r)).point(lambda v:min(255,int(v*glow*2)))
    bg=Image.composite(Image.new('RGB',(W,H),(6,3,2)),bg,m); bg.paste(l,(x,y),l)
    bg.resize(size,Image.LANCZOS).save('store/'+out,optimize=True)
def g(n,b=1.12,c=1.05): return ImageEnhance.Color(ImageEnhance.Brightness(Image.open(n+'.png').convert('RGB')).enhance(b)).enhance(c)
put(shade(g('header'),.6,.8),'l1.png',.92,.845,'header_capsule.png',(920,430))
Image.open('store/header_capsule.png').save('store/library_header.png')
put(shade(g('main'),.62,.8),'l1.png',.90,.83,'main_capsule.png',(1232,706))
put(shade(g('vert'),.6,.75),'l3.png',.72,.805,'vertical_capsule.png',(748,896))
put(shade(g('lib'),.6,.75),'l3.png',.86,.80,'library_capsule.png',(600,900))
put(shade(ImageEnhance.Brightness(g('small')).enhance(.42).filter(ImageFilter.GaussianBlur(4)),.9,.2),'l2.png',.86,.5,'small_capsule.png',(462,174),.6)
shade(g('hero'),.75,.35,.3).save('store/library_hero.png',optimize=True)
shade(ImageEnhance.Brightness(g('bg')).enhance(.5),.4,.75,.5).save('store/page_background.png',optimize=True)
c=Image.new('RGBA',(1280,720),(0,0,0,0)); l=Image.open('l2.png'); l.thumbnail((1200,640),Image.LANCZOS); c.alpha_composite(l,((1280-l.width)//2,(720-l.height)//2)); c.save('store/library_logo.png',optimize=True)
s=Image.new('RGB',(1900,1500),(40,40,46))
def p(f,x,y,w):
    i=Image.open('store/'+f).convert('RGBA'); i=i.resize((w,round(i.height*w/i.width)),Image.LANCZOS); s.paste(i,(x,y),i)
p('header_capsule.png',0,0,920);p('main_capsule.png',0,440,920);p('vertical_capsule.png',930,0,480);p('library_capsule.png',1420,0,470);p('small_capsule.png',930,590,462)
i=Image.open('store/small_capsule.png'); s.paste(i.resize((184,69),Image.LANCZOS),(930,780)); s.paste(i.resize((120,45),Image.LANCZOS),(1130,780))
p('library_logo.png',1420,720,470);p('library_hero.png',0,980,1500);p('page_background.png',1510,1000,380)
s.save('s.png')
