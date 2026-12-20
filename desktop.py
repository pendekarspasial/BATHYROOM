"""BATHYROOM 1.2.1. Tk main thread owns all widgets."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import threading,queue,csv,os,sys,webbrowser,traceback
from engine import *
import time, wizard, ingest, extras
import journal, inspection
import clean, layout, choices, terrain, cursor, edits
def fmt(x):
    if type(x)==bool:return "Yes" if x else "No"
    if x is None:return '–'
    if isinstance(x,float):return f'{x:.4f}'.rstrip('0').rstrip('.')
    if isinstance(x,int):return f'{x:,}'
    return str(x)
def bar(parent):
    f=ttk.Frame(parent);f.pack(fill='x',pady=3);return f
def button(p,t,fn):return ttk.Button(p,text=t,command=fn).pack(side='left',padx=3,pady=2)
def label(p,t):ttk.Label(p,text=t).pack(side='left',padx=5)
def combo(p,values,n=16):
    c=ttk.Combobox(p,width=n,values=values,state='readonly');c.current(0);c.pack(side='left',padx=3);return c
def title(p,t):
    tk.Label(p,text=t,anchor='w',bg='#11354a',fg='white',padx=15,pady=9,font=('Segoe UI',12,'bold')).pack(fill='x')
def table(parent,cols,widths,h):
    frame=ttk.Frame(parent);frame.pack(fill='both',expand=True,pady=4)
    tv=ttk.Treeview(frame,columns=['c'+str(i) for i in range(len(cols))],show='headings',height=h,selectmode='browse')
    for i,(col,w) in enumerate(zip(cols,widths)):
        tv.heading('c'+str(i),text=col);tv.column('c'+str(i),width=w,anchor='w' if i==0 else 'center',minwidth=w)
    scroll=ttk.Scrollbar(frame,orient='vertical',command=tv.yview)
    tv.configure(yscrollcommand=scroll.set);xs=ttk.Scrollbar(frame,orient='horizontal',command=tv.xview);tv.configure(xscrollcommand=xs.set);xs.pack(side='bottom',fill='x');scroll.pack(side='right',fill='y');tv.pack(fill='both',expand=True)
    tv.tag_configure('diff',background='#e0f2ef');tv.tag_configure('bad',foreground='#af301c')
    tv.tag_configure('stripe',background='#f6f8fa')
    tv.tag_configure('missing',foreground='#885215')
    tv.tag_configure('deleted',foreground='#a0268e',background='#fff3fc')
    tv.tag_configure('bad',foreground='#b12c26',background='#fff3f0')
    return tv
def savecsv(header,rows):
    name=filedialog.asksaveasfilename(defaultextension='.csv',filetypes=[('CSV','*.csv')])
    if name:
        try:
            with open(name,'w',encoding='utf-8-sig',newline='') as f:
                w=csv.writer(f);w.writerow(header);w.writerows(rows)
        except OSError as e:messagebox.showerror('CSV',str(e))
def makewin(root,name,w,h):
    top=tk.Toplevel(root);top.withdraw();top.title(name);top.protocol('WM_DELETE_WINDOW',top.withdraw)
    top.geometry(f'{min(w,root.winfo_screenwidth()-54)}x{min(h,root.winfo_screenheight()-105)}');return top

def btn(p,t,fn,accent=False):
    b=ttk.Button(p,text=t,command=fn,style='Go.TButton' if accent else 'TButton',width=0)
    b.pack(side='left',padx=3,pady=2);return b
def note(p,v):
    w=ttk.Label(p,textvariable=v,justify='left',padding=(7,4));w.pack(fill='x')
    def wrap(e):
        if getattr(w,'_span',0)!=e.width:
            w._span=e.width;w.configure(wraplength=max(e.width-20,150))
    w.bind('<Configure>',wrap)
    return w
def num(v):return '–' if v is None or not np.isfinite(v) else f'{v:.4f}'
import workflow as wf
NAMES=['Depth','Depth 2']
FIELDS=list(zip(wf.DEFAULT, ['Corridor ± m','Track angle °','Window per side (m)','Position gap (m)','Time gap (s)','Minimum run (m)','End margin (m)','Continuity & PTS','Recovery angle °','End extension (m)','Recover long runs','Recovery length (m)','Trim overlap','Lateral distance (m)','Minimum overlap (m)','Detect Z anomalies','Z threshold (m)']))
QC=['order','radius','minimum','angle','method']
TV=[('main','Main direction'),('order','IHO order'),('radius','Radius (m)')]
def config(p):
    return {**p.o,**p.s,'vertical':p.o['vertical'],'order':p.qo['order'],'radius':p.qo['radius']}
def report(p):
    return '\n'.join(f'{name}    {fmt(v)}' for name,v in zip(['EDT files','Failed','Model points','Crossings','Evaluated','Within limit','Above limit','Unassessed','Bias (m)','SD (m)','RMSE (m)'],[len(p.lines),len(p.errors),p.model,*summary(p.rows)]))
class Cards:
    def __init__(self,parent,labels,cols=4):
        box=ttk.Frame(parent,padding=2);box.pack(fill='x');self.values=[]
        for i,t in enumerate(labels):
            box.columnconfigure(i%cols,weight=1,uniform='cards')
            cell=tk.Frame(box,bg='white',padx=6,pady=2);cell.grid(row=i//cols,column=i%cols,padx=2,pady=2,sticky='ew')
            tk.Label(cell,bg='white',fg='#527080',text=t,font=('Segoe UI',9)).pack(anchor='w')
            value=tk.Label(cell,bg='white',fg='#143c50',text='–',font=('Segoe UI',11,'bold'));value.pack(anchor='w')
            self.values.append(value)
    def set(self,*vals):
        colors={'Above':'#b52b24','Within':'#00725e','Deleted':'#a0268e','Flag':'#835006','Z anomaly':'#b52b24','Accepted':'#00725e','Samples':'#885215','Angle':'#885215'}
        for i,label0 in enumerate(self.values):
            value=vals[i] if i<len(vals) else '–'
            label0.configure(text=value,fg=colors.get(value,'#143c50'))
from projects import Workspace
class Studio(Workspace):
    def __init__(self,root):
        self.root=root;root.title('01    BATHYROOM 1.2.1   /   Survey');root.geometry('690x345')
        root.configure(bg='white')
        root.option_add('*Font',('Segoe UI',10))
        root.option_add('*Background','white')
        st=ttk.Style();st.theme_use('clam')
        st.configure('.',font=('Segoe UI',10),background='white',foreground='#16354a',bordercolor='#d6dfe6',lightcolor='white',darkcolor='white')
        st.configure('TButton',padding=(7,4),background='white',borderwidth=1)
        st.map('TButton',background=[('active','#e9f3f6')])
        st.configure('Go.TButton',background='#006865',foreground='white',font=('Segoe UI',10,'bold'))
        st.map('Go.TButton',background=[('active','#005350')])
        st.configure('Treeview',rowheight=24,fieldbackground='white',background='white',font=('Segoe UI',10))
        st.configure('Treeview.Heading',background='#eff2f5',foreground='#33495d',font=('Segoe UI',9,'bold'),padding=(3,4))
        st.map('Treeview',background=[('selected','#135b80')],foreground=[('selected','white')])
        st.configure('TNotebook',background='#eef0f3',borderwidth=0,tabmargins=(4,4,0,0))
        st.configure('TNotebook.Tab',padding=(12,6),background='#eef0f3',foreground='#536578',font=('Segoe UI',10,'bold'))
        st.map('TNotebook.Tab',background=[('selected','white'),('active','#e3e8ed')],foreground=[('selected','#006969')])
        st.map('TCombobox',fieldbackground=[('readonly','white')],selectbackground=[('readonly','white')],selectforeground=[('readonly','#12384a')])
        st.configure('TCheckbutton',padding=2)
        st.map('TCheckbutton',background=[('active','#eff4f7')])
        self.new_source=False;self.meta={};self.archive=None;self.cell=None;self.opening=False
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.bind_all('<Control-s>',lambda e:self.save_project())
        root.bind_all('<Control-o>',lambda e:self.open())
        self.projects={};self.maps={};self.q=queue.Queue();self.busy=False;self.hit=self.area=self.target=None;self.timer=None;self.s=0
        self.status=tk.StringVar(value='Select a survey source, then continue to settings.')
        self.src=tk.StringVar();self.dest=tk.StringVar(value=str(Path.home()/'BATHYROOM_Results'))
        self.params=wf.DEFAULT.copy()
        self.bundle=None;self.cancel=threading.Event();self.clock=0;self.recovery_key=None
        menu=tk.Menu(root);root.config(menu=menu)
        for name,items in [('File',[('New project…',self.new_project),('Open project…    Ctrl+O',self.open),('Recent projects…',self.open_recent),
            ('Save project    Ctrl+S',self.save_project),('Save project as…',lambda:self.save_project(True)),('Save active depth as…',self.save),('Project properties…',self.properties),('Exit',self.close)]),
            ('Export',[]),
            ('Window',[('Tile windows',self.tile),('Editing history',self.history),('Saved profiles',lambda:self.model.saved_profiles()),('Inspector',lambda:self.ins.show(self.s,0) if self.projects else None)])]:
            if name=='Export':
                menu.add_command(label=name,command=self.export)
                continue
            sub=tk.Menu(menu,tearoff=False);menu.add_cascade(label=name,menu=sub)
            for t,fn in items:sub.add_command(label=t,command=fn)
        extras.setup(self,menu)
        self.start=ttk.Frame(root,padding=14)
        title(self.start,'BATHYROOM 1.2.1    /    New survey')
        for t,v in [('Survey input',self.src),('Output folder',self.dest)]:
            ttk.Label(self.start,text=t).pack(anchor='w',pady=(9,0))
            g=bar(self.start);ttk.Entry(g,textvariable=v).pack(side='left',fill='x',expand=True)
            if v is self.src:btn(g,'Browse…',self.pick);btn(g,'Folder',lambda:self.pick(True))
            else:btn(g,'Browse',self.outdir)
        g=bar(self.start);btn(g,'Continue →',self.next,True);btn(g,'Open project',self.open)
        self.page=ttk.Frame(root,padding=8)
        self.book=ttk.Notebook(self.page)
        f=ttk.Frame(self.book,padding=10);tv=ttk.Frame(self.book,padding=10)
        self.book.add(f,text='Settings');self.book.add(tv,text='TVU')
        self.model=terrain.Model(self)
        g=bar(f);label(g,'Seabed preset');self.palette=combo(g,list(wf.PRESETS)+['Custom'],21)
        self.palette.bind('<<ComboboxSelected>>',self.apply);self.advanced_btn=btn(g,'Advanced settings',self.advanced)
        self.help=tk.StringVar();note(f,self.help);self.apply()
        self.main=tk.StringVar(value='NS');self.order=tk.StringVar(value='1a');self.radius=tk.StringVar(value='2.0')
        for i,(t,v,opts) in enumerate([('Main direction',self.main,['NS','EW']),('IHO order',self.order,list(qc.ORDERS)),('Radius (m)',self.radius,None)]):
            ttk.Label(tv,text=t).grid(row=i,column=0,sticky='w',padx=6,pady=4)
            wd=ttk.Combobox(tv,values=opts,textvariable=v,state='readonly',width=16) if opts else ttk.Entry(tv,textvariable=v,width=18)
            if i==0:self.direction_widget=wd
            wd.grid(row=i,column=1,sticky='w')
        ttk.Label(tv,text='Pooled CI95 = 1.96 × SD / √n     |     ΔZ checked separately',foreground='#006865').grid(row=3,columnspan=2,sticky='w',pady=6)
        self.main.trace_add('write',self.dirty)
        for v in [self.order,self.radius]:v.trace_add('write',self.delay)
        g=bar(self.page);g.pack_forget();g.pack(side='bottom',fill='x');btn(g,'Input',self.input);btn(g,'Process survey',self.run,True);btn(g,'Tile',self.tile);btn(g,'Export',self.export)
        self.active=combo(g,NAMES[:1],10);self.active.bind('<<ComboboxSelected>>',lambda e:self.ins.switch(self.active.current()))
        self.active.pack_forget();self.book.pack(fill='both',expand=True)
        self.foot=note(root,self.status);self.foot.pack_forget();self.foot.pack(side='bottom',fill='x')
        self.progress=ttk.Frame(root,padding=(10,1))
        self.percent=tk.StringVar(value='0%')
        ttk.Label(self.progress,textvariable=self.percent,width=6,anchor='e').pack(side='right')
        st.configure('Survey.Horizontal.TProgressbar',background='#00777b',troughcolor='#d9e8eb')
        self.gauge=ttk.Progressbar(self.progress,style='Survey.Horizontal.TProgressbar',maximum=100,mode='determinate')
        self.eta=tk.StringVar()
        ttk.Label(self.progress,textvariable=self.eta).pack(side='right',padx=4)
        ttk.Button(self.progress,text='Cancel',command=self.cancel.set,width=7).pack(side='right')
        self.gauge.pack(side='left',fill='x',expand=True)
        self.ins=Inspector(self);self.group=layout.Group(self);self.input();root.after(12,self.poll)
    def new_project(self):
        if self.busy:return
        self.input()
        self.bundle=None;self.new_source=True;self.src.set('')
        self.status.set('Select a survey. Processing creates a fresh project.')
    def input(self):
        if self.busy:return
        self.page.pack_forget();self.start.pack(fill='both',expand=True);self.root.geometry('690x345')
        for m in self.maps.values():m.win.withdraw()
        self.ins.win.withdraw()
        self.status.set('EDT / ZIP / folder, XYZ, CSV, TXT, Excel, SHP, GeoPackage, LAS / LAZ or GeoTIFF.')
        if self.projects: self.status.set('To return to the current maps, choose Window > Tile windows.')
    def outdir(self):
        d=filedialog.askdirectory()
        if d:self.dest.set(d)
    def pick(self,folder=False):
        d=filedialog.askdirectory() if folder else filedialog.askopenfilename(filetypes=[('Survey files','*.zip *.edt *.EDT *.ZIP *.csv *.txt *.xyz *.tsv *.dat *.xlsx *.shp *.gpkg *.tif *.tiff *.las *.laz')])
        if d:self.src.set(d)
    def next(self):
        if not self.src.get() or not Path(self.src.get()).exists() or not self.dest.get():return messagebox.showwarning('Input','Select an existing source and output folder.')
        try:Path(self.dest.get()).mkdir(exist_ok=True,parents=True)
        except OSError as e:return messagebox.showerror('Output',str(e))
        self.bundle=None
        path=Path(self.src.get())
        if path.is_dir() and not any(f.suffix.lower()=='.edt' for f in path.rglob('*')):return wizard.launch(self,path)
        if not path.is_dir() and path.suffix.lower() not in ('.zip','.edt'):return wizard.launch(self,path)
        def ready(t):
            if messagebox.askyesno('EDT validation',t,parent=self.root):self.ready()
        self.launch(lambda:('callback',ready,wizard.edt_check(path,self.meter)))
    def mode_ui(self,mode):
        edt=mode=='EDT'
        self.book.tab(1,state='normal' if mode in ('EDT','Survey lines') else 'disabled')
        self.direction_widget.configure(state='readonly' if edt else 'disabled')
        self.palette.configure(state='readonly' if edt else 'disabled')
        self.advanced_btn.configure(state='normal' if mode in ('EDT','Survey lines') else 'disabled')
        if not edt:
            self.help.set({'Survey lines':'Confirmed roles and gap settings are fixed at import. Advanced settings control vertical spike detection. Use TVU to set order and radius.','Scattered points':'Unordered observations. Use Tools for spatial checks and raster settings. No track or crossing calculations.','Existing raster':'Read-only grid. The Model tab uses the working raster and preserves NoData. Source-line settings do not apply.'}[mode])
        else:self.apply()
    def ready(self):
        self.mode_ui(self.bundle['options']['mode'] if self.bundle else 'EDT')
        self.start.pack_forget();self.page.pack(fill='both',expand=True);self.book.select(0)
        for m in self.maps.values():m.win.withdraw()
        self.status.set('Check Settings and TVU, then select Process survey.')
    def dirty(self,*_):
        if self.projects:self.status.set('Pending changes. Process the survey to update tracks.')
    def apply(self,*_):
        name=self.palette.get()
        if name in wf.PRESETS:self.params=wf.preset(name);self.help.set(wf.PRESETS[name][0]+'  Use as a starting point.')
        else:self.help.set('Custom parameters. Open Advanced settings to edit.')
        self.dirty()
    def advanced(self):
        win=tk.Toplevel(self.root);win.title('Advanced settings');vals={}
        f=ttk.Frame(win,padding=12);f.pack()
        fields=FIELDS[-2:] if self.bundle or (not self.src.get() and self.projects and self.projects[0].s.get('input_options')) else FIELDS
        for i,(k,t) in enumerate(fields):
            r=i%9;c=2*(i//9);v=self.params[k];b=type(v)==bool
            var=vals[k]=tk.BooleanVar(value=v) if b else tk.StringVar(value=str(v))
            ttk.Label(f,text=t).grid(row=r,column=c,sticky='w',padx=8,pady=5)
            wd=ttk.Checkbutton(f,variable=var) if b else ttk.Entry(f,width=8,textvariable=var)
            wd.grid(row=r,column=c+1,sticky='w')
        def commit():
            try:
                out=self.params.copy()
                for k,t in fields:
                    v=vals[k].get()
                    if type(v)!=bool:
                        v=float(v.replace(',','.'))
                        if not math.isfinite(v) or v<=0 or (k in ('angle','bend') and v>=90):raise ValueError()
                    out[k]=v
            except ValueError:return messagebox.showwarning('Invalid parameter','Check '+t,parent=win)
            if out!=self.params:self.params=out;self.palette.current(len(wf.PRESETS));self.apply()
            win.destroy()
        g=bar(win);btn(g,'Apply',commit,True);btn(g,'Cancel',win.destroy);win.transient(self.root);win.grab_set()
    def radius_m(self):
        try:r=float(str(self.radius.get()).replace(',','.'))
        except ValueError:r=0
        if not .1<=r<=10:raise ValueError('Use a radius between 0.1 and 10 m.')
        return r
    def delay(self,*args):
        if self.timer:self.root.after_cancel(self.timer)
        self.timer=self.root.after(300,self.recalc)
    def recalc(self):
        self.timer=None
        if not self.projects:return
        try:r=self.radius_m()
        except ValueError as e:self.status.set(str(e));return
        if all(p.qo['radius']==r and p.qo['order']==self.order.get() and p.qo['method']=='mean' and p.qo['angle']==45 and p.qo['minimum']==2 for p in self.projects.values()):return
        for p in self.projects.values():
            p.qo=dict(qc.defaults(),order=self.order.get(),radius=r)
            journal.recalc(p)
        self.ins.fill();self.redraw()
    def run(self):
        try:
            if not self.src.get() or not Path(self.src.get()).exists():raise ValueError('Choose the original survey input first.')
            args=(Path(self.src.get()),Path(self.dest.get()),self.params.copy(),self.main.get(),self.order.get(),self.radius_m())
        except ValueError as e:return messagebox.showwarning('Input',str(e))
        if not self.leave():return
        self.opening=False
        if self.bundle is not None and self.bundle['path']==args[0]:
            return self.launch(lambda:ingest.process(self.bundle,*args[1:],self.meter))
        if not args[0].is_dir() and args[0].suffix.lower() not in ('.zip','.edt'):return self.input()
        self.launch(lambda:wf.process(*args,notify=lambda t:None,meter=self.meter))
    def install(self,projects):
        if getattr(self,'measure',None):self.measure.close()
        self.projects=dict(enumerate(projects));p=projects[0]
        NAMES[:]=['Depth 1','Depth 2'] if len(projects)==2 else ['Depth','Depth 2']
        self.s=self.ins.s=0;self.area=self.hit=self.target=None
        self.active.configure(values=NAMES[:len(projects)]);self.active.current(0);self.active.pack(side='left',padx=5)
        self.params={k:config(p)[k] for k in wf.DEFAULT}
        if 'terrain_guard' in p.o:self.params['terrain_guard']=p.o['terrain_guard']
        self.palette.current(next((i for i,k in enumerate(wf.PRESETS) if wf.preset(k)==self.params),len(wf.PRESETS)));self.apply()
        self.main.set(p.s['main']);self.order.set(p.qo['order']);self.radius.set(p.qo['radius'])
        for s,m in self.maps.items():
            if s not in self.projects:
                if m.pending:self.root.after_cancel(m.pending)
                m.win.destroy()
        self.maps={s:m for s,m in self.maps.items() if s in self.projects}
        for s,project in self.projects.items():
            if s not in self.maps:self.maps[s]=Map(self,s)
            self.maps[s].attach(project)
        if self.opening:self.bundle=None
        self.mode_ui(p.mode if p.s.get('input_options') else 'EDT')
        st=self.restore_state(p)
        self.recovery_key=None
        self.ins.filters=None;self.ins.clear();self.ins.book.select(0 if p.mode=='Survey lines' else 1);self.ins.flt.current(0)
        if self.ins.find.get():self.ins.find.set('')
        else:self.ins.fill()
        self.tile()
        if st.get('active') in self.projects:self.ins.switch(st['active'])
        if st.get('area'):
            self.area=tuple(st['area']);self.redraw()
        else:self.root.after(180,lambda:self.maps[0].fit() if self.projects.get(0) is p and not self.area else None)
        self.status.set(f'{len(p.lines)} groups    |    {len(p.errors)} failed    |    '+ ' / '.join(f"D{v.s['channel']}     {v.model:,} model points" for v in projects))
    def redraw(self):
        for s in self.projects:self.maps[s].request()
    def tile(self):
        if not self.projects:return
        self.new_source=False
        self.start.pack_forget();self.page.pack(fill='both',expand=True)
        self.group.tile()
    def meter(self,n,t):
        if self.cancel.is_set():raise InterruptedError('Operation cancelled. The original survey is unchanged.')
        if time.monotonic()-getattr(self,'lastmeter',0)<.04 and n<95:return
        self.lastmeter=time.monotonic();self.q.put(('progress',(int(n),t)))
    def update_meter(self,n):
        self.gauge.configure(value=n)
        self.percent.set(f'{n}%')
    def launch(self,fn):
        if self.busy:return self.status.set('Please wait until processing finishes.')
        self.cancel.clear();self.clock=time.monotonic();self.eta.set('')
        self.busy=True;self.status.set('Processing…')
        self.progress.pack(side='bottom',fill='x',after=self.foot)
        self.update_meter(0)
        def work():
            try:self.q.put(('done',fn()))
            except Exception as e:traceback.print_exc();self.q.put(('error',str(e)))
        threading.Thread(target=work).start()
    def poll(self):
        try:
            while not self.q.empty():
                k,v=self.q.get()
                if k=='recoverwin':v.deiconify();v.grab_set();continue
                if k=='terrain':self.model.receive(*v);continue
                if k=='image':
                    if self.maps.get(v[0].s) is v[0]:v[0].paint(*v[1:])
                    continue
                if k=='progress':
                    elapsed=time.monotonic()-self.clock
                    self.eta.set(f'{elapsed:.0f}s elapsed    ~{elapsed*(100-v[0])/max(v[0],1):.0f}s left' if v[0]>2 else '')
                    self.update_meter(v[0]);self.status.set(v[1]);continue
                if k=='msg':self.status.set(v);continue
                self.busy=False
                if k=='error':self.opening=False;self.progress.pack_forget();messagebox.showerror('BATHYROOM',v);self.status.set('Processing failed');continue
                if isinstance(v,tuple) and v[0]=='callback':
                    self.progress.pack_forget();v[1](v[2]);continue
                if isinstance(v,list):self.install(v)
                elif isinstance(v,tuple) and v[0]=='saved':self.accepted(*v[1:])
                else:self.status.set(str(v))
                self.update_meter(100)
                self.root.after(2200,lambda:None if self.busy else self.progress.pack_forget())
        finally:self.root.after(10,self.poll)
    def save(self):
        if self.busy:return
        self.recalc()
        p=self.projects.get(self.s)
        if not p:return
        dst=filedialog.asksaveasfilename(defaultextension='.sbes',filetypes=[('SBES','*.sbes')])
        if not dst:return
        if any(Path(dst).resolve()==a.path.resolve() for a in self.projects.values()):return messagebox.showinfo('Save','Choose a new filename to preserve the open project.')
        if Path(dst).with_suffix('.sbes.edits.json').exists():return messagebox.showinfo('Save','Choose a new name without an existing edit log.')
        manual=edits.snapshot(p)
        opt={**p.o,**p.qo}
        def write():
            with zipfile.ZipFile(p.path) as z,zipfile.ZipFile(dst,'w') as out:
                for i in z.infolist():
                    if i.filename!='manual.json':out.writestr(i,json.dumps(opt).encode() if i.filename=='options.json' else z.read(i))
                out.writestr('manual.json',manual)
            return dst
        self.launch(write)
    def export(self):
        try:self.radius_m()
        except ValueError as e:return messagebox.showerror('Export',str(e))
        choices.show(self)

def ident(p,r):return (p.lookup[r[1]][1],p.lookup[r[2]][1],*key(r)[2:])
class Map(cursor.Interaction):
    def __init__(self,a,s):
        self.a=a;self.s=s;self.win=makewin(a.root,f'0{s+2}    Map   /   '+NAMES[s],1030,730)
        self.state=tk.StringVar();self.pending=None;self.running=False;self.ver=0;self.drag=None;self.shift=[0,0]
        g=bar(self.win);btn(g,'Fit',self.reset);btn(g,'+',lambda:self.zoom(.7));btn(g,'−',lambda:self.zoom(1/.7))
        btn(g,'TVU',lambda:a.ins.show(s,0),True);btn(g,'Data',lambda:a.ins.show(s,1))
        self.file=combo(g,['All tracks'],13);self.file.bind('<<ComboboxSelected>>',lambda e:self.fit())

        btn(g,'Tile',a.tile)
        self.tools(g)
        self.on=[];g=bar(self.win)
        for i,t in enumerate(LAYERS):
            if not i:self.checks=[]
            v=tk.BooleanVar(value=i in (0,1,4,6));self.on.append(v)
            widget=tk.Checkbutton(g,text=t if i!=9 else 'Hide deleted',variable=v,onvalue=int(i!=9),offvalue=int(i==9),command=self.request,fg=COLORS[i],bg='white',activebackground='#eff4f7',font=('Segoe UI',9),borderwidth=0,padx=0,pady=0)
            self.checks.append(widget)
        def arrange(e):
            width=0;row=col=0
            for check in self.checks:
                n=check.winfo_reqwidth()+3
                if width and width+n>e.width:row+=1;col=width=0
                check.place_forget()
                check.place(x=width,y=row*check.winfo_reqheight())
                width+=n;col+=1
            g.configure(height=(row+1)*check.winfo_reqheight())
        g.bind('<Configure>',arrange)
        ttk.Label(self.win,textvariable=self.state,font=('Segoe UI',9),padding=(5,1)).pack(fill='x')
        c=self.c=tk.Canvas(self.win,bg='white',highlightthickness=0,cursor='crosshair');c.pack(fill='both',expand=True)
        c.bind('<Configure>',lambda e:self.request());c.bind('<Map>',lambda e:self.request())
        self.init_icons()
        c.bind('<Button-1>',self.press)
        c.bind('<Motion>',self.motion);c.bind('<Leave>',self.clear_hover)
        self.win.bind('<Escape>',self.escape)
        self.win.bind('<Control-z>',lambda e:self.apply_edit('Undo'))
        self.win.bind('<Control-y>',lambda e:self.apply_edit('Redo'))
        c.bind('<B1-Motion>',self.move);c.bind('<ButtonRelease-1>',self.release)
        c.bind('<MouseWheel>',lambda e:self.zoom(.78 if e.delta>0 else 1/.78,e))
        for b,m in [(4,.78),(5,1/.78)]:c.bind(f'<Button-{b}>',lambda e,m=m:self.zoom(m,e))
    def attach(self,p):
        self.win.title(f'0{self.s+2}    Map   /   '+NAMES[self.s])
        self.drag=None;self.shift=[0,0];self.p=p;self.lookup={l[0]:i for i,l in enumerate(p.lines)}
        self.poly=False;self.vertices=[];self.set_icon(0)
        self.mode.current(0);self.target.configure(state='readonly');self.target.current(0);self.box=None
        self.total.set(f'{sum(map(len,p.excluded.values())):,} deleted')
        self.reindex(p)
        self.pending_cross=None
        self.setup_file(p)
    def reindex(self,p):
        self.marker_ids=np.array([[self.lookup[r[1]],self.lookup[r[2]]] for r in p.rows],dtype=int).reshape(-1,2)
        self.marker_xy=np.array([r[3:5] for r in p.rows],dtype=float).reshape(-1,2)
        self.idx={ident(p,r):r for r in p.rows}
    def setup_file(self,p):
        self.file.configure(values=['All tracks']+[l[0]+'  '+l[1].split('/')[-1] for l in p.lines]);self.file.current(0)
        for j in (1,2,4,5,6,7,8,9):
            self.checks[j].configure(state='disabled' if p.s.get('grid') or (p.mode!='Survey lines' and j in (1,7,8)) else 'normal')
        self.checks[0].configure(text='Main' if p.mode=='Survey lines' else 'Cells' if p.s.get('grid') else 'Points')
        self.c.delete('all');self.request()
    def only(self):return self.file.current()-1 if self.file.current()>0 else None
    def reset(self):
        for s in self.a.projects:self.a.maps[s].file.current(0)
        self.a.cell=self.a.target=self.a.hit=None;self.a.model.pin(None);self.fit()
    def fit(self):
        i=self.only();x,y,X,Y=self.p.extent
        if i!=None:
            l=self.p.lines[i];xy=l[7]
            if len(xy):x,y=xy.min(0);X,Y=xy.max(0)
            self.a.ins.line(self.s,l,0,True)
        self.a.area=((x+X)/2,(y+Y)/2,.89*min(self.c.winfo_width()/max(10,X-x),self.c.winfo_height()/max(10,Y-y)))
        self.a.redraw()
    def zoom(self,m,e=None):
        if not self.a.area:return
        x,y,k=self.a.area;n=min(800,max(.002,k/m))
        if e:x+=(e.x-self.c.winfo_width()/2)*(1/k-1/n);y-=(e.y-self.c.winfo_height()/2)*(1/k-1/n)
        self.a.area=x,y,n;self.a.redraw()
    def move(self,e):
        if not self.drag or not self.a.area:return
        u,v,i,j=self.drag;dx=e.x-i;dy=e.y-j
        if self.box:
            self.c.delete('rubber')
            self.c.create_rectangle(u,v,e.x,e.y,outline='#a0268e',width=2,dash=(4,2),tags='rubber')
            return
        if not self.moved and abs(e.x-u)+abs(e.y-v)<4:return
        self.moved=True
        self.drag=u,v,e.x,e.y
        x,y,k=self.a.area;self.a.area=x-dx/k,y+dy/k,k
        for s in self.a.projects:
            view=self.a.maps[s];view.c.move('world',dx,dy);view.draw_polygon();view.ver+=1
            view.shift[0]+=dx;view.shift[1]+=dy
            if max(map(abs,view.shift))>90:
                if not view.running and not view.pending:view.request()
    def request(self):
        self.clear_hover()
        self.ver+=1
        if self.pending:self.a.root.after_cancel(self.pending)
        self.pending=self.a.root.after(10,self.draw)
    def draw(self):
        self.pending=None
        if self.running or not self.a.area or not self.win.winfo_ismapped() or self.s not in self.a.projects:return
        w,h=self.c.winfo_width(),self.c.winfo_height();x,y,k=self.a.area;pad=210
        on=self.current_on();p=self.p;only=self.only();ver=self.ver;self.running=True
        ids=self.marker_ids;xy=self.marker_xy;rows=p.rows
        def work():
            try:
                markers=None
                if on[8] and len(rows):
                    colors={'IN':(17,71,98),'CHECK':(238,56,35)}
                    markers=(xy,np.array([colors.get(r[-1],(232,153,6)) for r in rows],dtype='u1'),ids)
                img=p.raster(x,y,w+2*pad,h+2*pad,k,on,only,markers)
            except Exception as e:img=str(e)
            self.a.q.put(('image',(self,ver,img,x,y,k,w,h,on,only,pad)))
        threading.Thread(target=work,daemon=True).start()
    def paint(self,ver,img,x,y,k,w,h,on,only,pad):
        self.running=False
        if ver!=self.ver and self.a.area and self.a.area[2]==k and any(m.drag for m in self.a.maps.values()):
            X,Y,_=self.a.area
            offx,offy=(x-X)*k,(Y-y)*k
            if abs(offx)<pad and abs(offy)<pad:
                ver=self.ver
        else:offx=offy=0
        if ver!=self.ver:
            if not any(m.drag for m in self.a.maps.values()):self.request()
            return
        if isinstance(img,str):self.state.set(img);return
        c=self.c;p=self.p
        def pos(a,b):return w/2+(a-x)*k,h/2+(y-b)*k
        photo=tk.PhotoImage(data=img,format='PPM');c.delete('all');c.photo=photo;c.create_image(-pad,-pad,image=c.photo,anchor='nw',tags='world')
        if on[7]:
            for j,l in enumerate(p.lines):
                if only in (None,j) and len(l[6])>1:c.create_line(*[t for a,b in l[6] for t in pos(a,b)],fill=COLORS[7],dash=(4,4),tags='world')
        self.shift=[offx,offy]
        r=self.idx.get(self.a.hit)
        if r and on[8]:
            r=p.rows[r[0]-1];u,v=pos(*r[3:5]);d=journal.radius(p,r)*k
            c.create_oval(u-d,v-d,u+d,v+d,dash=(6,3),outline='#636a7e',width=2,tags='world')
            for role,id,row,off,z,ch,X,Y,why in samples_for(p,r):
                i,j=pos(X,Y);color=COLORS[int(role=='Cross')] if r[10]!=None else '#909da6'
                fn=c.create_oval if role=='Main' else c.create_rectangle
                fn(i-5,j-5,i+5,j+5,fill=color,outline='#152d40',tags='world')
                if k>36:c.create_text(i+9,j-8,anchor='w',text=f'{row} · {z:.2f}',fill=color,tags='world')
        if self.a.target and self.a.hit is None and (not self.a.ins.lineinfo or self.a.ins.lineinfo[1][13][self.a.ins.lineinfo[2]]!=9 or on[9]):
            u,v=pos(*self.a.target);c.create_oval(u-8,v-8,u+8,v+8,outline='#f27820',width=2,tags='world')
        if self.a.cell:
            lo,hi,groups=self.a.cell
            c.create_rectangle(*pos(*lo),*pos(*hi),outline='#f18e21',width=2,tags='world')
            if self.s in groups:
                pts=groups[self.s]
                for px,py in pts[::max(1,(len(pts)+2999)//3000)]:
                    xx,yy=pos(px,py)
                    c.create_oval(xx-3,yy-3,xx+3,yy+3,outline='#bb5304',fill='#ffce4d',tags='world')
        if offx or offy:c.move('world',offx,offy)
        length=10**math.floor(math.log10(max(.001,w*.23/k)))
        if length*5*k<w*.23:length*=5
        elif length*2*k<w*.23:length*=2
        c.create_line(14,h-13,14+length*k,h-13,width=3);c.create_text(14,h-25,text=f'{length:g} m',anchor='w')
        self.draw_polygon()
        import measurement
        measurement.redraw(self)
        self.state.set(f"{p.view}   /   {NAMES[self.s]}     |     {len(p.rows):,} crossings     |     {w/k:.1f} m wide    ↑ N"+(f"     |     #{r[0]}   CI95 {num(journal.stat(p,r)[4])} m    TVU max {num(r[11])} m" if r else ''))

class Inspector:
    def __init__(self,a):
        self.a=a;self.win=makewin(a.root,'04    Data inspector',1100,720)
        self.s=0;self.lineinfo=None;self.msg=tk.StringVar();self.about=tk.StringVar();self.find=tk.StringVar()
        g=bar(self.win);self.side=combo(g,NAMES[:1],8);self.side.bind('<<ComboboxSelected>>',lambda e:self.switch(self.side.current()))
        self.flt=combo(g,['All','Above limit','Unassessed','Disagreement','Unique to depth'],14)
        self.flt.bind('<<ComboboxSelected>>',lambda e:self.fill())
        label(g,'Find');ttk.Entry(g,textvariable=self.find,width=10).pack(side='left')
        self.find.trace_add('write',lambda *a:self.fill() if self.a.projects else None);btn(g,'Export TVU',self.csv)
        more=ttk.Menubutton(g,text='Tabs ▾');more.pack(side='left',padx=3)
        self.book=ttk.Notebook(self.win);self.book.pack(fill='both',expand=True)
        tabs=[]
        for t in ['Crossings & TVU','Soundings','Samples','Summary','History','Tracks','Field Notes','Temporal','References']:
            f=ttk.Frame(self.book);tabs.append(f);self.book.add(f,text=t)
        self.kpi=Cards(tabs[0],['Crossings','Within limit','Above limit','Unassessed','IHO order','Radius (m)','Bias (m)','RMSE (m)'])
        inspection.setup(self,tabs,table,bar,btn,more)
        more.configure(menu=self.tabs_menu)
        self.grid=table(tabs[0],['ID','CI95 m','TVU max m','CI status',*journal.cols[:6],'ΔZ m','ΔZ check','Warning','Source','Review','Notes','Main shift','Cross shift','Z main','Z cross','nM','nC','Main','Cross','E','N','Angle'],[50,83,101,90,81,105,119,83,105,119,83,90,125,100,112,240,110,110,74,74,42,42,86,86,90,98,65],7)
        self.grid.bind('<<TreeviewSelect>>',self.select)
        self.grid.bind('<Double-1>',lambda e:self.select(e,True))
        ttk.Label(tabs[1],textvariable=self.about,anchor='w',padding=(6,2),foreground='#155465').pack(fill='x')
        g=bar(tabs[1]);btn(g,'Export track',self.export);btn(g,'Details',self.details);btn(g,'Profile',lambda:self.a.model.along(self.s));btn(g,'Locate',self.focus);btn(g,'Previous',lambda:self.page(-1));btn(g,'Next',lambda:self.page(1))
        self.edt=table(tabs[1],['Row','Day','Date','Time','Z m','D1 m','D2 m','Status','E','N','Angle','Plan offset'],[66,58,99,121,70,70,70,124,98,110,68,88],7)
        self.edt.bind('<<TreeviewSelect>>',self.edtselect)
        self.samplecards=Cards(tabs[2],['Crossing','Main m  (n)','Cross m  (n)','Status','ΔZ (m)','TVU max (m)','Order','Radius (m)'])
        self.review=ttk.Button(tabs[2],text='Mark reviewed',command=self.toggle_review)
        self.sample=table(tabs[2],['Track','Row','Day','Date','Time','Z (m)','Source','To crossing ± m','Status','Track name','E','N'],[67,60,57,100,121,72,65,122,94,145,90,100],7)
        self.sample.bind('<Double-1>',self.samplego)
        g=bar(tabs[4])
        btn(g,'Undo',lambda:a.maps[self.s].apply_edit('Undo'))
        btn(g,'Redo',lambda:a.maps[self.s].apply_edit('Redo'))
        btn(g,'Restore original',a.restore_all)
        self.history_count=tk.StringVar()
        ttk.Label(g,textvariable=self.history_count).pack(side='left',padx=6)
        self.log=table(tabs[4],['Edit day','Edit date','Edit time','Action','Change','Tracks','Deleted now','Vertices'],[81,104,115,210,80,60,110,80],7)
        self.stats=table(tabs[3],['Parameter','Depth 1','Depth 2'],[205,138,138],9)
        self.clear()
    def clear(self):
        self.lineinfo=None;self.edt.delete(*self.edt.get_children());self.about.set('Click a sounding on the map or select a track.')
    def sync_depth(self,s):
        self.a.s=s
        self.a.active.current(s)
        self.side.current(s)
        self.a.model.depth.current(s)
        self.a.model.schedule()
    def switch(self,s):
        if s not in self.a.projects:return
        self.sync_depth(s)
        if s==self.s:return
        old=self.lineinfo
        tab=self.book.index('current')
        self.s=s
        self.clear()
        self.fill()
        p=self.a.projects[s]
        if self.a.hit is not None:
            match=self.a.maps[s].idx.get(self.a.hit)
            if match:
                iid=str(match[0])
                if self.grid.exists(iid):
                    self.grid.selection_set(iid)
                    self.grid.see(iid)
            else:
                self.samplecards.set('No match')
        elif tab==1 and old:
            prev,line,i=old
            row=detail(prev,line)['row'][i]
            other=p.lookup.get(line[0])
            if other is not None and other[1]==line[1]:
                rows=detail(p,other)['row']
                j=int(np.searchsorted(rows,row))
                if j<len(rows) and rows[j]==row:
                    self.line(s,other,j,False)
                    return
            self.about.set('This row is unavailable at the selected depth.')
    def show(self,s,index):
        if self.s!=s:self.s=s;self.clear();self.fill()
        self.sync_depth(s);self.book.select(index);self.win.deiconify();self.win.lift()
    def fill(self):
        a=self.a
        if not a.projects:return
        if self.s not in a.projects:self.s=0
        self.side.configure(values=NAMES[:len(a.projects)]);self.side.current(self.s)
        self.flt.configure(values=['All','Above limit','Unassessed','Disagreement']+(['Unique to depth'] if len(a.projects)==2 else []))
        p=a.projects[self.s];word=self.find.get().strip().lower();f=self.flt.current();self.filtered=[]
        self.review.pack_forget()
        self.grid.delete(*self.grid.get_children());self.sample.delete(*self.sample.get_children());self.samplecards.set('Select a row')
        other=a.projects.get(1-self.s)
        for r in p.rows:
            if f==1 and r[-1]!='CHECK' or f==2 and r[10]!=None or f==4 and (not other or ident(p,r) in a.maps[1-self.s].idx):continue
            if word and word not in (' '.join([str(r[0]),*r[1:3],*ident(p,r)[:2]])).lower():continue
            if self.filters and not inspection.linefilter(self,journal.times(p,r),p):continue
            ext=journal.extra(p,r)
            if f==3 and not ext[12]:continue
            self.filtered.append(r)
            self.grid.insert('','end',iid=str(r[0]),values=[r[0],num(ext[10]),num(r[11]),STATES[r[-1]],*ext[:6],num(r[10]),*ext[11:18],num(r[8]),num(r[9]),*r[6:8],*r[1:3],round(r[3],2),round(r[4],2),round(r[5],1)],tags=('diff',) if ext[12] else ('bad',) if r[-1]=='CHECK' else ('missing',) if r[10] is None else ('stripe',) if len(self.filtered)%2==0 else ())
        n,j,i,b,u,d,sd,rm=summary(p.rows)
        self.kpi.set(f'{len(self.filtered)} / {n}',i,b,u,p.qo['order'],fmt(p.qo['radius']),num(d),num(rm))
        self.stats.heading('c1',text=NAMES[0]);self.stats.configure(displaycolumns=['c0','c1','c2'] if len(a.projects)==2 else ['c0','c1'])
        self.stats.delete(*self.stats.get_children())
        def metrics(p):
            return [p.s['channel'],p.s['filled'],p.s['vertical'],sum(map(len,p.excluded.values())),p.model,*summary(p.rows),*[config(p)[k] for k,t in FIELDS+TV]]
        vals=[metrics(v) for v in a.projects.values()]
        for j,t in enumerate(['Primary channel','Fallback rows','Z anomalies (initial)','Manually deleted','Model points','Crossing','Evaluated','Within limit','Above limit','Unassessed','Bias','SD','RMSE']+[t for k,t in FIELDS+TV]):
            v=[fmt(m[j]) for m in vals];self.stats.insert('','end',values=[t,*v],tags=('diff',) if len(set(v))>1 else ())
        inspection.fill(self,p)
        self.pts=[]
        if a.hit in a.maps[self.s].idx:self.choose(self.s,p.rows[a.maps[self.s].idx[a.hit][0]-1],False,False)
        elif a.hit is not None:self.samplecards.set('No match')
        self.history_fill()
    def history_fill(self):
        if not self.a.projects:return
        p=self.a.projects[self.s]
        self.log.delete(*self.log.get_children())
        self.history_count.set(f"{sum(map(len,p.excluded.values())):,} deleted   /   {len(p.history)} actions")
        for n,h in enumerate(reversed(p.history)):
            self.log.insert('','end',values=[journal.dayname(h['time'][:10]),h['time'][:10],h['time'][11:],h['action'],f"{h['delta']:+,}",h['tracks'],h['total'],len(h.get('polygon') or [])],tags=('stripe',) if n%2 else ())
    def csv(self):
        p=self.a.projects[self.s];savecsv(HEADER+journal.cols+QC,([*r,*journal.extra(p,r),*[journal.radius(p,r) if k=='radius' else p.qo[k] for k in QC]] for r in self.filtered))
    def select(self,e,openit=False):
        ids=self.grid.selection()
        if ids:
            p=self.a.projects[self.s]
            r=p.rows[int(ids[0])-1]
            if openit or ident(p,r)!=self.a.hit:self.choose(self.s,r,openit)
    def choose(self,s,r,openit=True,zoom=True):
        a=self.a;p=a.projects[s]
        if openit:self.show(s,2)
        if zoom and not a.maps[s].win.winfo_ismapped():a.maps[s].win.deiconify()
        a.hit=ident(p,r);a.target=r[3:5]
        a.cell=None;a.model.pin(a.target)
        if zoom:
            size=min(min(a.maps[j].c.winfo_height(),a.maps[j].c.winfo_width()) for j in a.projects if a.maps[j].win.winfo_ismapped()) if any(a.maps[j].win.winfo_ismapped() for j in a.projects) else 400
            a.area=(*a.target,max(80,size)/(max(p0.qo['radius'] for p0 in a.projects.values())*2.8))
            for j in a.projects:a.maps[j].file.current(0);a.maps[j].on[8].set(True)
        a.redraw()
        self.pts=list(samples_for(p,r));self.sample.delete(*self.sample.get_children())
        for i,(role,id,row,off,z,ch,x,y,state) in enumerate(self.pts):
            self.sample.insert('','end',iid=str(i),values=[role,row,*journal.rowtime(p,id,row),num(z),'D'+str(ch),num(off),state,p.lookup[id][1].split('/')[-1],round(x,2),round(y,2)],tags=('bad',) if state=='Z anomaly' else ('stripe',) if i%2 else ())
        self.review.pack_forget()
        self.note.config(text=f'CI95 {num(journal.stat(p,r)[4])} m   {journal.state(p,r)[0]}   '+ ' / '.join(' '.join(v[2:]) for t in journal.times(p,r) for v in journal.notes(p,t)))

        self.samplecards.set('#'+str(r[0]),f'{num(r[8])} ({r[6]})',f'{num(r[9])} ({r[7]})',STATES[r[-1]],num(r[10]),num(r[11]),p.qo['order'],fmt(journal.radius(p,r)))
    def toggle_review(self):
        if self.a.busy:return
        p=self.a.projects[self.s];r=self.a.maps[self.s].idx.get(self.a.hit)
        if not r:return
        r=p.rows[r[0]-1]
        if r[-1]!='CHECK':return
        try:edits.toggle_review(p,r)
        except OSError as e:return messagebox.showerror('Review',str(e))
        self.choose(self.s,r,False,False)
    def samplego(self,e):
        if self.sample.selection():
            role,id,row,*_=self.pts[int(self.sample.selection()[0])];p=self.a.projects[self.s];l=p.lookup[id]
            self.line(self.s,l,int(np.searchsorted(detail(p,l)['row'],row)))
    def line(self,s,l,i,popup=True):
        if popup:self.show(s,1)
        elif s!=self.s:self.s=s;self.sync_depth(s);self.fill()
        p=self.a.projects[s];d=detail(p,l);self.lineinfo=(p,l,i)
        self.edt.delete(*self.edt.get_children())
        lo=max(0,i-200);hi=min(len(d['row']),i+201)
        for j in range(lo,hi):
            row=d['row'][j]
            self.edt.insert('','end',iid=str(j),values=[row,*journal.stamp(p,l[0],j),num(d['z'][j]),num(d['d1'][j]),num(d['d2'][j]),reason(l,j),*np.round(d['xy'][j],2),fmt(d['angle'][j]) if np.isfinite(d['angle'][j]) else '—',num(d['dist'][j])],tags=('deleted',) if l[13][j]==9 else ('bad',) if l[9][j]&128 else ('stripe',) if j%2 else ())
        if len(d['row']):self.edt.selection_set(str(i));self.edt.see(str(i));self.edtselect(None)
    def edtselect(self,e):
        if self.lineinfo and self.edt.selection():
            p,l,_=self.lineinfo;i=int(self.edt.selection()[0]);self.lineinfo=p,l,i
            d=detail(p,l);ch=p.s['channel'];fill=bool(l[9][i]&8)
            source='–' if not np.isfinite(d['z'][i]) else (f'D{3-ch} fallback' if fill else f'D{ch}')
            self.about.set(f"{l[1].split('/')[-1]}     {l[2]}      Row {d['row'][i]}      {source}      {reason(l,i)}")
            self.a.target=tuple(l[7][i]);self.a.hit=None
            if self.a.cell and not (np.all(l[7][i]>=self.a.cell[0]-.01) and np.all(l[7][i]<=self.a.cell[1]+.01)):self.a.cell=None
            self.a.model.pin(self.a.target)
            if self.a.area:
                x,y,k=self.a.area
                c=self.a.maps[self.s].c
                if abs(x-self.a.target[0])*k>c.winfo_width()*.49 or abs(y-self.a.target[1])*k>c.winfo_height()*.49:
                    self.a.area=(*self.a.target,k)
            self.a.redraw()
    def details(self):
        if self.lineinfo:
            p,l,i=self.lineinfo
            messagebox.showinfo('Sounding evidence',evidence(p,l,i).replace('   •   ','    ').replace(chr(10),chr(10)*2),parent=self.win)
    def page(self,direction):
        if self.lineinfo:
            p,l,i=self.lineinfo
            edge=int(self.edt.get_children()[-1 if direction>0 else 0])
            idx=min(len(l[7])-1,max(0,edge+direction*200))
            self.line(self.s,l,idx)
    def focus(self):
        if self.lineinfo:
            p,l,i=self.lineinfo;self.a.area=(*l[7][i],28);self.a.redraw()
    def export(self):
        if not self.lineinfo:return messagebox.showinfo('EDT','Select a sounding first.')
        p,l,_=self.lineinfo;d=detail(p,l)
        savecsv('EDT Row Day Date Time E N Z D1 D2 Status Reference Threshold'.split(),([l[1],row,*journal.stamp(p,l[0],i),*d['xy'][i],d['z'][i],d['d1'][i],d['d2'][i],reason(l,i),*d['audit'].get(str(row),['','',''])[1:3]] for i,row in enumerate(d['row'])))

if __name__=='__main__':
    root=tk.Tk();app=Studio(root);extras.brand(root);root.mainloop()
