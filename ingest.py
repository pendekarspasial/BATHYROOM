"""Survey interchange. Coordinates always enter the calculation engine in metres."""
from pathlib import Path
import csv, datetime as dt, io, json, re, sqlite3, struct, zipfile, math, itertools
from types import SimpleNamespace
import numpy as np
from pyproj import CRS, Transformer
import qc, clean, engine
MODES=['Scattered points','Survey lines','Existing raster']
FIELDS=['X','Y','Depth 1','Depth 2','Line ID','Role','Time','Quality flag','Date']
DELIMS={'Whitespace':None,'Comma':',','Semicolon':';','Tab':'\t','Pipe':'|'}
def epsg(v):
    v=str(v).upper().strip().replace('EPSG:','').replace('UTM','').strip()
    if re.fullmatch(r'\d{1,2}[NS]',v) and 1<=int(v[:-1])<=60:v=(32600 if v[-1]=='N' else 32700)+int(v[:-1])
    return CRS.from_epsg(int(v)).to_epsg()
def metric(v):
    c=CRS.from_epsg(epsg(v))
    if not c.is_projected or any(abs(a.unit_conversion_factor-1)>1e-9 for a in c.axis_info[:2]):raise ValueError('Choose a projected working CRS in metres, e.g. UTM 49S.')
    return c.to_epsg()
def initial(path):
    path=Path(path);ext=path.suffix.lower()
    if path.is_dir():
        files=folder_files(path)
        if not files:raise ValueError('No delimited tables in this folder.')
        return initial(files[0])
    opt=dict(mode=MODES[0],delimiter='Whitespace',skip=0,header=False,decimal='.',layer='',source='',work='',datum='Unknown',sign='Depth (+ down)',unit='m',offset=0.,nodata='-9999',reject='',gap=30.,seconds=10.,turn=70.,mapping={},layers=[])
    src=None
    if ext=='.shp':
        prj=path.with_suffix('.prj')
        if prj.exists():src=CRS.from_wkt(prj.read_text()).to_epsg()
    elif ext=='.gpkg':
        with db(path) as conn:
            opt['layers']=[n for n, in conn.execute("SELECT table_name FROM gpkg_geometry_columns WHERE upper(geometry_type_name) in ('POINT','GEOMETRY')")]
            if not opt['layers']:raise ValueError('The GeoPackage contains no point layer.')
            opt['layer']=opt['layers'][0];src=layer_info(path,opt['layer'])[1]
    elif ext=='.xlsx':
        import openpyxl
        book=openpyxl.load_workbook(path,read_only=True,data_only=True);opt['layers']=book.sheetnames;opt['layer']=book.sheetnames[0];book.close()
    elif ext in ('.las','.laz'):
        import laspy
        with laspy.open(path) as f:
            c=f.header.parse_crs();src=c.to_epsg() if c else None
        opt['sign']='Elevation (+ up)'
    elif ext in ('.tif','.tiff'):
        import rasterio
        with rasterio.open(path) as f:
            src=f.crs.to_epsg() if f.crs else None;opt['mode']=MODES[2]
            opt['layers']=[str(i+1) for i in range(f.count)];opt['layer']='1'
    else:
        with path.open(encoding='utf-8-sig',errors='replace') as f:
            first=next((s for s in f if s.strip() and not s.lstrip().startswith('#')),'')
        for n in ['Tab','Semicolon','Pipe','Comma']:
            if DELIMS[n] in first:opt['delimiter']=n;break
        if opt['delimiter']=='Semicolon' and re.search(r'\d,\d',first):opt['decimal']=','
    if src and src>0:
        opt['source']=str(src)
        try:opt['work']=str(metric(src))
        except ValueError:pass
    if ext in ('.xlsx','.csv','.txt','.xyz','.tsv','.dat'):
        row=next(iter(raw(path,opt)),[])
        opt['header']=sum(not finite(str(k).replace(',','.')) for k in row[:3])>=2
    return opt
def finite(v):
    try:return math.isfinite(float(v))
    except (TypeError,ValueError):return False
def db(path):
    return sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
def layer_info(path,name):
    with db(path) as c:
        return c.execute('SELECT column_name,srs_id FROM gpkg_geometry_columns WHERE table_name=?',(name,)).fetchone()
