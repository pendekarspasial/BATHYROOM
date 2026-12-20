"""Export dialog. Snapshot selections and QC state before starting the worker."""
import copy
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import exporter

def show(app):
    if app.busy or not app.projects:
        return messagebox.showinfo('Export','Wait for a processed survey or open a saved survey.')
    app.recalc()
    projects=list(app.projects.values())
    counts=[exporter.inventory(p) for p in projects]
    selected=app.ins.lineinfo[1][0] if app.ins.lineinfo else None
    win=tk.Toplevel(app.root)
    win.title('Export survey')
    win.transient(app.root)
    win.resizable(True,True)
    body=ttk.Frame(win,padding=12)
    body.pack(fill='both',expand=True)
    body.columnconfigure(0,weight=1)
    body.columnconfigure(1,weight=1)
    preview=tk.StringVar()
    dest=tk.StringVar(value=app.dest.get())
    flags={}
    def box(name,row,col,span=1):
        f=ttk.LabelFrame(body,text=name,padding=6)
        f.grid(row=row,column=col,columnspan=span,sticky='nsew',padx=4,pady=3)
        return f
    def check(f,k,t,row,col=0,on=False,disabled=False):
        v=flags[k]=tk.BooleanVar(value=on)
        b=ttk.Checkbutton(f,text=t,variable=v,command=refresh)
        b.grid(row=row,column=col,sticky='w',padx=5,pady=2)
        if disabled:b.configure(state='disabled')
    def options():
        enabled={k for k,v in flags.items() if v.get()}
        return ([i for i in range(len(projects)) if 'd'+str(i) in enabled],
                enabled&(set(range(7))|{9}),enabled&{'csv','xyz','shp'},'fallback' in enabled,enabled&{'xlsx','tvu','txt','plan','edt','tif','labels','pdf'})
    def refresh():
        ids,kinds,formats,fb,extras=options()
        lines=[]
        for i in ids:
            n=counts[i][:,:2 if fb else 1,:].sum(axis=1)
            model=sum(n[k].sum() for k in kinds if k in (0,1,4))
            other=sum(n[k].sum() for k in kinds if k not in (0,1,4))
            missing=sum(n[k,1] for k in kinds)
            text=f"D{projects[i].s['channel']}     {model:,} model     {other:,} separate QC"
            if 'xyz' in formats:text+=f"     {missing:,} skipped in XYZ"
            lines.append(text if formats else f"D{projects[i].s['channel']}     Additional files only")
        preview.set('\n'.join(lines) or 'Choose a depth.')
    f=box('Depth',0,0)
    for i,p in enumerate(projects):check(f,'d'+str(i),f"Depth {p.s['channel']}",0,i,i==app.s)
    f=box('Sounding formats',0,1)
    for i,k in enumerate(['csv','xyz','shp']):check(f,k,k.upper(),0,i,False)
    f=box('Clean model',1,0)
    for j,(k,t) in enumerate([(0,('Main' if projects[0].mode=='Survey lines' else 'Cells / points')),(1,'Cross'),(4,'Recovered (both tracks)')]):check(f,k,t,j,on=True)
    check(f,'fallback','Include fallback depths¹',3,on=True)
    f=box('Separate QC files',1,1)
    for j,(k,t) in enumerate([(2,'Review'),(3,'Flag (no usable depth)'),(5,'Overlap'),(6,'Z anomaly'),(9,'Deleted')]):check(f,k,t,j)
    f=box('GIS and reports',2,0,2)
    check(f,'plan','Planned lines (SHP)',0,disabled=not any(l[6] for l in projects[0].lines))
    check(f,'tvu','All crossings (CSV)',0,1,disabled=projects[0].mode!='Survey lines')
    check(f,'txt','Survey report (TXT)',1)
    check(f,'edt',f"All rows of {selected or 'selected track'} (CSV)",1,1,disabled=not selected)
    check(f,'tif','Depth raster (GeoTIFF)',2)
    check(f,'labels','Scale labels (SHP)',2,1)
    check(f,'pdf','Survey report (PDF)',3)
    check(f,'xlsx','QC workbook (XLSX)',4,disabled=not any(p.rows for p in projects))
    epsg=tk.StringVar(value=str(projects[0].epsg))
    boxcrs=ttk.Frame(f);boxcrs.grid(row=3,column=1,sticky='w')
    ttk.Label(boxcrs,text='Output EPSG  ').pack(side='left')
    ttk.Entry(boxcrs,textvariable=epsg,width=9).pack(side='left')
    ttk.Label(body,text='¹ Soundings and labels follow the selected filters. XYZ skips missing Z.\nGeoTIFF follows Raster sources. Reports use the working CRS.',foreground='#476378').grid(row=3,column=0,columnspan=2,sticky='w',padx=8,pady=3)
    ttk.Label(body,textvariable=preview,background='#d8eeec',foreground='#074e52',padding=8).grid(row=4,column=0,columnspan=2,sticky='ew',padx=4)
    g=box('Output folder   /   a new subfolder will be created',5,0,2)
    ttk.Entry(g,textvariable=dest,width=42).pack(side='left',fill='x',expand=True)
    def browse():
        path=filedialog.askdirectory(parent=win)
        if path:dest.set(path)
    ttk.Button(g,text='Browse',command=browse).pack(side='left')
    def start():
        ids,kinds,formats,fb,extra=options()
        def warn(t):messagebox.showwarning('Export',t,parent=win)
        if not ids:return warn('Select a depth.')
        if not dest.get().strip():return warn('Choose an output folder.')
        if not (kinds and formats or extra):return warn('Select soundings and a format, or an additional file.')
        if kinds and formats=={'xyz'} and 3 in kinds:return warn('Flag has no depth. Add CSV or SHP, or clear Flag.')
        if 'labels' in extra and not kinds&{0,1,4}:return warn('Select a clean model category for labels.')
        work=[copy.copy(projects[i]) for i in ids]
        if 'edt' in extra and any(selected not in p.lookup or p.lookup[selected][1]!=app.ins.lineinfo[1][1] for p in work):
            return warn('The selected track is unavailable in one of the depths.')
        folder=Path(dest.get().strip())
        import ingest
        try:
            code=ingest.epsg(epsg.get())
            if not (ingest.CRS.from_epsg(code).is_projected or ingest.CRS.from_epsg(code).is_geographic):raise ValueError('Choose a horizontal CRS.')
        except Exception as e:return warn(str(e))
        if 'xlsx' in extra and any(not p.rows for p in work):return warn('Each selected depth needs a crossing.')
        ctx=dict(hit=app.hit,output_epsg=code,surface=app.model.data,options=app.model.options,projects=list(app.projects.values()),meta=app.meta.copy(),style=app.model.style.copy(),ve=int(app.model.ve.get()[1:]))
        win.destroy()
        app.launch(lambda:exporter.batch(work,folder,kinds,formats,fb,extra,selected,app.meter,ctx))
    g=ttk.Frame(body)
    g.grid(row=6,column=0,columnspan=2,sticky='ew',pady=(6,0))
    ttk.Button(g,text='Export selected',command=start,style='Go.TButton').pack(side='right')
    ttk.Button(g,text='Cancel',command=win.destroy).pack(side='right',padx=5)
    refresh()
    win.bind('<Escape>',lambda e:win.destroy())
    win.grab_set()
