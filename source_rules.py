"""Raster policy, independent of display and export visibility."""
import numpy as np, tkinter as tk, json
from tkinter import ttk,messagebox,filedialog
from wizard import bar,field,btn
names=['Main','Cross','Recovered','Fallback','Review','Overlap','Z anomaly']
defaults=dict(classes=names[:4],method='Mean',minimum=1,distance=0.,smooth=0.,boundary=None)
def mask(p,l):
    classes=p.rules.get('classes',defaults['classes'])
    ids=[i for i,n in enumerate(['Main','Cross','Review','Flag','Recovered','Overlap','Z anomaly']) if n in classes and i!=3]
    valid=np.isin(l[13],ids)&((l[9]&16)==0)
    if 'Fallback' not in classes:valid&=(l[9]&8)==0
    return valid
def boundary(path,code):
    import shapefile,shapely,pyproj
    from pathlib import Path
    prj=Path(path).with_suffix('.prj')
    if not prj.exists() or not pyproj.CRS.from_wkt(prj.read_text()).equals(pyproj.CRS.from_epsg(code),ignore_axis_order=True):
        raise ValueError('Boundary requires a .prj matching the working CRS.')
    from shapely.geometry import shape
    with shapefile.Reader(path) as reader:
        if reader.shapeType not in (5,15,25):raise ValueError('Select a polygon shapefile.')
        geom=shapely.union_all([shape(r.__geo_interface__) for r in reader.iterShapes()])
        if geom.is_empty or not geom.is_valid:raise ValueError('The boundary is empty or invalid.')
        return geom.wkb_hex
def filter_grid(grid,low,cell,rules):
    from scipy.ndimage import gaussian_filter
    if rules.get('boundary'):
        import shapely
        geom=shapely.from_wkb(bytes.fromhex(rules['boundary']))
        x,y=[v+cell*(np.arange(n)+.5) for n,v in zip(grid.shape[::-1],low)]
        grid[~shapely.intersects_xy(geom,x[None,:],y[:,None])]=np.nan
    sigma=rules.get('smooth',0)
    if sigma>0:
        m=np.isfinite(grid)
        grid[m]=gaussian_filter(np.nan_to_num(grid),sigma)[m]/gaussian_filter(m.astype(float),sigma)[m]
    return grid
def describe(p):
    r={**defaults,**p.rules}
    return ('GeoTIFF' if p.s.get('grid') else r['method']+' / '+', '.join(r['classes']))+(' / clipped' if r['boundary'] else '')+(' / smoothed' if r['smooth'] else '')
def dialog(app):
    p=app.projects[0];r={**defaults,**p.rules};w=tk.Toplevel(app.root);w.title('Raster sources');w.transient(app.root);w.grab_set()
    body=ttk.Frame(w,padding=14);body.pack()
    vars={}
    if not p.s.get('grid'):
        f=bar(body)
        for i,k in enumerate(names):
            if i==4:f=bar(body)
            v=vars[k]=tk.BooleanVar(value=k in r['classes'])
            ttk.Checkbutton(f,text=k,variable=v).pack(side='left')
        ttk.Label(body,text='Deleted rows and missing depths are always excluded.',foreground='#006865').pack(anchor='w')
    opts={}
    for key,title,choices in [('method','Within each source cell',['Mean','Median','Shallowest']),('minimum','Minimum samples per occupied cell',None),('distance','Maximum interpolation reach (m, 0 = auto)',None),('smooth','Gaussian smoothing (cells, 0 = off)',None)]:
        if p.s.get('grid') and key!='smooth':continue
        v=opts[key]=tk.StringVar(value=r[key]);field(bar(body),title,v,choices)
    name=tk.StringVar(value='Embedded polygon' if r['boundary'] else 'No clip')
    def clip():
        path=filedialog.askopenfilename(parent=w,filetypes=[('Polygon','*.shp')])
        if path:
            try:r['boundary']=boundary(path,p.epsg);name.set('Embedded polygon')
            except Exception as e:messagebox.showwarning('Clip',str(e),parent=w)
    f=bar(body);btn(f,'Clip SHP',clip);btn(f,'Remove',lambda:(r.update(boundary=None),name.set('No clip')));ttk.Label(f,textvariable=name).pack(side='left')
    def apply():
        try:
            for k,v in opts.items():r[k]=(str if k=='method' else int if k=='minimum' else float)(v.get())
            if not 0<=r['smooth']<=5 or not 0<=r['distance']<=100000 or r['minimum']<1:raise ValueError('Minimum ≥ 1, smoothing 0–5 cells, reach 0–100000 m.')
            if vars:r['classes']=[k for k,v in vars.items() if v.get()]
            if not set(r['classes'])-{'Fallback'}:raise ValueError('Select a source category.')
        except ValueError as e:return messagebox.showwarning('Raster',str(e),parent=w)
        for q in app.projects.values():q.rules=r.copy()
        w.destroy();app.model.invalidate();app.book.select(2);app.model.start()
    f=bar(body);btn(f,'Apply and rebuild',apply,True);btn(f,'Cancel',w.destroy)
