import csv
from pathlib import Path
import base64, math, json, zipfile
import numpy as np
import functools
import qc

LAYERS=['Main','Cross','Review','Flag','Recovered','Overlap','Z anomaly','Plan','Crossing','Deleted']
COLORS=['#006c74','#3e52c6','#be5812','#886200','#137839','#7041b5','#c32121','#6f8394','#135470','#a0268e']
STATES={'CHECK':'Above','IN':'Within','SAMPLE':'Samples','ANGLE':'Angle'}
HEADER='ID Main Cross Easting Northing Angle nM nC Zmain Zcross Delta TVUmax Status'.split()

def evaluate(hits,o):
    rows=[];a,b=qc.ORDERS[o['order']]
    for i,(m,c,x,y,ang,u,v) in enumerate(hits,1):
        n,z=qc.estimate(u,o);k,t=qc.estimate(v,o);delta=limit=None
        if ang<o['angle']:status='ANGLE'
        elif z is None or t is None:status='SAMPLE'
        else:
            delta=t-z;ci,limit=qc.pooled(u,v,o)[-2:]
            status='IN' if ci<limit else 'CHECK'
        rows.append((i,m,c,x,y,ang,n,k,z,t,delta,limit,status))
    return rows

def summary(rows):
    d=np.array([r[10] for r in rows if r[10] is not None])
    n=len(d);bad=sum(r[-1]=='CHECK' for r in rows)
    return (len(rows),n,n-bad,bad,len(rows)-n,round(float(d.mean()),5) if n else None,round(float(d.std(ddof=1)),5) if n>1 else None,round(float(np.sqrt(np.mean(d*d))),5) if n else None)

def key(r):return (r[1],r[2],round(r[3],2),round(r[4],2))
def pix(s):return tuple(bytes.fromhex(s[1:]))
palette=np.array(list(map(pix,COLORS)),np.uint8)

