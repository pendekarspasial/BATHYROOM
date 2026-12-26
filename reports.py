"""Aggregate quality summaries for one processed depth."""
import io
import numpy as np
from engine import summary,reviewed
from exporter import inventory
from PIL import Image
import graphics, source_rules,copy

def statistics(p):
    n,k,good,bad,missing,bias,sd,rmse=summary(p.rows)
    checked=reviewed(p)
    a=inventory(p)
    counts=a.sum((1,2))
    fmt=lambda x:'n/a' if x is None else f'{x:+.5f}' if x<0 else f'{x:.5f}'
    cleaning=[('Accepted main / points',counts[0]),('Accepted cross',counts[1]),('Recovered',counts[4]),
        ('Review',counts[2]),('Flag',counts[3]),('Overlap',counts[5]),('Vertical anomaly',counts[6]),
        ('Manually deleted',counts[9]),('Clean model',p.model)]
    qc=[('All crossings',n),('Assessed',k),('Within limit',good),('Above limit',bad),('Already reviewed',checked),
        ('Awaiting review',bad-checked),('Unassessed',missing),('Bias (m)',fmt(bias)),('Sample SD (m)',fmt(sd)),('RMSE (m)',fmt(rmse))]
    return cleaning,qc,int(a[[0,1,4],1].sum())

def parameters(p):
    o=p.o;t=p.s;q=p.qo
    yn=lambda b:'On' if b else 'Off'
    if t.get('input_options'):
        x=t['input_options']
        return [('Mode',p.mode),('Input EPSG',str(x['source'])),('Work EPSG',str(p.epsg)),('Input Z',x['sign']),('Unit',x['unit']),('Offset m',x['offset']),('Datum',x['datum']),('Method',p.rules.get('method','Mean')),('IHO order',q['order'] if p.mode=='Survey lines' else 'n/a'),('Radius m',q['radius'] if p.mode=='Survey lines' else 'n/a')]
    return [('Main direction',t['main']),('IHO order',q['order']),('Radius',f"{q['radius']:g} m"),
      ('Corridor',f"±{t['corridor']:g} m"),('Track angle',f"{t['angle']:g}°"),('Window',f"{t['window']:g} m"),
      ('Position gap',f"{t['gap']:g} m"),('Time gap',f"{t['seconds']:g} s"),('Min. run',f"{t['minrun']:g} m"),
      ('End margin',f"{t['end']:g} m"),('Continuity',yn(o['continuity'])),('Recovery angle',f"{o['bend']:g}°"),
      ('End extension',f"{o['extend']:g} m"),('Long recovery',f"{o['long']:g} m" if o['recover'] else 'Off'),
      ('Trim overlap',yn(o['trim'])),('Lateral limit',f"{o['sep']:g} m"),('Min. overlap',f"{o['over']:g} m"),
      ('Z threshold',f"{o['vertical']:g} m" if o['detect'] else 'Off')]

def map_image(p,s,i):
    a=s.clouds[i]
    if len(a):lo,hi=a[:,:2].min(0),a[:,:2].max(0)
    else:lo,hi=np.array(p.extent[:2]),np.array(p.extent[2:])
    mid=(lo+hi)/2
    k=min(900/max(hi[0]-lo[0],1),520/max(hi[1]-lo[1],1))
    p=copy.copy(p);p.view='Edited'
    bitmap=p.raster(*mid,940,550,k,[True,True]+[False]*8,markers=None)
    return Image.open(io.BytesIO(bitmap))

