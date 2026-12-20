"""Additional recovery from original records only. No snapping or gap creation."""
import numpy as np

def runs(mask):
    return np.flatnonzero(np.diff(np.r_[False,mask,False])).reshape(-1,2)

def reconnect(src,config,opt):
    plans={}
    for t in src.values():
        t.extra=np.zeros(len(t.seg),'u1')
        t.guide=np.zeros(len(t.seg),'i4')
        t.before=t.seg.copy()
        if t.fam=='REVIEW':continue
        p=t.p[:,::-1] if t.fam=='NS' else t.p
        if np.ptp(p[:,0])<120 or np.ptp(p[:,1])>.06*np.ptp(p[:,0]):continue
        plans.setdefault(t.fam,[]).append((t.id,p[p[:,0].argsort()]))
    for t in src.values():
        if t.fam=='REVIEW' or not opt['continuity']:continue
        u,v=t.u,t.v
        row,x,y,time=t.a[:4]
        dt=np.diff(time);dt[dt<-43200]+=86400
        gap=(dt<0)|(dt>config['seconds'])|(np.diff(row)!=1)|(np.hypot(np.diff(x),np.diff(y))>config['gap'])|~np.isfinite(dt+np.diff(x)+np.diff(y))
        bad=(t.seg==0)&(t.r!='XY_TIME')
        length=np.hypot(*np.diff(t.p,axis=0).T).sum()
        # Cross-track distance to the extended axis only for assessment near an end.
        ext=np.maximum(0,np.maximum(-t.s,t.s-length))
        lateral=np.sqrt(np.maximum(0,t.d**2-ext**2))
        along=t.fam=='NS'
        for i,j in runs(bad):
            if gap[i:j-1].any():continue
            left=i>0 and t.seg[i-1] and not gap[i-1]
            right=j<len(u) and t.seg[j] and not gap[j-1]
            lo=i-int(bool(left));hi=j+int(bool(right))
            if hi-lo<2:continue
            du=np.diff(u[lo:hi]);dv=np.diff(v[lo:hi])
            distance=np.hypot(du,dv).sum()
            progress=abs(du.sum())/max(1.e-8,distance)
            if left and right:
                # Isolated excursions inside one continuous occupation.
                if distance<=350 and progress>=(.72 if distance<=35 else .935) and np.max(t.ang[i:j])<=opt['bend'] and np.max(t.d[i:j])<=(24 if along else 40) and np.max(ext[i:j])<=config['end']:
                    t.extra[i:j]=1
                continue
            if left or right:
                # Extend outwards to the first real turn. Do not re-admit a U-turn.
                ix=np.arange(i,j) if left else np.arange(j-1,i-1,-1)
                anchor=i-1 if left else j
                inner=anchor+(-1 if left else 1)
                if inner<0 or inner>=len(u) or t.seg[inner]!=t.seg[anchor]:continue
                ref=anchor
                for h in range(1,20):
                    test=anchor+(-h if left else h)
                    if test<0 or test>=len(u) or t.seg[test]!=t.seg[anchor]:break
                    ref=test
                direction=np.sign(u[anchor]-u[ref])
                ok=(t.ang[ix]<=min(24,opt['bend']))&(lateral[ix]<= (23 if along else 32))&(ext[ix]<=opt['extend'])&((u[ix]-u[anchor])*direction>=-.1)
                stop=np.flatnonzero(~ok)
                if len(stop):ix=ix[:stop[0]]
                if not len(ix):continue
                z=np.r_[anchor,ix]
                dist=np.hypot(np.diff(u[z]),np.diff(v[z])).sum()
                if dist>=3 and abs(u[ix[-1]]-u[anchor])>=.945*dist:
                    t.extra[ix]=2
                continue
            # An isolated short occupation may have another file's planned line.
            if i or j<len(u) or distance<100 or progress<.975 or np.ptp(v)>20:continue
            best=1e10;peer=0
            for key,p in plans.get(t.fam,[]):
                if key==t.id or np.min(u)<p[0,0]-10 or np.max(u)>p[-1,0]+10:continue
                if v.mean()<p[:,1].min()-15 or v.mean()>p[:,1].max()+15:continue
                delta=np.abs(v-np.interp(u,p[:,0],p[:,1]))
                score=np.percentile(delta,95)
                if score<=config['corridor'] and score<best:best=score;peer=key
            if peer:
                for a,b in runs(t.ang<=min(opt['bend'],30)):
                    if abs(u[b-1]-u[a])>=100:
                        t.extra[a:b]=3;t.guide[a:b]=peer
        # Preserve all old breaks except those with fully observed continuity.
        old=t.before;accepted=(old>0)|(t.extra>0)
        cut=gap|((old[1:]!=old[:-1])&(old[1:]>0)&(old[:-1]>0))
        t.seg=np.cumsum(accepted&np.r_[True,(~accepted[:-1])|cut])*accepted
        t.res|=t.extra>0
