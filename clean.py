"""SBES  • EDT track filter. Source files stay unchanged."""
import csv, datetime, io, json, math, re, struct, sys, zipfile, itertools
from pathlib import Path
from contextlib import ExitStack
from collections import Counter
import numpy as np
import qc, resolve, journal

DEFAULT=dict(corridor=12.,angle=25.,window=6.,gap=5.,seconds=3.,minrun=12.,end=2.)
def val(s):
    try: return float(s)
    except (ValueError,TypeError): return math.nan

def read(data):
    rows=data.splitlines()
    h={}; pts=[]
    for j,b in enumerate(rows):
        p=b.decode('latin1').strip().split()
        if not p:continue
        if p[0]=='PTS':pts.append(list(map(float,p[1:3])))
        if p[0]=='LIN' and 'LIN' in h: raise ValueError('Multiple LIN records')
        h[p[0]]=' '.join(p[1:])
        if p[0]=='EOH':break
    else:raise ValueError('Missing EOH')
    pro=h.get('PRO','').split()
    if h.get('FTP')!='ALL 2' or not re.search('WGS[- ]?84',h.get('ELL','')) or len(pro)!=8 or pro[0]!='"TME"' or not np.allclose(list(map(float,pro[2:7])),[.9996,0,0,0,500000],rtol=0,atol=1e-6) or float(pro[7]) not in (0,10000000) or float(pro[1]) not in range(-177,178,6):
        raise ValueError('Expected FTP ALL 2 WGS84 UTM')
    h['_epsg']=(32700 if float(pro[7]) else 32600)+int((float(pro[1])+183)/6)
    if len(pts)<2 or len(pts)!=int(h.get('LIN',len(pts))) or not np.isfinite(pts).all():raise ValueError('Incomplete PTS')
    out=[]
    for k in range(j+1,len(rows)):
        if not rows[k].strip():continue
        f=rows[k].split(b',',13)
        if len(f)<13:raise ValueError('Short record at row '+str(k+1))
        if val(f[12]) not in (0,) and f[12].strip():raise ValueError('Check heave correction')
        try:
            a,b,c=map(float,f[3].split(b':')); t=a*3600+b*60+c
        except ValueError:t=math.nan
        corr=val(f[10])+val(f[11])
        def depth(i):return val(f[i])+val(f[i+2])+corr if val(f[i+1]) in (0,1) else math.nan
        out.append((k,val(f[1]),val(f[2]),t,depth(4),depth(7)))
    if not out:raise ValueError('No soundings')
    return rows,h,np.array(pts),np.array(out).T

def runs(mask):
    return np.flatnonzero(np.diff(np.r_[False,mask,False])).reshape(-1,2)

