"""Map interaction shared by both channel views."""
import math
import numpy as np
import tkinter as tk
from tkinter import ttk,messagebox
from engine import reason,detail
import edits,manual

def nearest(p,xy,scale,only,on,target='Auto',action='Inspect',radius=12):
    x,y=xy
    if on[8] and action=='Inspect' and target!='Sounding':
        if only is None and p.rows:
            if not hasattr(p,'cross_tree'):
                from scipy.spatial import cKDTree
                p.cross_tree=cKDTree([r[3:5] for r in p.rows])
            r=p.rows[p.cross_tree.query([x,y])[1]]
        else:
            r=min((r for r in p.rows if only is None or p.lines[only][0] in r[1:3]),
                  key=lambda r:(r[3]-x)**2+(r[4]-y)**2,default=None)
        if r and math.hypot(r[3]-x,r[4]-y)*scale<=(radius if target=='Crossing' else 7):
            return ('cross',r,None)
    if action=='Inspect' and target=='Crossing':return
    ids=p.visible(x,y,2*radius,2*radius,scale,only)
    best=(radius/scale)**2
    result=None
    for j,i in ids:
        l=p.lines[j];sl=slice(i,i+512)
        diff=l[7][sl]-xy
        dist=np.einsum('ij,ij->i',diff,diff)
        kinds=p.layer(l,sl,on)
        show=np.asarray(on)[kinds]
        if action=='Restore':show&=kinds==9
        if action=='Delete':show&=kinds!=9
        dist[~show]=np.inf
        k=dist.argmin()
        if dist[k]<=best:result=('point',l,int(i+k));best=dist[k]
    return result

