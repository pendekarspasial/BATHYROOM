"""Portable projects. Original survey archives are immutable inside the snapshot."""
import json,os,zipfile,shutil,tempfile,datetime
from pathlib import Path
from tkinter import ttk,filedialog,messagebox
import tkinter as tk
import edits,workflow,engine
from surface import METHODS,FILTERS

HOME=Path.home()/'.bathyroom'
RECENT=HOME/'recent.json'
FIELDS=('Project','Area','Survey date','Surveyor','Processor','Organization','Instrument','Vertical datum','Notes')
def recent(add=None):
    try:
        items=json.loads(RECENT.read_text(encoding='utf8'))
        if not isinstance(items,list):items=[]
        items=[i for i in items if isinstance(i,str)]
    except (OSError,ValueError):items=[]
    if add:
        items=[str(add)]+[i for i in items if i!=str(add)]
        try:
            HOME.mkdir(exist_ok=True,parents=True)
            RECENT.write_text(json.dumps(items[:8]),encoding='utf8')
        except OSError:pass
    return items[:8]

def pack(path,ps,state,meter=lambda *a:None):
    path=Path(path)
    if path.suffix.lower()!='.bathyroom':raise ValueError('Use the .bathyroom extension.')
    state=dict(state,version=1,count=len(ps),saved=datetime.datetime.now().astimezone().isoformat(),
               order=ps[0].qo['order'],radius=ps[0].qo['radius'])
    fd,name=tempfile.mkstemp(dir=path.parent,suffix='.partial')
    os.close(fd)
    try:
        with zipfile.ZipFile(name,'w') as z:
            z.writestr('project.json',json.dumps(state))
            for i,p in enumerate(ps):
                meter(5+90*i/len(ps),f"Packing depth {p.s['channel']}")
                z.write(p.path,f'{i}.sbes')
                z.writestr(f'{i}.json',edits.snapshot(p),compress_type=zipfile.ZIP_DEFLATED)
        os.replace(name,path)
    finally:Path(name).unlink(missing_ok=True)
    return path

def load(path,meter=lambda *a:None):
    path=Path(path)
    if path.suffix.lower()!='.bathyroom':return workflow.load(path)
    with zipfile.ZipFile(path) as z:
        state=json.loads(z.read('project.json'))
        if state['version']!=1 or state['count'] not in (1,2):raise ValueError('Unsupported project version.')
        m,a,f,b=state['options']
        if m not in METHODS or f not in FILTERS or any(v!=None and not .01<=v<=100000 for v in (a,b)):raise ValueError('Invalid grid options.')
        if not .1<=state['radius']<=10:raise ValueError('Invalid radius.')
        work=tempfile.TemporaryDirectory(prefix='Bathyroom_')
        ps=[]
        for i in range(state['count']):
            meter(8+90*i/state['count'],'Loading project')
            file=Path(work.name)/f'{i}.sbes'
            with z.open(file.name) as src,file.open('wb') as dst:shutil.copyfileobj(src,dst,1024*1024)
            file.with_suffix('.sbes.edits.json').write_bytes(z.read(f'{i}.json'))
            p=engine.Project(file);p._work=work
            p.qo.update(order=state['order'],radius=state['radius'])
            __import__("journal").recalc(p)
            p.saved_state=state;p.archive=path
            ps.append(p)
        if len(ps)==2 and [p.s['channel'] for p in ps]!=[1,2]:raise ValueError('Unexpected depth order.')
        return ps

def snapshot(app):
    m=app.model
    return dict(rules=app.projects[0].rules.copy(),meta=app.meta.copy(),options=m.options,interval=m.interval,width=m.width,
                style=m.style.copy(),active=app.s,area=app.area,history=list(m.routes),
                layers=[[bool(v.get()) for v in win.on] for win in app.maps.values()],
                view=[m.view.current(),m.ve.current(),m.az,m.tilt,m.zoom,m.dx,m.dy],
                overlays=[m.lines.get(),m.labels.get(),m.show_all])

def properties(app):
    win=tk.Toplevel(app.root);win.title('Project properties');win.transient(app.root)
    f=ttk.Frame(win,padding=16);f.pack(fill='both',expand=True)
    fields={}
    for i,k in enumerate(FIELDS):
        ttk.Label(f,text=k).grid(row=i,column=0,sticky='w',padx=5,pady=4)
        v=fields[k]=tk.StringVar(value=app.meta.get(k,''))
        ttk.Entry(f,textvariable=v,width=43).grid(row=i,column=1,sticky='ew')
    ttk.Label(f,text=(f'EPSG {app.projects[0].epsg}    metres' if app.projects else 'Working CRS set during import')).grid(row=i+1,columnspan=2,pady=8)
    def apply():
        app.meta={k:v.get().strip() for k,v in fields.items()}
        app.new_source=False
        app.project_title();win.destroy()
    ttk.Button(f,text='Apply',command=apply,style='Go.TButton').grid(row=i+2,column=1,sticky='e')
    win.grab_set()

