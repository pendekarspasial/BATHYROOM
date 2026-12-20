import tkinter as tk
from tkinter import ttk,messagebox
from pathlib import Path
import datetime,time,json,threading,copy
import engine,projects,edits,source_rules,diagnostics,measurement,sheets
from wizard import bar,btn,grid
from PIL import Image
REC=projects.HOME/'Recovery.bathyroom'
def brand(root):
    root.icon=tk.PhotoImage(file=str(Path(__file__).with_name('icon.png')))
    root.iconphoto(True,root.icon)
    w=tk.Toplevel(root);w.overrideredirect(True);w.configure(bg='#0b3449')
    w.geometry(f'450x185+{max(0,root.winfo_screenwidth()//2-225)}+{max(0,root.winfo_screenheight()//2-92)}')
    tk.Label(w,image=root.icon,bg='#0b3449').pack(side='left',padx=14)
    tk.Label(w,text='BATHYROOM   1.2.1',bg='#0b3449',fg='white',font=('Segoe UI',18,'bold')).pack(pady=(57,4))
    tk.Label(w,text='Bathymetry   /   Survey QC',bg='#0b3449',fg='#87e5d4').pack()
    w.after(950,w.destroy)
def dashboard(app):
    p=app.projects[app.s]
    w=tk.Toplevel(app.root);w.title('Project dashboard')
    body=ttk.Frame(w,padding=14);body.pack(fill='both',expand=True)
    ttk.Label(body,text=app.meta.get('Project') or p.s.get('filename') or 'Survey',font=('Segoe UI',15,'bold')).pack(anchor='w')
    ttk.Label(body,text=f"{p.mode}     EPSG {p.epsg}     Datum {app.meta.get('Vertical datum') or 'Unknown'}",padding=4).pack(anchor='w')
    x,y,X,Y=p.extent
    w.image=tk.PhotoImage(data=p.raster((X+x)/2,(Y+y)/2,660,132,min(640/max(X-x,1),124/max(Y-y,1)),[True]*10),format='PPM')
    ttk.Label(body,image=w.image).pack()
    t=grid(body,['Statistic']+[f"Depth {v.s['channel']}" for v in app.projects.values()],[255,175,175],10)
    def metrics(q):
        roles=[sum(l[2]==r for l in q.lines) for r in ['MAIN','CROSS','REVIEW']]
        return [q.size,*roles,q.model,q.s['vertical'],sum(map(len,q.excluded.values())),*engine.summary(q.rows)]
    for name,values in zip(['Records','Main lines','Cross lines','Review lines','Model points','Initial Z anomalies','Deleted','Crossings','Rated','Within','Above','Unassessed','Bias (m)','SD (m)','RMSE (m)'],zip(*map(metrics,app.projects.values()))):
        t.insert('','end',values=(name,*['—' if v==None else f'{v:,}' for v in values]))
    for key,v in p.s.get('validation',{}).items():t.insert('','end',values=(key,v))
    last=app.archive.stat().st_mtime if app.archive and app.archive.exists() else None
    ttk.Label(body,text='Saved    '+(time.ctime(last) if last else 'No portable project saved')+'     /    '+source_rules.describe(p),wraplength=655,padding=5).pack(anchor='w')
    f=bar(body);btn(f,'Properties',app.properties);btn(f,'Save',app.save_project);btn(f,'Line quality',lambda:diagnostics.lines(app))
def recover(app):
    if app.busy:return
    if not REC.exists():return messagebox.showinfo('Recovery','No automatic recovery snapshot yet.')
    if not app.leave():return
    def work():
        ps=projects.load(REC,app.meter)
        for p in ps:del p.archive
        return ps
    app.opening=True;app.launch(work)
def autosave(app):
    try:
        if not app.projects or app.busy or getattr(app,'saving_auto',False):return
        state=projects.snapshot(app);ps=list(app.projects.values())
        key=json.dumps([state,[(len(p.history),sorted(p.reviews)) for p in ps],ps[0].qo],default=str,sort_keys=True)
        if key==app.recovery_key:return
        ps=[copy.copy(p) for p in ps]
        for p in ps:
            p.undo=p.undo.copy();p.redo=p.redo.copy();p.history=p.history.copy();p.reviews=p.reviews.copy();p.qo=p.qo.copy()
        app.saving_auto=True
        def work():
            try:
                projects.HOME.mkdir(exist_ok=True,parents=True)
                projects.pack(REC,ps,state)
                app.recovery_key=key
            except Exception as e:app.q.put(('msg','Recovery snapshot failed    '+str(e)))
            finally:app.saving_auto=False
        threading.Thread(target=work,daemon=True).start()
    finally:app.root.after(120000,lambda:autosave(app))
def setup(app,menu):
    def use(fn):
        if app.busy or not app.projects:return messagebox.showinfo('Survey tools','Process or open a survey first.')
        fn(app)
    tools=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Tools',menu=tools)
    for name,fn in [('Project dashboard',dashboard),('Line quality',diagnostics.lines),('Outlier review',diagnostics.audit),('Raster sources',source_rules.dialog),('Measure on model',lambda a:measurement.start(a,a.model,True)),('Map layout   /   PDF or PNG',sheets.dialog)]:
        tools.add_command(label=name,command=lambda fn=fn:use(fn))
    tools.add_separator()
    tools.add_command(label='Recover last snapshot',command=lambda:recover(app))
    menu.add_command(label='About',command=lambda:messagebox.showinfo('BATHYROOM 1.2.1','BATHYROOM 1.2.1    /    Desktop\nSurvey inspection and bathymetric modelling\n\nRecovery snapshot every 2 minutes after changes.\nUse Save as for a permanent project.\n\nFor visual evaluation. Not for navigation.'))
    app.root.after(120000,lambda:autosave(app))
