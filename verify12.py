"""Regression checks for the inspector, edits and project persistence."""
from pathlib import Path
import tempfile,math,zipfile
from unittest.mock import MagicMock,patch
import journal,inspection,engine,desktop,manual,workflow,edits,projects,qc,drawing,exporter
import numpy as np
import openpyxl

def test():
    t=[.18]*3+[.19]*3+[.2]*2+[8.56,8.55,8.55,8.55,8.56,8.56]
    def test_ci(v,n):
        val=qc.pooled([(0,x) for x in v],[],qc.defaults())
        assert abs(val[4]-n)<1e-10
    test_ci(t,2.2506522295684728)
    test_ci([8.78]*5+[8.77]*2+[8.76]*2+[8.81]+[8.80]*3+[8.79]*2,.00757093858851818)
    with tempfile.TemporaryDirectory() as dst:
        root=Path(dst)
        z=root/'Survey.zip'
        with zipfile.ZipFile('Synthetic_EDT.zip') as a,zipfile.ZipFile(z,'w') as b:
            for k in a.namelist():b.writestr(k,a.read(k).replace(b',300020,924000',b',300036,924000').replace(b'EOH',b'TND 11:00:00 1/1/2025\r\nEOH'))
        ps=workflow.process(z,root,dict(workflow.DEFAULT,continuity=False,recover=False),'NS','1a',2,lambda *x:None)
        p=ps[0];r=p.rows[0];xy=r[3:5]
        p.extra['notes']=journal.loadnotes('Examples/Field_Notes.csv')
        assert journal.times(p,r)[0][:2]==['Wed','2025-01-01']
        assert journal.extra(p,r)[-2]=='A'
        assert journal.notes(p,['Thu','2025-01-02','02:00:00.000'])[0][2]=='B'
        n=p.model
        for l in p.lines:
            if l[2] in ('MAIN','CROSS') and np.any(l[13]==2):break
        v=l[7];a,b=v.min(0)-1;c,d=v.max(0)+1
        poly=[(a,b),(a,d),(c,d),(c,b)]
        found=manual.eligible(p,drawing.collect(p,poly,None,[True]*10,False))
        if found:
            num=edits.commit(p,'Accept review',found,poly)
            assert num and p.model==n+num
            edits.commit(p,'Undo');assert p.model==n
            edits.commit(p,'Redo');assert p.model==n+num
            print('Accepted',num)
        else:raise AssertionError('No review points')
        main,cross=manual.nearby(p,xy,10)
        h=manual.candidate(p,xy,main,cross,10);assert h
        nr=len(p.rows)
        r=manual.add(p,h,3)
        assert journal.radius(p,r)==3 and len(p.rows)==nr
        p.extra['refs'].append(manual.reference(p,*r[1:3],xy,2))
        out=root/'qc.xlsx';inspection.workbook(p,r,out)
        w=openpyxl.load_workbook(out);assert w['Calculation']['K6'].value.startswith('=IF');w.close()
        q=engine.Project(p.path)
        assert q.extra['manual']==p.extra['manual'] and q.model==p.model
        assert projects.load(Path('Examples/Training.bathyroom'))[0].rows
        f=exporter.batch([p],root,{0,1},{'csv'},True,{'tvu','edt','xlsx'},selected=r[1])
        print('OK • pooled CI, timestamps, note matching, polygon, undo/redo, crossing, reference, workbook, edits')
        app=MagicMock();app.projects={0:p};m=app.maps[0];m.idx={desktop.ident(p,v):v for v in p.rows};app.hit=None;app.area=None;app.cell=None
        def mocktable(parent,cols,widths,height):
            assert len(cols)==len(widths),(cols,widths)
            g=MagicMock()
            def check(*a,values,**kwargs):
                assert len(values)<=len(cols),(cols,values)
            g.insert.side_effect=check
            return g
        with patch.object(desktop,'tk',MagicMock()),patch.object(desktop,'ttk',MagicMock()),patch.object(inspection,'tk',MagicMock()),patch.object(inspection,'ttk',MagicMock()),patch.object(desktop,'makewin',MagicMock()),patch.object(desktop,'table',mocktable):
            app.ins=ins=desktop.Inspector(app);ins.flt.current.return_value=0;ins.find.get.return_value=''
            ins.fill();ins.choose(0,r,False,False);ins.line(0,p.lookup[r[1]],0,False)
            print('OK • simulated inspector tables')
if __name__=='__main__':test()