class Workspace:
    def project_title(self):
        self.root.title('01    BATHYROOM 1.2.1    /    '+(self.meta.get('Project') or (self.archive.stem if self.archive else 'Survey')))
    def properties(self):
        if self.busy:return
        properties(self)
    def history(self):
        if self.projects:self.ins.show(self.s,4);self.ins.history_fill()
    def restore_all(self):
        if self.busy or not self.projects:return
        p=self.projects[self.ins.s]
        n=sum(map(len,p.excluded.values()))
        if not n:return messagebox.showinfo('Restore original','No manual exclusions in this depth.')
        if messagebox.askyesno('Restore original',f"Restore {n:,} manually deleted rows in depth {p.s['channel']} to their previous QC classes?",parent=self.ins.win):
            self.maps[self.ins.s].apply_edit('Restore original',p.excluded.copy())
    def save_project(self,ask=False):
        if self.busy:return
        if not self.projects:return messagebox.showinfo('Save project','Process a survey first.')
        dst=self.archive if not ask else None
        if not dst:
            dst=filedialog.asksaveasfilename(defaultextension='.bathyroom',filetypes=[('BATHYROOM project','*.bathyroom')])
        if not dst:return
        try:self.radius_m()
        except ValueError as e:return messagebox.showerror('Save project',str(e))
        self.recalc()
        state=snapshot(self)
        ps=list(self.projects.values())
        import copy
        ps=[copy.copy(p) for p in ps]
        state['controls']=(self.order.get(),str(self.radius.get()))
        self.launch(lambda:('saved',pack(Path(dst),ps,state,self.meter),state))
    def accepted(self,path,state):
        self.archive=Path(path)
        self.saved_qc=state['controls']
        self.saved_edits=[(len(p.history),set(p.reviews)) for p in self.projects.values()]
        self.saved_state=state;self.project_title();recent(path)
        self.status.set(f'Project saved    {path}')
    def open(self,path=None):
        if self.busy:return
        path=path or filedialog.askopenfilename(filetypes=[('Project or processed survey','*.bathyroom *.sbes6 *.sbes')])
        if not path or not self.leave():return
        def read():
            ps=load(Path(path),self.meter)
            recent(path)
            return ps
        self.opening=True
        self.launch(read)
    def leave(self):
        if not self.projects:return True
        if self.archive:
            st=snapshot(self)
            changed=any(st[k]!=self.saved_state.get(k) for k in ['meta','options','interval','width','style','history','rules'])
            if changed or [(len(p.history),set(p.reviews)) for p in self.projects.values()]!=self.saved_edits or self.saved_qc!=(self.order.get(),str(self.radius.get())):
                return messagebox.askyesno('Unsaved project','Discard unsaved changes? Choose No to return and save the project first.',default='no')
        elif self.meta or self.model.routes or any(p.history or p.reviews for p in self.projects.values()):
            return messagebox.askyesno('Leave project','Leave without saving a portable project? Local edit logs remain in the processed survey folder.',default='no')
        return True
    def close(self):
        if self.busy:return self.status.set('Wait for the current operation to finish.')
        if self.leave():self.root.destroy()
    def open_recent(self):
        win=tk.Toplevel(self.root);win.title('Recent projects');win.transient(self.root)
        items=recent()
        if not items:ttk.Label(win,text='No projects yet.',padding=18).pack()
        for p in items:
            ttk.Button(win,text=p,command=lambda p=p:(win.destroy(),self.open(p))).pack(fill='x',padx=8,pady=3)
    def restore_state(self,p):
        st=getattr(p,'saved_state',{})
        self.archive=getattr(p,'archive',None)
        self.meta=st.get('meta',{}).copy() if st else ({} if self.opening or self.new_source else self.meta)
        if self.opening:self.src.set('')
        self.opening=False
        self.project_title()
        self.cell=None
        m=self.model
        for q in self.projects.values():q.rules=st.get('rules',{}).copy()
        if p.s.get('datum') and not self.meta.get('Vertical datum'):self.meta['Vertical datum']=p.s['datum']
        m.options=tuple(st.get('options',('IDW',None,'Bilinear',None)))
        m.interval=st.get('interval',1.);m.width=st.get('width',5.)
        from relief import defaults
        m.style={**defaults(),**st.get('style',{})}
        m.routes=list(st.get('history',[]))
        m.lines.set(False);m.labels.set(False);m.show_all=False
        if 'overlays' in st:
            l,v,m.show_all=st['overlays'];m.lines.set(l);m.labels.set(v)
        for i,win in self.maps.items():
            for v,val in zip(win.on,st.get('layers',[[j in (0,1,4,6) for j in range(10)]]*2)[i]):v.set(val)
        self.model.attach(list(self.projects.values()))
        if 'view' in st:
            mode,ve,m.az,m.tilt,m.zoom,m.dx,m.dy=st['view']
            m.view.current(mode);m.ve.current(ve);m.ve.configure(state='readonly' if mode else 'disabled')
        self.saved_edits=[(len(q.history),set(q.reviews)) for q in self.projects.values()]
        self.saved_state=snapshot(self);self.saved_qc=self.order.get(),str(self.radius.get())
        return st