def raw(path,o):
    ext=path.suffix.lower()
    if ext=='.xlsx':
        import openpyxl
        book=openpyxl.load_workbook(path,read_only=True,data_only=True)
        try:yield from itertools.islice(book[o['layer']].values,int(o['skip']),None)
        finally:book.close()
    elif ext=='.shp':
        import shapefile
        with shapefile.Reader(str(path),encodingErrors='replace') as f:
            if f.shapeType not in (1,11,21):raise ValueError('Select a point shapefile.')
            yield ['X','Y','Geometry Z']+[a[0] for a in f.fields[1:]]
            for r in f.iterShapeRecords():
                yield [*(r.shape.points[0][:2] if r.shape.points else (None,None)),(getattr(r.shape,'z',[]) or [None])[0],*r.record]
    elif ext=='.gpkg':
        name=o['layer'];geom,_=layer_info(path,name)
        with db(path) as c:
            cur=c.execute('SELECT * FROM "'+name.replace('"','""')+'"')
            cols=[d[0] for d in cur.description];ix=cols.index(geom);cols.pop(ix)
            yield ['X','Y','Geometry Z',*cols]
            for rec in cur:
                rec=list(rec);g=rec.pop(ix)
                if not g or g[3]&16:yield [None,None,None,*rec];continue
                k=8+8*[0,4,6,6,8][(g[3]>>1)&7];endian='<' if g[k] else '>'
                typ=struct.unpack_from(endian+'I',g,k+1)[0]
                if typ not in (1,1001,2001,3001):raise ValueError('Only point geometries are supported.')
                x,y=struct.unpack_from(endian+'dd',g,k+5)
                yield [x,y,struct.unpack_from(endian+'d',g,k+21)[0] if typ in (1001,3001) else None,*rec]
    elif ext in ('.las','.laz'):
        import laspy
        yield ['X','Y','Z','Classification','Point source ID']
        with laspy.open(path) as f:
            for a in f.chunk_iterator(100000):
                yield from zip(np.asarray(a.x),np.asarray(a.y),np.asarray(a.z),np.asarray(a.classification),a.point_source_id)
    else:
        with path.open(encoding='utf-8-sig',errors='replace',newline='') as f:
            lines=(s for s in itertools.islice(f,int(o['skip']),None) if s.strip() and not s.lstrip().startswith('#'))
            sep=DELIMS[o['delimiter']]
            yield from (csv.reader(lines,delimiter=sep,skipinitialspace=True) if sep else (s.split() for s in lines))
def folder_files(path):
    return sorted(f for f in path.iterdir() if f.is_file() and f.suffix.lower() in ('.txt','.csv','.tsv','.dat','.xyz'))
def rows(path,o):
    if path.is_dir():return rows(folder_files(path)[0],o)
    r=iter(raw(path,o));first=next(r,None)
    if not first:raise ValueError('No records found.')
    if o['header'] or path.suffix.lower() in ('.shp','.gpkg','.las','.laz'):return list(map(str,first)),r
    return ['Column '+str(i+1) for i in range(len(first))],itertools.chain([first],r)
def guess(cols):
    names=[re.sub('[^a-z0-9]','',k.lower()) for k in cols]
    aliases=['x e easting east longitude lon long','y n northing north latitude lat','depth1 d1 z depth zm depthm elevation bathymetry geometryz','depth2 d2 z2','lineid track trackid line filename','role type linetype','time timestamp datetime seconds','quality flag qc status','date surveydate acquisitiondate']
    return {k:next((names.index(n) for n in a.split() if n in names),j if j<3 and j<len(cols) else -1) for j,(k,a) in enumerate(zip(FIELDS,aliases))}
def timestamp(s):
    if finite(s):return float(s)
    try:
        if isinstance(s,dt.time):return s.hour*3600+s.minute*60+s.second+s.microsecond/1e6
        if str(s).count(':') in (1,2) and len(str(s).split(':')[0])<=2:return timestamp(dt.time.fromisoformat(str(s)))
        t=dt.datetime.fromisoformat(str(s));return (t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)).timestamp()
    except (ValueError,TypeError,OverflowError):return np.nan
def scale(o):
    return (.3048 if o['unit']=='ft' else 1.)*(1 if o['sign']=='Depth (+ down)' else -1)
