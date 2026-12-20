import tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
import json,itertools
from pathlib import Path
import ingest as I
import numpy as np

def bar(w):
    f=ttk.Frame(w);f.pack(fill='x',pady=4);return f
def btn(f,t,fn,accent=False):
    b=ttk.Button(f,text=t,command=fn,style='Go.TButton' if accent else 'TButton');b.pack(side='left',padx=2);return b
def field(f,t,v,opts=None,n=12):
    ttk.Label(f,text=t).pack(side='left',padx=(6,2))
    a=ttk.Entry(f,textvariable=v,width=n) if opts is None else ttk.Combobox(f,values=list(opts),textvariable=v,width=n,state='readonly')
    a.pack(side='left');return a
def grid(w,names,widths,height=8):
    f=ttk.Frame(w);f.pack(fill='both',expand=True)
    cols=list(range(len(names)))
    tree=ttk.Treeview(f,columns=cols,show='headings',height=height)
    for i,(label,width) in enumerate(zip(names,widths)):
        tree.heading(i,text=label);tree.column(i,width=width,minwidth=55)
    for pos,orient,fn in [('right','vertical',tree.yview),('bottom','horizontal',tree.xview)]:
        b=ttk.Scrollbar(f,orient=orient,command=fn);b.pack(side=pos,fill='y' if pos=='right' else 'x')
        tree.configure(**{('y' if pos=='right' else 'x')+'scrollcommand':b.set})
    tree.pack(fill='both',expand=True)
    return tree
