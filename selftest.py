"""Local read/write checks using only bundled synthetic inputs."""
import tempfile,threading
from pathlib import Path
import numpy as np
import engine,ingest,workflow,surface,diagnostics,edits,exporter,shapefile,rasterio,openpyxl,laspy,lazrs,shapely
def test():
    wd=Path(__file__).resolve().parent
    noop=lambda *a:None
    with tempfile.TemporaryDirectory() as d:
        dest=Path(d)
        for name,mode in [('Points.xyz',0),('Grid.tif',2),('Tracks.csv',1)]:
            path=wd/'Examples'/name
            opts=ingest.initial(path);opts.update(mode=ingest.MODES[mode],source='32749',work='49S')
            if mode!=2:opts['mapping']=ingest.guess(ingest.rows(path,opts)[0])
            ps=ingest.process(ingest.prepare(path,opts),dest,workflow.DEFAULT,'NS','1a',2.,noop)
            p=ps[0]
            assert len(p.rows)==(56 if mode==1 else 0)
            print('OK',name,p.size,'records',len(p.rows),'crossings')
        assert diagnostics.scan(p,'Hampel / MAD',1.,10.,noop)[1]==18
        n=p.model;edits.commit(p,'Delete',{'L000001':[0,1]});assert p.model==n-2
        edits.commit(p,'Undo');assert p.model==n
        s=surface.build(ps,('IDW',4,'Bilinear',1),noop,threading.Event())
        file=exporter.batch([p],dest,{0,1},{'shp'},True,{'tif','pdf','txt'},context=dict(surface=s,output_epsg=4326))/'D1'
        with rasterio.open(file/'depth.tif') as f:assert f.crs.to_epsg()==4326
        with shapefile.Reader(str(file/'model.shp')) as f:assert len(f)==n
        print('OK  QC, editing and GIS output')
        ps=workflow.process(wd/'Synthetic_EDT.zip',dest,workflow.DEFAULT,'NS','1a',2.,noop)
        assert [len(q.rows) for q in ps]==[75,75]
        print('OK  EDT survey and dual depth')
if __name__=='__main__':
    test()
    import verify12;verify12.test()
    import desktop
    root=desktop.tk.Tk();app=desktop.Studio(root);root.update();root.destroy()
    print('OK  Desktop startup')
