import numpy as np
from continuity import reconnect
from types import SimpleNamespace as Obj
def spans(mask):
    return np.flatnonzero(np.diff(np.r_[False,mask,False])).reshape(-1,2)

def segments(old,good):
    return np.cumsum(good&np.r_[True,(old[1:]!=old[:-1])|~good[:-1]])*good

def prepare(src,channel):
    for key,t in src.items():
        t.id=key;t.orig=t.seg>0;t.res=np.zeros(len(t.seg),bool);t.drop=t.res.copy();t.vert=t.res.copy()
        t.z=np.where(np.isfinite(t.a[3+channel]),t.a[3+channel],t.a[6-channel])
        t.u,t.v=(t.a[2],t.a[1]) if t.fam=='NS' else (t.a[1],t.a[2])
        t.link=np.zeros(len(t.seg),int)
        t.audit={};t.ref=np.full(len(t.seg),np.nan)

def rescue(src,config,classify,opt):
    # Independent geometric support from accepted parallel survey tracks.
    for fam in ['NS','EW']:
        pool=[t for t in src.values() if t.fam==fam]
        grid={}
        for t in pool:
            i=np.flatnonzero(t.orig)[::15]
            for j in i:grid.setdefault(int(t.u[j]//50),[]).append((t.v[j],t.id))
        for t in pool:
            for lo,hi in spans((t.r=='END')|(t.r=='OFF_LINE')):
                u=t.u[lo:hi];v=t.v[lo:hi]
                if len(u)<20 or np.ptp(u)<opt['long'] or not np.isfinite(u+v).all():continue
                k=max(1,len(u)//10)
                du=np.median(u[-k:])-np.median(u[:k])
                if abs(du)<.65*np.ptp(u):continue
                slope=(np.median(v[-k:])-np.median(v[:k]))/du
                if abs(slope)>.035:continue
                offset=np.median(v-slope*u)
                if np.median(abs(v-slope*u-offset))>config['corridor']*.55:continue
                ends=np.array([min(u),max(u)])
                axis=np.column_stack((ends,slope*ends+offset))
                if fam=='NS':axis=axis[:,::-1]
                _,r,_,_,_,seg=classify(axis,t.a[:,lo:hi],config)
                for start,end in spans(seg>0):
                    iv=np.arange(start,end,12)
                    if abs(u[end-1]-u[start])<opt['long']:continue
                    support=0
                    for j in iv:
                        g=grid.get(int(u[j]//50),[])
                        if any(25<a-v[j]<165 and b!=t.id for a,b in g) and any(-165<a-v[j]<-25 and b!=t.id for a,b in g):support+=1
                    if support<len(iv)*.70:continue
                    sl=slice(lo+start,lo+end)
                    t.res[sl]=True;t.seg[sl]=seg[start:end]+t.seg.max()

def rank(t):
    # Only count distance between successive usable samples in the same segment.
    valid=(t.seg>0)&np.isfinite(t.z)
    t.length=float(np.sum(np.abs(np.diff(t.u))[(np.diff(t.seg)==0)&valid[1:]&valid[:-1]]))
    i=np.flatnonzero(valid)
    if not len(i):return False
    t.bounds=(t.u[i].min(),t.u[i].max(),t.v[i].min(),t.v[i].max())
    t.sorted=i[np.argsort(t.u[i])]
    return True

def overlap(pool,opt,extra=False):
    ordered=sorted(pool,key=lambda t:(-t.length,t.id))
    for idx,t in enumerate(ordered):
        a,b,c,d=t.bounds
        if extra and not t.extra.any():continue
        for pos,h in enumerate(ordered if extra else ordered[:idx]):
            if h is t:continue
            if t.fam!=h.fam:continue
            e,f,g,l=h.bounds;tol=opt['sep']
            if min(b,f)-max(a,e)<opt['over'] or g>d+tol or l<c-tol:continue
            p=t.sorted[(t.u[t.sorted]>=e)&(t.u[t.sorted]<=f)&~t.drop[t.sorted]]
            if extra:p=p[t.extra[p]>0]
            q=h.sorted[~h.drop[h.sorted]]
            if extra and pos>=idx:q=q[h.extra[q]==0]
            if not len(p) or not len(q):continue
            j=np.searchsorted(h.u[q],t.u[p]).clip(0,len(q)-1)
            prev=np.maximum(0,j-1)
            j=q[np.where(abs(h.u[q[prev]]-t.u[p])<abs(h.u[q[j]]-t.u[p]),prev,j)]
            m=(abs(t.u[p]-h.u[j])<=.85)&(abs(t.v[p]-h.v[j])<=tol)
            pp=p[m];jj=j[m]
            if not len(pp):continue
            cuts=np.flatnonzero((np.diff(t.u[pp])>2)|(np.diff(t.seg[pp])!=0)|(np.diff(h.seg[jj])!=0))+1
            for i,k in zip(np.r_[0,cuts],np.r_[cuts,len(pp)]):
                ix=pp[i:k];iy=jj[i:k]
                if t.u[ix[-1]]-t.u[ix[0]]<opt['over']:continue
                if np.median(abs(t.z[ix]-h.z[iy]))>.4:continue
                same=ix[abs(t.z[ix]-h.z[iy])<=.5]
                t.drop[same]=True;t.link[same]=h.id

def anomaly(pool,opt):
    if opt.get('terrain_guard'):
        # Local linear prediction for closely spaced, regularly sampled steep transects.
        for t in pool:
            for a,b in spans((t.seg>0)&~t.drop&np.isfinite(t.z)):
                j=np.arange(a+3,b-3)
                j=j[t.seg[j-3]==t.seg[j+3]]
                if not len(j):continue
                ref=np.median([(t.z[j-k]+t.z[j+k])/2 for k in (1,2,3)],axis=0)
                t.ref[j]=ref
                hit=j[abs(t.z[j]-ref)>opt['vertical']]
                t.vert[hit]=True
                for h in hit:t.audit[int(h)]=['Along-track spike',float(t.ref[h]),opt['vertical'],6]
        return
    # Compare independent parallel occupations, not the checkline being evaluated.
    bins={}
    for t in pool:
        i=t.sorted[~t.drop[t.sorted]]
        if not len(i):continue
        keys=np.floor(t.u[i]/20).astype(int)
        for ix in np.split(i,np.flatnonzero(np.diff(keys))+1):
            if len(ix)<4:continue
            bins.setdefault((t.fam,int(t.u[ix[0]]//20)),[]).append((t,ix,np.median(t.v[ix]),np.median(t.z[ix])))
    for items in bins.values():
        vs=np.array([b[2] for b in items]);zs=np.array([b[3] for b in items])
        for t,ix,v,z in items:
            near=np.flatnonzero((abs(vs-v)>=25)&(abs(vs-v)<180))
            if len(near)<3:continue
            ref=np.median(zs[near]);mad=np.median(abs(zs[near]-ref))
            t.ref[ix]=ref
            limit=max(opt['vertical'],6*1.4826*mad)
            t.vert[ix]=abs(t.z[ix]-ref)>limit
            for h0 in ix[t.vert[ix]]:
                t.audit[int(h0)]=['Parallel tracks',float(ref),float(limit),int(len(near))]
    for t in pool:
        # short spikes inside uninterrupted records
        for a,b in spans((t.seg>0)&~t.drop&np.isfinite(t.z)):
            if b-a<11:continue
            j=np.arange(a+5,b-5)
            m=(np.abs(t.z[j-5]-t.z[j+5])<.4)&(t.seg[j-5]==t.seg[j+5])
            mean=(t.z[j-5]+t.z[j+5])/2
            pick=m&(abs(t.z[j]-mean)>opt['vertical'])&~t.vert[j]
            for h0,v0 in zip(j[pick],mean[pick]):
                t.audit[int(h0)]=['Along-track spike',float(v0),opt['vertical'],2]
            t.vert[j[pick]]=True;t.ref[j[pick]]=mean[pick]

def solve(src,channel,config,classify,opt,meter=lambda *a:None):
    meter(.34,"Recovering tracks")
    prepare(src,channel)
    if opt['recover']:rescue(src,config,classify,opt)
    if opt['trim']:
        previous=[t for t in src.values() if t.fam!='REVIEW' and rank(t)]
        overlap(previous,opt)
    meter(.4,"Checking continuity and overlap")
    reconnect(src,config,opt)
    pool=[t for t in src.values() if t.fam!='REVIEW' and rank(t)]
    if opt['trim']:overlap(pool,opt,extra=True)
    meter(.46,'Checking depths')
    if opt['detect']:anomaly(pool,opt)
    for t in src.values():
        t.seg=segments(t.seg,(t.seg>0)&~t.drop)
        t.r[t.res]='KEEP';t.r[t.drop]='OVERLAP'
