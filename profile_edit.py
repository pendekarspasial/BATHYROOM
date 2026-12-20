import numpy as np
import tkinter as tk
from tkinter import ttk,messagebox
from drawing import inside
from wizard import bar,btn,field
class Editor:
    def editor(self):
        self.shape=tk.StringVar(value='Inspect');self.points=[];self.selection=None
        self.channel=tk.StringVar(value='D'+str(self.channels[self.model.app.s]))
        f=bar(self.win)
        field(f,'Edit',self.channel,['D'+str(k) for k in self.channels],4).bind('<<ComboboxSelected>>',self.unselect)
        field(f,'Select',self.shape,['Inspect','Point','Box','Polygon'],9).bind('<<ComboboxSelected>>',self.unselect)
        btn(f,'Finish',self.pick_poly)
        for a in ['Delete','Restore','Undo','Redo']:btn(f,a,lambda a=a:self.commit(a))
        btn(f,'Clear',self.unselect)
        self.win.bind('<Escape>',self.unselect);self.win.bind('<Return>',self.pick_poly)
    def index(self):return self.channels.index(int(self.channel.get()[1:]))
    def unselect(self,*a):
        self.points=[];self.selection=None;self.c.delete('selection');self.c.delete('shape')
    def refresh_data(self):
        from profiles import along,stats
        self.data=along(list(self.model.app.projects.values()),self.data[4][0][0])
        self.unselect();self.draw()
        for i,lab in self.stats_labels.items():
            lab.configure(text=f'D{self.channels[i]}    '+stats(self.data[0],self.data[2][i],self.data[4][i][1]['seg']))
    def coords(self):
        s=self.data[0];z=self.data[4][self.index()][1]['z']
        a,b,r,h=self.rect;l,t,lo,hi=self.limits
        return np.column_stack([a+(s-l)*(r-a)/(t-l),b+(z-lo)*(h-b)/(hi-lo)])
    def select(self,ix):
        self.unselect();self.selection=np.asarray(ix,int);self.highlight()
        self.msg.set(f'{len(ix):,} measurements selected in {self.channel.get()}')
    def highlight(self):
        if getattr(self,'selection',None) is None:return
        a,b,r,h=self.rect
        for x,y in self.coords()[self.selection[::max(1,len(self.selection)//1200)]]:
            if a<=x<=r and b<=y<=h:self.c.create_oval(x-4,y-4,x+4,y+4,outline='#da6a0c',width=2,tags='selection')
    def pick_poly(self,*args):
        if len(self.points)<3:return
        xy=self.coords()
        if not self.show.get():xy[~np.isfinite(self.data[2][self.index()])]=np.nan
        self.select(np.flatnonzero(inside(xy,self.points)))
    def pick_edit(self,e,start):
        a,b,r,h=self.rect
        x,y=np.clip((e.x,e.y),(a,b),(r,h))
        if self.shape.get()=='Polygon':
            self.points.append((x,y))
            if len(self.points)>1:self.c.create_line(*self.points[-2],x,y,fill='#dc6004',width=2,tags='shape')
            self.c.create_oval(x-3,y-3,x+3,y+3,fill='#dc6004',tags='shape');return
        xy=self.coords()
        if not self.show.get():xy[~np.isfinite(self.data[2][self.index()])]=np.nan
        if self.shape.get()=='Box':
            self.select(np.flatnonzero(((xy>=np.maximum([a,b],np.minimum(start,(x,y))))&(xy<=np.minimum([r,h],np.maximum(start,(x,y))))).all(1)))
        else:
            d=np.nan_to_num(np.linalg.norm(xy-[x,y],axis=1),nan=np.inf)
            self.select([d.argmin()] if d.min()<=12 else [])
    def commit(self,action):
        i=self.index();m=self.model.app.maps[i];l=self.data[4][i][0]
        found=None
        if action in ('Delete','Restore'):
            if self.selection is None or not len(self.selection):return self.msg.set('Select measurements first.')
            indices=self.selection[(l[13][self.selection]==9)==(action=='Restore')]
            if not len(indices):return self.msg.set('No matching measurements.')
            if not messagebox.askyesno('Profile edit',f'{action} {len(indices)} observations on {self.channel.get()}?',parent=self.win):return
            found={l[0]:indices}
        m.apply_edit(action,found)
