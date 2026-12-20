"""Shared UTM raster grid, bounded interpolation and on-demand output samples."""
from dataclasses import dataclass
import io, math, zipfile
import numpy as np
from scipy.spatial import cKDTree, Delaunay, QhullError
from scipy.interpolate import RBFInterpolator, LinearNDInterpolator
from scipy.ndimage import map_coordinates
import contourpy, source_rules

METHODS=('IDW','Nearest neighbor','TIN (linear)','Spline (thin plate)')
FILTERS=('Nearest neighbor','Bilinear','Cubic convolution')

def interp(points,values,query,method,reach=2.25):
    tree=cKDTree(points)
    dist,idx=tree.query(query,k=min(8,len(points)))
    if dist.ndim==1:dist=dist[:,None];idx=idx[:,None]
    supported=(dist[:,0]<=min(.72,reach))|((dist<=reach).sum(1)>=2)
    out=np.full(len(query),np.nan)
    if method==METHODS[0]:
        w=np.where(dist<=reach,1/np.maximum(dist**2,1e-15),0)
        out[supported]=((w[supported]*values[idx[supported]]).sum(1)/w[supported].sum(1))
    elif method==METHODS[1]:out[supported]=values[idx[supported,0]]
    elif method==METHODS[2]:
        if len(points)<3:raise ValueError('TIN needs at least three non-collinear cells.')
        try:tri=Delaunay(points)
        except QhullError:raise ValueError('TIN needs a wider spread of cells. Try IDW.') from None
        regions=tri.find_simplex(query)
        poly=points[tri.simplices]
        short=(((poly-np.roll(poly,1,axis=1))**2).sum(2)<=25).all(1)
        valid=supported&(regions>=0)&short[regions]
        out[valid]=LinearNDInterpolator(tri,values)(query[valid])
    else:
        if len(points)<4:raise ValueError('Spline needs more occupied cells.')
        try:
            fit=RBFInterpolator(points,values,kernel='thin_plate_spline',neighbors=min(len(points),24),smoothing=.025)
            out[supported]=fit(query[supported])
        except (np.linalg.LinAlgError,ValueError):
            raise ValueError('Spline needs non-collinear neighbours. Try IDW or a larger cell.') from None
    return out

def cubic(grid,x,y):
    # Keys cubic convolution, a = -0.5. Require valid support, including at edges.
    i=np.floor(x).astype(int);j=np.floor(y).astype(int)
    def weights(t):
        return [-.5*t*(1-t)**2,1-2.5*t*t+1.5*t**3,.5*t+2*t*t-1.5*t**3,-.5*t*t*(1-t)]
    wx,wy=weights(x-i),weights(y-j)
    out=np.zeros_like(x,dtype=float)
    for dy in range(4):
        r=(j+dy-1).clip(0,grid.shape[0]-1)
        for dx in range(4):
            v=grid[r,(i+dx-1).clip(0,grid.shape[1]-1)]
            wt=wx[dx]*wy[dy]
            out+=np.where(abs(wt)>1e-12,v*wt,0)
    # Keep the edge of the valid footprint when the cubic stencil is incomplete.
    edge=~np.isfinite(out)
    if edge.any():
        out[edge]=map_coordinates(grid,[y[edge],x[edge]],order=1,mode='nearest')
    return out

@dataclass
class Surface:
    grids:list
    clouds:list
    origin:np.ndarray
    base:float
    cell:float
    method:str
    resample:str
    def __post_init__(self):
        self.span=np.array(self.grids[0].shape[::-1])*self.base
        self.center=self.origin+self.span/2
        self.size=np.ceil(self.span/self.cell-1e-8).astype(int)
        finite=np.concatenate([g[np.isfinite(g)] for g in self.grids])
        if not len(finite):raise ValueError('No usable surface. Change interpolation or grid size.')
        self.lo,self.hi=finite.min(),finite.max()
    def at(self,s,x,y):
        # Lazy sampling prevents allocating a full 1 m grid for an entire bay.
        x,y=np.broadcast_arrays(x,y)
        i=np.floor((x-self.origin[0])/self.cell).astype(int)
        j=np.floor((y-self.origin[1])/self.cell).astype(int)
        good=(i>=0)&(i<self.size[0])&(j>=0)&(j<self.size[1])
        out=np.full(x.shape,np.nan)
        if not good.any():return out
        g=self.grids[s]
        u=(i[good]+.5)*self.cell/self.base-.5
        v=(j[good]+.5)*self.cell/self.base-.5
        if self.resample==FILTERS[2]:
            z=cubic(g,u,v)
        else:z=map_coordinates(g,[v,u],order=int(self.resample==FILTERS[1]),mode='nearest')
        out[good]=z
        return out
    def window(self,s,bounds=None,limit=600):
        box=np.asarray(bounds if bounds is not None else [*self.origin,*(self.origin+self.span)])
        low=np.maximum(0,np.floor((box[:2]-self.origin)/self.cell).astype(int))
        end=np.minimum(self.size,np.ceil((box[2:]-self.origin)/self.cell).astype(int))
        stride=max(1,math.ceil(max(end-low)/limit))
        xs,ys=[o+(np.arange(a,b,stride)+.5)*self.cell for o,a,b in zip(self.origin,low,end)]
        return xs,ys,self.at(s,xs[None,:],ys[:,None])

