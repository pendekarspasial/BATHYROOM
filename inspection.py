"""Window 04 additions. All timestamps are acquisition times unless marked as edits."""
from tkinter import ttk,messagebox,filedialog,simpledialog
import tkinter as tk
import numpy as np
import journal as j,engine,edits,qc
import math,csv
from datetime import datetime,time
from pathlib import Path

def selected(ins):
    p=ins.a.projects[ins.s]
    r=ins.a.maps[ins.s].idx.get(ins.a.hit)
    if r:return p,p.rows[r[0]-1]
    messagebox.showinfo('Inspection','Select a crossing first.',parent=ins.win)
    return p,None

def samples(p,r):
    avg=j.stat(p,r)[1]
    for role,k,row,off,z,ch,x,y,status in engine.samples_for(p,r):
        v=z-avg
        yield [role,k,int(row),*j.rowtime(p,k,row),z,v,v*v,off,'D'+str(ch),x,y,status]
fields=['Track','ID','Row','Day','Date','Time','Depth','Residual','Residual²','Offset','Channel','E','N','Status']
temporal=['Track','Day','Date','Hour','Shift','Count','Assessed','Above','Above %','ΔZ min','ΔZ mean','ΔZ max','CI min','CI mean','CI max']

def workbook(p,r,path):
    import openpyxl as xl
    from openpyxl.styles import PatternFill,Font
    w=xl.Workbook(write_only=True)
    def sheet(title,cols,width=19):
        s=w.create_sheet(title);s.freeze_panes='B2'
        header=[]
        for i,c in enumerate(cols,1):
            s.column_dimensions[xl.utils.get_column_letter(i)].width=max(width,len(c)+3)
            cell=xl.cell.WriteOnlyCell(s,c);cell.fill=PatternFill('solid',fgColor='104461');cell.font=Font(color='FFFFFF',bold=True)
            header.append(cell)
        s.append(header);return s
    def clean(row):
        return ["'"+v if isinstance(v,str) and v.startswith(('=','@','+','-')) else v for v in row]
    s=sheet('Summary',['Parameter','Before','After','Change'],26)
    for v in j.changes(p):s.append(v)
    s.append(['Order',p.qo['order']]);s.append(['Depth',p.s['channel']])
    s.append(['Acquisition range',*[' '.join(x) for x in span(p)]])
    s.append(['CI screening only','Not a survey certificate'])
    c=sheet('Crossings',engine.HEADER+j.cols)
    a=sheet('Samples',['Crossing']+fields)
    for rr in p.rows:
        c.append(clean([*rr,*j.extra(p,rr)]))
        for point in samples(p,rr):a.append([rr[0],*point])
    d=sheet('Calculation',['Crossing','Role','Row','Day','Date','Time','Depth','Residual','Residual²','Parameter','Result'],21)
    data=list(samples(p,r));last=max(2,len(data)+1)
    alpha,beta=qc.ORDERS[p.qo['order']]
    formulas=[('Count',f'=COUNT(G2:G{last})'),('Mean',f'=IF(K2>0,AVERAGE(G2:G{last}),"")'),('Sample SD',f'=IF(K2>1,SQRT(SUM(I2:I{last})/(K2-1)),"")'),('SE','=IF(K2>1,K4/SQRT(K2),"")'),('CI95 half width','=IF(K2>1,1.96*K5,"")'),('a',alpha),('b',beta),('TVU max','=IF(K2>0,SQRT(K7^2+(K8*K3)^2),"")'),('Eligible',r[10] is not None),('CI decision','=IF(AND(K10,K2>1),IF(K6<K9,"Within","Above"),"Unassessed")'),('Radius m',j.radius(p,r)),('Angle',r[5]),('Order',p.qo['order']),('Crossing ID',r[0])]
    for i in range(max(len(data),len(formulas))):
        v=data[i] if i<len(data) else None
        d.append(([r[0],v[0],*v[2:7],f'=G{i+2}-$K$3',f'=H{i+2}^2'] if v else [None]*9)+list(formulas[i] if i<len(formulas) else []))
    for title,cols,rows in [('History',["Edit day","Edit time","Action","Delta","Deleted"],([j.dayname(h["time"][:10]),h["time"],h['action'],h['delta'],h['total']] for h in p.history)),('Field Notes',['Start','End','Shift','Condition','Remarks'],p.extra['notes']),('Temporal',temporal,j.groups(p,p.rows)),('Tracks',['ID','File','Start day','Start date','Start time','End day','End date','End time'],([l[0],l[1],*b] for l,b in zip(p.lines,p.span))),('References',['Main','Cross','E','N','Radius','Main timestamp','Cross timestamp','CI95','Limit','Recorded'],p.extra['refs'])]:
        s=sheet(title,cols,25)
        for v in rows:s.append(clean(v))
    w.save(path)

