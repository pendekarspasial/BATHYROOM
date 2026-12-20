"""Batch export, by map class. All geometry is in the input grid."""
import journal
import csv, datetime, struct, json, threading
import geodata,source_rules
from pyproj import CRS,Transformer
from contextlib import ExitStack
from pathlib import Path
import numpy as np
from clean import Points
from engine import detail, HEADER, LAYERS, summary

GROUPS={'model':(0,1,4),'review':(2,),'flag':(3,),'overlap':(5,),'z_anomaly':(6,),'deleted':(9,)}
QC=['order','radius','minimum','angle','method']

class Shapes(Points):
    fields=Points.fields+[('STATUS','C',12,0),('NO_Z','N',1,0)]
    def write(self,record,bounds,values):
        data=bytearray(b' ')
        for (_,typ,w,d),v in zip(self.fields,values):
            if v is None:field=' '*w
            elif typ=='C':field=str(v).ljust(w)
            elif d:field=f'{v:{w}.{d}f}'
            else:field=str(v).rjust(w)
            if len(field)!=w:raise OverflowError('DBF field overflow')
            data.extend(field.encode('ascii'))
        if len(data)!=self.width():raise ValueError('Incorrect DBF record')
        self.db.write(data)
        size=len(record)//2
        self.shx.write(struct.pack('>ii',self.shp.tell()//2,size))
        self.n+=1
        self.shp.write(struct.pack('>ii',self.n,size)+record)
        x,y,X,Y=bounds
        a,b,c,d=self.box or bounds
        self.box=min(x,a),min(y,b),max(X,c),max(Y,d)

class MapPoints(Shapes):
    fields=Shapes.fields+[('DAY','C',7,0),('DATE_OBS','C',10,0),('TIME_OBS','C',12,0),('LBL_LEVEL','N',1,0),('LABEL_M','C',14,0)]
    def point(self,row,level,stamp):
        x,y,z=row[4:7]
        self.write(struct.pack('<idd',1,x,y),(x,y,x,y),[*row,*stamp,level,'' if z is None else f'{z:.1f}'])

class Plans(Shapes):
    shape_type=3
    fields=[('LINE_ID','C',8,0),('ROLE','C',8,0),('VERTICES','N',8,0)]
    def line(self,l,tr=None):
        xy=np.asarray(l[6],dtype='<f8')
        if tr:xy=np.column_stack(tr.transform(*xy.T,errcheck=True))
        bounds=(*xy.min(0),*xy.max(0))
        self.write(struct.pack('<i4d3i',3,*bounds,1,len(xy),0)+xy.tobytes(),bounds,[l[0],l[2],len(xy)])

def inventory(p):
    # [map class, fallback, missing depth]
    n=np.zeros((10,2,2),dtype=np.int64)
    for l in p.lines:
        f=l[9]
        key=4*l[13]+2*((f&8)!=0)+((f&16)!=0)
        n+=np.bincount(key,minlength=40).reshape(n.shape)
    return n

def safe(name):
    return "'"+name if name.startswith(('=','+','-','@')) else name

def table(stack,path,fields):
    writer=csv.writer(stack.enter_context(path.open('w',encoding='utf-8-sig',newline='')))
    writer.writerow(fields)
    return writer

def number(x):return float(x) if np.isfinite(x) else None

def records(l,d,ch,indices):
    for i in indices:
        x,y=d['xy'][i]
        z=number(d['z'][i])
        filled=int(bool(l[9][i]&8))
        source=None if z is None else (3-ch if filled else ch)
        yield [l[0],d['row'][i],l[2],d['seg'][i],x,y,z,number(d['dist'][i]),number(d['along'][i]),
               source,filled,number(d['d1'][i]),number(d['d2'][i]),'Manual' if l[14][i]==2 and l[13][i] in (0,1) else LAYERS[l[13][i]],int(z is None)]

def batch(projects,dest,kinds,formats,fallback,extra,selected=None,meter=lambda *a:None,context=None):
    root=Path(dest)/datetime.datetime.now().strftime('Export_%Y%m%d_%H%M%S_%f')
    work=root.with_name(root.name+'.partial')
    work.mkdir(parents=True)
    ctx=context or {}
    model=ctx.get('surface')
    allp=ctx.get('projects',projects)
    if extra&{'tif','pdf'} and model is None:
        import surface
        model=surface.build(allp,ctx.get('options',('IDW',None,'Bilinear',None)),lambda msg:meter(2,msg),threading.Event())
    for j,p in enumerate(projects):
        ch=p.s['channel']
        folder=work/f'D{ch}'
        folder.mkdir()
        dest_epsg=ctx.get('output_epsg') or p.epsg
        tr=Transformer.from_crs(p.epsg,dest_epsg,always_xy=True) if dest_epsg!=p.epsg else None
        def data(l):
            d=detail(p,l)
            if tr:d=dict(d,xy=np.column_stack(tr.transform(*d['xy'].T,errcheck=True)))
            return d
        def crossing(r):
            if tr:return [*r[:3],*tr.transform(*r[3:5],errcheck=True),*r[5:]]
            return list(r)
        info=dict(channel=ch,source=getattr(p,"archive",p.path).name,categories=[LAYERS[i] for i in sorted(kinds)],
                  formats=sorted(formats),include_fallback=fallback,extras=sorted(extra),counts={},crs=f'EPSG:{dest_epsg}',working_epsg=p.epsg,vertical_datum=ctx.get('meta',{}).get('Vertical datum',p.s.get('datum','Unknown')),mode=p.mode)
        def notify(percent,text):meter(4+95*(j+percent/100)/len(projects),text)
        idx=next(i for i,q in enumerate(allp) if q.s['channel']==ch)
        if p.s.get('input_options'):
            info['input']=p.s['input_options'];info['validation']=p.s.get('validation',{})
        if 'tif' in extra:
            info['raster']=geodata.geotiff(folder/'depth.tif',model,idx,lambda f:notify(f*30,f'Writing D{ch} GeoTIFF'),p.epsg)
            info['raster']['source']=source_rules.describe(p)
            info['raster']['settings']={k:v for k,v in p.rules.items() if k!='boundary'}
            if tr:
                info['raster'].update(geodata.warp(folder/'depth.tif',p.epsg,dest_epsg))
                info['raster']['working_cell_m']=info['raster'].pop('cell_m')
        if 'xlsx' in extra:
            import inspection,desktop
            rr=next((r for r in p.rows if desktop.ident(p,r)==ctx.get('hit')),None)
            if not rr:rr=next((r for r in p.rows if r[-1]=='CHECK'),p.rows[0])
            inspection.workbook(p,rr,folder/'QC.xlsx')
        if 'pdf' in extra or 'txt' in extra:
            import reports
            notify(32,'Preparing statistics')
            reports.write(folder,p,model,idx,ctx,extra)
        with ExitStack() as stack:
            if 'tvu' in extra:
                tv=table(stack,folder/'crossings.csv',HEADER+journal.cols+QC)
                tv.writerows([*crossing(r),*journal.extra(p,r),*[journal.radius(p,r) if k=="radius" else p.qo[k] for k in QC]] for r in p.rows)
            if 'edt' in extra:
                l=p.lookup[selected]
                d=data(l)
                w=table(stack,folder/(selected+'_all_rows.csv'),[f[0] for f in Shapes.fields]+['EDT','Day','Date','Time'])
                w.writerows([*r,safe(l[1]),*journal.rowtime(p,l[0],r[1])] for r in records(l,d,ch,range(len(d['row']))))
            plan=Plans(folder/'planned_lines.shp',stack) if 'plan' in extra else None
            index=table(stack,folder/'tracks.csv',['LINE_ID','EDT','ROLE','PTS_COUNT','StartDay','StartDate','StartTime','EndDay','EndDate','EndTime'])
            labels=MapPoints(folder/'labels',stack) if 'labels' in extra else None
            levels=None
            if labels or ('shp' in formats and kinds&{0,1,4}):
                notify(38,'Ranking sounding labels')
                levels=geodata.label_levels(p,kinds,fallback)
            outputs={}
            for name,ids in GROUPS.items():
                use=set(ids)&kinds
                if not formats or not use:continue
                path=folder/name
                w=table(stack,path.with_suffix('.csv'),[f[0] for f in Shapes.fields]+['EDT','Day','Date','Time']) if 'csv' in formats else None
                shp=MapPoints(path,stack) if 'shp' in formats else None
                xyz=stack.enter_context(path.with_suffix('.xyz').open('w')) if 'xyz' in formats and name!='flag' else None
                outputs[name]=(list(use),w,shp,xyz)
                info['counts'][name]={'selected':0,'missing_z':0,'xyz_written':0}
            for ix,l in enumerate(p.lines):
                index.writerow([l[0],safe(l[1]),l[2],len(l[6]),*p.span[ix]])
                if plan and len(l[6])>=2:plan.line(l,tr)
                if labels:
                    label_ids=np.flatnonzero(levels[l[0]]<4)
                    if len(label_ids):
                        for i,row in zip(label_ids,records(l,data(l),ch,label_ids)):labels.point(row,levels[l[0]][i],journal.stamp(p,l[0],i))
                if outputs:
                    d=data(l)
                    for name,(use,w,shp,xyz) in outputs.items():
                        mask=np.isin(l[13],use)
                        if not fallback:mask&=(l[9]&8)==0
                        if not mask.any():continue
                        valid=mask&np.isfinite(d['z'])
                        count=info['counts'][name]
                        count['selected']+=int(mask.sum())
                        count['missing_z']+=int(mask.sum()-valid.sum())
                        if xyz:
                            np.savetxt(xyz,np.column_stack((d['xy'][valid],d['z'][valid])),fmt='%.6f')
                            count['xyz_written']+=int(valid.sum())
                        if w or shp:
                            indices=np.flatnonzero(mask)
                            for i,row in zip(indices,records(l,d,ch,indices)):
                                if w:w.writerow([*row,safe(l[1]),*journal.stamp(p,l[0],i)])
                                if shp:
                                    shp.point(row,levels[l[0]][i] if name=='model' else 0,journal.stamp(p,l[0],i))
                notify(40+60*(ix+1)/len(p.lines),f'Exporting D{ch}    {ix+1} / {len(p.lines)} EDT')
            if labels:info['representative_labels']=labels.n
            if plan:info['planned_lines']=plan.n
        for prj in folder.glob('*.prj'):prj.write_text(CRS.from_epsg(dest_epsg).to_wkt(version='WKT1_ESRI'),encoding='utf8')
        (folder/'manifest.json').write_text(json.dumps(info,indent=2),encoding='utf8')
    work.rename(root)
    return root
