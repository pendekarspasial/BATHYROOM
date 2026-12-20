"""Acquisition times, field records and reproducible crossing checks."""
from datetime import datetime,date,timedelta,timezone,time
import math,csv,zipfile,io,json
import numpy as np
import qc,engine
from pathlib import Path
from collections import defaultdict
from functools import lru_cache

def start(h):
    try:return datetime.strptime(h['TND'].split()[1],'%m/%d/%Y').date().isoformat()
    except (KeyError,IndexError,ValueError):return ''

def index(p):
    p.clock={}
    with zipfile.ZipFile(p.path) as z:
        for l in p.lines:
            with np.load(io.BytesIO(z.read(l[0]+'.npz')),allow_pickle=False) as d:
                t=d['time'].copy()
                if not p.s.get('input_options'):
                    valid=np.isfinite(t)
                    t[valid]+=86400*np.cumsum(np.r_[False,np.diff(t[valid])<-43200])[:valid.sum()]
                p.clock[l[0]]=d['row'],t,str(d['start']) if 'start' in d else ''
    p.span=[bounds(p,l) for l in p.lines]

@lru_cache(1024)
def dayname(d):
    return ('Mon','Tue','Wed','Thu','Fri','Sat','Sun')[date.fromisoformat(d).weekday()] if d else 'Unknown'

def stamp(p,k,i):
    rows,t,base=p.clock[k]
    base=p.extra['dates'].get(k,base)
    if i>=len(t) or not math.isfinite(t[i]):return [dayname(base),base or 'Unknown','Unknown']
    v=float(t[i])
    if p.s.get('input_options') and 315532800<=v<4102444800:
        base='1970-01-01'
    elif not 0<=v<86400*366:return ['Unknown']*3
    days,ms=divmod(round(v*1000),86400000)
    if base:base=(date.fromisoformat(base)+timedelta(days=days)).isoformat()
    return [dayname(base),base or 'Unknown',f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}']

def rowtime(p,k,row):
    rows=p.clock[k][0];j=np.searchsorted(rows,row)
    return stamp(p,k,j) if j<len(rows) and rows[j]==row else ['Unknown']*3

def bounds(p,l):
    k=l[0];t=p.clock[k][1];ix=np.flatnonzero(np.isfinite(t))
    return stamp(p,k,ix[0] if ix.size else 0)+stamp(p,k,ix[-1] if ix.size else len(t))

def times(p,r):
    h=p.hits[r[0]-1]
    return [rowtime(p,k,min(side,key=lambda x:abs(x[0]))[2]) if side else stamp(p,k,int(np.argmin(np.linalg.norm(p.lookup[k][7]-h[2:4],axis=1)))) for k,side in zip(h[:2],h[5:7])]

def notes(p,ts):
    key=' '.join(ts[1:])[:19]
    return [s for s in p.extra['notes'] if s[0]<=key<=s[1] and 'Unknown' not in key]

def loadnotes(file):
    if str(file).lower().endswith('.xlsx'):
        import openpyxl
        w=openpyxl.load_workbook(file,read_only=True,data_only=True)
        rows=list(w.active.values);w.close()
    else:
        with open(file,encoding='utf-8-sig',newline='') as f:rows=list(csv.reader(f))
    fields=['date','start','end','shift','condition','remarks']
    cols=[list(str(x).strip().lower() for x in rows[0]).index(k) for k in fields]
    out=[]
    for r in rows[1:]:
        if not any(r):continue
        d,a,b,*meta=[str(r[i] or '').strip() for i in cols]
        a,b=[datetime.fromisoformat(d[:10]+' '+v) for v in (a,b)]
        if b<a:b+=timedelta(days=1)
        out.append([str(a)[:19],str(b)[:19],*meta])
    return out

def token(h):
    if len(h)==13:h=h[1:]
    return json.dumps([*h[:2],round(float(h[2]),3),round(float(h[3]),3)])
def radius(p,h):return p.extra['manual'].get(token(h),p.qo['radius'])
def recalc(p):
    p.calc_cache={}
    p.rows=engine.evaluate(p.hits,p.qo)
    for i,h in enumerate(p.hits):
        if token(h) in p.extra['manual']:
            p.rows[i]=(i+1,*engine.evaluate([h],dict(p.qo,radius=radius(p,h)))[0][1:])
def stat(p,r):
    h=p.hits[r[0]-1]
    rad=radius(p,h)
    if not hasattr(p,'calc_cache'):p.calc_cache={}
    key=(id(h),p.qo['order'],rad)
    if key not in p.calc_cache:p.calc_cache[key]=qc.pooled(*h[5:7],dict(p.qo,radius=rad))
    return p.calc_cache[key]
def state(p,r):
    return p.extra['cases'].get(engine.review_key(p,r),['Reviewed' if engine.review_key(p,r) in p.reviews else 'Unreviewed',''])
def origin(p,r):
    k=token(r)
    if k in p.extra['manual']:return 'Manual'
    return 'Automatic' if k in p.basekeys else 'Recovered'

cols=['Main day','Main date','Main time','Cross day','Cross date','Cross time','N','Mean','SD','SE','CI95','Delta check','Warning','Origin','Review state','Notes','Main shift','Cross shift','Radius m']
def extra(p,r):
    a,b=times(p,r);delta='Unassessed';warn=''
    if r[10]!=None:
        ok=abs(r[10])<=r[11]
        delta='Within' if ok else 'Above'
        if ok!=(r[-1]=='IN'):warn='Disagreement'
    return [*a,*b,*stat(p,r)[:5],delta,warn,origin(p,r),*state(p,r),*[' / '.join(x[2] for x in notes(p,t)) for t in (a,b)],radius(p,r)]

def groups(p,rows):
    out=defaultdict(list)
    for r in rows:
        for role,t in zip(['Main','Cross'],times(p,r)):
            shifts={x[2] for x in notes(p,t)} or {'Unknown'}
            for shift in shifts:out[role,*t[:2],t[2][:2]+':00' if t[2]!='Unknown' else 'Unknown',shift].append(r)
    for k,rs in sorted(out.items()):
        n,m,g,b,u,*_=engine.summary(rs)
        ds=[r[10] for r in rs if r[10]!=None];cs=[stat(p,r)[4] for r in rs if r[10]!=None]
        yield [*k,n,m,b,round(100*b/m,2) if m else None,*[round(float(v),5) if m else None for a in [ds,cs] for v in ([min(a),np.mean(a),max(a)] if m else [None]*3)]]

def changes(p):
    for k,a,b in zip(['Clean','Crossings','Assessed','Within','Above','Unassessed','Bias','SD','RMSE'],[p.base_count,*engine.summary(engine.evaluate(p.original_hits,p.qo))],[p.model,*engine.summary(p.rows)]):
        yield [k,a,b,None if None in (a,b) else round(b-a,6)]

def writecsv(p,path):
    with open(path,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(engine.HEADER+cols)
        for r in p.rows:w.writerow([*r,*extra(p,r)])