def build(projects,settings,update,stop):
    method,custom,sampling,requested=settings
    clouds=[]
    for p in projects:
        parts=[]
        with zipfile.ZipFile(p.path) as src:
            for j,l in enumerate(p.lines):
                if stop.is_set():return
                if j%16==0:update(f"Reading clean D{p.s['channel']}   {j+1} / {len(p.lines)}")
                mask=source_rules.mask(p,l)
                if not mask.any():continue
                with np.load(io.BytesIO(src.read(l[0]+'.npz')),allow_pickle=False) as f:
                    z=f['d'+str(p.s['channel'])][mask]
                    missing=~np.isfinite(z)
                    if missing.any():z[missing]=f['d'+str(3-p.s['channel'])][mask][missing]
                    xy=f['xy'][mask]
                    parts.append(np.column_stack((xy,z)))
        clouds.append(np.concatenate(parts) if parts else np.empty((0,3)))
        del parts
    if not any(map(len,clouds)):raise ValueError('No clean depths in the survey.')
    meta=projects[0].s.get('grid')
    if meta:
        low=np.array(meta['origin']);cell=meta['cell'];a=clouds[0]
        g=np.full((meta['height'],meta['width']),np.nan)
        i,j=np.floor((a[:,:2]-low)/cell).astype(int).T;g[j,i]=a[:,2]
        source_rules.filter_grid(g,low,cell,projects[0].rules)
        return Surface([g],clouds,low,cell,requested or cell,'GeoTIFF',sampling if requested else FILTERS[0])
    low=np.min([a[:,:2].min(0) for a in clouds if len(a)],0)
    high=np.max([a[:,:2].max(0) for a in clouds if len(a)],0)
    cell=custom or max(.05,max(high-low)/405)
    if custom is None and projects[0].s.get('input_options'):
        # Keep small, sparse imports legible while allowing an explicit finer cell.
        cell=max(cell,max(high-low)/max(2,math.sqrt(max(map(len,clouds)))))
    nx,ny=np.maximum(2,np.floor((high-low)/cell).astype(int)+1)
    if int(nx)*int(ny)>550000:
        raise ValueError('Source grid exceeds 550,000 cells. Use Auto for source size and Resample for a finer display.')
    if requested and requested>min(nx,ny)*cell:raise ValueError('Output cell exceeds the short side of the grid.')
    grids=[]
    y,x=np.mgrid[:ny,:nx]
    q=np.column_stack([x.ravel(),y.ravel()])+.5
    for p,a in zip(projects,clouds):
        if stop.is_set():return
        update(f"{method}   /   Depth {p.s['channel']}")
        if not len(a):
            grids.append(np.full((ny,nx),np.nan));continue
        # Mean depth and mean position per source cell protect interactive response.
        col,row=np.floor((a[:,:2]-low)/cell).astype(int).T
        index=col+row*nx
        count=np.bincount(index,minlength=nx*ny)
        idx=np.flatnonzero(count>=p.rules.get("minimum",1))
        if not len(idx):raise ValueError("No occupied cells meet the minimum sample count.")
        centroids=np.column_stack([np.bincount(index,v,minlength=nx*ny)[idx]/count[idx] for v in a.T])
        aggregation=p.rules.get('method','Mean')
        if aggregation!='Mean':
            order=np.lexsort((a[:,2],index));off=np.cumsum(count)[idx];n=count[idx]
            z=a[order,2]
            centroids[:,2]=z[off-n] if aggregation=='Shallowest' else (z[off-n//2-1]+z[off-(n+1)//2])/2
        pts=(centroids[:,:2]-low)/cell
        reach=p.rules.get('distance',0)/cell or 2.25
        z=interp(pts,centroids[:,2],q,method,reach)
        if p.rules.get('minimum',1)>1:z[(count>0)&(count<p.rules['minimum'])]=np.nan
        # Do not extrapolate the spline past the convex hull of occupied centres.
        if method==METHODS[3]:
            try:z[Delaunay(pts).find_simplex(q)<0]=np.nan
            except QhullError:raise ValueError('Insufficient area for spline.')
        z[idx]=centroids[:,2]
        grids.append(source_rules.filter_grid(z.reshape(ny,nx),low,cell,p.rules))
    return Surface(grids,clouds,low,cell,requested or cell,method,sampling if requested else FILTERS[0])

def contours(xs,ys,z,interval):
    if min(z.shape)<2 or not np.isfinite(z).any():return []
    low,high=np.nanmin(z),np.nanmax(z)
    if (high-low)/interval>250:raise ValueError('Choose a larger contour interval (up to 250 levels).')
    lines=contourpy.contour_generator(x=xs,y=ys,z=z,corner_mask=False)
    return [(float(k),path) for k in np.arange(math.ceil(low/interval)*interval,high,interval)
            for path in lines.lines(k) if len(path)>1]
