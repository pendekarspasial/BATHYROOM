"""Run from the BATHYROOM source tree. Generates synthetic measurements only."""
from pathlib import Path
import csv, datetime as dt, math, io, zipfile, sys, tempfile, json
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent))
import workflow as wf,engine,resolve,clean
names=list(wf.PRESETS)
spec=[
 ('Low relief',40,12,600,['Inner shelf','Open shelf','Oblique shelf']),
 ('Reef and rock',5,16,200,['Fine grooves','Broad spurs','Oblique grooves']),
 ('Mobile sand',30,12,900,['Coastal waves','Offshore waves','Compound waves']),
 ('Steep slopes',15,16,250,['Gentle wall','Incised wall','Narrow canyon']),
 ('Shallow channels',10,13,50,['Straight channel','Bend','Alternating thalweg'])]
def code(i,j):return 'LRSWC'[i]+str(j+1)
def folder(i):return ROOT/('%02d '%(i+1)+spec[i][0])
def file(i,j):return folder(i)/(code(i,j)+' '+spec[i][4][j]+'.zip')
def bed(i,j,x,y):
    sin,cos=np.sin,np.cos
    tw=2*np.pi
    if i==0:
        return [14,22,31][j]+np.tan(np.radians([.05,.1,.08][j]))*(y+x*[0,0,.5][j])+.035*cos(tw*x/180)*sin(tw*y/230)
    if i==1:
        lam,H=[18,34,26][j],[.5,1,1.5][j]
        return 3+y*np.tan(np.radians(2.5))+H*(.5+.5*cos(tw*(x+[0,.04,.16][j]*y+1.2*sin(y/42))/lam))**2
    if i==2:
        L,H=[760,203,203][j],[1.5,1.79,1.79][j]
        u=y+.07*x
        return [17,28,26][j]+.0009*y-H/2*cos(tw*u/L)+(0 if j<2 else .12*sin(tw*u/10.14))
    if i==3:
        d=abs(y-125-6*sin(x/65))
        return 42+np.tan(np.radians([4.5,12,24][j]))*np.clip(102-d,0,[72,85,96][j])
    c=25+[0,3,5][j]*sin(tw*x/140)
    return 2+4.5*np.maximum(0,1-((y-c)/25)**2)*(1+[0,.04,.12][j]*cos(tw*x/100))
