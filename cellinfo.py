"""Report the original cell under a map click separately from resampled Z."""
import numpy as np
from engine import detail
import source_rules

def describe(p,s,ch,point,matches=None):
    pt=np.asarray(point)
    ij=np.floor((pt-s.origin)/s.base).astype(int)
    i,j=ij
    ny,nx=s.grids[ch].shape
    if not (0<=i<nx and 0<=j<ny):return 'Outside the surface.'
    lo=s.origin+ij*s.base;hi=lo+s.base
    center=(lo+hi)/2
    blocks=p.visible(*center,s.base+.03,s.base+.03,1,None)
    counts=np.zeros(10,int)
    tracks=[];fallback=0;z=[]
    for k in np.unique(blocks[:,0]):
        line=p.lines[k]
        data=detail(p,line)
        cells=np.floor((data['xy']-s.origin)/s.base).astype(int)
        ids=np.flatnonzero((cells==ij).all(axis=1))
        if not len(ids):continue
        code=line[13][ids];counts+=np.bincount(code,minlength=10)
        ids=ids[source_rules.mask(p,line)[ids]]
        if not len(ids):continue
        if matches is not None:matches.append((line,ids,data['xy'][ids]))
        fallback+=np.count_nonzero(line[9][ids]&8)
        values=data['z'][ids];z.extend(values)
        rows=[r for r in p.rows if line[0] in r[1:3] and r[10] is not None]
        n=sum(r[-1]=='CHECK' for r in rows)
        tracks.append(f"{line[1].split('/')[-1]}   {len(ids)} pts   mean {values.mean():.3f} m   {n}/{len(rows)} above")
    def val(v):return f'{float(v):.3f} m' if np.isfinite(v) else 'No data'
    info=[source_rules.describe(p),f"Depth {p.s['channel']}     E {pt[0]:.2f}    N {pt[1]:.2f}",
          f"Display ({s.cell:g} m)    {val(s.at(ch,*pt))}",
          f"Source ({s.base:.2f} m)    {val(s.grids[ch][j,i])}",
          f"Source centre    E {center[0]:.2f}    N {center[1]:.2f}",'',
          f'Eligible    {len(z)}   (including {fallback} fallback)',
          f'Main {counts[0]}    Cross {counts[1]}    Recovered {counts[4]}',
          f'Classes    Review {counts[2]}    Flag {counts[3]}    Overlap {counts[5]}',
          f'Z anomaly {counts[6]}    Deleted {counts[9]}']
    if z:
        info+=[f'Min {min(z):.3f}    Mean {np.mean(z):.3f}    Max {max(z):.3f} m','',
               f"Contributing EDTs    /    {p.qo['order']} above limit per entire track",*tracks[:10]]
        if len(tracks)>10:info.append(f'{len(tracks)-10} additional tracks')
    elif np.isfinite(s.grids[ch][j,i]):info.append('Interpolated from neighbouring cells.')
    info+=['','Counts refer to this source cell only. Resampling may use adjacent cells.']
    return '\n'.join(info)
