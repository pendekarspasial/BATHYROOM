from pathlib import Path
import datetime,json,zipfile,numpy as np
from contextlib import ExitStack
import clean,qc
from engine import Project

DEFAULT=dict(clean.DEFAULT,continuity=True,bend=42.,extend=100.,recover=True,trim=True,detect=True,long=300.,sep=12.,over=10.,vertical=1.5)
# BATHYROOM 1.2.1. See Seabed Examples/Methods for design and tests.
def survey_profile(spacing,trim,threshold,guard=False):
    window=max(2.5,min(6.,spacing/2))
    return dict(corridor=.30*spacing, window=window, minrun=2*window,
                trim=trim, sep=spacing*.20, over=2*window,
                long=min(300.,10*spacing),extend=min(100.,2*spacing),
                vertical=threshold,terrain_guard=guard)
PRESETS={
'Low relief':('Open shelf with gentle slopes. Standard recovery and overlap checks.',survey_profile(40,True,.25)),
'Reef & rock':('Dense tracks over reef relief. Keep repeat passes for review.',survey_profile(5,False,.25,True)),
'Mobile sand':('Preserve repeat passes where bedforms may change.',survey_profile(30,False,.25,True)),
'Steep slopes':('Retain parallel passes across steep terrain.',survey_profile(15,False,.25,True)),
'Shallow channels':('Short runs with a narrow corridor and overlap distance.',survey_profile(10,True,.5,True))}
def preset(name):return dict(DEFAULT,**PRESETS[name][1])
def channels(src,notify):
    seen=set()
    with ExitStack() as stack:
        files=clean.inputs(src,stack)
        if not files:raise ValueError('No EDT files found.')
        for i,(name,get) in enumerate(files):
            if i%20==0:notify(f'Checking original depth channels    {i+1} / {len(files)}')
            try:_,_,_,a=clean.read(get())
            except (ValueError,IndexError,RuntimeError):continue
            for ch in (1,2):
                if np.isfinite(a[3+ch]).any():seen.add(ch)
            if len(seen)==2:break
    if not seen:raise ValueError('No valid depth in supported FTP ALL 2 files. Check flags, projection and corrections.')
    return sorted(seen)
def process(src,dest,settings,main,order,radius,notify=print,meter=lambda *a:None):
    meter(1,"Detecting depth channels")
    ids=channels(src,notify)
    root=dest/('BATHYROOM_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    config={k:settings[k] for k in clean.DEFAULT}
    opt=dict(qc.defaults(),**{k:v for k,v in settings.items() if k not in config})
    opt.update(order=order,radius=radius)
    files=[]
    for j,channel in enumerate(ids):
        def progress(t):notify(f'Depth {channel}   /   '+t)
        def step(fraction,text):
            meter(4+91*(j+fraction)/len(ids),f'D{channel}    {text}')
        folder=clean.process(src,root/f'D{channel}',config,channel,main,progress,opt,step)
        files.append(folder/'hasil.sbes')
    (root/'survey.sbes6').write_text(json.dumps([str(f.relative_to(root).as_posix()) for f in files]))
    meter(96,"Loading maps and inspector")
    return [Project(f) for f in files]
def load(path):
    if path.suffix.lower()=='.sbes':
        with zipfile.ZipFile(path) as z:
            if not any(n.endswith('.npz') for n in z.namelist()):raise ValueError('Use a v5 or v6 project, or process the original EDT files.')
        return [Project(path)]
    names=json.loads(path.read_text())
    if not isinstance(names,list) or len(names) not in (1,2):raise ValueError('Invalid survey index.')
    files=[(path.parent/n).resolve() for n in names]
    if any(f.suffix.lower()!='.sbes' or not f.is_relative_to(path.parent.resolve()) for f in files):raise ValueError('Invalid project path.')
    return [Project(f) for f in files]