def launch(app,path):
    try:o=I.initial(path)
    except Exception as e:return messagebox.showerror('Import',str(e))
    raster=o['mode']==I.MODES[2]
    w=tk.Toplevel(app.root);w.title('Import survey   /   '+path.name);w.transient(app.root);w.grab_set()
    w.geometry(f'{min(990,w.winfo_screenwidth()-60)}x{min(660,w.winfo_screenheight()-100)}')
    body=ttk.Frame(w,padding=12);body.pack(fill='both',expand=True)
    vars={k:tk.StringVar(value=x) for k,x in o.items() if k not in ['mapping','layers']}
    vars['header']=tk.BooleanVar(value=o['header'])
    mapping={};controls=[]
    f=bar(body);field(f,'Mode',vars['mode'],I.MODES[2:] if raster else I.MODES[:2],18)
    if o['layers']:
        def layer(e):
            if path.suffix.lower()=='.gpkg':
                src=I.layer_info(path,vars['layer'].get())[1];vars['source'].set(str(src))
                try:vars['work'].set(str(I.metric(src)))
                except Exception:vars['work'].set('')
            refresh()
        field(f,'Layer / band',vars['layer'],o['layers'],17).bind('<<ComboboxSelected>>',layer)
    def values():
        return dict(**{k:v.get() for k,v in vars.items()},mapping={k:c.current()-1 for k,c in mapping.items()})
    def template(load):
        try:
            if load:
                name=filedialog.askopenfilename(parent=w,filetypes=[('Template','*.json')])
                if not name:return
                cfg=json.loads(Path(name).read_text())
                for k,v in vars.items():
                    if k in cfg and k!='layer':v.set(cfg[k])
                refresh(cfg['mapping'])
            else:
                name=filedialog.asksaveasfilename(parent=w,defaultextension='.json')
                if name:Path(name).write_text(json.dumps(values(),indent=2))
        except Exception as e:messagebox.showerror('Template',str(e),parent=w)
    btn(f,'Load template',lambda:template(True));btn(f,'Save template',lambda:template(False))
    if not raster:
        f=bar(body);field(f,'Separator',vars['delimiter'],I.DELIMS);field(f,'Decimal',vars['decimal'],['.',','],3)
        field(f,'Skip rows',vars['skip'],n=4);ttk.Checkbutton(f,text='Header',variable=vars['header']).pack(side='left',padx=5)
        btn(f,'Refresh preview',lambda:refresh())
    f=bar(body);field(f,'Source EPSG',vars['source']);field(f,'Working EPSG',vars['work'])
    def search():
        import pyproj
        query=simpledialog.askstring('CRS search','Enter EPSG code, CRS name or UTM zone',parent=w)
        if not query:return
        results=[c for c in pyproj.database.query_crs_info(auth_name='EPSG') if query.lower() in c.name.lower() or query.strip()==c.code]
        pop=tk.Toplevel(w);pop.title('Choose CRS');pop.grab_set()
        t=grid(pop,['EPSG','CRS'],[100,540],12)
        for r in results[:500]:t.insert('','end',values=(r.code,r.name))
        def choose(k):
            if t.selection():vars[k].set(t.item(t.selection()[0],'values')[0]);pop.destroy();w.grab_set()
        f=bar(pop);btn(f,'Set source',lambda:choose('source'));btn(f,'Set working',lambda:choose('work'))
    btn(f,'Find CRS',search);ttk.Label(f,text='    EPSG code or UTM zone, e.g. 49S').pack(side='left')
    f=bar(body);field(f,'Z',vars['sign'],['Depth (+ down)','Depth (− down)','Elevation (+ up)'],17);field(f,'Unit',vars['unit'],['m','ft'],3)
    c=field(f,'Datum',vars['datum'],['Unknown','MSL','LAT','LWS','Chart Datum','Ellipsoidal'],15);c.configure(state='normal')
    field(f,'Offset (m)',vars['offset'],n=6);field(f,'NoData',vars['nodata'],n=7)
    if not raster:
        f=bar(body);field(f,'Reject flags (CSV)',vars['reject'],n=10);field(f,'Split at gap (m)',vars['gap'],n=6);field(f,'Time (s)',vars['seconds'],n=5);field(f,'Turn (°)',vars['turn'],n=5)
        for j,k in enumerate(I.FIELDS):
            if j%4==0:f=bar(body)
            mapping[k]=field(f,k,None,[],15)
    bottom=bar(body);bottom.pack_forget();bottom.pack(side='bottom',fill='x')
    preview=ttk.Frame(body);preview.pack(fill='both',expand=True)
    def refresh(saved=None):
        for x in preview.winfo_children():x.destroy()
        try:
            if raster:
                import rasterio
                with rasterio.open(path) as ds:
                    g=ds.read(int(vars['layer'].get()),window=((0,min(20,ds.height)),(0,min(10,ds.width))),masked=True)
                    ttk.Label(preview,text=f'{ds.width} × {ds.height} cells    {ds.crs}    {ds.res}    NoData {ds.nodata}').pack(anchor='w')
                    t=grid(preview,[str(i+1) for i in range(g.shape[1])],[90]*g.shape[1])
                    for r in g:t.insert('','end',values=list(map(str,r)))
            else:
                cols,it=I.rows(path,values());m=saved or I.guess(cols)
                for k,c in mapping.items():
                    c.configure(values=['—']+[f'{i+1}  {n}' for i,n in enumerate(cols)])
                    idx=m.get(k,-1);c.current(idx+1 if -1<=idx<len(cols) else 0)
                t=grid(preview,cols,[114]*len(cols))
                for r in itertools.islice(it,20):t.insert('','end',values=[str(v)[:80] for v in r])
        except Exception as e:ttk.Label(preview,text=str(e),foreground='#bd2628').pack()
    def start():
        config=values()
        if config['source'].strip()=='' or config['work'].strip()=='':
            return messagebox.showwarning('CRS required','Choose the source CRS and a projected working CRS in metres.',parent=w)
        if config['mode']==I.MODES[1] and config['mapping'].get('Line ID',-1)<0:
            if not messagebox.askyesno('Reconstruct lines','No line ID. Are records in acquisition order within each file? Only proceed for ordered survey lines.',parent=w,default='no'):return
        w.withdraw()
        def result(b):
            w.deiconify();w.grab_set()
            if b:review(app,b,w)
        def work():
            try:return ('callback',result,I.prepare(path,config,app.meter))
            except Exception:app.q.put(('recoverwin',w));raise
        app.launch(work)
    btn(bottom,'Validate and review →',start,True);btn(bottom,'Cancel',w.destroy)
    ttk.Label(bottom,text='Datum is metadata. Offset applies after sign and unit conversion.').pack(side='right')
    refresh()