def excel(ins):
    p,r=selected(ins)
    if not r:return
    path=filedialog.asksaveasfilename(parent=ins.win,defaultextension='.xlsx',initialfile=f"D{p.s['channel']}_QC_{r[0]}.xlsx")
    if path:
        def write():
            workbook(p,r,path)
            return 'Workbook saved    /    '+path
        ins.a.launch(write)

def span(p):
    records=[(r[1],r[2],r[0]) for b in p.span for r in (b[:3],b[3:]) if 'Unknown' not in r]
    return [[v[2],*v[:2]] for v in [min(records),max(records)]] if records else [['Unknown']*3]*2

def linefilter(ins,ts,p):
    if not ins.filters:return True
    date,start,end,shift,role=ins.filters
    for who,t in zip(['Main','Cross'],ts):
        if role!='Either' and who!=role:continue
        if date and date!=t[1]:continue
        if start or end:
            x=t[2][:5];a=start or '00:00';b=end or '23:59'
            if t[2]=='Unknown' or not (a<=x<=b if a<=b else x>=a or x<=b):continue
        if shift and not any(n[2].lower()==shift.lower() for n in j.notes(p,t)):continue
        return True
    return False

def window(ins,title):
    f=tk.Toplevel(ins.win);f.title(title);f.config(bg='white');f.transient(ins.win);f.grab_set()
    return f
def form(ins,title,labels,defaults,fn):
    f=window(ins,title);items=[]
    for i,(k,v) in enumerate(zip(labels,defaults)):
        ttk.Label(f,text=k).grid(row=i,column=0,padx=10,pady=6,sticky='w')
        if isinstance(v,list):
            e=ttk.Combobox(f,values=v,state='readonly',width=28);e.current(0)
        else:e=ttk.Entry(f,width=31);e.insert(0,v)
        e.grid(row=i,column=1,padx=10,pady=6);items.append(e)
    def ok():
        try:fn(*[e.get().strip() for e in items])
        except Exception as ex:return messagebox.showerror(title,str(ex),parent=f)
        f.destroy();ins.fill()
    ttk.Button(f,text='Apply',command=ok).grid(row=len(items),column=1,pady=8)
def filters(ins):
    def go(d,a,b,s,role):
        if d:datetime.strptime(d,'%Y-%m-%d')
        for t in (a,b):
            if t and time.fromisoformat(t).strftime('%H:%M')!=t:raise ValueError('Use HH:MM')
        ins.filters=(d,a,b,s,role) if any([d,a,b,s]) else None
    old=ins.filters or ('','','','','Either')
    form(ins,'Acquisition filter • blank fields clear the filter',['Date YYYY-MM-DD','From HH:MM','Through HH:MM','Shift','Track'],[*old[:4],list(dict.fromkeys([old[4],'Either','Main','Cross']))],go)
def review(ins):
    p,r=selected(ins)
    if not r:return
    old,note=j.state(p,r)
    def go(status,text):
        key=engine.review_key(p,r);p.extra['cases'][key]=[status,text]
        (p.reviews.add if status in ('Resolved','Reviewed') else p.reviews.discard)(key)
        edits.log(p,f'#{r[0]} {status} {text}')
    form(ins,'Crossing review',['Status','Reviewer notes'],[list(dict.fromkeys([old,'Unreviewed','Investigating','Reviewed','Resolved'])),note],go)