def classify(p,a,o):
    row,x,y,t,z1,z2=a
    n=len(x); best=np.full(n,np.inf); s=np.zeros(n); u=np.zeros(n); v=u.copy()
    length=0.; weights=[0.,0.]
    for (X,Y),(dx,dy) in zip(p,np.diff(p,axis=0)):
        d=math.hypot(dx,dy)
        if d<1e-6:continue
        co,si=dx/d,dy/d
        weights[0]+=d*(abs(si)>=.8660254); weights[1]+=d*(abs(co)>=.8660254)
        along=(x-X)*co+(y-Y)*si
        foot=along.clip(0,d)
        dist=np.hypot(x-X-foot*co,y-Y-foot*si)
        m=dist<best;best[m]=dist[m];s[m]=length+foot[m];u[m]=co;v[m]=si
        if not length:before=along.copy()
        after=along-d;length+=d
    if length<=0:raise ValueError('Zero-length plan')
    family='NS' if weights[0]>=.8*length else 'EW' if weights[1]>=.8*length else 'REVIEW'
    s=np.where(s==0,np.minimum(0,before),np.where(s==length,length+np.maximum(0,after),s))
    valid=np.isfinite(x)&np.isfinite(y)&np.isfinite(t)
    step=np.hypot(np.diff(x),np.diff(y));dt=np.diff(t);dt[dt<-43200]+=86400
    cut=np.r_[True,(~valid[1:])|(~valid[:-1])|(np.diff(row)>1)|(dt<0)|(dt>o['seconds'])|(step>o['gap'])]
    limits=np.r_[np.flatnonzero(cut),n]
    angle=np.full(n,180.);speed=np.zeros(n); segment=np.zeros(n,int)
    reason=np.full(n,'KEEP',dtype='U16')
    reason[best>o['corridor']]='OFF_LINE'
    reason[(s < -o['end'])|(s>length+o['end'])]='END'
    reason[~valid]='XY_TIME'
    for lo,hi in zip(limits,limits[1:]):
        if hi-lo<2:continue
        sl=slice(lo,hi)
        dist=np.r_[0,np.cumsum(step[lo:hi-1])]
        L=lo+np.maximum(0,np.searchsorted(dist,dist-o['window'],'right')-1)
        R=lo+np.minimum(hi-lo-1,np.searchsorted(dist,dist+o['window']))
        dx=x[R]-x[L];dy=y[R]-y[L]
        dot=dx*u[sl]+dy*v[sl]
        speed[sl]=dot/np.maximum(.001,dist[R-lo]-dist[L-lo])
        angle[sl]=np.degrees(np.arctan2(abs(dx*v[sl]-dy*u[sl]),abs(dot)))
    m=reason=='KEEP'
    reason[m&(angle>o['angle'])]='TURN'
    reason[m&(abs(speed)<.45)]='LOOP_STOP'
    # Choose one direction per file by aligned length.
    direction=1 if np.nansum(np.where((reason[1:]=='KEEP')&~cut[1:],np.diff(s),0))>=0 else -1
    reason[(reason=='KEEP')&(direction*speed<0)]='REVERSE'
    seg=0
    for lo,hi in zip(limits,limits[1:]):
        for i,j in runs(reason[lo:hi]=='KEEP'):
            i+=lo;j+=lo
            if direction*(s[j-1]-s[i])<o['minrun']:reason[i:j]='SHORT'
            else:
                seg+=1;segment[i:j]=seg
    return family,reason,s,best,angle,segment

WKT='PROJCS["WGS_1984_UTM_Zone_49S",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137,298.257223563]],PRIMEM["Greenwich",0],UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",500000],PARAMETER["False_Northing",10000000],PARAMETER["Central_Meridian",111],PARAMETER["Scale_Factor",0.9996],PARAMETER["Latitude_Of_Origin",0],UNIT["Meter",1]]'
class Points:
    shape_type=1
    fields=[('LINE_ID','C',8,0),('ROW_EDT','N',9,0),('ROLE','C',6,0),('SEG_ID','N',8,0),('EASTING','N',15,4),('NORTHING','N',16,4),('DEPTH','N',14,5),('XTD_M','N',12,3),('ATD_M','N',13,3),('Z_SRC','N',1,0),('FILLED','N',1,0),('DEPTH1','N',14,5),('DEPTH2','N',14,5)]
    def __init__(self,root,stack):
        def file(ext):return stack.enter_context(root.with_suffix(ext).open('wb'))
        self.shp=file('.shp');self.shx=file('.shx');self.db=file('.dbf')
        self.shp.write(bytes(100));self.shx.write(bytes(100))
        self.db.write(bytes(32))
        for k,t,w,d in self.fields:self.db.write(struct.pack('<11sc4xBB14x',k.encode(),t.encode(),w,d))
        self.db.write(b'\r');self.n=0;self.box=None
        root.with_suffix('.prj').write_text(WKT)
        stack.callback(self.close)
    def add(self,id,row,role,seg,x,y,z,d,s,src,fill,d1,d2):
        data=(' %-8s%9d%-6s%8d%15.4f%16.4f%14.5f%12.3f%13.3f%d%d%14.5f%14.5f'%(id,row,role,seg,x,y,z,d,s,src,fill,d1,d2)).encode()
        if len(data)!=self.width():raise OverflowError('DBF field overflow')
        self.db.write(data);self.shx.write(struct.pack('>ii',50+14*self.n,10));self.n+=1
        self.shp.write(struct.pack('>ii',self.n,10)+struct.pack('<idd',1,x,y))
        a,b,c,e=self.box or (x,y,x,y);self.box=(min(a,x),min(b,y),max(c,x),max(e,y))
    @classmethod
    def width(cls):return 1+sum(f[2] for f in cls.fields)
    def close(self):
        for f in [self.shp,self.shx]:
            size=f.tell()//2;f.seek(0);f.write(struct.pack('>i20xi',9994,size)+struct.pack('<ii8d',1000,self.shape_type,*(self.box or [0]*4),0,0,0,0))
        now=datetime.date.today();self.db.write(b'\x1a');self.db.seek(0)
        self.db.write(struct.pack('<BBBBIHH20x',3,now.year-1900,now.month,now.day,self.n,33+32*len(self.fields),self.width()))

