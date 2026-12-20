"""Linked plan, 3D and profile tools."""
import threading,math,traceback
import numpy as np
import tkinter as tk
from tkinter import ttk,messagebox
import profiles,graphics,relief
from surface import build,METHODS,FILTERS

def button(f,name,fn):
    b=ttk.Button(f,text=name,command=fn,width=0)
    b.pack(side='left',padx=2)
    return b

def choose(f,options,width,fn=None):
    box=ttk.Combobox(f,values=options,width=width,state='readonly')
    box.pack(side='left',padx=3)
    box.current(0)
    if fn:box.bind('<<ComboboxSelected>>',fn)
    return box

def parse(value,label):
    try:v=float(value.strip().replace(',','.'))
    except ValueError:v=0
    if not .01<=v<=100000:raise ValueError(f'{label} must be between 0.01 and 100000 m.')
    return v

class Model:
    def __init__(self,app):
        self.app=app
        self.style=relief.defaults()
        self.routes=[]
        self.pinned=None
        self.frame=f=ttk.Frame(app.book,padding=(3,2))
        app.book.add(f,text='Model')
        self.options=(METHODS[0],None,FILTERS[1],None)
        self.interval=1.
        self.width=5.
        self.data=self.job=self.viewer=self.drag=None
        self.stop=threading.Event()
        self.running=self.rendering=False
        self.ver=0
        self.profile_id=0
        self.wait_quick=False
        self.show_all=False
        self.route=[]
        self.state=tk.StringVar(value='Open or process a survey first.')
        top=ttk.Frame(f);top.pack(fill='x',pady=(1,3))
        self.depth=choose(top,['Depth'],8,lambda e:app.ins.switch(self.depth.current()))
        button(top,'Raster…',self.settings)
        self.view=choose(top,['2D','3D'],4,lambda e:self.set_view())
        self.ve=choose(top,[f'×{i}' for i in (1,5,10,25,50,100,200,500)],5,lambda e:self.schedule())
        self.ve.current(3)
        self.ve.configure(state='disabled')
        button(top,'Reset',self.reset)
        self.tool=choose(top,('Profile…','Line','Polyline','Along track'),11,self.tool_change)
        self.finish_button=button(top,'Finish',self.finish)
        self.finish_button.configure(state='disabled')
        tools=ttk.Frame(f);tools.pack(fill='x',pady=(0,3))
        self.labels=tk.BooleanVar(value=False);self.lines=tk.BooleanVar(value=False)
        for title,var in [('Soundings',self.labels),('Contours',self.lines)]:
            ttk.Checkbutton(tools,text=title,variable=var,command=self.overlay).pack(side='left',padx=3)
        button(tools,'Style…',lambda:relief.dialog(self))
        tools_menu=ttk.Menubutton(tools,text='View')
        menu=tk.Menu(tools_menu,tearoff=False)
        for label,fn in [('Measure…',lambda:__import__('measurement').start(self.app,self,True)),('Top',self.reset),('Isometric',lambda:self.camera(45,35.264)),('Front',lambda:self.camera(0,14)),('Left',lambda:self.camera(90,14)),('Right',lambda:self.camera(-90,14)),('Copy image',self.copy),('Saved profiles…',self.saved_profiles),('Clear profile',self.clear)]:
            menu.add_command(label=label,command=fn)
        tools_menu.config(menu=menu);tools_menu.pack(side='left',padx=2)
        button(tools,'Clear',self.clear)
        self.info=tk.StringVar(value='')
        ttk.Label(tools,textvariable=self.info,foreground='#376078',font=('Segoe UI',9)).pack(side='left',padx=5)
        self.banner=ttk.Label(f,textvariable=self.state,anchor='w',font=('Segoe UI',9),padding=(4,2))
        self.state.trace_add('write',self.visibility)
        c=self.c=tk.Canvas(f,bg='white',highlightthickness=0,height=180,width=290)
        c.pack(fill='both',expand=True)
        c.bind('<Map>',self.start)
        c.bind('<Configure>',lambda e:self.schedule())
        for key in (1,3):
            c.bind(f'<ButtonPress-{key}>',self.press)
            c.bind(f'<B{key}-Motion>',self.move)
            c.bind(f'<ButtonRelease-{key}>',self.release)
        c.bind('<Double-Button-1>',lambda e:self.finish() if self.tool.get()=='Polyline' else None)
        c.bind('<Return>',lambda e:self.finish())
        c.bind('<Escape>',lambda e:self.clear())
        c.bind('<BackSpace>',self.back)
        c.bind('<Motion>',self.trace)
        c.bind('<MouseWheel>',self.wheel)
        for b in (4,5):c.bind(f'<Button-{b}>',self.wheel)
        self.reset()
    def attach(self,projects):
        self.pinned=None
        self.depth.configure(values=[f"Depth {p.s['channel']}" for p in projects])
        self.depth.current(0)
        self.reset()
        self.invalidate()
    def invalidate(self):
        if self.app.cell:
            self.app.cell=None
            self.app.redraw()
        self.stop.set()
        self.stop=threading.Event()
        self.ver+=1
        self.running=False
        self.data=None
        viewer=self.viewer
        if viewer and viewer.data[4] and viewer.data[4][0][0] is self.app.projects[0].lookup.get(viewer.data[4][0][0][0]):
            viewer.refresh_data()
        else:self.clear()
        self.info.set('')
        self.c.delete('all')
        self.state.set('Ready to build the surface.')
        if self.c.winfo_ismapped():self.start()
    def start(self,*a):
        if not self.app.projects or self.running:return
        if self.data is not None:return self.schedule()
        self.running=True
        stop=self.stop;projects=list(self.app.projects.values());options=self.options
        def send(k,v):self.app.q.put(('terrain',(stop,k,v)))
        def work():
            try:
                surface=build(projects,options,lambda t:send('status',t),stop)
                if not stop.is_set():send('ready',surface)
            except Exception as e:traceback.print_exc();send('error',str(e))
        self.state.set('Preparing clean soundings…')
        threading.Thread(target=work,daemon=True).start()
    def receive(self,stop,k,v):
        if k=='image':
            self.rendering=False
            if stop is not self.stop or v[0]!=self.ver:
                if self.data and not self.job:self.schedule(bool(self.drag))
                if stop is not self.stop or not v[2] or v[3]!=self.depth.current() or v[4]!=self.view.current():return
            if isinstance(v[1],str):self.state.set(v[1]);return
            self.photo=tk.PhotoImage(data=v[1],format='PPM')
            self.c.delete('surface')
            self.c.create_image(0,0,image=self.photo,anchor='nw',tags='surface')
            self.c.tag_lower('surface')
            self.draw_route();self.draw_pin()
            import measurement
            measurement.redraw(self)
            return
        if stop is not self.stop:return
        if k=='profile':
            pid,v=v
            if pid!=self.profile_id:return
            self.running=False
            self.hint()
            if isinstance(v,str):messagebox.showerror('Profile',v,parent=self.app.root)
            else:self.open_profile(*v)
            return
        self.running=k=='status'
        if k=='ready':
            self.data=v
            label=f'{v.method.split()[0]}   {v.base:.2f} m'
            if self.options[-1]:label+=f' → {v.cell:g} m'
            self.info.set(label)
            self.hint();self.schedule()
        else:
            self.state.set(v)
            if k=='error':messagebox.showerror('Surface',v,parent=self.app.root)
    def settings(self):
        win=tk.Toplevel(self.app.root);win.title('Raster & profiles');win.transient(self.app.root)
        f=ttk.Frame(win,padding=16);f.pack(fill='both',expand=True)
        method,base,filter_,size=self.options
        def row(label):
            g=ttk.Frame(f);g.pack(fill='x',pady=4)
            ttk.Label(g,text=label,width=24).pack(side='left')
            return g
        def entry(label,value):
            v=tk.StringVar(value=value)
            ttk.Entry(row(label),textvariable=v,width=16).pack(side='left')
            return v
        m=choose(row('Surface method'),METHODS,21);m.current(METHODS.index(method))
        source=entry('Source cell (m)',str(base or ''))
        if self.app.projects and self.app.projects[0].s.get('grid'):
            m.master.pack_forget()
            f.winfo_children()[1].pack_forget()
            ttk.Label(f,text='GeoTIFF source grid. Resample to change output resolution.').pack()
        else:ttk.Label(f,text='Leave blank for Auto. Source limit is 550,000 cells.',foreground='#476479').pack(anchor='w',pady=3)
        enabled=tk.BooleanVar(value=bool(size))
        slot=ttk.Frame(f);slot.pack(fill='x')
        extra=ttk.Frame(slot)
        def toggle():
            if enabled.get():extra.pack(fill='x')
            else:extra.pack_forget()
        ttk.Checkbutton(slot,text='Resample',variable=enabled,command=toggle).pack(anchor='w')
        ttk.Label(extra,text='Output cell (m)').grid(row=0,column=0,sticky='w',pady=4)
        val=tk.StringVar(value=str(size or ''))
        ttk.Entry(extra,textvariable=val,width=12).grid(row=0,column=1,sticky='w')
        ttk.Label(extra,text='Filter',width=24).grid(row=1,column=0,sticky='w')
        res=ttk.Combobox(extra,values=FILTERS,state='readonly',width=21);res.current(FILTERS.index(filter_));res.grid(row=1,column=1)
        ttk.Label(extra,text='1, 2, 5, 10 or custom. Finer cells add no observations.',foreground='#476479').grid(row=2,column=0,columnspan=2,pady=4)
        toggle()
        ttk.Separator(f).pack(fill='x',pady=9)
        interval=entry('Contour interval (m)',str(self.interval))
        force=tk.BooleanVar(value=self.show_all)
        ttk.Checkbutton(f,text='Label every visible contour (may overlap)',variable=force).pack(anchor='w')
        corridor=entry('Profile half-width (m)',str(self.width))
        def apply():
            try:
                new=(m.get(),parse(source.get(),'Source size') if source.get().strip() else None,res.get(),parse(val.get(),'Output size') if enabled.get() else None)
                h=parse(interval.get(),'Contour interval');width=parse(corridor.get(),'Profile half-width')
            except ValueError as e:return messagebox.showwarning('Raster',str(e),parent=win)
            self.interval=h;self.width=width;self.show_all=force.get()
            win.destroy()
            if new!=self.options or not self.data:
                self.options=new;self.invalidate()
            else:self.schedule()
        ttk.Label(f,text='Right-click the 2D map to inspect a source cell.',foreground='#476479').pack(anchor='w',pady=5)
        controls=ttk.Frame(f);controls.pack(fill='x',pady=(10,0))
        if self.app.projects:button(controls,'Raster sources…',lambda:(win.destroy(),__import__('source_rules').dialog(self.app)))
        button(controls,'Apply',apply).configure(style='Go.TButton')
        button(controls,'Cancel',win.destroy)
        win.grab_set()
    def visibility(self,*a):
        if self.state.get():self.banner.pack(side='bottom',fill='x',before=self.c)
        else:self.banner.pack_forget()
    def hint(self):
        if self.data and not self.running:self.state.set('')
    def set_view(self):
        self.az,self.tilt=24,32
        self.dx=self.dy=0
        self.zoom=1.
        if self.view.current():
            self.tool.current(0);self.finish_button.configure(state='disabled')
        self.ve.configure(state='readonly' if self.view.current() else 'disabled')
        self.hint();self.schedule()
    def reset(self):
        self.view.current(0)
        self.set_view()
    def overlay(self):
        if self.view.current():self.reset()
        else:self.schedule()
    def schedule(self,quick=False):
        self.ver+=1
        if self.job:
            if quick and self.wait_quick:return
            self.c.after_cancel(self.job)
        self.wait_quick=quick
        self.job=self.c.after(12 if quick else 45,lambda:self.paint(quick))
    def paint(self,quick=False):
        self.job=None
        self.wait_quick=False
        if not self.data or not self.c.winfo_ismapped():return
        if self.rendering:return
        self.rendering=True
        s=self.data;ch=self.depth.current();stop=self.stop;ver=self.ver
        args=(s,ch,max(self.c.winfo_width(),100),max(self.c.winfo_height(),70))
        view=self.view.current()
        if view:
            fn=graphics.scene
            args+=self.az,self.tilt,self.zoom,int(self.ve.get()[1:]),self.dx,self.dy,quick
        else:
            fn=graphics.plan
            args+=self.zoom,self.dx,self.dy,self.interval if self.lines.get() else 0,self.labels.get(),quick,self.show_all
        args+=(self.style.copy(),)
        def draw():
            try:v=graphics.ppm(fn(*args))
            except Exception as e:traceback.print_exc();v=str(e)
            self.app.q.put(('terrain',(stop,'image',(ver,v,quick,ch,view))))
        threading.Thread(target=draw,daemon=True).start()
        if quick and not self.drag:self.job=self.c.after(170,self.refine)
    def refine(self):
        self.job=None
        self.ver+=1
        self.paint()
    def transform(self):return graphics.top_transform(self.data,self.c.winfo_width(),self.c.winfo_height(),self.zoom,self.dx,self.dy)
    def geo(self,e):
        a,b,k=self.transform()
        return np.array([(e.x-a)/k,(b-e.y)/k])
    def press(self,e):
        self.c.focus_set()
        self.moved=False
        self.press_xy=(e.x,e.y)
        self.drag=e.x,e.y,e.num
    def move(self,e):
        if not self.drag:return
        x,y,n=self.drag
        if not self.moved and abs(e.x-x)+abs(e.y-y)<=3:return
        self.moved=True
        if n==1 and self.tool.current():return
        if n==3 or not self.view.current():self.dx+=e.x-x;self.dy+=e.y-y
        else:
            self.az=(self.az+(e.x-x)*.4)%360
            self.tilt=min(80,max(14,self.tilt+(e.y-y)*.4))
        self.drag=e.x,e.y,n
        self.schedule(True)
    def release(self,e):
        if not self.drag:return
        self.drag=None
        if self.data and not self.moved and not self.tool.current() and abs(e.x-self.press_xy[0])+abs(e.y-self.press_xy[1])<=3:
            if self.view.current():
                xy=relief.pick(self.data,self.depth.current(),*self.params(),e.x,e.y)
                if xy is None:return self.schedule()
            else:xy=self.geo(e)
            import measurement
            if e.num==1 and measurement.take(self,xy):return
            self.inspect(xy,e.num==3)
            return
        if e.num==3 and not self.moved and self.data and not self.view.current() and self.press_xy==(e.x,e.y):
            from cellinfo import describe
            ch=self.depth.current()
            msg=describe(self.app.projects[ch],self.data,ch,self.geo(e))
            return messagebox.showinfo('Raster cell',msg,parent=self.app.root)
        if e.num==1 and not self.moved and self.tool.get() in ('Line','Polyline') and self.data:
            point=self.geo(e)
            if not self.route or np.linalg.norm(self.route[-1]-point)>.001:self.route.append(point)
            self.draw_route()
            if self.tool.get()=='Line' and len(self.route)==2:self.finish()
        else:self.schedule()
    def wheel(self,e):
        if not self.data:return
        before=self.geo(e)
        self.zoom=min(160,max(.22,self.zoom*(1.23 if e.num==4 or getattr(e,'delta',0)>0 else 1/1.23)))
        if not self.view.current():
            a,b,k=self.transform()
            self.dx+=e.x-a-before[0]*k;self.dy+=e.y-b+before[1]*k
        self.schedule(True)
    def trace(self,e):
        if self.route and self.tool.current() and not self.drag:self.draw_route((e.x,e.y))
    def back(self,e):
        if self.tool.current() and self.route:self.route.pop();self.draw_route()
    def draw_route(self,extra=None):
        c=self.c;c.delete('profile')
        if not self.data or not len(self.route) or self.view.current():return
        x0,y0,k=self.transform()
        pts=np.asarray(self.route)*[k,-k]+[x0,y0]
        if extra:pts=np.vstack((pts,extra))
        if len(pts)>1:
            for col,width in [('white',4),('#992061',2)]:
                c.create_line(*pts.ravel().tolist(),width=width,fill=col,tags='profile')
        for i,(x,y) in enumerate(pts if len(pts)<60 else [pts[0],pts[-1]]):
            c.create_oval(x-4,y-4,x+4,y+4,fill='#992061',outline='white',tags='profile')
    def mark(self,xy):
        for m in self.app.maps.values():
            m.c.delete('trace')
            if xy is not None and self.app.area:
                x,y,k=self.app.area;u=m.c.winfo_width()/2+(xy[0]-x)*k;v=m.c.winfo_height()/2+(y-xy[1])*k
                m.c.create_oval(u-6,v-6,u+6,v+6,outline='#f06317',width=3,tags='trace')
        self.c.delete('trace')
        if xy is not None and self.data and not self.view.current():
            x,y,k=self.transform();u=x+xy[0]*k;v=y-xy[1]*k
            self.c.create_oval(u-6,v-6,u+6,v+6,fill='#ffbc3a',outline='white',width=2,tags='trace')
    def clear(self):
        self.profile_id+=1
        if self.data:self.running=False
        self.route=[]
        self.c.delete('profile')
        self.tool.current(0)
        self.finish_button.configure(state='disabled')
        if self.viewer:self.viewer.close()
        self.hint()
    def tool_change(self,e):
        i=self.tool.current()
        self.clear()
        if not i:return
        if not self.app.projects:return
        if i==3:return self.pick_track()
        if self.running or not self.data:return self.state.set('Wait for the surface, then choose Line or Polyline.')
        if self.view.current():self.reset()
        self.tool.current(i)
        self.finish_button.configure(state='normal' if i==2 else 'disabled')
        self.hint()
    def pick_track(self):
        s=self.depth.current();p=self.app.projects[s]
        w=tk.Toplevel(self.app.root);w.title('Along-track profile');w.transient(self.app.root)
        ttk.Label(w,text='Choose an EDT',padding=9).pack(anchor='w')
        box=choose(w,[l[0]+'    '+l[1].split('/')[-1] for l in p.lines],34)
        if self.app.ins.lineinfo:
            key=self.app.ins.lineinfo[1][0]
            if key in self.app.maps[s].lookup:box.current(self.app.maps[s].lookup[key])
        def go():
            l=p.lines[box.current()]
            w.destroy();self.along(s,l)
        button(w,'Plot',go);w.grab_set()
    def along(self,s,line=None):
        if self.app.projects[s].mode!="Survey lines":return messagebox.showinfo("Profile","Use Line or Polyline on unordered points or grids.")
        if line is None:
            if not self.app.ins.lineinfo:return self.pick_track()
            line=self.app.ins.lineinfo[1]
        try:data=profiles.along(list(self.app.projects.values()),line)
        except ValueError as e:return messagebox.showwarning('Profile',str(e))
        self.clear()
        if self.view.current():self.reset()
        self.route=list(data[1]);self.draw_route()
        self.open_profile('Along track   /   '+line[1].split('/')[-1],data,data[1])
    def finish(self):
        if len(self.route)<2 or not self.data or self.running or not self.tool.current():return
        route=np.array(self.route);width=self.width;s=self.data;stop=self.stop;pid=self.profile_id
        name=f'{self.tool.get()}    /    {s.method}    /    {s.cell:g} m cells    /    ±{width:g} m corridor'
        self.tool.current(0);self.finish_button.configure(state='disabled')
        self.state.set('Extracting section and nearby measurements…');self.running=True
        def calculate():
            try:v=(name,profiles.section(s,route,width),route)
            except Exception as e:traceback.print_exc();v=str(e)
            self.app.q.put(('terrain',(stop,'profile',(pid,v))))
        threading.Thread(target=calculate,daemon=True).start()
    def open_profile(self,name,data,path):
        if self.viewer:self.viewer.close()
        self.viewer=profiles.Viewer(self,name,data,path)
        record={'track':data[4][0][0][0]} if data[4] else {'route':np.asarray(path).tolist(),'width':self.width}
        if record not in self.routes:self.routes.append(record)
    def params(self):
        return (max(100,self.c.winfo_width()),max(70,self.c.winfo_height()),self.az,self.tilt,
                self.zoom,int(self.ve.get()[1:]),self.dx,self.dy)
    def camera(self,az,tilt):
        self.view.current(1);self.set_view()
        self.az,self.tilt=az,tilt
        self.schedule()
    def copy(self):
        if not self.data:return self.start()
        from clipwin import copy_image
        w,h,a,t,zoom,ve,x,y=self.params()
        n=max(1,min(2,3200/max(w,h)))
        size=int(w*n),int(h*n)
        try:
            if self.view.current():
                img=graphics.scene(self.data,self.depth.current(),*size,a,t,zoom,ve,x*n,y*n,False,self.style)
            else:
                img=graphics.plan(self.data,self.depth.current(),*size,zoom,x*n,y*n,self.interval if self.lines.get() else 0,self.labels.get(),False,self.show_all,self.style)
            copy_image(img,self.app.root.winfo_id())
            self.app.status.set('Model copied to the clipboard.')
        except Exception as exc:messagebox.showerror('Clipboard',str(exc),parent=self.app.root)
    def pin(self,xy):
        self.pinned=xy
        self.draw_pin()
        if self.viewer:self.viewer.pin(xy)
    def draw_pin(self):
        self.c.delete('pin')
        if self.pinned is None or self.data is None:return
        x,y=self.pinned
        if self.view.current():
            d=float(self.data.at(self.depth.current(),x,y))
            if not math.isfinite(d):return
            u,v=relief.camera(self.data,*self.params())(x,y,d)
        else:
            a,b,k=self.transform();u=a+x*k;v=b-y*k
        for r,col in ((8,'white'),(6,'#dd540c')):
            self.c.create_oval(u-r,v-r,u+r,v+r,width=2,outline=col,tags='pin')
    def inspect(self,xy,show_info=False):
        from cellinfo import describe
        app=self.app;ch=self.depth.current();s=self.data
        if s is None:return
        xy=np.asarray(xy)
        ij=np.floor((xy-s.origin)/s.base).astype(int)
        if (ij<0).any() or (ij>=s.grids[ch].shape[::-1]).any():return
        lo=s.origin+ij*s.base;hi=lo+s.base
        groups={};matches=[]
        for n,p in app.projects.items():
            arr=[]
            description=describe(p,s,n,xy,arr)
            if n==ch:msg=description;matches=arr
            groups[n]=np.concatenate([a[2] for a in arr]) if arr else np.empty((0,2))
            app.maps[n].file.current(0)
        app.cell=(lo,hi,groups)
        app.area=(*((lo+hi)/2),max(80,min(app.maps[ch].c.winfo_width(),app.maps[ch].c.winfo_height()))/(s.base*1.35))
        app.hit=None
        if matches:
            _,l,idx=min(((float(np.linalg.norm(pt-xy)),l,int(index)) for l,ids,pts in matches for pt,index in zip(pts,ids)),key=lambda r:r[0])
            app.ins.line(ch,l,idx)
        else:
            app.target=tuple(xy);self.pin(app.target)
            app.ins.show(ch,1);app.ins.clear();app.ins.about.set('No eligible observations in this source cell.')
        app.redraw()
        app.status.set('Source cell     '+'     '.join(f"D{app.projects[i].s['channel']}   {len(a):,} eligible" for i,a in groups.items()))
        if show_info:messagebox.showinfo('Raster cell',msg,parent=app.root)
    def saved_profiles(self):
        if not self.routes:return messagebox.showinfo('Profiles','Draw a section or plot an EDT to add it to this project.')
        win=tk.Toplevel(self.app.root);win.title('Saved profiles');win.transient(self.app.root)
        body=ttk.Frame(win,padding=12);body.pack(fill='both',expand=True)
        names=[]
        for i,r in enumerate(self.routes):
            if 'track' in r:label='EDT    '+self.app.projects[0].lookup[r['track']][1].split('/')[-1]
            else:label=f"Section    {len(r['route'])} vertices   /   {profiles.chain(np.array(r['route']))[-1]:,.1f} m"
            names.append(f'{i+1}   {label}')
        box=choose(body,names,37);box.current(len(names)-1)
        def open_it():
            r=self.routes[box.current()]
            if 'track' in r:
                win.destroy();self.along(self.app.s,self.app.projects[self.app.s].lookup[r['track']]);return
            self.app.book.select(2)
            if not self.data or self.running:
                self.start();return messagebox.showinfo('Profiles','Wait for the model to load, then select Plot again.',parent=win)
            win.destroy();self.clear();self.reset()
            self.width=r['width'];self.route=[np.array(a) for a in r['route']]
            self.tool.current(1 if len(self.route)==2 else 2);self.draw_route();self.finish()
        button(body,'Plot',open_it)