def review(app,b,parent):
    survey=b['options']['mode']==I.MODES[1];groups=b['groups']
    w=tk.Toplevel(parent);w.title('Validation   /   '+b['path'].name);w.transient(parent);w.grab_set()
    w.geometry(f'{min(990,w.winfo_screenwidth()-55)}x{min(625,w.winfo_screenheight()-105)}')
    body=ttk.Frame(w,padding=12);body.pack(fill='both',expand=True)
    f=bar(body);ttk.Label(f,text=b['options']['mode'],font=('Segoe UI',12,'bold')).pack(side='left')
    if survey:field(f,'Main direction',app.main,['NS','EW'],5).bind('<<ComboboxSelected>>',lambda e:fill())
    def issues():
        messagebox.showinfo('Validation', '\n'.join(b['preview']) or 'No skipped positions or missing depths.',parent=w)
    btn(f,'Example issues',issues)
    detail=ttk.Frame(body);detail.pack(fill='x',pady=6)
    for i,(k,v) in enumerate(b['stats'].items()):
        ttk.Label(detail,text=f'{k}    {v}',wraplength=432,padding=3).grid(row=i//2,column=i%2,sticky='w')
    def back():w.destroy();parent.grab_set()
    w.protocol('WM_DELETE_WINDOW',back)
    def commit():
        if not groups:return
        if survey:
            for g in groups:g['role']=I.classify(g,app.main.get())
        app.bundle=b;parent.destroy();app.ready()
        app.status.set('Confirmed roles are fixed. Re-import to change track assignments.' if survey else 'Crossing QC is unavailable for unordered points and grids.')
    f=bar(body);btn(f,'Confirm tracks →' if survey else 'Continue →',commit,True);btn(f,'Back',back)
    if not survey:
        ttk.Label(body,text='Model and section profiles available. No artificial lines or crossings will be created.',padding=8).pack();return
    f=bar(body)
    def edit(action):
        selected=sorted(map(int,t.selection()))
        if not selected:return
        i=selected[0];g=groups[i];a=g['data'];name=g['name']
        if action=='Rename':
            s=simpledialog.askstring('Rename','Track name',initialvalue=name,parent=w)
            if s:g['name']=s
        elif action=='Split':
            if len(a)<2:return
            n=simpledialog.askinteger('Split track',f'Split after position 1 … {len(a)-1}',minvalue=1,maxvalue=len(a)-1,parent=w)
            if n:groups[i:i+1]=[I.candidate(name+' A',a[:n],g['role']),I.candidate(name+' B',a[n:],g['role'])]
        elif action in ('Merge','Exclude'):
            entries=[groups[k] for k in selected]
            for k in reversed(selected):groups.pop(k)
            if action=='Merge':groups.insert(i,I.candidate(name,np.concatenate([g['data'] for g in entries])))
        else:
            for k in selected:
                v=groups[k]
                if action=='Reverse':groups[k]=I.candidate(v['name'],v['data'][::-1],v['role'])
                else:v['role']=action
        fill()
        if groups:t.selection_set(str(min(i,len(groups)-1)));t.see(str(min(i,len(groups)-1)))
    for k in ['MAIN','CROSS','REVIEW','AUTO','Split','Merge','Reverse','Rename','Exclude']:btn(f,k,lambda k=k:edit(k))
    t=grid(body,['Candidate','Points','Azimuth °','Length m','Role','Source range'],[225,85,90,100,92,130])
    def fill():
        t.delete(*t.get_children())
        for i,g in enumerate(groups):
            a=g['data'];t.insert('','end',iid=str(i),values=(g['name'],len(a),round(g['az'],2),round(g['length'],2),I.classify(g,app.main.get()),f'{int(a[0,0])} → {int(a[-1,0])}'))
    fill()

def edt_check(path,meter):
    import clean,contextlib
    issues=[];zones=set();count=bad=missing=times=duplicate=0;lo=np.inf;hi=-np.inf
    with contextlib.ExitStack() as s:
        files=clean.inputs(path,s)
        if not files:raise ValueError('No EDT in this source.')
        for j,(name,get) in enumerate(files):
            meter(100*j/len(files),f'Checking EDT {j+1} of {len(files)}')
            try:_,h,pts,a=clean.read(get())
            except Exception as e:issues.append(f'{name}   {e}');continue
            zones.add(h['_epsg']);count+=a.shape[1];bad+=int((~np.isfinite(a[1:3]).all(0)).sum())
            times+=int((~np.isfinite(a[3])).sum());missing+=int((~np.isfinite(a[4:]).any(0)).sum())
            duplicate+=int((np.diff(a[1:3],axis=1)==0).all(0).sum())
            if np.isfinite(a[4:]).any():lo=min(lo,np.nanmin(a[4:]));hi=max(hi,np.nanmax(a[4:]))
    if len(zones)>1:raise ValueError('Mixed EDT projections. Process one CRS at a time.')
    if not np.isfinite(lo):raise ValueError('No usable depths. '+'\n'.join(issues[:5]))
    return f'{len(files)} files    {count:,} rows    EPSG {zones.pop()}\nInvalid XY {bad:,}    No Z {missing:,}    Missing time {times:,}\nRepeated adjacent XY {duplicate:,}    Range {lo:.3f} to {hi:.3f} m\nUnsupported files {len(issues)}\n'+'\n'.join(issues[:5])+'\nProceed with supported records?'