def georaster(path,o):
    import rasterio as rio
    from rasterio.warp import calculate_default_transform,reproject,Resampling
    src,dst=epsg(o['source']),metric(o['work'])
    with rio.open(path) as f:
        t=f.transform;w,h=f.width,f.height
        warp=(src!=dst or t.b!=0 or t.d!=0 or t.a<=0 or t.e>=0 or not np.isclose(t.a,-t.e))
        if warp:t,w,h=calculate_default_transform(src,dst,w,h,*f.bounds)
        if w*h>6000000 or f.width*f.height>12000000:raise ValueError('Clip or downsample first. The working raster limit is 6 million cells.')
        g=f.read(int(o['layer']),masked=True).astype(float).filled(np.nan)
        if finite(o['nodata']):g[g==float(o['nodata'])]=np.nan
        if warp:
            b=np.full((h,w),np.nan);reproject(g,b,src_transform=f.transform,src_crs=rio.crs.CRS.from_epsg(src),dst_transform=t,dst_crs=rio.crs.CRS.from_epsg(dst),src_nodata=np.nan,dst_nodata=np.nan,resampling=Resampling.nearest);g=b
        g=g[::-1]*scale(o)+float(o['offset'])
        i,j=np.where(np.isfinite(g));low=t.f-h*t.a
        x=t.c+(j+.5)*t.a;y=low+(i+.5)*t.a
        a=np.array([(h-1-i)*w+j+1,x,y,np.full(len(i),np.nan),g[i,j],np.full(len(i),np.nan)]).T
        return a,dict(width=w,height=h,origin=[t.c,low],cell=t.a,warped=bool(warp))
def candidate(name,a,role='AUTO'):
    dx,dy=a[-1,1:3]-a[0,1:3];az=math.degrees(math.atan2(dx,dy))%360
    if role not in ('MAIN','CROSS','REVIEW','POINT','GRID'):role='AUTO'
    return dict(name=name,data=a,role=role,az=az,length=float(np.linalg.norm(np.diff(a[:,1:3],axis=0),axis=1).sum()))
def classify(g,main):
    if g['role']!='AUTO':return g['role']
    if len(g['data'])<2 or g['length']==0:return 'REVIEW'
    angle=abs((g['az']-(0 if main=='NS' else 90)+90)%180-90)
    return 'MAIN' if angle<=35 else 'CROSS' if angle>=55 else 'REVIEW'