def field(ins):
    path=filedialog.askopenfilename(parent=ins.win,filetypes=[('Field Notes','*.xlsx *.csv')])
    if not path:return
    try:notes=j.loadnotes(path)
    except Exception as ex:return messagebox.showerror('Notes','Expected Date, Start, End, Shift, Condition, Remarks. '+str(ex),parent=ins.win)
    if not messagebox.askyesno('Notes',f'Replace field notes on all depths with {len(notes)} intervals? Use the same clock as the survey.',parent=ins.win):return
    for p in ins.a.projects.values():
        p.extra['notes']=notes;edits.log(p,'Import field notes')
    ins.fill()

def assign(ins):
    ids=ins.tracks.selection()
    if not ids:return messagebox.showinfo('Track date','Select a track first.')
    k=ids[0];d=simpledialog.askstring('Acquisition date','Start date YYYY-MM-DD for '+k+' on all depths. Blank resets override.',parent=ins.win)
    if d is None:return
    if d:
        try:d=datetime.strptime(d,'%Y-%m-%d').date().isoformat()
        except ValueError:return messagebox.showerror('Date','Use YYYY-MM-DD')
    for p in ins.a.projects.values():
        if k not in p.lookup:continue
        if d:p.extra['dates'][k]=d
        else:p.extra['dates'].pop(k,None)
        p.span=[j.bounds(p,l) for l in p.lines];edits.log(p,'Date '+k+' '+d)
    ins.clear();ins.fill()
def setup(ins,tabs,table,bar,btn,more):
    ins.filters=None
    f=bar(tabs[0]);btn(f,'Time filter',lambda:filters(ins));btn(f,'Clear',lambda:reset(ins));btn(f,'Review',lambda:review(ins));btn(f,'Calculation',lambda:calculation(ins,table));btn(f,'Excel',lambda:excel(ins))
    ins.filtertext=ttk.Label(f);ins.filtertext.pack(side='left')
    f=bar(tabs[2]);btn(f,'Calculation',lambda:calculation(ins,table));btn(f,'Review',lambda:review(ins));btn(f,'Excel',lambda:excel(ins))
    ins.note=ttk.Label(f);ins.note.pack(side='left')
    f=bar(tabs[5]);btn(f,'Set date',lambda:assign(ins))
    ins.tracks=table(tabs[5],['ID','File','Start day','Date','Time','End day','Date','Time','Role','Rows'],[85,195,83,100,116,82,100,116,80,80],9)
    def locate(e):
        ids=ins.tracks.selection()
        if ids:ins.line(ins.s,ins.a.projects[ins.s].lookup[ids[0]],0)
    ins.tracks.bind('<Double-1>',locate)
    f=bar(tabs[6]);btn(f,'Import CSV / XLSX',lambda:field(ins))
    ins.notes=table(tabs[6],['Day','Start','End','Shift','Condition','Remarks'],[60,169,169,70,130,250],9)
    f=bar(tabs[7]);btn(f,'Chart',lambda:graph(ins));ttk.Label(f,text='Filtered crossings    /    Above % uses assessed crossings').pack(side='left')
    ins.temp=table(tabs[7],temporal,[80,60,99,69,75]+[95]*10,9)
    ins.refs=table(tabs[8],['Main','Cross','E','N','Radius','Main time','Cross time','CI95','Limit','Recorded'],[90]*5+[220,220,90,90,190],9)
    menu=tk.Menu(more,tearoff=0)
    for i,name in enumerate(['Crossings & TVU','Soundings','Samples','Summary','History','Tracks / EDT','Field Notes','Temporal','Manual references']):
        menu.add_command(label=name,command=lambda i=i:ins.book.select(i))
    ins.win.bind('<Control-space>',lambda e:menu.tk_popup(e.x_root,e.y_root))
    ins.tabs_menu=menu

