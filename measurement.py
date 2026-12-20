import tkinter as tk,math
from tkinter import ttk
from wizard import btn,bar
import numpy as np
def start(app,owner,model=False):
    if getattr(app,'measure',None):app.measure.close()
    if model:
        app.book.select(2)
        if owner.view.current():owner.reset()
        owner.tool.current(0);owner.start()
    else:owner.escape(None)
    app.measure=Meter(app,owner,model)
def redraw(owner):
    app=getattr(owner,'app',None) or owner.a
    if getattr(app,'measure',None) and app.measure.owner is owner:app.measure.draw()
def take(owner,pt):
    app=getattr(owner,'app',None) or owner.a
    m=getattr(app,'measure',None)
    if m and m.owner is owner:m.add(pt);return True
    return False
def calc(points):
    xy=np.asarray(points,float);d=np.diff(xy[:,:2],axis=0)
    dist=np.linalg.norm(d,axis=1);total=dist.sum()
    x,y=(xy[:,:2]-xy[0,:2]).T
    ar=abs(x@np.roll(y,1)-y@np.roll(x,1))*.5
    az=math.degrees(math.atan2(*d[-1]))%360 if len(d) else 0
    slope=math.degrees(math.atan2(xy[-1,2]-xy[-2,2],dist[-1])) if len(d) and dist[-1] else np.nan
    return total,ar,az,slope
class Meter:
    def __init__(self,app,owner,model):
        self.app=app;self.owner=owner;self.model=model;self.pts=[]
        self.win=w=tk.Toplevel(app.root);w.title('Measure   /   '+('Model' if model else 'Map'))
        w.transient(app.root if model else owner.win);w.protocol('WM_DELETE_WINDOW',self.close)
        self.info=tk.StringVar(value='Click vertices. Area closes to the first vertex.');ttk.Label(w,textvariable=self.info,padding=10).pack()
        f=bar(w);btn(f,'Copy coordinates',self.copy);btn(f,'Back',lambda:self.clear(False));btn(f,'Clear',lambda:self.clear(True));btn(f,'Finish',self.close)
    def close(self):
        self.owner.c.delete('measure');self.app.measure=None;self.win.destroy()
    def clear(self,all):
        self.pts=[] if all else self.pts[:-1];self.update()
    def add(self,pt):
        o=self.owner;x,y=pt;z=np.nan
        if self.model:z=float(o.data.at(o.depth.current(),x,y))
        else:
            import cursor
            hit=cursor.nearest(o.p,pt,self.app.area[2],o.only(),o.current_on(),'Sounding')
            if hit:
                from engine import detail
                d=detail(o.p,hit[1]);x,y=d['xy'][hit[2]];z=d['z'][hit[2]]
        self.pts.append((x,y,z));self.update()
    def update(self):
        self.draw()
        if not self.pts:self.info.set('Click vertices.');return
        x,y,z=self.pts[-1];dist,ar,az,slope=calc(self.pts)
        val=lambda v:f'{v:.3f}' if np.isfinite(v) else '—'
        self.info.set(f'E {x:.3f}    N {y:.3f}    Depth {val(z)} m\nPath {dist:.2f} m    Area {ar:.2f} m²\nLast leg    Bearing {az:.2f}°    Slope {val(slope)}°')
    def draw(self):
        o=self.owner;c=o.c;c.delete('measure')
        if not self.pts:return
        if self.model:
            if not o.data or o.view.current():return
            a,b,k=o.transform()
        else:
            x,y,k=self.app.area;a=c.winfo_width()/2-x*k;b=c.winfo_height()/2+y*k
        pts=[(a+x*k,b-y*k) for x,y,z in self.pts]
        if len(pts)>1:c.create_line(*[v for xy in pts for v in xy],fill='#e14c04',width=2,tags=('measure','world'))
        if len(pts)>2:c.create_line(*pts[0],*pts[-1],dash=(4,4),tags=('measure','world'))
        for i,j in pts:c.create_oval(i-4,j-4,i+4,j+4,fill='#ffa111',tags=('measure','world'))
    def copy(self):
        self.win.clipboard_clear();self.win.clipboard_append('E\tN\tDepth_m\n'+'\n'.join(f'{x:.4f}\t{y:.4f}\t'+(f'{z:.4f}' if np.isfinite(z) else '') for x,y,z in self.pts))
