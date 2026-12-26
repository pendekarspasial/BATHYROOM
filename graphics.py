"""Shared off-screen drawings for the model and profiles."""
import numpy as np
import math,relief
from functools import lru_cache
from PIL import Image,ImageDraw,ImageFont
from surface import contours

@lru_cache(40)
def font(size=12,bold=False):
    for name in (('segoeuib.ttf','arialbd.ttf','DejaVuSans-Bold.ttf') if bold else ('segoeui.ttf','arial.ttf','DejaVuSans.ttf')):
        try:return ImageFont.truetype(name,size)
        except OSError:pass
    return ImageFont.load_default()

def ppm(img):
    return f'P6\n{img.width} {img.height}\n255\n'.encode()+img.tobytes()

def text(d,at,msg,size=12,color='#18354a',bold=False,anchor='mm',halo=0):
    d.text(at,msg,fill=color,font=font(size,bold),anchor=anchor,stroke_width=halo,stroke_fill='white')

def legend(img,s,az=0,style=None):
    RAMP,lo,hi=relief.colors(s,style)
    w,h=img.size
    d=ImageDraw.Draw(img)
    n=min(110,h-50)
    if n<20:return
    d.rounded_rectangle((w-76,6,w-6,n+40),6,fill='white',outline='#dde6eb')
    text(d,(w-41,18),'Depth m',11,bold=True)
    for i,c in enumerate(RAMP[np.linspace(0,511,n).astype(int)]):
        d.line((w-68,31+i,w-60,31+i),fill=tuple(c))
    for i in (0,.5,1):text(d,(w-55,31+int(i*(n-1))),f'{lo+(hi-lo)*i:.2f}',11,anchor='lm')
    r=math.radians(az)
    x,y=31-13*math.sin(r),33-13*math.cos(r)
    d.line((31,33,x,y),fill='#16354a',width=2)
    text(d,(31-22*math.sin(r),33-22*math.cos(r)),'N',12,bold=True,halo=1)

def top_transform(s,w,h,zoom,dx,dy):
    k=max(.000001,min(max(20,w-105)/s.span[0],max(20,h-24)/s.span[1])*zoom)
    cx,cy=s.center
    return (w-55)/2+dx-cx*k,h/2+dy+cy*k,k

