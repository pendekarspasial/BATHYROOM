"""Numeric, north-up GeoTIFF and hierarchical sounding labels for ArcMap."""
import struct
import numpy as np

def geotiff(path,s,channel,progress=lambda f:None,epsg=32749):
    # Classic little-endian TIFF. Uncompressed strips keep memory independent of height.
    nx,ny=map(int,s.size)
    if nx*ny>1000000000 or nx>8000000:
        raise ValueError('Grid exceeds the classic TIFF size limit. Increase the output cell size.')
    top=float(s.origin[1]+ny*s.cell)
    rows=max(1,min(ny,400000//nx))
    sizes=[4*nx*min(rows,ny-j) for j in range(0,ny,rows)]
    tags={}
    def tag(k,t,values):
        if t==2:raw=values.encode('ascii')+b'\0';count=len(raw)
        else:
            count=len(values)
            raw=struct.pack('<'+{3:'H',4:'I',12:'d'}[t]*count,*values)
        tags[k]=(t,count,raw)
    for k,v in ((256,nx),(257,ny),(278,rows)):tag(k,4,[v])
    for k,v in ((258,32),(259,1),(262,1),(277,1),(284,1),(339,3)):tag(k,3,[v])
    tag(270,2,'Depth in metres, positive down')
    tag(305,2,'BATHYROOM 1.2.1')
    tag(273,4,[0]*len(sizes));tag(279,4,sizes)
    tag(33550,12,[s.cell,s.cell,0.])
    tag(33922,12,[0.,0.,0.,float(s.origin[0]),top,0.])
    tag(34735,3,[1,1,0,4,1024,0,1,1,1025,0,1,1,3072,0,1,epsg,3076,0,1,9001])
    tag(42113,2,'-9999')
    def header():
        fields=bytearray(b'II*\0'+struct.pack('<IH',8,len(tags)))
        start=14+len(tags)*12
        more=bytearray()
        for key,(kind,n,raw) in sorted(tags.items()):
            fields.extend(struct.pack('<HHI',key,kind,n))
            if len(raw)<=4:fields.extend(raw.ljust(4,b'\0'))
            else:
                more.extend(bytes(-(start+len(more))%8))
                fields.extend(struct.pack('<I',start+len(more)))
                more.extend(raw)
        fields.extend(bytes(4)+more)
        return fields+bytes(-len(fields)%8)
    first=len(header())
    tag(273,4,[first+j*rows*nx*4 for j in range(len(sizes))])
    x=s.origin[0]+(np.arange(nx)+.5)*s.cell
    valid=0
    with open(path,'wb') as dst:
        dst.write(header())
        for j in range(0,ny,rows):
            y=top-(np.arange(j,min(j+rows,ny))+.5)*s.cell
            z=s.at(channel,x[None,:],y[:,None])
            ok=np.isfinite(z)
            valid+=int(ok.sum())
            z[~ok]=-9999.
            dst.write(z.astype('<f4').tobytes())
            progress(min(1,(j+rows)/ny))
    if not valid:raise ValueError('The selected depth has no valid raster cells.')
    return dict(width=nx,height=ny,cell_m=s.cell,source_m=s.base,method=s.method,filter=s.resample,
                west=s.origin[0],north=top,nodata=-9999,units='m positive down',valid=valid,
                source='All active Main, Cross and Recovered, including fallback')

def label_levels(p,kinds,fallback):
    """First shallowest selected sounding per nested UTM bin. Stable ties by input order."""
    from engine import detail
    levels={}
    cells={}
    for line in p.lines:
        key=line[0]
        mask=np.isin(line[13],list(set(kinds)&{0,1,4}))
        if not fallback:mask&=(line[9]&8)==0
        levels[key]=np.full(len(mask),4,np.uint8)
        if not mask.any():continue
        d=detail(p,line)
        ix=np.flatnonzero(mask&np.isfinite(d['z']))
        xy=np.floor(d['xy'][ix]/25).astype('int64')
        codes=xy[:,0]*1000000+xy[:,1]
        _,inverse=np.unique(codes,return_inverse=True)
        inverse=inverse.reshape(-1)
        if not len(ix):continue
        z=d['z'][ix]
        low=np.full(inverse.max()+1,np.inf)
        np.minimum.at(low,inverse,z)
        ties=np.flatnonzero(z==low[inverse])
        for n in ties[np.unique(inverse[ties],return_index=True)[1]]:
            code=tuple(xy[n])
            if code not in cells or z[n]<cells[code][0]:cells[code]=(z[n],key,ix[n])
    for level,div in ((3,4),(2,5),(1,1)):
        coarse={}
        for (x,y),item in cells.items():
            z,key,index=item
            levels[key][index]=level
            k=x//div,y//div
            if k not in coarse or z<coarse[k][0]:coarse[k]=item
        cells=coarse
    return levels

def warp(path,source,dest):
    from rasterio.warp import calculate_default_transform,reproject,Resampling
    import rasterio as rio
    target=path.with_suffix('.tmp.tif')
    with rio.open(path) as a:
        transform,w,h=calculate_default_transform(source,dest,a.width,a.height,*a.bounds)
        if w*h>1000000000:raise ValueError('Reprojected raster too large.')
        with rio.open(target,'w',driver='GTiff',width=w,height=h,count=1,crs=rio.crs.CRS.from_epsg(dest),transform=transform,dtype='float32',nodata=-9999.,compress='deflate') as b:
            reproject(rio.band(a,1),rio.band(b,1),src_transform=a.transform,src_crs=rio.crs.CRS.from_epsg(source),dst_transform=transform,dst_crs=b.crs,resampling=Resampling.nearest)
            b.update_tags(DEPTH_UNIT='m positive down',RESAMPLING='nearest')
    target.replace(path)
    with rio.open(path) as a:
        return dict(width=w,height=h,west=transform.c,north=transform.f,cell_output=transform.a,valid=sum(int((a.read_masks(1,window=win)>0).sum()) for _,win in a.block_windows(1)))
