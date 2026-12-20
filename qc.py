import numpy as np
import math,json,base64,csv
from pathlib import Path
ORDERS={'Exclusive':(.15,.0075),'Special':(.25,.0075),'1a':(.5,.013),'1b':(.5,.013),'2':(1,.023)}
def defaults():
    return dict(order='1a',radius=2.,minimum=2,angle=45.,method='mean',gis=False)

def pack(x,y,status):
    # Status occupies the two low bits of encoded centimetre Easting.
    ok=np.isfinite(x)&np.isfinite(y)
    a=np.empty((sum(ok),2),dtype='<i4')
    a[:,0]=np.rint(x[ok]*100).astype('i8')*4+status[ok]
    a[:,1]=np.rint(y[ok]*100)
    return base64.b64encode(a.tobytes()).decode()

def add(lines,tracks,id,name,role,p,a,seg,z,note,r,filled,source,t0,rawbad):
    row,x,y=a[:3];ok=seg>0;use=ok&np.isfinite(z)
    finite=np.isfinite(x)&np.isfinite(y)
    flags=np.zeros(len(x),dtype='u1')
    for n,k in enumerate(['KEEP','OFF_LINE','END','XY_TIME','TURN','LOOP_STOP','REVERSE','SHORT']):flags[r==k]=n
    flags[t0.res]|=32
    flags[t0.drop]|=64
    flags[t0.vert]|=128
    flags[filled]|=8
    flags[~np.isfinite(z)]|=16
    breaks=np.flatnonzero(np.diff(row[finite])!=1)+1
    starts=[[int(i),int(row[finite][i])+1] for i in np.r_[0,breaks]] if finite.any() else []
    lines.append([id,name,role,len(x),int(ok.sum()),int(use.sum()),p.tolist(),pack(x,y,np.where(use,0,np.where(ok,2,1))),note,base64.b64encode(flags[finite].tobytes()).decode(),starts,rawbad, [int(t0.res.sum()),int(t0.drop.sum()),int(t0.vert.sum())]])
    if not ok.any() or role=='REVIEW':return
    tracks[id]=(role, np.array([x[ok],y[ok],z[ok],seg[ok],row[ok]+1,source[ok]]))

def chunks(t):
    x,y,z,seg,row,source=t
    good=np.flatnonzero((np.diff(seg)==0)&((np.diff(x)!=0)|(np.diff(y)!=0)))
    for k in range(0,len(good),48):
        i=good[k:k+48];j=np.r_[i,i+1]
        yield (x[j].min(),y[j].min(),x[j].max(),y[j].max()),i

def cells(b):
    for u in range(math.floor(b[0]/50),math.floor(b[2]/50)+1):
        for v in range(math.floor(b[1]/50),math.floor(b[3]/50)+1):yield u,v

def candidates(tracks):
    grid={};blocks=[]
    for id,(role,t) in tracks.items():
        if role!='CROSS':continue
        for b,i in chunks(t):
            for cell in cells(b):grid.setdefault(cell,[]).append(len(blocks))
            blocks.append((id,b,i))
    if not blocks:return
    for m,(role,t) in tracks.items():
        if role!='MAIN':continue
        seen=set()
        for b,i in chunks(t):
            for k in {k for cell in cells(b) for k in grid.get(cell,())}:
                c,f,j=blocks[k]
                if b[0]>f[2] or b[2]<f[0] or b[1]>f[3] or b[3]<f[1]:continue
                v=tracks[c][1]
                x,y=t[:2,i];dx,dy=t[:2,i+1]-t[:2,i]
                u,w=v[:2,j];du,dw=v[:2,j+1]-v[:2,j]
                A=u-x[:,None];B=w-y[:,None]
                den=dx[:,None]*dw-dy[:,None]*du
                with np.errstate(divide='ignore',invalid='ignore'):
                    h=(A*dw-B*du)/den;l=(A*dy[:,None]-B*dx[:,None])/den
                for a,bj in zip(*np.where((h>=-1e-8)&(h<=1+1e-8)&(l>=-1e-8)&(l<=1+1e-8))):
                    alpha=h[a,bj];beta=l[a,bj]
                    key=(c,round(i[a]+alpha,6),round(j[bj]+beta,6))
                    if key in seen:continue
                    seen.add(key)
                    ang=math.degrees(math.atan2(abs(den[a,bj]),abs(dx[a]*du[bj]+dy[a]*dw[bj])))
                    yield m,c,i[a],j[bj],x[a]+alpha*dx[a],y[a]+alpha*dy[a],ang

def samples(t,i,X,Y):
    x,y,z,s,row,source=t;pts=[]
    for start,step in [(i,-1),(i+1,1)]:
        for k in range(start,len(s) if step==1 else -1,step):
            if s[k]!=s[i]:break
            d=math.hypot(x[k]-X,y[k]-Y)
            if d>10+1e-8:break
            if np.isfinite(z[k]):pts.append([step*d,float(z[k]),int(row[k]),int(source[k])])
    return pts

def collect(tracks):
    return [[m,c,float(x),float(y),ang,samples(tracks[m][1],i,x,y),samples(tracks[c][1],j,x,y)]
            for m,c,i,j,x,y,ang in candidates(tracks)]

def estimate(pts,opt):
    v=[(s,z) for s,z,r,src in pts if abs(s)<=opt['radius']+1e-8]
    n=len(v)
    if n<opt['minimum'] or min(s for s,z in v)>0 or max(s for s,z in v)<0:return n,None
    a=sum(s for s,z in v)/n;b=sum(z for s,z in v)/n
    if opt['method']=='mean':return n,b
    den=sum((s-a)**2 for s,z in v)
    if den<1e-12:return n,None
    return n,b-a*sum((s-a)*(z-b) for s,z in v)/den

def save(folder,lines,hits,opt,settings,errors):
    from engine import evaluate
    from collections import Counter
    counts=dict(Counter(r[-1] for r in evaluate(hits,opt)))
    save_project(folder/'hasil.sbes',lines,hits,opt,settings,errors)
    return counts

def save_project(path,lines,hits,opt,settings,errors):
    import zipfile
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,compresslevel=2) as f:
        for name,item in [('lines',lines),('hits',hits),('options',opt),('settings',settings),('errors',errors)]:
            f.writestr(name+'.json',json.dumps(item,separators=(',',':'),allow_nan=False))

def pooled(u,v,o):
    import statistics
    a,b=ORDERS[o['order']]
    data=[z for side in (u,v) for d,z,*_ in side if abs(d)<=o['radius']+1e-8 and math.isfinite(z)]
    n=len(data)
    mean=statistics.fmean(data) if n else None
    sd=statistics.stdev(data) if n>1 else None
    se=sd/math.sqrt(n) if n>1 else None
    return n,mean,sd,se,1.96*se if n>1 else None,math.hypot(a,b*mean) if n else None
