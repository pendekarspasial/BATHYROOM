"""Map editing tools. Vertices remain in map coordinates during navigation."""
import numpy as np
import tkinter as tk
from tkinter import messagebox

def inside(xy,vertices):
    vertices=list(vertices)
    x,y=xy.T
    hit=np.zeros(len(x),bool)
    edge=hit.copy()
    for (a,b),(u,v) in zip(vertices,vertices[1:]+vertices[:1]):
        dx=u-a;dy=v-b
        if not (dx or dy):continue
        cross=(x-a)*dy-(y-b)*dx
        edge|=(abs(cross)<=1e-7*np.hypot(dx,dy))&((x-a)*(x-u)+(y-b)*(y-v)<=1e-9)
        if dy:hit^=((y>b)!=(y>v)) & ((cross<0) if dy>0 else (cross>0))
    return hit|edge

def collect(p,vertices,only,on,restore):
    low=np.min(vertices,axis=0);high=np.max(vertices,axis=0)
    found={}
    for j,l in enumerate(p.lines):
        if only not in (None,j):continue
        x,y=l[7].T
        ids=np.flatnonzero((x>=low[0])&(x<=high[0])&(y>=low[1])&(y<=high[1]))
        if not len(ids):continue
        code=p.layer(l,ids,on)
        ids=ids[np.array(on,bool)[code]&((code==9)==restore)]
        ids=ids[inside(l[7][ids],vertices)]
        if len(ids):found[l[0]]=ids
    return found

class Polygon:
    def init_icons(self):
        self.poly=False;self.vertices=[];self.icons=[]
        f=tk.Frame(self.c,bg='#cbd6df',padx=1,pady=1)
        f.place(x=8,y=8)
        self.tip=tk.Label(self.c,bg='#173447',fg='white',padx=6,pady=3,font=('Segoe UI',9))
        for j,title in enumerate(('Inspect','Delete point','Restore point','Delete polygon','Restore polygon','Undo','Redo','Finish polygon','Accept Review polygon','Add crossing')):
            color=('#164761','#bb352d','#007b68','#bb352d','#007b68','#234b69','#234b69','#007b68','#137839','#005a88')[j]
            icon=tk.Canvas(f,width=29,height=28,highlightthickness=0,bg='white',cursor='hand2')
            icon.pack(side='left',padx=(1 if j in (1,3,5,7) else 0,0))
            self.icons.append(icon)
            def line(*a):icon.create_line(*a,fill=color,width=2)
            if j==0:
                icon.create_oval(6,5,18,17,outline=color,width=2);line(17,16,24,23)
            elif j<5:
                if j<3:icon.create_oval(6,5,23,22,outline=color,width=2)
                else:
                    pts=[(4,10),(15,4),(25,10),(21,23),(7,22)]
                    icon.create_polygon(*[v for pair in pts for v in pair],outline=color,fill='',width=1)
                    for x,y in pts:icon.create_rectangle(x-1,y-1,x+1,y+1,fill=color,outline=color)
                line(10,14,19,14)
                if j in (2,4):line(14,9,14,19)
            elif j<7:
                flip=lambda x:29-x if j==6 else x
                icon.create_line(flip(9),21,flip(25),21,flip(23),10,flip(6),10,smooth=True,width=2,fill=color)
                line(flip(11),5,flip(5),10,flip(11),15)
            elif j==8:
                icon.create_polygon(3,11,15,3,26,11,22,24,6,24,outline=color,fill='')
                line(9,14,13,18,20,11)
            elif j==9:
                line(4,14,25,14);line(14,4,14,24);icon.create_oval(9,9,19,19,outline=color,width=2)
            else:line(6,14,12,20,23,7)
            icon.bind('<Enter>',lambda e,j=j,t=title:self.hover_icon(j,t))
            icon.bind('<Leave>',lambda e:self.tip.place_forget())
            icon.bind('<Button-1>',lambda e,j=j:self.use_icon(j))
        self.win.bind('<Return>',self.finish_polygon)
        self.win.bind('<BackSpace>',self.drop_vertex)
        self.c.bind('<Button-3>',self.finish_polygon)
        self.set_icon(0)
    def hover_icon(self,j,t):
        self.tip.configure(text=t);self.tip.place(x=9+j*24,y=42);self.tip.lift()
    def set_icon(self,j):
        for n,icon in enumerate(self.icons):icon.configure(bg='#bee5e6' if j==n else 'white')
    def use_icon(self,j):
        self.tip.place_forget()
        self.c.focus_set()
        if j==9:return __import__('manual').start(self,False)
        self.pending_cross=None;self.c.config(cursor='')
        if j==8:
            self.escape(None);self.poly=True;self.on[2].set(True);self.mode.current(3)
            self.set_icon(8);self.change_mode();return
        if j==7:return self.finish_polygon()
        if j>=5:return self.apply_edit(('Undo','Redo')[j-5])
        self.vertices=[];self.poly=j in (3,4)
        self.mode.current((0,1,2,1,2)[j])
        self.set_icon(j);self.draw_polygon();self.change_mode()
    def draw_polygon(self,pointer=None):
        c=self.c;c.delete('selection')
        if not self.poly or not self.a.area:return
        X,Y,k=self.a.area
        pts=[(c.winfo_width()/2+(x-X)*k,c.winfo_height()/2+(Y-y)*k) for x,y in self.vertices]
        col='#ba2c30' if self.mode.get()=='Delete' else '#007864'
        args=dict(tags='selection')
        seq=pts+([pointer] if pointer else [])
        if len(seq)>1:
            coords=[v for pair in seq for v in pair]
            c.create_line(*coords,width=4,fill='white',**args)
            c.create_line(*coords,width=2,fill=col,**args)
            c.create_line(*seq[-1],*seq[0],dash=(3,3),fill=col,**args)
        for x,y in pts:c.create_oval(x-4,y-4,x+4,y+4,fill=col,outline='white',**args)
        c.create_text(10,48,anchor='nw',text=f'{self.mode.get()} polygon   /   {len(pts)} vertices   /   Enter to finish',fill=col,font=('Segoe UI',9,'bold'),**args)
    def add_vertex(self,e):
        xy=self.geo(e.x,e.y)
        if len(self.vertices)>=3 and np.linalg.norm(np.subtract(xy,self.vertices[0]))*self.a.area[2]<7:return self.finish_polygon()
        if not self.vertices or xy!=self.vertices[-1]:self.vertices.append(xy)
        self.draw_polygon()
    def drop_vertex(self,e):
        if self.poly and self.vertices:self.vertices.pop();self.draw_polygon()
    def finish_polygon(self,e=None):
        if not self.poly:return
        if len(self.vertices)<3:return messagebox.showinfo('Polygon','Choose at least three vertices.',parent=self.win)
        if np.linalg.matrix_rank(np.diff(self.vertices,axis=0))<2:return messagebox.showinfo('Polygon','Choose an area with non-collinear vertices.',parent=self.win)
        action=self.mode.get()
        found=collect(self.p,self.vertices,self.only(),self.current_on(),action=='Restore')
        if not found:return messagebox.showinfo('Polygon','No eligible visible points inside the polygon.',parent=self.win)
        if self.confirm(action,found):
            self.vertices=[]
            self.draw_polygon()