class Project:
    def __init__(self,path):
        self.path=Path(path)
        with zipfile.ZipFile(path) as f:
            def read(n):return json.loads(f.read(n+'.json'))
            self.o=read('options');self.s=read('settings');self.hits=read('hits');self.errors=read('errors');self.lines=read('lines')
            saved=read('manual') if 'manual.json' in f.namelist() else None
        if not self.lines:raise ValueError('No valid EDT. See inventory.csv.')
        self.view='Edited';self.rules={};self.epsg=self.s.get('epsg',32749);self.mode=self.s.get('mode','Survey lines')
        self.blocks=[];self.lookup={};self.size=sum(l[3] for l in self.lines)
        self.model=sum(l[5] for l in self.lines)-self.s['vertical']
        for l in self.lines:
            self.lookup[l[0]]=l
            a=np.frombuffer(base64.b64decode(l[7]),dtype='<i4').reshape(-1,2)
            flags=np.frombuffer(base64.b64decode(l[9]),dtype='u1')
            xy=a.astype(float);xy[:,0]=a[:,0]>>2;xy*=.01
            status=a[:,0]&3
            role={'MAIN':0,'CROSS':1,'POINT':0,'GRID':0}.get(l[2],2)
            kind=np.select([flags&64!=0,flags&128!=0,status==1,status==2,flags&32!=0],[5,6,2,3,4],default=role).astype('u1')
            l[7]=xy;l[9]=flags;l.append(kind)
            if not len(xy):continue
            for i in range(0,len(xy),512):
                block=xy[i:i+512]
                self.blocks.append((*block.min(0),*block.max(0),len(self.lookup)-1,i))
        if not self.blocks:raise ValueError('No valid positions.')
        self.blocks=np.array(self.blocks)
        self.extent=(*self.blocks[:,:2].min(0),*self.blocks[:,2:4].max(0))
        self.rows=evaluate(self.hits,self.o);self.qo=self.o.copy()
        from edits import initialize
        initialize(self,saved)
        import journal
        journal.index(self)
    def visible(self,cx,cy,w,h,k,only):
        b=self.blocks
        m=(b[:,0]<=cx+w/(2*k))&(b[:,2]>=cx-w/(2*k))&(b[:,1]<=cy+h/(2*k))&(b[:,3]>=cy-h/(2*k))
        if only is not None:m&=b[:,4]==only
        return b[m,4:].astype(int)
    def layer(self,l,j,on):
        code=l[13][j]
        if self.view=='Automatic':code=l[14][j]
        if self.view=='Original':return np.full(code.shape,int(l[2]=='CROSS'),dtype='u1')
        if self.view=='Removed only':return np.where(code==9,9,7)
        if not on[4]:code=np.where(code==4,0 if l[2]=='MAIN' else 1,code)
        return code
    def raster(self,cx,cy,w,h,k,on,only=None,markers=None):
        img=np.full((h,w,3),255,np.uint8)
        blocks=self.visible(cx,cy,w,h,k,only);step=max(1,min(48,int(.92/k))) if w/k>500 else 1
        if len(blocks):
            # Coalesce adjacent blocks from the same line before copying coordinates.
            cuts=np.r_[0,np.flatnonzero((np.diff(blocks[:,0])!=0)|(np.diff(blocks[:,1])!=512))+1]
            ends=np.r_[cuts[1:]-1,len(blocks)-1]
            spans=list(zip(blocks[cuts,0],blocks[cuts,1],blocks[ends,1]+512))
            xy=np.concatenate([self.lines[j][7][i:end:step] for j,i,end in spans])
            kinds=np.concatenate([self.lines[j][13][i:end:step] for j,i,end in spans])
            if not on[4] or self.view!='Edited':
                kinds=np.concatenate([self.layer(self.lines[j],slice(i,end,step),on) for j,i,end in spans])
            if self.view in ("Edited","Removed only") and on[9] and self.excluded and step>1:
                extra=[l[7][list(self.excluded[l[0]])] for j,l in enumerate(self.lines) if l[0] in self.excluded and only in (None,j)]
                if extra:
                    xy=np.concatenate([xy,*extra])
                    kinds=np.r_[kinds,np.full(len(xy)-len(kinds),9,dtype='u1')]
            x=((xy[:,0]-cx)*k+w/2).astype(int);y=((cy-xy[:,1])*k+h/2).astype(int)
            show=np.array(on,bool)[kinds]&(x>=0)&(x<w-2)&(y>=0)&(y<h-2)
            x=x[show];y=y[show];colors=palette[kinds[show]]
            if self.view=='Edited' and self.accepted:
                before=np.concatenate([self.lines[j][14][i:end:step] for j,i,end in spans])
                marked=(before==2)&(kinds[:len(before)]<2)
                colors[np.pad(marked,(0,len(kinds)-len(marked)))[show]]=(12,177,94)
            img[y,x]=colors
            if k>.75:img[y+1,x]=img[y,x+1]=img[y+1,x+1]=colors
            if k>4:img[y+2,x+1]=img[y+1,x+2]=colors
            if on[9]:
                ii=kinds[show]==9
                for dx,dy in ((0,0),(0,1),(1,0),(1,1),(2,1),(1,2)):
                    img[y[ii]+dy,x[ii]+dx]=palette[9]
        if on[8] and markers is not None:
            xy,colors,ids=markers
            u=((xy[:,0]-cx)*k+w/2).astype(int)
            v=((cy-xy[:,1])*k+h/2).astype(int)
            mask=(u>=4)&(u<w-4)&(v>=4)&(v<h-4)
            if only is not None:mask&=(ids==only).any(axis=1)
            u=u[mask];v=v[mask];cs=colors[mask]
            for i in range(-3,4):
                for j in range(-3,4):
                    if i*i+j*j<=10:img[v+i,u+j]=cs
        return ('P6\n%d %d\n255\n'%(w,h)).encode()+img.tobytes()
import io,functools
@functools.lru_cache(12)
def audit(path,id):
    with zipfile.ZipFile(path) as f, np.load(io.BytesIO(f.read(id+'.npz')),allow_pickle=False) as a:
        d=dict(a)
    d['audit']=json.loads(str(d['audit']))
    d['z']=np.where(np.isfinite(d['d1']),d['d1'],d['d2'])
    return d

def detail(p,l):
    d=dict(audit(p.path,l[0]))
    if p.s['channel']==2:d['z']=np.where(np.isfinite(d['d2']),d['d2'],d['d1'])
    return d

def reason(l,i):
    if l[13][i]==9:return 'Deleted'
    if l[14][i]==2 and l[13][i] in (0,1):return 'Manually accepted'
    f=int(l[9][i])
    return 'Overlap' if f&64 else 'Z anomaly' if f&128 else 'Flag' if f&16 else 'Recovered' if f&32 else ['Accepted','Off track','End','Gap','Turn','Loop','Reverse','Short'][f&7]

