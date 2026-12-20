"""Sections and along-track profiles share one viewer and export format."""
from pathlib import Path
import csv,math
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import numpy as np
from PIL import Image, ImageDraw
from engine import detail,reason
from graphics import text,ppm

COLORS=['#007a78','#6045ba']
def chain(path):
    return np.r_[0,np.cumsum(np.hypot(*np.diff(path,axis=0).T))]

def sample(route,step):
    path=np.asarray(route,float)
    d=chain(path)
    if d[-1]<1e-7:raise ValueError('Draw two different positions.')
    s=np.unique(np.r_[np.linspace(0,d[-1],min(50001,max(2,int(np.ceil(d[-1]/step))+1))),d])
    return s,np.column_stack([np.interp(s,d,x) for x in path.T])

def nearby(cloud,route,width):
    # Assign each sounding to its closest segment once, even near a bend.
    dist=np.full(len(cloud),np.inf)
    pos=np.zeros(len(cloud))
    offset=0
    for a,b in zip(route,route[1:]):
        u=b-a;length=np.linalg.norm(u)
        if not length:continue
        low=np.minimum(a,b)-width;high=np.maximum(a,b)+width
        ids=np.flatnonzero((cloud[:,0]>=low[0])&(cloud[:,0]<=high[0])&(cloud[:,1]>=low[1])&(cloud[:,1]<=high[1]))
        delta=cloud[ids,:2]-a
        t=np.clip((delta[:,0]*u[0]+delta[:,1]*u[1])/length**2,0,1)
        sep=np.hypot(*(delta-t[:,None]*u).T)
        ok=(sep<=width)&(sep<dist[ids])
        dist[ids[ok]]=sep[ok]
        pos[ids[ok]]=offset+length*t[ok]
        offset+=length
    ix=np.flatnonzero(np.isfinite(dist))
    ix=ix[np.argsort(pos[ix])]
    return np.column_stack([pos[ix],cloud[ix,2],dist[ix],cloud[ix,:2]])

def section(surface,route,width):
    s,xy=sample(route,surface.cell*.5)
    vals=[surface.at(i,*xy.T) for i in range(len(surface.grids))]
    obs=[nearby(cloud,route,width) for cloud in surface.clouds]
    return s,xy,vals,obs,[]

def along(projects,line):
    anchor=next(p for p in projects if line[0] in p.lookup and p.lookup[line[0]][1]==line[1])
    base=detail(anchor,anchor.lookup[line[0]])
    xy=base['xy']
    if len(xy)<2:raise ValueError('This EDT has fewer than two positions.')
    s=chain(xy)
    vals=[];extra=[];obs=[]
    for p in projects:
        l=p.lookup.get(line[0])
        if l is None or l[1]!=line[1]:raise ValueError('This EDT is unavailable in one channel.')
        d=detail(p,l)
        if not np.array_equal(d['row'],base['row']):raise ValueError('The EDT row indices differ.')
        z=d['z'];mask=np.isin(l[13],(0,1,4))
        vals.append(np.where(mask,z,np.nan))
        obs.append(np.column_stack([s[mask],z[mask],np.zeros(mask.sum()),xy[mask]]))
        extra.append((l,d))
    return s,xy,vals,obs,extra

def stats(s,z,segments=None):
    valid=z[np.isfinite(z)]
    if not len(valid):return 'No connected surface or accepted depths'
    m=(np.diff(s)>1e-6)&np.isfinite(z[:-1])&np.isfinite(z[1:])
    if segments is not None:m&=np.diff(segments)==0
    slopes=np.degrees(np.arctan(np.abs(np.diff(z)[m]/np.diff(s)[m])))
    t=f'    Slope mean / max  {slopes.mean():.2f}° / {slopes.max():.2f}°' if len(slopes) else ''
    return f'Min {valid.min():.2f}   Mean {valid.mean():.2f}   Max {valid.max():.2f}   Range {np.ptp(valid):.2f} m'+t