def prepare(path,o,meter=lambda *a:None):
    path=Path(path)
    if path.is_dir():
        files=folder_files(path)
        groups=[];preview=[];stats={'Tables':len(files),'Input records':0,'Invalid XY (skipped)':0,'No usable depth':0,'Repeated XY (kept)':0}
        expected=rows(files[0],o)[0]
        for j,f in enumerate(files):
            if rows(f,o)[0]!=expected:raise ValueError(f'{f.name} uses a different column layout. Import separately.')
            part=prepare(f,o,lambda n,t:meter((100*j+n)/len(files),f.name+'   '+t))
            for g in part['groups']:
                if not g['name'].startswith(f.name):g['name']=f.name+' / '+g['name']
                groups.append(g)
            preview.extend(f.name+'  '+s for s in part['preview'][:4])
            for k in list(stats)[1:]:stats[k]+=part['stats'][k]
        stats['Working CRS']=part['stats']['Working CRS'];stats['Vertical datum']=part['stats']['Vertical datum']
        return dict(path=path,groups=groups,options=o,grid=None,preview=preview[:24],stats=stats)
    src,dst=epsg(o['source']),metric(o['work']);isgrid=path.suffix.lower() in ('.tif','.tiff')
    if (o['mode']==MODES[2])!=isgrid:raise ValueError('Existing raster mode requires a GeoTIFF.')
    m=o['mapping'];stats={};preview=[];grid=None
    if epsg(o['work'])>65534:raise ValueError('Use a working EPSG code below 65535 for GeoTIFF.')
    if not finite(o['offset']):raise ValueError('Enter a finite vertical offset in metres.')
    if isgrid:
        a,grid=georaster(path,o);group=np.zeros(len(a),int);names=[(path.name,'GRID')]
        stats['NoData cells']=grid['width']*grid['height']-len(a)
    else:
        cols,it=rows(path,o);indices=[int(m.get(k,-1)) for k in FIELDS]
        if min(indices[:3])<0 or max(indices)>=len(cols) or len(set(indices[:3]))<3:raise ValueError('Assign distinct X, Y and depth columns.')
        if o['decimal']==',' and o['delimiter']=='Comma':raise ValueError('Use different field and decimal separators.')
        def number(s):
            try:return float(str(s).replace(',','.')) if o['decimal']==',' else float(s)
            except (ValueError,TypeError):return np.nan
        reject={v.strip().upper() for v in o['reject'].split(',') if v.strip()}
        chunks=[];pool={};buf=[];flags=0
        for i,r in enumerate(it,1):
            x,y,z,b,line,role,t,flag,day=[r[j] if 0<=j<len(r) else None for j in indices]
            if day and t is not None and ':' in str(t) and len(str(t).split(':')[0])<=2:t=str(day)[:10]+'T'+str(t)
            if flag is not None and str(flag).strip().upper() in reject:
                flags+=1;z=b=None
            key=(str(line if line not in (None,'') else path.name),str(role or 'AUTO').strip().upper()) if o['mode']==MODES[1] else (path.name,'POINT')
            buf.append((i,number(x),number(y),timestamp(t) if t!=None else np.nan,number(z),number(b),pool.setdefault(key,len(pool))))
            if len(buf)>=50000:
                meter(min(78,10+len(chunks)),f'Reading record {i:,}');chunks.append(np.asarray(buf));buf=[]
        if buf:chunks.append(np.asarray(buf))
        if not chunks:raise ValueError('No data rows.')
        arr=np.concatenate(chunks);del chunks
        a=arr[:,:6];group=arr[:,6].astype(int);names=list(pool);stats['Rejected by quality code']=flags
        if finite(o['nodata']):a[:,4:][a[:,4:]==float(o['nodata'])]=np.nan
        a[:,4:][~np.isfinite(a[:,4:])]=np.nan
        a[:,4:]=a[:,4:]*scale(o)+float(o['offset'])
        if src!=dst:a[:,1],a[:,2]=Transformer.from_crs(src,dst,always_xy=True).transform(a[:,1],a[:,2])
    meter(80,'Validating positions and depths')
    valid=np.isfinite(a[:,1:3]).all(1)
    stats['Input records']=len(a);stats['Invalid XY (skipped)']=int((~valid).sum())
    for j in np.flatnonzero(~valid)[:20]:preview.append(f'Record {int(a[j,0])}  invalid coordinates')
    a=a[valid];group=group[valid]
    if not len(a) or not np.isfinite(a[:,4:]).any():raise ValueError('No valid points. Check the CRS, delimiter, sign and column assignments.')
    if np.max(abs(a[:,1]))>5368708 or np.max(abs(a[:,2]))>21474835:raise ValueError('Working coordinates exceed storage range. Choose a local UTM zone.')
    missing=~np.isfinite(a[:,4:]).any(1);stats['No usable depth']=int(missing.sum())
    for j in np.flatnonzero(missing)[:15]:preview.append(f'Record {int(a[j,0])}  missing Z')
    stats['Depth range (m)']=f'{np.nanmin(a[:,4:]):.3f} to {np.nanmax(a[:,4:]):.3f}'
    stats['Negative or > 11000 m']=int(((a[:,4:]<0)|(a[:,4:]>11000)).any(1).sum())
    stats['Missing / invalid time']=int((~np.isfinite(a[:,3])).sum()) if m.get('Time',-1)>=0 else 'Not supplied'
    if grid:stats['Repeated XY (kept)']=0
    else:
        # Same XY at a crossing is not by itself a duplicate observation.
        pos=np.ascontiguousarray(a[:,1:3]).view('V16').ravel()
        stats['Repeated XY (kept)']=len(a)-len(np.unique(pos))
        rec=np.ascontiguousarray(np.column_stack([a[:,1:],group])).view('V48').ravel()
        _,unique=np.unique(rec,return_index=True)
        stats['Duplicate records (kept)']=len(a)-len(unique)
        if len(unique)<len(a):
            rep=np.ones(len(a),bool);rep[unique]=False
            for j in np.flatnonzero(rep)[:8]:preview.append(f'Record {int(a[j,0])}  duplicate values')
    stats['Vertical datum']=o['datum'] if o['datum']!='Unknown' else 'Unknown — check before combining data'
    stats['Working CRS']=CRS.from_epsg(dst).name
    groups=[]
    if o['mode']==MODES[1]:
        if any(not finite(o[k]) or float(o[k])<=0 for k in ['gap','seconds','turn']):raise ValueError('Enter positive gap and turn limits.')
        ids=np.argsort(group,kind='stable')
        for ix in np.split(ids,np.flatnonzero(np.diff(group[ids]))+1):
            name,role=names[group[ix[0]]];v=a[ix];d=np.diff(v[:,1:3],axis=0);t=np.diff(v[:,3])
            br=(np.linalg.norm(d,axis=1)>float(o['gap']))|(t>float(o['seconds']))|(t<0)
            stats['Backwards time']=stats.get('Backwards time',0)+int((t<0).sum())
            if m.get('Line ID',-1)<0 and len(v)>8:
                h=np.arctan2(*(v[4:,1:3]-v[:-4,1:3]).T)
                turns=np.flatnonzero(abs(np.angle(np.exp(1j*(h[4:]-h[:-4]))))>np.deg2rad(float(o['turn'])))+4
                if len(turns):br[turns[np.r_[True,np.diff(turns)>4]]-1]=True
            for j,b in enumerate(np.split(v,np.flatnonzero(br)+1)):
                groups.append(candidate(name+(f' / {j+1}' if br.any() else ''),b,role))
                if len(groups)>20000:raise ValueError('Over 20,000 tracks. Increase gap thresholds or use Scattered points.')
    else:
        groups=[candidate(path.name+(' / '+str(i//100000+1) if len(a)>100000 else ''),a[i:i+100000],names[0][1]) for i in range(0,len(a),100000)]
    meter(100,'Validation ready')
    return dict(groups=groups,stats=stats,preview=preview,grid=grid,options=o,path=path)
def process(bundle,dest,settings,main,order,radius,meter):
    o=bundle['options'];groups=bundle['groups'];survey=o['mode']==MODES[1]
    if not groups:raise ValueError('No groups selected.')
    root=Path(dest)/('BATHYROOM_'+dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f'));root.mkdir(parents=True)
    channels=[i for i in [1,2] if any(np.isfinite(g['data'][:,3+i]).any() for g in groups)]
    if not channels:raise ValueError('No usable depth.')
    opt=dict(qc.defaults(),**{k:v for k,v in settings.items() if k not in clean.DEFAULT})
    opt.update(order=order,radius=radius)
    paths=[]
    for ic,ch in enumerate(channels):
        lines=[];tracks={};blobs={};nfill=nvert=0
        for j,g in enumerate(groups):
            meter(2+90*(ic+.85*j/len(groups))/len(channels),f'D{ch}   {g["name"]}')
            key=f'L{j+1:06}';role=classify(g,main);a=g['data'].T.copy();orig=a[0].astype(int);a[0]=np.arange(len(orig))
            row,x,y,t,z1,z2=a
            z=np.where(np.isfinite(a[ch+3]),a[ch+3],a[6-ch])
            filled=~np.isfinite(a[ch+3])&np.isfinite(z);nfill+=int(filled.sum())
            source=np.where(filled,3-ch,ch);xy=a[1:3].T
            step=np.linalg.norm(np.diff(xy,axis=0),axis=1);station=np.r_[0.,np.cumsum(step)]
            breaks=(step>float(o['gap'])) if survey else np.zeros(len(step),bool)
            if survey:breaks|=abs(np.diff(t))>float(o['seconds'])
            seg=np.r_[1,1+np.cumsum(breaks)].astype('i4')
            if role=='REVIEW':seg[:]=0
            bad=np.zeros(len(z),bool);audit={}
            if survey and settings['detect'] and len(z)>=3:
                ref=(z[2:]+z[:-2])/2
                bad[1:-1]=(abs(z[1:-1]-ref)>settings['vertical'])&(abs(z[2:]-z[:-2])<settings['vertical']/2)&(seg[2:]==seg[:-2])&(seg[1:-1]>0)
                audit={int(k+1):['Along-track spike',float(ref[k-1]),settings['vertical'],2] for k in np.flatnonzero(bad)}
                nvert+=int(bad.sum())
            nan=np.full(len(z),np.nan);t0=SimpleNamespace(res=np.zeros_like(bad),drop=np.zeros_like(bad),vert=bad)
            qc.add(lines,tracks,key,g['name'],role,np.empty((0,2)),a,seg,z,[],np.where(seg>0,'KEEP','OFF_LINE'),filled,source,t0,{})
            if not survey:tracks.clear()
            buf=io.BytesIO()
            np.savez_compressed(buf,row=row.astype('i4')+1,source_row=orig,time=t,xy=xy,d1=z1,d2=z2,seg=seg,dist=nan,angle=nan,along=station if survey else nan,audit=json.dumps(audit))
            blobs[key]=buf.getvalue()
        meter(2+90*(ic+.89)/len(channels),'Finding actual crossings' if survey else 'Indexing points')
        hits=qc.collect(tracks) if survey else []
        path=root/f'D{ch}.sbes';paths.append(path)
        st=dict(**{k:settings[k] for k in clean.DEFAULT},main=main,channel=ch,filled=nfill,vertical=nvert,recovered=0,overlap=0,mode=o['mode'],epsg=metric(o['work']),datum=o['datum'],grid=bundle['grid'],input_options=o,validation=bundle['stats'],filename=bundle['path'].name)
        qc.save_project(path,lines,hits,opt,st,[])
        with zipfile.ZipFile(path,'a') as f:
            for key,blob in blobs.items():f.writestr(key+'.npz',blob)
    (root/'survey.sbes6').write_text(json.dumps([p.name for p in paths]))
    meter(95,'Opening survey')
    return [engine.Project(p) for p in paths]