def write(folder,p,s,i,ctx,extra):
    meta=ctx.get('meta',{})
    title=meta.get('Project') or 'Bathymetric survey'
    ch=p.s['channel']
    clean,qc,filled=statistics(p)
    params=parameters(p)
    def number(x):return x if isinstance(x,str) else f'{x:,}'
    inventory_rows=[('Input groups',len(p.lines)),('Failed',len(p.errors)),('Input rows',p.size),
                    ('Positioned rows',sum(len(l[7]) for l in p.lines)),('Clean fallback',filled)]
    if 'txt' in extra:
        out=['BATHYROOM 2.0.1    /    '+title,f'Depth {ch}    /    EPSG {p.epsg}']
        for name,rows in [('Project',meta.items()),('Inventory',inventory_rows),('Processing',params),
                          ('Statistics   /   Cleaning',clean),('Statistics   /   Crossings',qc)]:
            out+=['',name.upper()]+[f'{key:28}  {number(val)}' for key,val in rows if val!='']
        out+=['','Depth is positive down. Differences use cross minus main in metres.',
              'TVU screening alone cannot certify survey order.']
        (folder/'report.txt').write_text('\n'.join(out),encoding='utf8')
    if 'pdf' not in extra:return
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.colors import HexColor
    from reportlab.lib.utils import ImageReader
    W,H=A4
    c=Canvas(str(folder/'report.pdf'),pagesize=A4,pageCompression=1)
    c.setTitle(f'{title} | Depth {ch}');c.setAuthor('BATHYROOM 2.0.1')
    ink='#112f44';teal='#006e70';muted='#4d6778';blue='#3e52c6';red='#a63c29'
    def label(x,y,t,size=10,bold=False,col=ink,width=505,right=False):
        font='Helvetica-Bold' if bold else 'Helvetica'
        t=str(t).replace('\n',' ')
        if c.stringWidth(t,font,size)>width:
            while t and c.stringWidth(t+'...',font,size)>width:t=t[:-1]
            t+='...'
        c.setFont(font,size);c.setFillColor(HexColor(col))
        (c.drawRightString if right else c.drawString)(x,H-y,t)
    def line(x,y,x2,col='#d5e1e6'):
        c.setStrokeColor(HexColor(col));c.setLineWidth(.65);c.line(x,H-y,x2,H-y)
    def rect(x,y,w,h,col):
        c.setFillColor(HexColor(col));c.rect(x,H-y-h,w,h,stroke=0,fill=1)
    def header(page,name):
        rect(0,0,W,6,teal)
        label(38,37,'BATHYROOM    /    2.0.1',11,True,teal)
        label(W-38,37,f'DEPTH {ch}     /     {name.upper()}',9,True,muted,right=True)
        line(38,49,W-38)
        line(38,793,W-38)
        label(38,812,f'EPSG {p.epsg}      {p.mode}      |      Depth in metres, positive down',8,False,muted)
        label(W-38,812,f'{page}   /   2',9,True,teal,right=True)
    def pic(im,x,y,w,h):
        c.drawImage(ImageReader(im),x,H-y-h,w,h,preserveAspectRatio=True,anchor='c')
    def rows(x,y,w,values,gap=17):
        for j,(key,v) in enumerate(values):
            yy=y+j*gap
            if j%2==0:rect(x,yy-gap+4,w,gap,'#f1f6f7')
            label(x+6,yy,key,9,False,muted,w*.65)
            color=red if key in ('Above limit','Awaiting review','Vertical anomaly') and v else teal if key in ('Clean model','Within limit') else ink
            label(x+w-6,yy,number(v),9,True,color,w*.42,right=True)
    header(1,'Quality control')
    label(38,83,title,21,True,width=518)
    sub='    /    '.join(meta[k] for k in ('Area','Survey date','Organization') if meta.get(k))
    label(38,104,sub or 'Single-beam echo sounding',10,False,muted)
    for j,k in enumerate(('Surveyor','Processor','Instrument','Vertical datum')):
        x=38+131*j;label(x,129,k.upper(),8,True,teal);label(x,144,meta.get(k) or 'Unspecified',10,False,ink,124)
    line(38,158,W-38)
    label(38,184,'Survey inventory',14,True)
    rows(38,208,206,inventory_rows,20)
    label(38,317,'Main tracks',9,True,teal)
    label(38,332,'Cross tracks',9,True,blue)
    label(38,347,'Tracks for review',9,True,muted)
    for j,role in enumerate(['MAIN','CROSS','REVIEW']):
        label(236,317+15*j,sum(l[2]==role for l in p.lines),9,True,ink,right=True)
    pic(map_image(p,s,i),251,165,308,179)
    label(406,355,'Clean track overview    /    North up',8,False,muted,156,True)
    rect(414,348,8,8,teal);label(427,355,'Main',8,True,teal)
    rect(465,348,8,8,blue);label(478,355,'Cross',8,True,blue)
    line(38,370,W-38)
    label(38,398,'Statistics',18,True)
    label(W-38,397,f"Order {p.qo['order']}     /     Radius {p.qo['radius']:g} m",10,True,teal,right=True)
    label(38,426,'Cleaning',12,True,teal);label(305,426,'Crossings & TVU',12,True,teal)
    rows(38,451,249,clean,21);rows(305,451,252,qc,21)
    rect(38,665,519,104,'#eaf4f2')
    label(50,685,'How to read these results',10,True,teal)
    texts=['Clean model counts include recovered observations and fallback depths. Manual deletions are current totals.',
           'Pooled screen: 1.96 x sample SD / sqrt(n) < TVU max at pooled mean. Not a full uncertainty budget.',
           'Bias, sample SD and RMSE use assessed cross minus main depth differences. Review does not alter the test.',
           'An above-limit crossing does not remove its soundings. This screen alone cannot certify survey order.']
    for j,t in enumerate(texts):label(50,703+16*j,t,9,False,ink,495)
    c.showPage();header(2,'Model and settings')
    label(38,82,'Bathymetric model',21,True)
    label(38,103,f'{s.method}    /    Source {s.base:.2f} m    /    Output {s.cell:.2f} m    /    {s.resample}',10,False,muted)
    style=ctx.get('style') or {}
    opt=style or None
    ve=ctx.get('ve',25)
    pic(graphics.plan(s,i,1350,520,1,0,0,0,False,style=opt),38,114,519,200)
    label(38,326,'01    Plan view',10,True,teal)
    label(W-38,326,f"{style.get('palette','Ocean')}    /    Hillshade {'on' if style.get('shade',True) else 'off'}",9,False,muted,right=True)
    line(38,338,W-38)
    pic(graphics.scene(s,i,1260,460,24,32,1,ve,0,0,False,opt),38,344,519,189)
    label(38,547,'02    Orthographic view',10,True,teal)
    label(W-38,547,f'Vertical exaggeration ×{ve:g}    /    Display only',9,False,muted,right=True)
    line(38,559,W-38)
    label(38,586,'Processing parameters',15,True)
    for j in range(3):rows(38+j*175,610,168,params[6*j:6*j+6],19)
    label(38,742,'Raster    '+source_rules.describe(p),9,False,muted)
    label(38,758,'The vertical reference follows the supplied depths. Verify the datum before combining surveys.',9,False,muted)
    if meta.get('Notes'):label(38,777,meta['Notes'],9,False,ink,519)
    c.showPage();c.save()