from drawing import Polygon
class Interaction(Polygon):
    def tools(self,g):
        self.mode=ttk.Combobox(g,width=8,values=('Inspect','Delete','Restore','Accept review'),state='readonly')
        self.mode.current(0)
        self.mode.bind('<<ComboboxSelected>>',self.change_mode)
        self.target=ttk.Combobox(g,width=9,values=('Auto','Sounding','Crossing'),state='readonly')
        self.target.current(0);self.target.pack(side='left',padx=2)
        extra=ttk.Menubutton(g,text='Tools')
        menu=tk.Menu(extra,tearoff=False)
        import measurement
        menu.add_command(label='Measure…',command=lambda:measurement.start(self.a,self))
        menu.add_command(label='Accept Review polygon',command=lambda:self.use_icon(8))
        menu.add_command(label='Add crossing • snap',command=lambda:manual.start(self,False))
        menu.add_command(label='Add crossing • custom',command=lambda:manual.start(self,True))
        for t in ('Edited','Original','Automatic','Removed only'):
            menu.add_command(label='View   /   '+t,command=lambda t=t:self.set_view(t))
        menu.add_separator()
        for t in ('Delete','Restore'):
            menu.add_command(label=t+' selected track',command=lambda t=t:self.whole(t))
        extra.config(menu=menu);extra.pack(side='left',padx=2)
        self.total=tk.StringVar(value='')
        ttk.Label(g,textvariable=self.total,foreground='#9e296e').pack(side='left',padx=4)
        self.pending_hover=None
        self.box=None
        self.moved=False
    def change_mode(self,*a):
        if self.mode.get()=='Restore':self.on[9].set(True)
        if self.mode.get()!='Inspect':
            self.target.current(1)
            self.a.status.set(self.mode.get()+(' polygon   /   Enter to finish   /   Esc to cancel' if self.poly else ' point   /   Shift-drag for box   /   Esc to inspect'))
        else:self.target.current(0)
        self.target.configure(state='readonly' if self.mode.get()=='Inspect' else 'disabled')
        self.request()
    def set_view(self,name):
        self.escape(None);self.p.view=name;self.request()
    def current_on(self):
        v=[j.get() for j in self.on]
        if self.p.view=='Removed only':return [False]*9+[True]
        if self.p.view=='Original':return [True,True]+[False]*8
        if self.p.view=='Automatic':v[9]=False;v[8]=False
        return v
    def geo(self,x,y):
        X,Y,k=self.a.area
        return X+(x-self.c.winfo_width()/2)/k,Y-(y-self.c.winfo_height()/2)/k
    def pick(self,x,y):
        return nearest(self.p,self.geo(x,y),self.a.area[2],self.only(),self.current_on(),self.target.get(),self.mode.get())
    def clear_hover(self,*a):
        if self.pending_hover:self.c.after_cancel(self.pending_hover);self.pending_hover=None
        for m in self.a.maps.values():m.c.delete('hover')
    def motion(self,e):
        if self.drag or not self.a.area:return
        if self.poly:return self.draw_polygon((e.x,e.y))
        self.cursor=(e.x,e.y)
        if not self.pending_hover:self.pending_hover=self.c.after(26,self.hover)
    def hover(self):
        self.pending_hover=None
        self.clear_hover()
        if self.drag or not self.a.area:return
        obj=self.pick(*self.cursor)
        if not obj:return
        kind,l,i=obj
        if kind=='cross':
            x,y=l[3:5]
            txt=f"Crossing  #{l[0]}    "+(f"ΔZ {l[10]:+.3f} m" if l[10]!=None else "Unassessed")
        else:
            d=detail(self.p,l)
            x,y=l[7][i]
            def z(v):return f'{v:.2f}' if math.isfinite(v) else '—'
            a,b=d['d1'][i],d['d2'][i]
            txt=f"{l[1].split('/')[-1]}    row {d['row'][i]}    {reason(l,i)}\nD1  {z(a)} m    D2  {z(b)} m"
        X,Y,k=self.a.area
        for m in self.a.maps.values():
            c=m.c
            u=c.winfo_width()/2+(x-X)*k
            v=c.winfo_height()/2+(Y-y)*k
            c.create_oval(u-7,v-7,u+7,v+7,width=2,outline='#ff8a18',tags='hover')
            if m==self:
                tag=c.create_text(u+15,v+12,anchor='nw',text=txt,font=('Segoe UI',9),fill='white',tags='hover')
                a,b,d,e=c.bbox(tag)
                rect=c.create_rectangle(a-7,b-5,d+7,e+5,fill='#162f46',outline='',tags='hover')
                c.tag_lower(rect,tag)
                dx=min(0,c.winfo_width()-d-10)
                dy=0 if e<c.winfo_height()-8 else -e+b-28
                c.move(rect,dx,dy);c.move(tag,dx,dy)
    def press(self,e):
        self.c.focus_set()
        self.clear_hover()
        self.moved=False
        self.box=None
        self.drag=(e.x,e.y,e.x,e.y)
        if not self.poly and e.state&1 and self.mode.get()!='Inspect':self.box=(e.x,e.y)
    def select_box(self,e):
        a,b=self.geo(*self.box);x,y=self.geo(e.x,e.y)
        self.box=None
        self.c.delete('rubber')
        action=self.mode.get()
        on=self.current_on()
        found={}
        for j,l in enumerate(self.p.lines):
            if self.only() not in (None,j):continue
            xy=l[7]
            mask=(xy[:,0]>=min(x,a))&(xy[:,0]<=max(x,a))&(xy[:,1]>=min(y,b))&(xy[:,1]<=max(y,b))
            if not mask.any():continue
            code=self.p.layer(l,slice(None),on)
            mask&=np.asarray(on)[code]
            mask&=(code==9) if action=='Restore' else (code!=9)
            if mask.any():found[l[0]]=np.flatnonzero(mask)
        self.confirm(action,found)
    def whole(self,action):
        if self.only() is None:return messagebox.showinfo('Edit EDT','Choose one EDT in this map first.',parent=self.win)
        l=self.p.lines[self.only()]
        self.confirm(action,{l[0]:np.flatnonzero((l[13]==9) if action=='Restore' else (l[13]!=9))})
    def confirm(self,action,found):
        if action=='Accept review':return manual.accept(self,found)
        n=sum(map(len,found.values()))
        if n and messagebox.askyesno('Edit soundings',f"{action} {n:,} soundings in D{self.p.s['channel']} only?",parent=self.win):
            return self.apply_edit(action,found)
    def apply_edit(self,action,found=None):
        if self.a.busy:return self.a.status.set('Please wait for the current job to finish.')
        if self.p.view!='Edited' or self.p.s.get('grid'):return messagebox.showinfo('Editing','Editing requires the Edited view of measured points.',parent=self.win)
        try:n=edits.commit(self.p,action,found,list(self.vertices) if self.poly and found and len(self.vertices)>=3 else None)
        except OSError as exc:return messagebox.showerror('Cannot save changes',str(exc),parent=self.win)
        if not n:return
        self.clear_hover()
        p=self.p
        count=sum(map(len,p.excluded.values()))
        self.reindex(p)
        self.total.set(f'{count:,} deleted')
        self.a.status.set(f"D{p.s['channel']}   {action}   {n:,} points    |    {p.model:,} clean    |    Local edit log updated")
        ins=self.a.ins
        if ins.s==self.s and ins.lineinfo and self.a.hit is None:
            _,l,i=ins.lineinfo
            ins.line(self.s,l,i,False)
        ins.fill()
        self.a.cell=None
        self.a.model.invalidate()
        self.a.redraw()
        return n
    def release(self,e):
        if not self.drag:return
        if not self.a.area:self.drag=self.box=None;return
        u,v,i,j=self.drag
        self.drag=None
        if self.box:return self.select_box(e)
        if self.moved or abs(e.x-u)+abs(e.y-v)>=4:
            for m in self.a.maps.values():
                if m.running or m.pending or max(map(abs,m.shift))>76:m.request()
            return
        import measurement
        if getattr(self,'pending_cross',None):return manual.choose(self,self.geo(e.x,e.y))
        if measurement.take(self,self.geo(e.x,e.y)):return
        if self.poly:return self.add_vertex(e)
        obj=self.pick(e.x,e.y)
        if not obj:return
        kind,l,i=obj
        if kind=='cross':self.a.ins.choose(self.s,l);return
        mode=self.mode.get()
        if mode!='Inspect':self.apply_edit(mode,{l[0]:[i]})
        else:self.a.ins.line(self.s,l,i)
    def escape(self,e):
        self.pending_cross=None;self.c.config(cursor='')
        self.poly=False;self.vertices=[];self.set_icon(0);self.draw_polygon()
        self.mode.current(0);self.target.current(0);self.target.configure(state='readonly')
        self.drag=self.box=None
        self.clear_hover();self.c.delete('rubber')
        self.a.cell=None;self.a.model.pin(None)
        self.a.target=self.a.hit=None
        self.a.redraw()