def reset(ins):ins.filters=None;ins.fill()
def fill(ins,p):
    ins.note.config(text='')
    ins.filtertext.config(text='  '.join(ins.filters or []))
    for grid in [ins.tracks,ins.notes,ins.temp,ins.refs]:grid.delete(*grid.get_children())
    for l,b in zip(p.lines,p.span):
        if len(l[7]):ins.tracks.insert('','end',iid=l[0],values=[l[0],Path(l[1]).name,*b,l[2],len(l[7])])
    for n in p.extra['notes']:ins.notes.insert('','end',values=[j.dayname(n[0][:10]),*n])
    for v in j.groups(p,ins.filtered):ins.temp.insert('','end',values=['—' if a is None else a for a in v])
    for v in p.extra['refs']:ins.refs.insert('','end',values=v)
    for t,v in zip(['Survey start','Survey end'],zip(*(span(q) for q in ins.a.projects.values()))):ins.stats.insert('','end',values=[t,*map(' '.join,v)])
    for name,b,a,d in j.changes(p):ins.stats.insert('','end',values=[name+'  before → after (change)',f'{b} → {a} ({d})' if ins.s==0 else '',f'{b} → {a} ({d})' if ins.s==1 else ''])

def calculation(ins,table):
    p,r=selected(ins)
    if not r:return
    f=window(ins,'Calculation • #'+str(r[0]));f.geometry('980x540')
    n,mean,sd,se,ci,lim=j.stat(p,r)
    fmt=lambda v:'—' if v is None else f'{v:.7f}'
    a,b=qc.ORDERS[p.qo['order']]
    txt=f'n = {n}     Mean = {fmt(mean)} m     SD = {fmt(sd)} m     SE = SD / √n = {fmt(se)} m\nCI95 = 1.96 × SE = {fmt(ci)} m      TVU max = √({a}² + ({b} × mean)²) = {fmt(lim)} m     {engine.STATES[r[-1]]}\n'
    for role,t in zip(['Main','Cross'],j.times(p,r)):
        txt+=role+'   '+' '.join(t)+'    '+' | '.join('  '.join(x[2:]) for x in j.notes(p,t))+'\n'
    ttk.Label(f,text=txt,wraplength=930,padding=10).pack(fill='x')
    g=table(f,fields,[75,87,65,60,103,114,80,100,100,82,75,110,110,160],10)
    for v in samples(p,r):g.insert('','end',values=[round(x,7) if isinstance(x,float) else x for x in v])


def graph(ins):
    p=ins.a.projects[ins.s];w=window(ins,'Temporal statistics • filtered crossings')
    top=ttk.Frame(w);top.pack(fill='x')
    def select(opts):
        q=ttk.Combobox(top,values=opts,width=17,state='readonly');q.current(0);q.pack(side='left',padx=5,pady=6)
        q.bind('<<ComboboxSelected>>',lambda e:draw());return q
    role=select(['Main','Cross']);unit=select(['Date','Hour','Shift']);measure=select(['Above %','Crossing count','Mean ΔZ (m)','Mean CI95 (m)'])
    c=tk.Canvas(w,bg='white',width=740,height=420);c.pack(fill='both',expand=True)
    c.bind('<MouseWheel>',lambda e:c.yview_scroll(-1 if e.delta>0 else 1,'units'))
    def draw():
        c.delete('all');data=j.defaultdict(list)
        for r in ins.filtered:
            t=j.times(p,r)[role.current()]
            keys=[t[1]] if unit.current()==0 else [t[2][:2]+':00' if t[2]!='Unknown' else 'Unknown'] if unit.current()==1 else {x[2] for x in j.notes(p,t)} or {'Unknown'}
            for k in keys:data[k].append(r)
        vals=[]
        for k,rs in sorted(data.items()):
            n,m,g,b,*_=engine.summary(rs)
            val=[100*b/m if m else None,n,np.mean([r[10] for r in rs if r[10]!=None]) if m else None,np.mean([j.stat(p,r)[4] for r in rs if r[10]!=None]) if m else None][measure.current()]
            vals.append((k,val,m,n))
        peak=max([abs(v) for k,v,m,n in vals if v is not None]+[.00001])
        for i,(k,v,m,n) in enumerate(vals):
            y=20+i*26
            c.create_text(12,y,text=k,anchor='w')
            if v is not None:c.create_rectangle(300,y-7,300+180*v/peak,y+7,fill='#007970' if v>=0 else '#7552af',outline='')
            c.create_text(495,y,anchor='w',text=('—' if v is None else f'{v:.4f}')+f'    ({m}/{n} assessed)')
        c.configure(scrollregion=(0,0,720,max(420,26*len(vals)+32)));c.yview_moveto(0)
    draw()
