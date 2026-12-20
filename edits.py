"""Per-channel manual exclusions. Leave the survey and original crossings intact."""
import json, os, datetime
import numpy as np
import journal,qc
from engine import evaluate, detail

def initialize(p,embedded):
    p.original_hits=p.hits
    p.order={journal.token(h):i for i,h in enumerate(p.hits)}
    p.basekeys={journal.token(h) for h in p.hits}
    p.extra=dict(dates={},notes=[],cases={},manual={},refs=[],roles={})
    p.accepted={}
    p.base_count=p.model
    p.excluded={}
    p.undo=[]
    p.redo=[]
    p.history=[]
    p.reviews=set()
    p.edit_path=p.path.with_suffix('.sbes.edits.json')
    for l in p.lines:
        l.append(l[13].copy()) # pristine map class
    data=json.loads(p.edit_path.read_text(encoding='utf8')) if p.edit_path.exists() else embedded
    if data:
        if data['signature']!=signature(p):
            raise ValueError('The edit log does not match this survey. Move the .edits.json file aside and check its source.')
        p.extra.update(data.get('extra',{}))
        p.accepted={k:set(v) for k,v in data.get('accepted',{}).items()}
        for k,role in p.extra['roles'].items():p.lookup[k][2]=role
        for key,ix in data['removed'].items():
            l=p.lookup[key]
            if any(i<0 or i>=len(l[13]) for i in ix):raise ValueError('Invalid edited index')
            p.excluded[key]=set(ix)
            l[13][ix]=9
        def decode(seq):
            result=[]
            for remove,changes in seq:
                entry={}
                for key,ix in changes.items():
                    if any(type(i)!=int or not 0<=i<len(p.lookup[key][13]) for i in ix):raise ValueError('Invalid edit history')
                    entry[key]=set(ix)
                result.append((remove,entry))
            return result
        p.undo=decode(data.get('undo',[]))
        p.redo=decode(data.get('redo',[]))
        p.history=data.get('history',[])
        p.reviews=set(data.get('reviews',[]))
        refresh(p)

def signature(p):
    return [p.s['channel'],[[l[0],l[1],len(l[7])] for l in p.lines]]

def snapshot(p):
    return json.dumps(dict(extra=p.extra,accepted=p.accepted,signature=signature(p),removed=p.excluded,undo=p.undo,redo=p.redo,history=p.history,reviews=p.reviews),default=sorted,separators=(',',':'))

def track(p,l):
    d=detail(p,l)
    x,y=d['xy'].T
    ok=np.isin(l[13],[0,1,4])
    j=np.flatnonzero(ok)
    if not j.size:return l[2],np.empty((6,0))
    opts=p.s.get('input_options',p.s)
    t=np.diff(d['time'][j])
    cut=(np.diff(j)>1)|(np.diff(d['row'][j])!=1)|(np.hypot(np.diff(x[j]),np.diff(y[j]))>float(opts['gap']))|(t<0)|(t>float(opts['seconds']))
    seg=d['seg'][j]
    cut|=(np.diff(seg)!=0)&(seg[:-1]>0)&(seg[1:]>0)
    ch=p.s['channel']
    return l[2],np.array([x[j],y[j],d['z'][j],np.r_[1,1+np.cumsum(cut)],d['row'][j],np.where(l[9][j]&8,3-ch,ch)])

def refresh(p):
    p.model=p.base_count
    affected=set(p.accepted)|set(p.excluded)
    for l in p.lines:
        k=l[0];cl=l[13];cl[:]=l[14]
        if k not in affected:continue
        cl[list(p.accepted.get(k,()))]=int(l[2]=='CROSS')
        cl[list(p.excluded.get(k,()))]=9
        p.model+=int(np.isin(cl,[0,1,4]).sum()-np.isin(l[14],[0,1,4]).sum())
    p.hits=[h for h in p.original_hits if h[0] not in affected and h[1] not in affected]
    if affected and p.mode=='Survey lines':
        boxes={k:(l[7].min(0),l[7].max(0)) for k,l in p.lookup.items() if len(l[7])}
        for role in ['MAIN','CROSS']:
            keys=[k for k in boxes if k in affected and p.lookup[k][2]==role]
            if not keys:continue
            other=[k for k,(lo,hi) in boxes.items() if p.lookup[k][2] in ('MAIN','CROSS') and p.lookup[k][2]!=role and (role=='MAIN' or k not in affected) and any((boxes[j][0]<=hi).all() and (boxes[j][1]>=lo).all() for j in keys)]
            p.hits.extend(qc.collect({k:track(p,p.lookup[k]) for k in keys+other}))
    for key,h in p.extra.get('added',{}).items():
        if not affected.intersection(h[:2]) and not any(journal.token(v)==key for v in p.hits):p.hits.append(h)
    p.hits.sort(key=lambda h:p.order.get(journal.token(h),len(p.order))) if hasattr(p,'order') else None
    if hasattr(p,'cross_tree'):del p.cross_tree
    journal.recalc(p)

def save(p):
    tmp=p.edit_path.with_suffix('.tmp')
    tmp.write_text(snapshot(p),encoding='utf8')
    os.replace(tmp,p.edit_path)

def log(p,action):
    p.history.append(dict(time=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),action=action,delta=0,tracks=0,total=sum(map(len,p.excluded.values()))))
    save(p)

def commit(p,action,changes=None,polygon=None):
    undo=action in ('Undo','Redo')
    if undo:
        stack=p.undo if action=='Undo' else p.redo
        if not stack:return 0
        op,changes=stack[-1]
    else:
        op='accept' if action=='Accept review' else action=='Delete'
        cleaned={}
        for k,ix in changes.items():
            l=p.lookup[k];ids=set(map(int,ix));existing=p.excluded.get(k,set())
            if op=='accept':
                ids={i for i in ids if l[13][i]==2 and not l[9][i]&208 and l[2] in ('MAIN','CROSS')}
            else:ids=ids-existing if op else ids&existing
            if ids:cleaned[k]=ids
        changes=cleaned
    if not changes:return 0
    target=p.accepted if op=='accept' else p.excluded
    add=(op=='accept' or op) != (action=='Undo')
    backup=(target.copy(),p.undo.copy(),p.redo.copy(),p.history.copy())
    for k,ids in changes.items():
        old=target.get(k,set())
        updated=old|ids if add else old-ids
        if updated:target[k]=updated
        else:target.pop(k,None)
    if undo:
        (p.redo if action=='Undo' else p.undo).append(stack.pop())
    else:
        p.undo.append((op,changes));p.redo.clear()
    n=sum(map(len,changes.values()))
    p.history.append(dict(time=datetime.datetime.now().astimezone().isoformat(timespec='seconds'),action=action,delta=n if add else -n,tracks=len(changes),total=sum(map(len,p.excluded.values())),polygon=polygon))
    try:
        refresh(p);save(p)
    except Exception:
        prev,p.undo,p.redo,p.history=backup
        target.clear();target.update(prev);refresh(p);raise
    return n

def toggle_review(p,r):
    from engine import review_key
    token=review_key(p,r)
    p.reviews.symmetric_difference_update({token})
    tmp=p.edit_path.with_suffix('.tmp')
    try:
        tmp.write_text(snapshot(p),encoding='utf8')
        os.replace(tmp,p.edit_path)
    except Exception:
        p.reviews.symmetric_difference_update({token})
        raise
