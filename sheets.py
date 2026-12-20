"""North-up map sheets on a metric projected grid."""
import math,threading,datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import numpy as np
from PIL import Image,ImageDraw
import graphics,source_rules,relief,surface
from wizard import field,bar,btn
def nice(v):
    b=10**math.floor(math.log10(v))
    return b*max(t for t in (1,2,5,10) if b*t<=v)
def render(s,ch,p,meta,style,size='A4',logo='',title='',meter=lambda *a:None,interval=0):
    W,H=(3508,2480) if size=='A4' else (4961,3508)
    page=Image.new('RGB',(W,H),'white');d=ImageDraw.Draw(page)
    ink='#0c3145';muted='#466479';teal='#006d71';line='#afc6cd'
    def label(x,y,v,sz=33,col=ink,bold=False,anchor='lm',maxw=None):
        v=str(v)
        if maxw and d.textlength(v,font=graphics.font(sz,bold))>maxw:
            while v and d.textlength(v+'…',font=graphics.font(sz,bold))>maxw:v=v[:-1]
            v+='…'
        graphics.text(d,(x,y),v,sz,col,bold,anchor)
    d.rectangle((0,0,W,19),fill=teal)
    label(115,105,'B A T H Y R O O M     /     SURVEY MAP',33,teal,True)
    label(110,208,title or meta.get('Project') or 'Bathymetry',68,ink,True,maxw=W-1020)
    if logo:
        with Image.open(logo) as lg:
            lg=lg.convert('RGBA');lg.thumbnail((540,165));page.paste(lg,(W-120-lg.width,65),lg)
    else:label(W-115,165,meta.get('Organization') or 'Hydrographic survey',39,ink,True,'rm',750)
    x0,y0,x1,y1=212,360,W-755,H-328
    w,h=x1-x0,y1-y0;k=.94*min(w/s.span[0],h/s.span[1]);cx,cy=s.center
    ramp,low,high=relief.colors(s,style)
    xi=cx+(np.arange(w)+.5-w/2)/k;yi=cy-(np.arange(h)+.5-h/2)/k
    xs,ys,z=s.window(ch,limit=1750)
    if not np.isfinite(z).any():raise ValueError('Empty depth grid for this channel.')
    rgb=ramp[(np.clip((np.nan_to_num(z,nan=low)-low)/max(.00001,high-low),0,1)*511).astype(int)]
    data=np.clip(rgb*relief.shade_map(z,xs,ys,style),0,255).astype('u1');data[~np.isfinite(z)]=255
    box=Image.new('RGB',(w,h),'#f7fafb');scale=s.cell*(xs[1]-xs[0])/s.cell if len(xs)>1 else s.cell
    left=round(w/2+(xs[0]-.5*scale-cx)*k);top=round(h/2-(ys[-1]+.5*scale-cy)*k)
    box.paste(Image.fromarray(data[::-1]).resize((max(1,round(len(xs)*scale*k)),max(1,round(len(ys)*scale*k))),Image.Resampling.NEAREST),(left,top))
    meter(55,'Drawing contours and coordinate grid')
    if interval:
        dr=ImageDraw.Draw(box)
        for level,xy in surface.contours(xs,ys,z,interval):
            pts=np.column_stack((w/2+(xy[:,0]-cx)*k,h/2-(xy[:,1]-cy)*k))
            if len(pts)>=2:dr.line(list(map(tuple,pts)),fill='#24495c',width=2)
            if len(pts)>25:graphics.text(dr,tuple(pts[len(pts)//2]),f'{level:g}',28,ink,True,halo=3)
    page.paste(box,(x0,y0));d=ImageDraw.Draw(page,'RGBA')
    tick=nice(max(w,h)/k/5)
    for e in np.arange(math.ceil(xi[0]/tick)*tick,xi[-1],tick):
        u=x0+w/2+(e-cx)*k
        d.line((u,y0,u,y1),fill=(12,49,69,70),width=2)
        label(u,y0-33,f'{e:g}' if abs(e)<100000 else f'{e:,.0f}',28,muted,False,'mm')
    for n in np.arange(math.ceil(yi[-1]/tick)*tick,yi[0],tick):
        v=y0+h/2-(n-cy)*k
        d.line((x0,v,x1,v),fill=(12,49,69,70),width=2)
        label(x0-15,v,f'{n:,.0f}',27,muted,False,'rm')
    d.rectangle((x0,y0,x1,y1),outline=ink,width=3)
    xx=x1+88;yy=y0+50
    label(xx,yy,'Depth (m)',44,ink,True)
    label(xx,yy+70,'Positive down',30,muted)
    for i,c in enumerate(ramp):d.line((xx,yy+144+i,xx+84,yy+144+i),fill=tuple(map(int,c)))
    for f in np.linspace(0,1,6):label(xx+113,yy+144+511*f,f'{low+(high-low)*f:.2f}',31)
    u=xx+430;v=yy+350;label(u,v-155,'N',40,ink,True,'mm')
    d.polygon([(u,v-110),(u-61,v+110),(u,v+70),(u+61,v+110)],fill=ink)
    d.polygon([(u,v-96),(u,v+60),(u+50,v+96)],fill='white')
    for i,(name,val) in enumerate([('REFERENCE',f'EPSG {p.epsg}   /   E, N (m)'),('VERTICAL DATUM',meta.get('Vertical datum') or p.s.get('datum','Unknown')),('GRID',f'{s.method}   /   {s.cell:g} m'),('CHANNEL',f"Depth {p.s['channel']}"),('SURVEYOR',meta.get('Surveyor') or 'Unspecified'),('SURVEY DATE',meta.get('Survey date') or 'Unspecified')]):
        y=yy+755+i*146
        d.line((xx,y-27,W-102,y-27),fill=line,width=2)
        label(xx,y+11,name,26,teal,True);label(xx,y+64,val,35,maxw=555)
    length=nice(w/k*.24);u=x0;v=y1+90
    for i in range(4):d.rectangle((u+length*k*i/4,v,u+length*k*(i+1)/4,v+22),outline=ink,fill='white' if i%2 else ink,width=3)
    label(u,v+62,'0',28);label(u+length*k,v+62,f'{length:g} m',28,anchor='rm')
    label(x1,v+10,f'1 : {300/(k*.0254):,.0f}    /    {size} at actual size',32,ink,True,'rm')
    label(x0,H-84,source_rules.describe(p),30,muted,maxw=W-1440)
    label(W-108,H-84,'For visual assessment only    /    Not for navigation',29,muted,False,'rm')
    return page
def save(image,path):
    if path.suffix.lower()=='.png':image.save(path,dpi=(300,300));return
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.utils import ImageReader
    from reportlab.lib.pagesizes import landscape,A4,A3
    size=landscape(A4 if image.width==3508 else A3)
    c=Canvas(str(path),pagesize=size);c.setTitle('BATHYROOM   /   Survey map')
    c.drawImage(ImageReader(image),0,0,*size);c.showPage();c.save()
def dialog(app):
    w=tk.Toplevel(app.root);w.title('Map layout');w.transient(app.root);w.grab_set()
    f=ttk.Frame(w,padding=14);f.pack()
    title=tk.StringVar(value=app.meta.get('Project') or 'Bathymetry')
    size=tk.StringVar(value='A4');logo=tk.StringVar();contour=tk.BooleanVar(value=app.model.lines.get())
    field(bar(f),'Title',title,n=42);g=bar(f);field(g,'Landscape',size,['A4','A3'])
    ttk.Checkbutton(g,text='Contours',variable=contour).pack(side='left')
    g=bar(f);field(g,'Logo',logo,n=30);btn(g,'Browse',lambda:logo.set(filedialog.askopenfilename(parent=w,filetypes=[('Image','*.png *.jpg *.jpeg')])))
    i=app.s;ps=list(app.projects.values());p=ps[i]
    ttk.Label(f,text=f"Depth {p.s['channel']}    EPSG {p.epsg}    300 dpi    Set credits under Project properties.").pack()
    def start(ext):
        out=filedialog.asksaveasfilename(parent=w,defaultextension='.'+ext,filetypes=[(ext.upper(),'*.'+ext)])
        if not out:return
        params=(i,p,app.meta.copy(),app.model.style.copy(),size.get(),logo.get(),title.get(),app.meter,app.model.interval if contour.get() else 0)
        model=app.model.data;opt=app.model.options
        def work():
            s=model or surface.build(ps,opt,lambda t:app.meter(20,t),threading.Event())
            image=render(s,*params);app.meter(80,'Writing map sheet');save(image,Path(out));return out
        w.destroy();app.launch(work)
    g=bar(f);btn(g,'Save PDF',lambda:start('pdf'),True);btn(g,'Save PNG',lambda:start('png'))
