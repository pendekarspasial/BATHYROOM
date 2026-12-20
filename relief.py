"""Shared transfer function, masked terrain lighting and orthographic camera."""
import math
import numpy as np
from PIL import ImageColor
from functools import lru_cache
from tkinter import ttk,messagebox
import tkinter as tk
PALETTES={
    'Ocean':'ffe098 8ce4c7 23b6b8 1181ad 2f519e 2f246d',
    'Bathymetric':'fafbe6 a1eee2 4bcbdf 2681bf 284888 0e1e4b',
    'Viridis':'fde725 7ad151 22a884 2a788e 414487 440154',
    'Terrain':'faf1c7 d9b680 85b873 349990 2468a2 18345d',
    'Grayscale':'f7f7f7 222735',
    'Custom':'fff1ae 11647f 201345'}
def defaults():
    return dict(palette='Ocean',reverse=False,shade=True,azimuth=315.,altitude=45.,factor=18.,
                strength=.5,low=None,high=None,steps=0,custom=PALETTES['Custom'])
@lru_cache(40)
def ramp(stops,reverse,steps):
    colors=np.array([ImageColor.getrgb('#'+v) for v in stops.split()])
    x=np.linspace(0,1,512)
    if steps:x=np.minimum(np.floor(x*steps),steps-1)/(steps-1)
    if reverse:colors=colors[::-1]
    return np.stack([np.interp(x,np.linspace(0,1,len(colors)),v) for v in colors.T],1).astype('uint8')
def colors(s,style):
    opt=style or defaults()
    stops=opt['custom'] if opt['palette']=='Custom' else PALETTES[opt['palette']]
    return (ramp(stops,opt['reverse'],opt['steps']),s.lo if opt['low'] is None else opt['low'],
            s.hi if opt['high'] is None else opt['high'])
def illumination(gx,gy,opt):
    # Z is positive down. Upward normals of the elevation field are (dD/dx,dD/dy,1).
    a,b=np.deg2rad([opt['azimuth'],opt['altitude']])
    gx=gx*opt['factor'];gy=gy*opt['factor']
    lum=((gx*np.sin(a)+gy*np.cos(a))*np.cos(b)+np.sin(b))/np.sqrt(1+gx*gx+gy*gy)
    return np.clip(1+opt['strength']*(np.maximum(lum,0)-np.sin(b)),.32,1.45)
def shade_map(z,x,y,opt):
    if not opt['shade'] or min(z.shape)<2:return 1.
    gy,gx=np.gradient(z,y,x)
    return np.nan_to_num(illumination(gx,gy,opt),nan=1.)[:,:,None]

def camera(s,w,h,az,tilt,zoom,ve,dx,dy):
    a,b=np.deg2rad([az,tilt])
    ca,sa,cb,sb=np.cos(a),np.sin(a),np.cos(b),np.sin(b)
    top=min(0.,float(s.lo));bottom=max(float(s.hi),top+.01)
    hx,hy=s.span/2
    pxspan=2*(abs(ca)*hx+abs(sa)*hy)
    pyspan=2*sb*(abs(sa)*hx+abs(ca)*hy)+(bottom-top)*ve*cb
    margin=min(60,max(20,h*.15))
    k=zoom*min(max(20,w-178)/pxspan,max(20,h-2*margin)/pyspan)
    ox=(w-45)/2+dx;oy=h/2+dy
    mid=(top+bottom)/2
    def project(e,n,dep):
        x=e-s.center[0];y=n-s.center[1]
        u=x*ca-y*sa;v=x*sa+y*ca
        return ox+u*k,oy-(v*sb+(mid-dep)*ve*cb)*k
    return project