def inputs(src,stack):
    if src.is_dir():
        return [(str(f.relative_to(src)),f.read_bytes) for f in sorted(src.rglob('*')) if f.suffix.lower()=='.edt' and f.is_file()]
    if src.suffix.lower()=='.edt':return [(src.name,src.read_bytes)]
    z=stack.enter_context(zipfile.ZipFile(src))
    return [(e.filename,lambda e=e:z.read(e)) for e in z.infolist() if e.filename.lower().endswith('.edt') and not e.filename.startswith('__MACOSX/')]

def process(src,parent,o=DEFAULT,channel=1,main='NS',notify=print,options=None,meter=lambda *a:None):
    options=dict(dict(continuity=True,bend=42.,extend=100.,recover=True,trim=True,detect=True,long=300.,sep=12.,over=10.,vertical=1.5),**(options or qc.defaults()))
    details={};tracks={};lines=[];errors=[]
    if not all(math.isfinite(v) and v>0 for v in o.values()) or o['angle']>=90:raise ValueError('Positive parameters required and angle < 90')
    folder=parent/('SBES_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    with ExitStack() as stack:
        jobs=inputs(src,stack)
        if not jobs:raise ValueError('No EDT files found')
        folder.mkdir(parents=True)
        (folder/'settings.json').write_text(json.dumps(dict(**o,channel=channel,main=main,qc=options),indent=2))
        def table(name,header):
            w=csv.writer(stack.enter_context((folder/name).open('w',encoding='utf-8-sig',newline='')))
            w.writerow(header.split());return w
        summary=table('inventory.csv','ID File Role Total Keep Review Model MissingSelected TVU Notes Fill1Kept Fill2Kept')
        review=table('review.csv','ID Row X Y Depth1 Depth2 ATD XTD Angle Reason')
        audit=table('fill.csv','ID Row From To Zcor_m Geometry')
        total_fill=np.zeros(2,dtype=int)
        model=Points(folder/'model',stack) if options['gis'] else None;num_model=0
        tvu=stack.enter_context(zipfile.ZipFile(folder/'TVU_v09.zip','w',zipfile.ZIP_DEFLATED,compresslevel=1))
        added=table('continuity.csv','ID File Action OldReason RowFrom RowTo N NafterOverlap Span_m E1 N1 E2 N2 PlanID')
        stats=table('segments.csv','ID File OldKeep LengthValid_m Recovered Overlap Vertical Model FinalGeo')
        actions=table('decisions.csv','ID FromRow ToRow Action Count LengthAxis_m OtherID MedianDepth MedianReference')
        nod=table('no_depth.csv','ID Row E N Raw1 Flag1 Raw2 Flag2')
        source={};total=kept=err=0;vsum=rsum=osum=0
        for ix,(name,get) in enumerate(jobs,1):
            id='L%06d'%ix
            meter(.34*(ix-1)/len(jobs),f'Reading EDT    {ix} / {len(jobs)}')
            notify(f'{ix}/{len(jobs)}   {name}')
            safe="'"+name if name.startswith(('=','+','-','@')) else name
            try:
                rows,h,p,a=read(get())
                fam,r,s,d,ang,seg=classify(p,a,o)
            except (ValueError,IndexError,zipfile.BadZipFile,RuntimeError) as e:
                summary.writerow([id,safe,'ERROR','','','','','','NO',str(e),'','']);err+=1;errors.append([id,name,str(e)]);continue
            source[ix]=resolve.Obj(a=a,fam=fam,p=p,r=r,why=r.astype("S12"),seg=seg,h=h,s=s,d=d,ang=ang)
        if len({item.h['_epsg'] for item in source.values()})>1:raise ValueError('Mixed EDT projections')
        notify('Checking continuity, overlaps and depth anomalies…')
        resolve.solve(source,channel,o,classify,options,meter)
        for ix,t0 in source.items():
            name,get=jobs[ix-1];id='L%06d'%ix
            meter(.5+.39*(ix-1)/len(jobs),f'Writing tracks    {ix} / {len(jobs)}')
            notify(f'Export {ix}/{len(jobs)}   {name}')
            safe="'"+name if name.startswith(('=','+','-','@')) else name
            rows=get().splitlines()
            a,fam,p,r,seg,h,s,d,ang=t0.a,t0.fam,t0.p,t0.r,t0.seg,t0.h,t0.s,t0.d,t0.ang
            role='REVIEW'  if fam=='REVIEW' else ('MAIN' if fam==main else 'CROSS')
            row,x,y,t,z1,z2=a
            missing1=~np.isfinite(z1)&np.isfinite(z2)
            missing2=~np.isfinite(z2)&np.isfinite(z1)
            filled=missing1 if channel==1 else missing2
            src_depth=np.where(filled,3-channel,channel)
            validxy=np.isfinite(x)&np.isfinite(y)
            buf=io.BytesIO()
            np.savez_compressed(buf,start=journal.start(h),time=t[validxy],row=(row[validxy]+1).astype('i4'),xy=np.column_stack((x[validxy],y[validxy])),d1=z1[validxy],d2=z2[validxy],seg=seg[validxy].astype('i4'),dist=d[validxy].astype('f4'),angle=ang[validxy].astype('f4'),along=s[validxy].astype('f4'),audit=json.dumps({int(row[k])+1:v for k,v in t0.audit.items()}))
            details[id]=buf.getvalue()
            z1[missing1]=z2[missing1];z2[missing2]=z1[missing2]
            z=a[channel+3]
            for i in np.flatnonzero(missing1|missing2):
                target=1 if missing1[i] else 2
                audit.writerow([id,int(row[i])+1,3-target,target,round(float(z[i]),6),r[i]])
                if seg[i]:
                    k=int(row[i]);fields=rows[k].split(b',')
                    dst,src=(4,7) if target==1 else (7,4)
                    fields[dst:dst+3]=fields[src:src+3]
                    rows[k]=b','.join(fields)
            ok=r=='KEEP';use=ok&np.isfinite(z)
            use&=~t0.vert
            vsum+=int(t0.vert.sum());rsum+=int(t0.res.sum());osum+=int(t0.drop.sum())
            for code,tag in enumerate(['BEND','TAIL','PLAN_MATCH'],1):
                for i,j in runs(t0.extra==code):
                    oldreason=' '.join(sorted(set(t0.why[i:j].astype(str))))
                    added.writerow([id,safe,tag,oldreason,int(row[i]+1),int(row[j-1]+1),j-i,int(ok[i:j].sum()),round(abs(t0.u[j-1]-t0.u[i]),2),x[i],y[i],x[j-1],y[j-1],'L%06d'%t0.guide[i] if t0.guide[i] else id])
            stats.writerow([id,safe,t0.orig.sum(),round(getattr(t0,'length',0),2),t0.res.sum(),t0.drop.sum(),t0.vert.sum(),use.sum(),ok.sum()])
            for action,mask in [('RECOVER',t0.res),('OVERLAP',t0.drop),('VERTICAL',t0.vert)]:
                for i,j in runs(mask):
                    def med(v):
                        w=v[np.isfinite(v)];return round(float(np.median(w)),4) if len(w) else ''
                    peers=' '.join('L%06d'%k for k in np.unique(t0.link[i:j]) if k) if action=='OVERLAP' else ''
                    actions.writerow([id,int(row[i]+1),int(row[j-1]+1),action,j-i,round(abs(t0.u[j-1]-t0.u[i]),2),peers,med(z[i:j]),med(t0.ref[i:j])])
            rawbad={}
            for j in np.flatnonzero(ok&~np.isfinite(z)):
                fields=rows[int(row[j])].split(b',')
                raw=[fields[k].decode('ascii','replace') for k in (4,5,7,8)]
                rawbad[int(row[j]+1)]=raw
                nod.writerow([id,int(row[j]+1),x[j],y[j],*raw])
            n=int(ok.sum());total+=len(row);kept+=n
            def num(v):return round(float(v),5) if math.isfinite(v) else ''
            num_model+=int(use.sum())
            if model:
                for i in np.flatnonzero(use):model.add(id,row[i]+1,role,seg[i],x[i],y[i],z[i],d[i],s[i],src_depth[i],filled[i],z1[i],z2[i])
            for i in np.flatnonzero(~use):
                review.writerow([id,int(row[i])+1,num(x[i]),num(y[i]),num(z1[i]),num(z2[i]),num(s[i]),num(d[i]),num(ang[i]),'VERTICAL' if t0.vert[i] else r[i] if not ok[i] else 'NO_DEPTH'])
            nfill=[int(sum(ok&missing1)),int(sum(ok&missing2))]
            total_fill+=nfill
            note=['%s=%s'%v for v in Counter(r[~ok]).items()]
            note.extend(['Recovered='+str(t0.res.sum()),'Overlap='+str(t0.drop.sum()),'Vertical='+str(t0.vert.sum())])
            note.extend(['D2→D1='+str(nfill[0]),'D1→D2='+str(nfill[1])])
            if not (h.get('TDF') or h.get('TFN')):note.append('CHECK TIDE')
            if not h.get('SVF'):note.append('CHECK SVP')
            export=role!='REVIEW' and n>=2 and np.any(ok&(np.isfinite(z1)|np.isfinite(z2)))
            if export:
                for k in row[~ok]:rows[int(k)]=b''
                # Insert a break if two adjacent rows belong to different segments.
                for i in np.flatnonzero(ok[1:]&ok[:-1]&(np.diff(seg)!=0))+1:
                    k=int(row[i]);rows[k]=b'\r\n'+rows[k]
                tvu.writestr(role+'/'+id+'.EDT',b'\r\n'.join(rows)+b'\r\n')
            summary.writerow([id,safe,role,len(row),n,len(row)-n,int(use.sum()),int((ok&~np.isfinite(z)).sum()),'YES' if export else 'NO',', '.join(note),*nfill])
            qc.add(lines,tracks,id,name,role,p,a,seg,z,note,r,filled,src_depth,t0,rawbad)
        notify('Finding actual crossings…')
        meter(.89,"Finding crossings")
        hits=qc.collect(tracks)
        notify('Saving project and tables…')
        meter(.96,"Saving project")
        counts=qc.save(folder,lines,hits,options,dict(**o,epsg=next(iter(source.values())).h['_epsg'],channel=channel,main=main,filled=int(total_fill[channel-1]),vertical=vsum,recovered=rsum,overlap=osum),errors)
        with zipfile.ZipFile(folder/'hasil.sbes','a') as archive:
            for id,blob in details.items():archive.writestr(id+'.npz',blob)
        journal.writecsv(journal.engine.Project(folder/'hasil.sbes'),folder/'crossing.csv')
        (folder/'summary.txt').write_text(f'EDT {len(jobs)} | Error {err} | Total {total} | Keep {kept} | Review {total-kept} | Recovered {rsum} | Overlap {osum} | Vertical {vsum} | Model {num_model} | Filled D1 and D2 {total_fill.tolist()} | Crossing {len(hits)} {counts}')
    return folder