def evidence(p,l,i):
    d=detail(p,l);r=int(d['row'][i]);z=d['z'][i]
    def val(v):return f'{v:.4f}' if np.isfinite(v) else '–'
    x,y=d['xy'][i]
    text=[f"{l[0]}   {l[1].split('/')[-1]}   •   {l[2]}   •   Row {r}   •   {reason(l,i)}   •   E {x:.2f}   N {y:.2f}",
          f"D1 {val(d['d1'][i])}   D2 {val(d['d2'][i])}   •   Z {val(z)} m   •   Plan offset {d['dist'][i]:.2f} m   •   Angle {d['angle'][i]:.1f}°"]
    text.append('Acquired   '+' '.join(__import__('journal').stamp(p,l[0],i)))
    if 'source_row' in d:text[1]=f"D1 {val(d['d1'][i])}   D2 {val(d['d2'][i])}   •   Z {val(z)} m"
    if "source_row" in d:text.append(f"Source record {d['source_row'][i]}")
    if str(r) in d['audit']:
        mode,ref,limit,n=d['audit'][str(r)]
        if not mode.isascii() or mode not in ('Along-track spike','Parallel tracks'):mode='Along-track spike' if n==2 else 'Parallel tracks'
        text.append(f"{mode} ({n} references)   •   Reference {ref:.4f} m   •   |Z − reference| {abs(z-ref):.4f} m > threshold {limit:.4f} m")
    elif l[9][i]&16:text.append('Invalid channels. D1 / flag / D2 / flag   '+' / '.join(l[11].get(str(r),[])))
    else:text.append('No depth anomaly flagged.' if p.o['detect'] else 'Detection disabled.')
    ix=np.arange(max(0,i-5),min(i+6,len(d['z'])))
    a=d['z'][ix[(ix!=i)&(d['seg'][ix]==d['seg'][i])&(d['seg'][i]>0)]]
    if np.isfinite(a).any():text.append(f"Local median {np.nanmedian(a):.4f} m   •   Difference {val(z-np.nanmedian(a))} m")
    hits=[h for h in p.rows if l[0] in h[1:3]]
    if hits:
        h=min(hits,key=lambda t:math.hypot(t[3]-x,t[4]-y));dist=math.hypot(h[3]-x,h[4]-y)
        text.append(f"Nearest crossing #{h[0]} at {dist:.2f} m   •   ΔZ "+(f"{h[10]:.4f} m" if h[10]!=None else 'not assessed'))
    return '\n'.join(text)

def samples_for(p,r):
    for role,id,pts in zip(('Main','Cross'),r[1:3],p.hits[r[0]-1][-2:]):
        l=p.lookup[id];d=detail(p,l)
        for off,z,row,ch in sorted(pts):
            if abs(off)>__import__('journal').radius(p,r)+1e-8:continue
            i=np.searchsorted(d['row'],row)
            yield role,id,row,off,z,ch,*d['xy'][i],reason(l,i)

def export_model(p,path,mode):
    import clean,contextlib
    with contextlib.ExitStack() as stack:
        if mode=='shp':out=clean.Points(path,stack)
        else:
            file=stack.enter_context(path.open('w',encoding='utf-8',newline=''))
            if mode=='csv':
                writer=csv.writer(file);writer.writerow('E N Z EDT Row Role Source D1 D2'.split())
        for l in p.lines:
            d=detail(p,l);m=np.isin(l[13],(0,1,4))
            if mode=='xyz':
                np.savetxt(file,np.column_stack((d['xy'][m],d['z'][m])),fmt='%.6f')
                continue
            for i in np.flatnonzero(m):
                x,y=d['xy'][i];z=d['z'][i];a,b=d['d1'][i],d['d2'][i]
                fill=int(bool(l[9][i]&8));src=3-p.s['channel'] if fill else p.s['channel']
                if mode=='csv':writer.writerow([x,y,z,l[0],d['row'][i],l[2],src,a if np.isfinite(a) else '',b if np.isfinite(b) else ''])
                else:out.add(l[0],d['row'][i],l[2],d['seg'][i],x,y,z,d['dist'][i],d['along'][i],src,fill,a if np.isfinite(a) else z,b if np.isfinite(b) else z)

def review_key(p,row):
    # A review belongs to these exact samples and TVU settings.
    import journal
    radius=journal.radius(p,row)
    hit=p.hits[row[0]-1]
    used=[[item for item in side if abs(item[0])<=radius+1e-8] for side in hit[5:7]]
    return json.dumps(['CI95',p.qo['order'],float(radius),list(row[1:]),used],separators=(',',':'))

def reviewed(p):
    return sum(review_key(p,r) in p.reviews for r in p.rows if r[-1]=='CHECK')