def mesh(s,ch,quick,w):
    return s.window(ch,limit=100 if quick else min(820,max(400,w//2)))

def pick(s,ch,w,h,az,tilt,zoom,ve,dx,dy,u,v):
    """Intersect the screen position with the exact two triangles of each mesh quad."""
    project=camera(s,w,h,az,tilt,zoom,ve,dx,dy)
    xs,ys,g=mesh(s,ch,False,w)
    x,y=np.meshgrid(xs,ys)
    U,V=project(x,y,g)
    i,j=np.where(np.isfinite(g[:-1,:-1])&np.isfinite(g[1:,1:])&np.isfinite(g[:-1,1:])&np.isfinite(g[1:,:-1]))
    I=i[:,None]+[0,0,1,1];J=j[:,None]+[0,1,1,0]
    px,py=U[I,J],V[I,J]
    ok=(px.min(1)<=u)&(px.max(1)>=u)&(py.min(1)<=v)&(py.max(1)>=v)
    best=None
    for i,j in zip(I[ok],J[ok]):
        for tri in ([0,1,2],[0,2,3]):
            idx=i[tri],j[tri]
            matrix=np.array([U[idx],V[idx],np.ones(3)])
            try:weights=np.linalg.solve(matrix,[u,v,1])
            except np.linalg.LinAlgError:continue
            if weights.min()>=-1e-8:
                z=weights@g[idx]
                if best is None or z<best[0]:best=z,np.array([weights@x[idx],weights@y[idx]])
    return None if best is None else best[1]

def dialog(m):
    win=tk.Toplevel(m.app.root);win.transient(m.app.root);win.title('Model appearance')
    f=ttk.Frame(win,padding=15);f.pack(fill='both',expand=True)
    labels={'palette':'Colour palette','custom':'Custom hex stops','reverse':'Reverse palette','steps':'Steps    (0 = smooth)',
            'low':'Shallow limit (m)','high':'Deep limit (m)','shade':'Hillshade','azimuth':'Light azimuth (°)',
            'altitude':'Light altitude (°)','factor':'Relief factor','strength':'Strength (0–1)'}
    vars={}
    for j,(key,title) in enumerate(labels.items()):
        v=m.style[key]
        ttk.Label(f,text=title).grid(row=j,column=0,sticky='w',padx=6,pady=4)
        var=vars[key]=tk.BooleanVar(value=v) if type(v)==bool else tk.StringVar(value='' if v is None else str(v))
        if key=='palette':w=ttk.Combobox(f,textvariable=var,values=list(PALETTES),state='readonly')
        elif type(v)==bool:w=ttk.Checkbutton(f,variable=var)
        else:w=ttk.Entry(f,textvariable=var,width=28)
        w.grid(row=j,column=1,sticky='w')
    ttk.Label(f,text='Blank limits use the survey range. Enter 2–12 custom RRGGBB stops.',foreground='#45657a').grid(row=j+1,columnspan=2,pady=6)
    def apply():
        opt={k:v.get() for k,v in vars.items()}
        try:
            for k,l,h in [('factor',0,1000),('azimuth',0,360),('altitude',0,90),('strength',0,1)]:
                opt[k]=float(opt[k])
                if not l<=opt[k]<=h:raise ValueError(labels[k])
            for k in ('low','high'):
                opt[k]=float(opt[k]) if opt[k].strip() else None
            if opt['low'] is not None or opt['high'] is not None:
                if None in (opt['low'],opt['high']) or not -1e6<=opt['low']<opt['high']<=1e6:raise ValueError('Set both depth limits in increasing order.')
            opt['steps']=int(opt['steps'])
            if opt['steps'] and not 2<=opt['steps']<=256:raise ValueError('Use 0 or 2–256 steps.')
            seq=opt['custom'].replace('#','').split()
            if not 2<=len(seq)<=12 or any(len(v)!=6 for v in seq):raise ValueError('Use hex colours such as ffe098 007976 222850.')
            opt['custom']=' '.join(seq)
            ramp(opt['custom'],False,0)
        except ValueError as e:return messagebox.showwarning('Appearance',str(e),parent=win)
        m.style=opt;m.schedule();win.destroy()
    ttk.Button(f,text='Defaults',command=lambda:[vars[k].set('' if v is None else v) for k,v in defaults().items()]).grid(row=j+2,column=0)
    ttk.Button(f,text='Apply',command=apply,style='Go.TButton').grid(row=j+2,column=1,sticky='e')
    win.grab_set()
