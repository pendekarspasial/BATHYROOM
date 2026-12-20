"""Independent review queue. A detection never changes a source class."""
import journal
import numpy as np, math, tkinter as tk
from tkinter import messagebox,ttk
from scipy.spatial import cKDTree
from engine import detail,summary
from wizard import bar,btn,field,grid
def quality(p):
    by={l[0]:[] for l in p.lines}
    for row in p.rows:
        for k in row[1:3]:by[k].append(row)
    out=[]
    for l in p.lines:
        n,k,good,bad,na,bias,sd,rms=summary(by[l[0]])
        flag='Check bias' if k>=5 and abs(bias)>max(.05,2*sd/math.sqrt(k)) else ''
        out.append([l[0],l[1],l[2],len(l[7]),n,k,bad,na,bias,sd,rms,flag,*journal.bounds(p,l)])
    return out,by
def lines(app):
    p=app.projects[app.s];s=app.s
    if p.mode!='Survey lines':return messagebox.showinfo('Line quality','Ordered survey lines required.')
    rows,by=quality(p)
    w=tk.Toplevel(app.root);w.title(f"Line quality    /    D{p.s['channel']}")
    f=bar(w);ttk.Label(f,text='ΔZ = cross − main (m)    •    Bias indicator for n ≥ 5 and |mean| > max(0.05 m, 2 SD / √n)').pack(side='left')
    t=grid(w,['ID','Name','Role','Rows','Crossings','Rated','Above','Open','Bias','SD','RMSE','Indicator','Start day','Date','Time','End day','Date','Time'],[85,155,75,74,78,66,64,65,85,80,80,110,75,105,112,75,105,112],11)
    def fill(k=6):
        t.delete(*t.get_children())
        for r in sorted(rows,key=lambda a:(a[k]!=None,a[k]),reverse=True):t.insert('','end',iid=r[0],values=['—' if x is None else x for x in r])
    fill()
    for j in range(12):t.heading(j,command=lambda j=j:fill(j))
    def key():return t.selection()[0] if t.selection() else None
    def focus(e=None):
        if not key() or app.projects.get(s)!=p:return
        m=app.maps[s];m.file.current(m.lookup[key()]+1);m.fit()
    def profile():
        if key() and app.projects.get(s)==p:app.model.along(s,p.lookup[key()])
    def compare():
        if not key():return
        l=p.lookup[key()];xy=l[7]
        if not len(xy):return
        tree=cKDTree(xy);near=[]
        for v in p.lines:
            if v is l or v[2]!=l[2] or not len(v[7]):continue
            x=v[7][::max(1,len(v[7])//100)]
            dist=tree.query(x)[0];near.append((float(np.median(dist)),v[0]))
        pop=tk.Toplevel(w);pop.title('Nearest tracks of the same role')
        tab=grid(pop,['Track','Median gap m','Above','Bias','RMSE','Day','Date','Time'],[130,130,80,90,90,75,100,120])
        for d,k in [(0,key()),*sorted(near)[:8]]:
            a=summary(by[k]);tab.insert('','end',iid=k,values=(k,round(d,2),a[3],a[5],a[7],*journal.bounds(p,p.lookup[k])[:3]))
        def jump(e):
            if tab.selection():t.selection_set(tab.selection()[0]);t.see(key());focus()
        tab.bind('<Double-1>',jump)
    f=bar(w);btn(f,'Locate',focus);btn(f,'Profile',profile);btn(f,'Nearby lines',compare);btn(f,'All tracks',lambda:app.maps[s].reset())
    def export():
        from desktop import savecsv
        savecsv('ID Name Role Rows Crossings Rated Above Unassessed Bias SD RMSE Indicator StartDay StartDate StartTime EndDay EndDate EndTime'.split(),rows)
    btn(f,'CSV',export)
    cross=grid(w,['Crossing','Main','Cross','ΔZ m','Limit m','Result','CI95','Main day','Date','Time','Cross day','Date','Time'],[85,135,135,90,90,90,90,85,105,115,85,105,115],6)
    def update(e):
        cross.delete(*cross.get_children())
        for r in by.get(key(),[]):cross.insert('','end',iid=str(r[0]),values=(r[0],r[1],r[2],r[10],r[11],r[12],journal.stat(p,r)[4],*journal.extra(p,r)[:6]))
    def jump(e):
        if cross.selection() and app.projects.get(s)==p:app.ins.choose(s,p.rows[int(cross.selection()[0])-1])
    t.bind('<<TreeviewSelect>>',update);t.bind('<Double-1>',focus);cross.bind('<Double-1>',jump)
METHODS=['Moving median','Hampel / MAD','Local plane','Nearby lines','Depth rate','Duplicate XY','Isolated points']
def scan(p,method,threshold,distance,meter):
    if not all(math.isfinite(v) and v>0 for v in [threshold,distance]):raise ValueError('Enter positive limits.')
    if method in (METHODS[0],METHODS[1],METHODS[3],METHODS[4]) and p.mode!='Survey lines':raise ValueError('Select a spatial check for unordered points.')
    rows=[];count=0
    def push(g,idx,value,ref,lim):
        nonlocal count
        count+=len(idx)
        for i in idx[:max(0,10000-len(rows))]:
            line,k=g(i)
            rows.append((line,int(k),float(value[i]),float(ref[i]),float(value[i]-ref[i]),float(lim[i] if np.ndim(lim) else lim)))
    spatial=method in [METHODS[i] for i in [2,3,5,6]]
    parts=[]
    for j,l in enumerate(p.lines):
        meter((30 if spatial else 98)*j/len(p.lines),f'Checking {l[0]}')
        d=detail(p,l);z=d['z'];valid=np.isfinite(z)&(l[13]!=9)
        if spatial:
            ix=np.flatnonzero(valid)
            if len(ix):parts.append(np.column_stack((d['xy'][ix],z[ix],np.full(len(ix),j),ix)))
            continue
        z=np.where(valid,z,np.nan);values=z
        if method==METHODS[4]:
            ds=np.linalg.norm(np.diff(d['xy'],axis=0),axis=1)
            values=np.r_[np.nan,np.diff(z)/np.where((ds>0)&(ds<=distance)&(np.diff(d['seg'])==0),ds,np.nan)]
            ref=np.zeros(len(z));limit=threshold
        else:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter('ignore',RuntimeWarning)
                pad=lambda x:np.lib.stride_tricks.sliding_window_view(np.pad(x.astype(float),5,constant_values=np.nan),11)
                a=pad(z).copy();a[:,5]=np.nan
                a[(pad(d['seg'])!=d['seg'][:,None])|(abs(pad(d['along'])-d['along'][:,None])>distance)]=np.nan
                ref=np.nanmedian(a,1);ref[np.isfinite(a).sum(1)<4]=np.nan
                limit=threshold if method==METHODS[0] else np.maximum(threshold,3*1.4826*np.nanmedian(abs(a-ref[:,None]),1))
        push(lambda i:(l[0],i),np.flatnonzero(abs(values-ref)>limit),values,ref,limit)
    if spatial and parts:
        a=np.concatenate(parts);del parts
        meter(32,'Indexing positions');tree=cKDTree(a[:,:2])
        def at(i):return p.lines[int(v[i,3])][0],v[i,4]
        for i in range(0,len(a),12000):
            meter(38+60*i/len(a),'Checking spatial neighbours')
            v=a[i:i+12000];k=min(len(a),64 if method==METHODS[3] else 12 if method==METHODS[2] else 2)
            if k<2:
                if method==METHODS[6]:push(at,[0],np.array([np.inf]),np.array([0]),distance)
                continue
            ds,ix=tree.query(v[:,:2],k=k)
            if method in METHODS[5:]:
                hit=ds[:,1]<1e-6 if method==METHODS[5] else ds[:,1]>distance
                push(at,np.flatnonzero(hit),ds[:,1],np.zeros(len(v)),0 if method==METHODS[5] else distance);continue
            b=a[ix];ok=(ds<=distance)&(ix!=np.arange(i,i+len(v))[:,None])
            if method==METHODS[3]:
                ok&=b[:,:,3]!=v[:,None,3]
                ref=np.where(ok.any(1),b[np.arange(len(v)),ok.argmax(1),2],np.nan)
            else:
                X=np.concatenate((b[:,:,:2]-v[:,None,:2],np.ones((*ds.shape,1))),axis=2)*ok[:,:,None]
                A=X.transpose(0,2,1)@X;rhs=X.transpose(0,2,1)@b[:,:,2:3]
                ref=(np.linalg.pinv(A)@rhs)[:,2,0]
                ref[(ok.sum(1)<5)|(np.linalg.matrix_rank(A)<3)]=np.nan
            push(at,np.flatnonzero(abs(v[:,2]-ref)>threshold),v[:,2],ref,threshold)
    return rows,count
def audit(app):
    s=app.s;p=app.projects[s]
    w=tk.Toplevel(app.root);w.title('Outlier review    /    D'+str(p.s['channel']))
    f=bar(w);m=tk.StringVar(value=METHODS[0] if p.mode=='Survey lines' else METHODS[2])
    lim=tk.StringVar(value='1.5');dist=tk.StringVar(value='60')
    field(f,'Check',m,METHODS,18);field(f,'Limit',lim,n=7);field(f,'Radius m',dist,n=7)
    note=tk.StringVar(value='Only review candidates are listed. Depth in metres, depth rate in m/m, neighbour distance in m.')
    ttk.Label(w,textvariable=note,padding=6).pack(anchor='w')
    headers=['Track','Index (1-based)','Value','Reference','Residual','Limit','Day','Date','Time']
    t=grid(w,headers,[112,120,120,120,120,120,75,102,124],14)
    found=[]
    def display(data):
        if not w.winfo_exists():return
        rows,total=data;found[:]=rows;t.delete(*t.get_children())
        for i,(line,j,*v) in enumerate(rows):t.insert('','end',iid=str(i),values=(line,j+1,*[round(x,5) for x in v],*journal.stamp(p,line,int(j))))
        note.set(f'{total:,} candidates    First {len(rows):,} shown    Double-click to locate. No classes changed.')
    def run():
        if app.projects.get(s)!=p:return w.destroy()
        args=(p,m.get(),lim.get(),dist.get())
        app.launch(lambda:('callback',display,scan(args[0],args[1],float(args[2]),float(args[3]),app.meter)))
    def locate(e):
        if t.selection() and app.projects.get(s)==p:
            k,i,*_=found[int(t.selection()[0])];app.ins.line(s,p.lookup[k],i);app.ins.focus()
    def export():
        from desktop import savecsv
        savecsv(headers,((k,i+1,*v,*journal.stamp(p,k,int(i))) for k,i,*v in found))
    t.bind('<Double-1>',locate);btn(f,'Run',run,True);btn(f,'CSV',export)