def tracks(i,j):
    _,sp,n,ht,_=spec[i];width=n*sp
    rng=np.random.default_rng(61220+10*i+j+1000*int(j==2))
    E,N=400000+i*2000,9200000+j*2000
    for idx in range(n+5):
        main=idx<=n;L=ht if main else width+2*sp
        u=np.arange(0,L+.1,.5);m=len(u)
        if idx%2:u=u[::-1]
        coord=sp*idx if main else ht*(idx-n)/5
        v=coord+sp*(.035*np.sin(u*2*np.pi/95+idx)+.012*np.cos(u/19+idx))
        if idx==2:v+=sp*.31*np.exp(-((u-L*.47)/max(7,sp*1.3))**2)
        x,y=(v,u) if main else (u-sp,v)
        x,y=np.round(x,2),np.round(y,2)
        z=bed(i,j,x,y)
        fname=('M%02d'%idx if main else 'C%02d'%(idx-n))+'.EDT'
        day=dt.date(2025,i+1,2+j*5+int(not main))
        start=dt.datetime.combine(day,dt.time(8 if main else 14))+dt.timedelta(minutes=idx*9)
        pts=[(coord,0),(coord,L)] if main else [(-sp,coord),(width+sp,coord)]
        lines=['FTP ALL 2','ELL WGS 84','PRO "TME" 111 0.9996 0 0 0 500000 10000000',start.strftime('TND %H:%M:%S %m/%d/%Y'),'LIN 2',*[f'PTS {E+a} {N+b}' for a,b in pts],'EOH']
        # Artificial dual-channel observations share a weak common perturbation.
        common=rng.normal(0,.012,m)
        a=z+common+rng.normal(0,.016,m);b=z+common+.025+rng.normal(0,.023,m)
        flag=np.zeros((2,m),int);events={}
        for h,k in enumerate(range(19+idx%12,m-10,67)):
            channel=h%2
            err=[.55,1.2,2.,3.8,5.][(idx+h)%5]*(-1 if (idx+h)%2 and z[k]>6 else 1)
            (a,b)[channel][k]+=err
            events[k]=('spike',channel+1,err)
        if idx in [0,3]:
            for k in [9,10,11]:
                flag[:,k]=2;events[k]=('no_depth',0,0)
            flag[0,14]=2;events[14]=('fallback',1,0)
        if j==2 and idx==n+3:
            a+=.65;b+=.65
        truth=[]
        for k in range(m):
            ts=start+dt.timedelta(milliseconds=k*210+int(idx==5 and k>=m//2)*8000)
            if k in events:truth.append([fname,len(lines)+1,*events[k],round(z[k],5)])
            lines.append(f"{k},{E+x[k]:.2f},{N+y[k]:.2f},{ts.strftime('%H:%M:%S.%f')[:-3]},{a[k]:.4f},{flag[0,k]},0,{b[k]:.4f},{flag[1,k]},0,0,0,0")
        yield fname,('\r\n'.join(lines)+'\r\n').encode(),truth
def write(path,headers,rows):
    with open(path,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(headers);w.writerows(rows)
def generate():
    records=[]
    for i in range(5):
        folder(i).mkdir(exist_ok=True)
        for j in range(3):
            with zipfile.ZipFile(file(i,j),'w',zipfile.ZIP_DEFLATED) as f:
                for name,b,events in tracks(i,j):
                    f.writestr(name,b)
                    records.extend([code(i,j),*event] for event in events)
    write(ROOT/'Methods'/'Events.csv',['ID','EDT','row','event','channel','offset_m','true_depth_m'],records)
from functools import lru_cache
@lru_cache(maxsize=2)
def parsed(i,j):
    return [(ix,clean.read(b),ev) for ix,(_,b,ev) in enumerate(tracks(i,j),1)]
def matrix(i,j,ch,opt):
    src={};targets={}
    for ix,(rows,h,p,a),ev in parsed(i,j):
        fam,r,s,d,ang,seg=clean.classify(p,a,opt)
        src[ix]=resolve.Obj(a=a,fam=fam,p=p,r=r,why=r.astype("S12"),seg=seg,h=h,s=s,d=d,ang=ang)
        targets[ix]=np.isin(a[0]+1,[v[1] for v in ev if v[2]=='spike' and v[3]==ch])
    resolve.solve(src,ch,opt,clean.classify,opt,lambda *x:None)
    tp=fp=fn=tn=0
    for k,t in src.items():
        truth=targets[k];good=np.isfinite(t.z)&~truth
        tp+=sum(t.vert&truth);fp+=sum(t.vert&good);fn+=sum(~t.vert&truth);tn+=sum(~t.vert&good)
    return np.array([tp,fp,fn,tn])
def score(v):
    a,b,c,d=v
    return 5*a/max(1,5*a+4*b+c)
levels=[.25,.5,.75,1.,1.5,2.,2.5,3.,3.5,4.,5.,6.,8.,12.]
def tune(guard):
    rows=[]
    for i,n in enumerate(names):
        trial=[]
        for h in levels:
            opt=dict(wf.preset(n),vertical=h,terrain_guard=guard)
            v=sum(matrix(i,j,ch,opt) for j in (0,1) for ch in (1,2))
            trial.append((score(v),h))
            rows.append([n,h,*v,score(v)])
        print(n,max(trial),flush=True)
    write(ROOT/'Methods'/('Local.csv' if guard else 'Baseline.csv'),['Preset','threshold_m','TP','FP','FN','TN','F0.5'],rows)
def validate():
    rows=[]
    with tempfile.TemporaryDirectory() as temp:
        for i,n in enumerate(names):
            o=wf.preset(n)
            for j in range(3):
                ps=wf.process(file(i,j),Path(temp),o,'NS','1a',2.,lambda *a:None)
                assert len(ps)==2
                for ch,p in enumerate(ps,1):
                    assert not p.errors and len(p.lines)==spec[i][2]+5 and len(p.rows)>0
                    v=matrix(i,j,ch,o)
                    assert v[0]+v[1]==p.s['vertical']
                    rows.append([code(i,j),n,'test' if j==2 else 'calibration',ch,len(p.lines),p.size,p.model,p.s['recovered'],p.s['overlap'],p.s['vertical'],*v,score(v),*engine.summary(p.rows)])
            print(n,rows[-1],flush=True)
    write(ROOT/'Results.csv','ID Preset Split Depth EDT Records Clean Recovered Overlap Z_anomaly TP FP FN TN F0.5 Crossings Assessed Within Above Unassessed Bias SD RMSE'.split(),rows)
    write(ROOT/'Presets.csv',['Preset',*wf.preset(names[0])],[[n,*wf.preset(n).values()] for n in names])
if __name__=='__main__':
    if 'generate' in sys.argv:generate()
    if 'tune' in sys.argv:tune(False);tune(True)
    if 'validate' in sys.argv:validate()
