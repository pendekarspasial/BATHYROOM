"""User-assisted crossings and reviewed sounding admission."""
import numpy as np
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
import math,datetime
import edits,engine,qc,journal

def eligible(p,found):
    out={}
    for k,ids in found.items():
        l=p.lookup[k];ix=np.asarray(ids,int)
        good=ix[(l[13][ix]==2)&((l[9][ix]&208)==0)]
        if len(good):out[k]=good
    return out

def accept(m,found):
    p=m.p
    if p.mode!='Survey lines' or p.view!='Edited' or m.a.busy:return False
    clean=eligible(p,found)
    if not clean:return messagebox.showinfo('Review','No eligible Review soundings. Check the Review layer and current track.',parent=m.win)
    roles={}
    for k in clean:
        l=p.lookup[k]
        if l[2]=='REVIEW':
            role=simpledialog.askstring('Assign track',k+' '+l[1]+'\nEnter Main or Cross for this track.',parent=m.win)
            if not role or role.upper() not in ('MAIN','CROSS'):return False
            roles[k]=role.upper()
    counts=[sum(len(v) for k,v in clean.items() if roles.get(k,p.lookup[k][2])==role) for role in ('MAIN','CROSS')]
    if not messagebox.askyesno('Accept Review polygon',f"Depth {p.s['channel']}    {len(clean)} tracks\nMain {counts[0]}    Cross {counts[1]}\nOther visible points unchanged: {sum(map(len,found.values()))-sum(counts)}\nRebuild affected crossings and admit these points?",parent=m.win):return False
    for k,role in roles.items():p.lookup[k][2]=role;p.extra['roles'][k]=role
    return m.apply_edit('Accept review',clean)

def start(m,custom):
    if m.p.view!='Edited' or m.p.mode!='Survey lines' or m.a.busy:
        return messagebox.showinfo('Crossing','Use Edited view on processed survey lines.')
    m.escape(None);m.pending_cross='Custom' if custom else 'Snap'
    m.a.status.set('Click near the desired crossing. Esc cancels.')
    m.c.config(cursor='crosshair')

def nearby(p,xy,distance):
    x,y=xy
    ids=set(i for i,j in p.visible(x,y,2*distance,2*distance,1,None))
    result={'MAIN':[],'CROSS':[]}
    for i in ids:
        l=p.lines[i]
        if l[2] not in result:continue
        ok=np.isin(l[13],[0,1,4])
        if ok.any():
            d=np.linalg.norm(l[7][ok]-xy,axis=1).min()
            if d<=distance:result[l[2]].append((d,l[0]))
    return [[k for d,k in sorted(v)] for v in result.values()]

def candidate(p,xy,main,cross,dist):
    tracks={k:edits.track(p,p.lookup[k]) for k in main+cross}
    hits=qc.collect(tracks)
    best=min(hits,key=lambda h:math.dist(h[2:4],xy),default=None)
    if best and math.dist(best[2:4],xy)<=dist:return best
    return None

def add(p,h,rad):
    key=journal.token(h)
    old=next((i for i,v in enumerate(p.hits) if journal.token(v)==key),None)
    if old is None:
        p.extra.setdefault('added',{})[key]=h
        p.hits.append(h)
        if hasattr(p,'cross_tree'):del p.cross_tree
    p.extra['manual'][key]=rad
    journal.recalc(p);edits.log(p,f'Manual {h[0]} × {h[1]}  {rad:g} m')
    return p.rows[old if old is not None else -1]

def choose(m,xy):
    p=m.p;custom=m.pending_cross=='Custom';m.pending_cross=None;m.c.config(cursor='')
    dist=max(5,min(75,24/m.a.area[2]))
    main,cross=nearby(p,xy,dist+5)
    if not main or not cross:return messagebox.showinfo('Crossing','No nearby clean Main / Cross pair. Accept eligible Review segments first.',parent=m.win)
    if custom:
        import inspection
        def go(a,b,r,mode):
            rad=float(r)
            if not .1<=rad<=10:raise ValueError('Radius 0.1–10 m')
            if mode=='Reference only':
                record=reference(p,a,b,xy,rad)
                if messagebox.askyesno('Reference only',f'{a} × {b}   CI95 {record[7]}   Limit {record[8]}\nSave snapshot outside crossing statistics?'):
                    p.extra['refs'].append(record);edits.log(p,'Reference '+a+' '+b)
                    m.a.ins.show(m.s,8)
                return
            preview(m,xy,[a],[b],rad,dist)
        inspection.form(m.a.ins,'Manual crossing',['Main ID','Cross ID','Radius m','Mode'],[main,cross,str(p.qo['radius']),['Snap to intersection','Reference only']],go)
    else:
        rad=simpledialog.askfloat('Snap to crossing','Radius (m)',initialvalue=p.qo['radius'],minvalue=.1,maxvalue=10,parent=m.win)
        if rad:preview(m,xy,main,cross,rad,dist)

def reference(p,a,b,xy,rad):
    pts=[];stamps=[]
    for k in (a,b):
        l=p.lookup[k];d=engine.detail(p,l);dist=np.linalg.norm(d['xy']-xy,axis=1)
        ix=np.flatnonzero((dist<=rad)&np.isin(l[13],[0,1,4]))
        if len(ix)<p.qo['minimum']:raise ValueError('Insufficient clean samples on '+k)
        stamps.append(' '.join(journal.stamp(p,k,ix[dist[ix].argmin()])))
        pts.append([(dist[i],d['z'][i]) for i in ix])
    ci,lim=qc.pooled(*pts,dict(p.qo,radius=rad))[-2:]
    return [a,b,*map(float,xy),rad,*stamps,round(ci,6),round(lim,6),datetime.datetime.now().astimezone().isoformat(timespec='seconds')]

def preview(m,xy,main,cross,rad,dist):
    p=m.p;h=candidate(p,xy,main,cross,dist)
    if not h:return messagebox.showinfo('Crossing','No clean intersection here. Use Manual reference for a nearby pair.',parent=m.win)
    o=dict(p.qo,radius=rad);r=engine.evaluate([h],o)[0]
    ci,lim=qc.pooled(*h[-2:],o)[-2:]
    duplicate=any(journal.token(v)==journal.token(h) for v in p.hits)
    X,Y,scale=m.a.area;c=m.c
    u=c.winfo_width()/2+(h[2]-X)*scale;v=c.winfo_height()/2+(Y-h[3])*scale
    c.create_oval(u-rad*scale,v-rad*scale,u+rad*scale,v+rad*scale,outline='#d76412',width=2,tags='preview')
    for k,side in zip(h[:2],h[-2:]):
        for d,z,row,ch in side:
            if abs(d)>rad:continue
            x,y=p.lookup[k][7][np.searchsorted(p.clock[k][0],row)]
            i,j=c.winfo_width()/2+(x-X)*scale,c.winfo_height()/2+(Y-y)*scale
            c.create_oval(i-4,j-4,i+4,j+4,outline='#ed5420',tags='preview')
    ask='Update the existing crossing radius?' if duplicate else 'Add this actual crossing?'
    ok=messagebox.askyesno('Crossing preview',f'{h[0]} × {h[1]}    {h[4]:.1f}°\nMain {r[6]}    Cross {r[7]}    Radius {rad} m\nCI95 {ci}    Limit {lim}\n{engine.STATES[r[-1]]}\n{ask}',parent=m.win)
    c.delete('preview')
    if ok:
        row=add(p,h,rad);m.reindex(p);m.a.ins.fill();m.a.ins.choose(m.s,row)