def full_view(data,show):
    s,_,vals,obs,extra=data
    zlist=vals.copy()
    if show:zlist+=[o[:,1] for o in obs]+[v['z'] for l,v in extra]
    valid=np.concatenate([v[np.isfinite(v)] for v in zlist])
    lo,hi=(valid.min(),valid.max()) if len(valid) else (0,1)
    pad=max(.05,(hi-lo)*.09)
    return (0,max(.001,s[-1]),lo-pad,hi+pad)

def scale_view(full,view,fx,fy,sx,sy):
    def axis(a,b,u,v,f,k):
        n=min(b-a,max(min(.01,b-a),(v-u)*k))
        x=min(b-n,max(a,u+f*((v-u)-n)))
        return x,x+n
    return (*axis(*full[:2],*view[:2],fx,sx),*axis(*full[2:],*view[2:],fy,sy))

def plot(data,channels,name,w,h,show,limits=None):
    s,xy,vals,obs,extra=data
    image=Image.new('RGB',(w,h),'white');d=ImageDraw.Draw(image)
    a,b,right,bottom=72,84,w-31,h-58
    left,stop,lo,hi=limits or full_view(data,show)
    def X(v):return a+(v-left)/(stop-left)*(right-a)
    def Y(v):return b+(v-lo)/(hi-lo)*(bottom-b)
    text(d,(18,20),name[:85],15,bold=True,anchor='lm')
    text(d,(16,57),'Depth (m)',12,bold=True,anchor='lm')
    for j,ch in enumerate(channels):
        d.line((120+110*j,56,146+110*j,56),fill=COLORS[j],width=3)
        text(d,(152+110*j,56),f'Depth {ch}',12,COLORS[j],True,'lm')
    if show:text(d,(365,56),'Dots = observations' if not extra else 'Red = anomaly   /   Grey = excluded',11,anchor='lm')
    for j in range(6):
        z=lo+(hi-lo)*j/5;y=Y(z)
        d.line((a,y,right,y),fill='#dee7ed')
        text(d,(a-9,y),(f'{z:.4f}' if hi-lo<.1 else f'{z:.2f}'),11,anchor='rm')
    for v in np.linspace(left,stop,min(9,max(3,w//116))):
        x=X(v);d.line((x,b,x,bottom),fill='#ebf0f3')
        text(d,(x,bottom+16),(f'{v:.3f}' if stop-left<2 else f'{v:,.1f}'),11)
    text(d,((a+right)/2,h-14),'Distance along profile (m)',12,bold=True)
    layer=Image.new('RGBA',image.size);d=ImageDraw.Draw(layer)
    for j,z in enumerate(vals):
        c=COLORS[j]
        if show:
            if extra:
                l,v=extra[j]
                for k in np.flatnonzero(np.isfinite(v['z'])&~np.isfinite(z)):
                    x=X(s[k]);y=Y(v['z'][k])
                    d.ellipse((x-2,y-2,x+2,y+2),fill='#d53b37' if l[13][k]==6 else '#9baaba')
            dots=obs[j]
            dots=dots[(dots[:,0]>=left)&(dots[:,0]<=stop)]
            for v,t in dots[::max(1,len(dots)//15000),:2]:
                x=X(v);y=Y(t);d.ellipse((x-1,y-1,x+1,y+1),fill=c)
        m=np.isfinite(z)
        connect=m[:-1]&m[1:]
        if extra:connect&=np.diff(extra[j][1]['seg'])==0
        starts=np.flatnonzero(m&~np.r_[False,connect])
        ends=np.flatnonzero(m&~np.r_[connect,False])+1
        for start,end in zip(starts,ends):
            pts=list(zip(X(s[start:end]),Y(z[start:end])))
            if len(pts)==1:d.point(pts[0],fill=c)
            else:d.line(pts,width=3-j,fill=c)
    layer=layer.crop((a,b,right+1,bottom+1))
    image.paste(layer,(a,b),layer)
    if not layer.getbbox():text(ImageDraw.Draw(image),(w/2,h/2),'No data in this view',14,bold=True)
    return image,(a,b,right,bottom)

from profile_edit import Editor
class Viewer(Editor):
    def __init__(self,model,name,data,path):
        self.model=model;self.data=data;self.path=path;self.name=name
        self.channels=[p.s['channel'] for p in model.app.projects.values()]
        self.win=w=tk.Toplevel(model.app.root);w.title('05    Profile viewer')
        w.geometry(f'{min(1060,w.winfo_screenwidth()-40)}x{min(640,w.winfo_screenheight()-120)}')
        w.protocol('WM_DELETE_WINDOW',self.close)
        top=ttk.Frame(w,padding=7);top.pack(fill='x')
        self.show=tk.BooleanVar(value=True);self.drag=None;self.limits=full_view(data,True)
        ttk.Checkbutton(top,text='Show observations',variable=self.show,command=self.fit).pack(side='left')
        for name,fn in [('−',lambda:self.zoom(1.5)),('+',lambda:self.zoom(1/1.5)),('Fit',self.fit),('Copy as image',self.copy)]:
            ttk.Button(top,text=name,width=0,command=fn).pack(side='left',padx=2)
        w.bind('<Control-c>',self.copy)
        for ext in ('PNG',):
            ttk.Button(top,text=ext,width=6,command=lambda k=ext:self.save(k)).pack(side='right',padx=3)
        ttk.Label(top,text='Export').pack(side='right')
        s,xy,vals,obs,extra=data
        self.msg=tk.StringVar(value=f'{s[-1]:,.1f} m    Wheel zoom    Ctrl+wheel depth    Shift+wheel distance    Drag to pan')
        ttk.Label(w,textvariable=self.msg,padding=6,foreground='#006964').pack(side='bottom',fill='x')
        self.stats_labels={}
        if extra:self.editor()
        for i in reversed(range(len(vals))):
            lab=self.stats_labels[i]=ttk.Label(w,text=f'D{self.channels[i]}    '+stats(s,vals[i],extra[i][1]['seg'] if extra else None),foreground=COLORS[i],padding=(8,3));lab.pack(side='bottom',fill='x')
        self.c=c=tk.Canvas(w,bg='white',highlightthickness=0);c.pack(fill='both',expand=True)
        self.timer=None
        c.bind('<MouseWheel>',self.wheel)
        c.bind('<ButtonPress-1>',self.begin)
        c.bind('<B1-Motion>',self.pan)
        c.bind('<ButtonRelease-1>',self.end)
        c.bind('<Double-Button-1>',self.fit)
        c.bind('<Configure>',self.resize);c.bind('<Motion>',self.trace)
    def copy(self,e=None):
        from clipwin import copy_image
        try:
            self.draw()
            copy_image(self.image,self.win.winfo_id())
            self.msg.set('Chart copied. Paste with Ctrl+V.')
        except Exception as exc:messagebox.showerror('Clipboard',str(exc),parent=self.win)
    def fit(self,e=None):
        self.drag=None;self.limits=full_view(self.data,self.show.get());self.draw()
    def wheel(self,e):
        self.zoom(1/1.35 if e.delta>0 else 1.35,e)
    def zoom(self,f,e=None):
        if not hasattr(self,'rect'):return
        a,b,r,h=self.rect
        x,y=((e.x-a)/(r-a),(e.y-b)/(h-b)) if e else (.5,.5)
        if not (0<=x<=1 and 0<=y<=1):return
        state=e.state if e else 0
        self.limits=scale_view(full_view(self.data,self.show.get()),self.limits,x,y,1 if state&4 else f,1 if state&1 else f)
        self.draw()
    def begin(self,e):
        self.drag=e.x,e.y,self.limits
        if self.data[4] and self.shape.get()!="Polygon":self.unselect()
    def pan(self,e):
        if self.drag is None or not hasattr(self,'rect'):return
        if self.data[4] and self.shape.get()!='Inspect':
            if self.shape.get()=='Box':
                self.c.delete('shape');self.c.create_rectangle(*self.drag[:2],e.x,e.y,outline='#dd6a00',width=2,tags='shape')
            return
        x,y,(l,t,lo,hi)=self.drag
        a,b,r,h=self.rect
        dx=(x-e.x)*(t-l)/(r-a);dy=(y-e.y)*(hi-lo)/(h-b)
        self.limits=scale_view(full_view(self.data,self.show.get()),(l+dx,t+dx,lo+dy,hi+dy),0,0,1,1)
        if not self.timer:self.timer=self.win.after(18,self.draw)
    def end(self,e):
        drag=self.drag;self.drag=None
        if drag is not None and self.data[4] and self.shape.get()!="Inspect" and hasattr(self,"rect"):return self.pick_edit(e,drag[:2])
        if drag is None or abs(e.x-drag[0])+abs(e.y-drag[1])>3 or not hasattr(self,'rect'):return
        a,b,r,h=self.rect
        if not (a<=e.x<=r and b<=e.y<=h):return
        station=self.limits[0]+(self.limits[1]-self.limits[0])*(e.x-a)/(r-a)
        j=int(np.argmin(abs(self.data[0]-station)))
        xy=self.data[1][j];app=self.model.app
        if self.data[4]:
            app.cell=None
            app.ins.line(app.s,self.data[4][app.s][0],j)
            app.ins.focus()
        elif self.model.data:self.model.inspect(xy,False)
    def pin(self,xy):
        self.c.delete('linked')
        if xy is None or not hasattr(self,'rect'):return
        d=np.linalg.norm(self.data[1]-xy,axis=1);j=int(d.argmin())
        if d[j]>max(self.model.width,np.median(np.diff(self.data[0]))*.6):return
        a,b,r,h=self.rect
        l,t=self.limits[:2];u=a+(self.data[0][j]-l)/(t-l)*(r-a)
        if a<=u<=r:self.c.create_line(u,b,u,h,fill='#e97712',width=2,tags='linked')
    def resize(self,e):
        if self.timer:self.win.after_cancel(self.timer)
        self.timer=self.win.after(75,self.draw)
    def draw(self):
        if self.timer:self.win.after_cancel(self.timer)
        self.timer=None
        self.image,self.rect=plot(self.data,self.channels,self.name,max(500,self.c.winfo_width()),max(250,self.c.winfo_height()),self.show.get(),self.limits)
        if getattr(self,'points',None):self.points=[]
        self.pic=tk.PhotoImage(data=ppm(self.image),format='PPM')
        self.c.delete('all');self.c.create_image(0,0,anchor='nw',image=self.pic)
        self.pin(self.model.app.target)
        self.highlight()
    def trace(self,e):
        if not hasattr(self,'rect'):return
        a,b,r,h=self.rect
        if not a<=e.x<=r:return
        s,xy,vals,_,extra=self.data
        pos=self.limits[0]+(self.limits[1]-self.limits[0])*(e.x-a)/(r-a)
        j=min(len(s)-1,np.searchsorted(s,pos))
        if j and pos-s[j-1]<s[j]-pos:j-=1
        self.c.delete('cursor');self.c.create_line(e.x,b,e.x,h,fill='#1c4053',dash=(4,3),tags='cursor')
        msg=f'{s[j]:.2f} / {s[-1]:.2f} m    '
        for n,z in enumerate(vals):
            t=f'{z[j]:.3f} m' if np.isfinite(z[j]) else 'No data'
            if extra:
                value=extra[n][1]['z'][j]
                if not np.isfinite(z[j]) and np.isfinite(value):t=f'{value:.3f} m'
                t+='  '+reason(extra[n][0],j)
            msg+=f'    D{self.channels[n]}   {t}'
        self.msg.set(msg)
        self.model.mark(xy[j])
    def close(self):
        if self.timer:self.win.after_cancel(self.timer)
        self.model.mark(None);self.win.destroy();self.model.viewer=None
    def save(self,k):
        ext='.'+k.lower()
        filename=filedialog.asksaveasfilename(parent=self.win,defaultextension=ext,filetypes=[(k,'*'+ext)])
        if not filename:return
        p=Path(filename)
        try:
            self.image.save(p)
        except Exception as exc:messagebox.showerror('Export',str(exc),parent=self.win)