def plan(s,ch,w,h,zoom,dx,dy,interval,labels,quick=False,all_labels=False,style=None,decorate=True,paint_grid=True):
    x0,y0,k=top_transform(s,w,h,zoom,dx,dy)
    bounds=(-x0/k,(y0-h)/k,(w-x0)/k,y0/k)
    # Sample visible output cells, avoiding full-survey high resolution arrays.
    stride=max(1,int(math.ceil(max(w,h)/(430 if quick else 1700))))
    pix=np.arange(0,w,stride);py=np.arange(0,h,stride)
    x=(pix-x0)/k;y=(y0-py)/k
    ii,ix=np.unique(np.floor((x-s.origin[0])/s.cell),return_inverse=True)
    jj,iy=np.unique(np.floor((y-s.origin[1])/s.cell),return_inverse=True)
    z=s.at(ch,s.origin[0]+(ii[None,:]+.5)*s.cell,s.origin[1]+(jj[:,None]+.5)*s.cell)
    opt=style or relief.defaults()
    ramp,lo,hi=relief.colors(s,opt)
    rgb=ramp[(np.clip((np.nan_to_num(z,nan=lo)-lo)/max(.00001,hi-lo),0,1)*511).astype(int)]
    colors=np.clip(rgb*relief.shade_map(z,ii*s.cell,jj*s.cell,opt),0,255).astype('u1')
    colors[~np.isfinite(z)]=255
    img=Image.fromarray(colors[iy[:,None],ix[None,:]]).resize((w,h),Image.Resampling.NEAREST)
    if not paint_grid:img=Image.new("RGB",(w,h),"white")
    d=ImageDraw.Draw(img)
    busy=[]
    def space(u,v,rx,ry):
        if u<rx or v<ry or u>w-rx-4 or v>h-ry or (u>w-92 and v<168):return False
        if any(abs(u-a)<rx+c and abs(v-b)<ry+e for a,b,c,e in busy):return False
        busy.append((u,v,rx,ry));return True
    if interval and not quick:
        lines=contours(*s.window(ch,bounds,limit=950),interval)
        places=[]
        for depth,path in lines:
            pts=path*[k,-k]+[x0,y0]
            d.line(list(map(tuple,pts)),fill='#173753',width=1)
            places.append((np.linalg.norm(np.diff(pts,axis=0),axis=1).sum(),depth,pts))
        for length,depth,pts in sorted(places,key=lambda a:-a[0]):
            if length<32 and not all_labels:continue
            for f in [.5,.25,.75,.1,.9]:
                u,v=pts[int(f*(len(pts)-1))]
                if (all_labels and 0<=u<w and 0<=v<h) or space(u,v,17,9):
                    text(d,(u,v),f'{depth:g}',11,'#173753',True,halo=2)
                    break
    if labels and not quick:
        cloud=s.clouds[ch]
        keep=(cloud[:,0]>=bounds[0])&(cloud[:,0]<=bounds[2])&(cloud[:,1]>=bounds[1])&(cloud[:,1]<=bounds[3])
        subset=cloud[keep]
        if len(subset):
            u=x0+subset[:,0]*k;v=y0-subset[:,1]*k
            cells=(u//89).astype(int)+(w//89+1)*(v//58).astype(int)
            mins=np.full(cells.max()+1,np.inf)
            np.minimum.at(mins,cells,subset[:,2])
            tied=np.flatnonzero(subset[:,2]==mins[cells])
            for i in tied[np.unique(cells[tied],return_index=True)[1]]:
                a,b=u[i],v[i]
                if not space(a,b,25,14):continue
                main,dec=f'{subset[i,2]:.1f}'.split('.')
                text(d,(a,b),main,15,'#0d2337',True,'rm',2)
                text(d,(a+1,b+5),dec,11,'#0d2337',True,'lm',2)
    if not decorate:return img
    length=10**math.floor(math.log10(95/k))
    for mult in [5,2,1]:
        if length*mult*k<=95: length*=mult;break
    d.line((12,h-10,12+k*length,h-10),fill='#193852',width=3)
    text(d,(12,h-22),f'{length:g} m',11,anchor='lm',halo=1)
    legend(img,s,style=style)
    return img

def scene(s,ch,w,h,az,tilt,zoom,ve,dx,dy,quick,style=None):
    # Orthographic triangulated height field. Rotate around a fixed model centre.
    xs,ys,g=relief.mesh(s,ch,quick,w)
    img=Image.new('RGB',(w,h),'white')
    if min(g.shape)<2:return img
    a,b=map(math.radians,(az,tilt))
    ca,sa,cb,sb=math.cos(a),math.sin(a),math.cos(b),math.sin(b)
    x,y=np.meshgrid(xs-s.center[0],ys-s.center[1])
    v=x*sa+y*ca
    # Local UTM coordinates. Use a single orthographic transform for the
    # box and surface. Depth is positive down from a horizontal zero plane.
    top=min(0.,float(s.lo));bottom=max(float(s.hi),top+.01)
    hx,hy=s.span/2
    pxspan=2*(abs(ca)*hx+abs(sa)*hy)
    pyspan=2*sb*(abs(sa)*hx+abs(ca)*hy)+(bottom-top)*ve*cb
    margin=min(60,max(20,h*.15))
    k=zoom*min(max(20,w-178)/pxspan,max(20,h-2*margin)/pyspan)
    factor=1 if quick else 2
    img=img.resize((w*factor,h*factor))
    draw=ImageDraw.Draw(img)
    ox=(w-45)/2+dx;oy=h/2+dy
    mid=(top+bottom)/2
    project=relief.camera(s,w,h,az,tilt,zoom,ve,dx,dy)
    px,py=project(x+s.center[0],y+s.center[1],g)
    def pos(i,j,depth):
        xx,yy=hx*i,hy*j
        return (ox+(xx*ca-yy*sa)*k,oy-((xx*sa+yy*ca)*sb+(mid-depth)*ve*cb)*k)
    def gridline(a,b,color='#c3d0db'):
        draw.line(tuple(t*factor for t in (*a,*b)),fill=color,width=factor)
    nearx=-1 if sa>=0 else 1
    neary=-1 if ca>=0 else 1
    for i in (-1,1):
        for d0 in (top,bottom):
            gridline(pos(i,-1,d0),pos(i,1,d0))
            gridline(pos(-1,i,d0),pos(1,i,d0))
        for j in (-1,1):gridline(pos(i,j,top),pos(i,j,bottom))
    if not quick:
        for t in (-.5,0,.5):
            gridline(pos(-1,t,bottom),pos(1,t,bottom),'#e4ecf0')
            gridline(pos(t,-1,bottom),pos(t,1,bottom),'#e4ecf0')
        for t in np.linspace(top,bottom,5)[1:-1]:
            gridline(pos(-nearx,-1,t),pos(-nearx,1,t),'#e0e8ee')
            gridline(pos(-1,-neary,t),pos(1,-neary,t),'#e0e8ee')
    cell=xs[1]-xs[0]
    i,j=np.where(np.isfinite(g[:-1,:-1])&np.isfinite(g[1:,1:])&np.isfinite(g[:-1,1:])&np.isfinite(g[1:,:-1]))
    i=i[:,None]+[0,0,1,1];j=j[:,None]+[0,1,1,0]
    X=px[i,j];Y=py[i,j]
    good=(X.max(1)>=0)&(Y.max(1)>=0)&(X.min(1)<w)&(Y.min(1)<h)
    order=np.flatnonzero(good)
    order=order[np.argsort(-v[i[order,0],j[order,0]])]
    opt=style or relief.defaults()
    ramp,lo,hi=relief.colors(s,opt)
    depths=g[i[order],j[order]]
    dz=(depths-depths[:,[0]])/cell
    gx=(dz[:,1]+dz[:,2]-dz[:,3])*.5
    gy=(dz[:,3]+dz[:,2]-dz[:,1])*.5
    lum=relief.illumination(gx,gy,opt)[:,None] if opt['shade'] else 1.
    polys=(np.stack([X[order],Y[order]],axis=2)*factor).round().astype(int)
    tri=np.array([[0,1,2],[0,2,3]])
    rgb=ramp[(np.clip((depths[:,tri].mean(2)-lo)/max(.00001,hi-lo),0,1)*511).astype(int)]
    shades=np.clip(rgb*(lum[:,:,None] if opt['shade'] else 1.),0,255).astype('u1')
    for pts,col in zip(polys[:,tri].reshape(-1,6).tolist(),shades.reshape(-1,3).tolist()):
        draw.polygon(pts,fill=tuple(col))
    if factor==2:img=img.resize((w,h),Image.Resampling.LANCZOS)
    d=ImageDraw.Draw(img)
    leftx=-1 if ca>=0 else 1
    lefty=1 if sa>=0 else -1
    def lab(pt,txt,dx=0,dy=0,anchor='mm',c='#34546b',bold=False):
        text(d,(pt[0]+dx,pt[1]+dy),txt,12,c,bold,anchor,2)
    a0=pos(leftx,lefty,top);a1=pos(leftx,lefty,bottom)
    d.line([a0,a1],fill='#135d87',width=2)
    if a1[1]-a0[1]>=31:
        for depth in np.linspace(top,bottom,5 if a1[1]-a0[1]>96 else 2):
            pt=pos(leftx,lefty,depth)
            d.line([pt,(pt[0]-4,pt[1])],fill='#135d87')
            lab(pt,f'{depth:.2f}',-7,0,'rm')
    else:
        lab(a0,f'{top:.2f}',-6,-6,'rm')
        lab(a1,f'{bottom:.2f}',-6,8,'rm')
    lab(a0,'Z ↓',-8,-23 if a1[1]-a0[1]<31 else -15,'rm','#135d87',True)
    for n,(start,end,label,col) in enumerate([
        (pos(-1,neary,bottom),pos(1,neary,bottom),'X  East','#8a4b23'),
        (pos(nearx,-1,bottom),pos(nearx,1,bottom),'Y  North','#00796e')]):
        d.line([start,end],fill=col,width=2)
        vx,vy=end[0]-start[0],end[1]-start[1]
        length=math.hypot(vx,vy)
        if length<58:continue
        nx,ny=-vy/length,vx/length
        if nx*(start[0]-ox)+ny*(start[1]-oy)<0:nx,ny=-nx,-ny
        for t in ([.18,.82] if length>260 and h>255 else []):
            midpt=start[0]+vx*t,start[1]+vy*t
            lab(midpt,f'{s.origin[n]+s.span[n]*t:.0f}',nx*33,ny*20,c=col)
        lab(((start[0]+end[0])/2,(start[1]+end[1])/2),label,nx*32,ny*20,c=col,bold=True)
    text(d,(10,h-11),f'XY (m)    Z depth (m)    ×{ve:g}',11,anchor='lm',halo=2)
    legend(img,s,az,style)
    return img
