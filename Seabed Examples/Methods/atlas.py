"""Optional overview of the ideal surfaces. Requires matplotlib."""
from build import *
import matplotlib as mpl
mpl.use('Agg')
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap
from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator
cmap=LinearSegmentedColormap.from_list('sea',['#f9e7a5','#7bd2b4','#149da6','#22639a','#20234f'])
desc=[
['Shelf gradient 0.05°','Shelf gradient 0.10°','Oblique gradient ≈0.089°'],
['Spacing 18 m   /   Relief 0.50 m','Spacing 34 m   /   Relief 1.00 m','Spacing 26 m   /   Relief 1.50 m'],
['Wavelength 760 m   /   Height 1.50 m','Wavelength 203 m   /   Height 1.79 m','203 m waves + 10.14 m megaripples'],
['Wall gradient 4.5°','Wall gradient 12°','Wall gradient 24°'],
['Straight axis   /   50 m section','Bend amplitude 3 m','Bend amplitude 5 m']]
ref=['UN • Definition of the continental shelf, Fig. 2','Duce et al. (2016) • Geomorphology 265, 68–83','Van Dijk & Kleinhans (2005) • Compound sand waves in the North Sea','Li et al. • Submarine canyons on the northwest South China Sea margin','North River estuary • Journal of Physical Oceanography 49 (2019)']
with PdfPages(ROOT/'Seabed Atlas.pdf') as pdf:
 for i,name in enumerate(names):
    _,sp,n,h,titles=spec[i];width=n*sp
    f=plt.figure(figsize=(11.7,8.3));f.patch.set_facecolor('#f8faf9')
    def text(x,y,s,size=10,b=False,col='#16384c'):
        f.text(x,y,s,fontsize=size,weight='bold' if b else 'normal',color=col)
    text(.055,.935,'BATHYROOM     /     SEABED EXAMPLES                                     SYNTHETIC SURVEY     /     NS',10,True,'#00796f')
    text(.87,.935,f'0{i+1}   /   05',10,True)
    text(.055,.86,name,29,True)
    text(.055,.81,f'{n+1} main lines at {sp} m spacing     •     4 crosslines     •     0.50 m nominal sampling     •     Depth positive down',11)
    for k in range(3):
        left=.055+k*.315
        text(left,.748,code(i,k)+'   '+titles[k],13,True)
        text(left,.713,desc[i][k],9)
        x,y=np.meshgrid(np.linspace(0,width,401),np.linspace(0,h,601));z=bed(i,k,x,y)
        ax=f.add_axes([left,.387,.258,.295])
        im=ax.imshow(z,extent=[0,width,0,h],cmap=cmap,origin='lower',aspect='auto')
        ax.contour(x,y,z,levels=8,colors='white',linewidths=.42,alpha=.55)
        ax.tick_params(labelsize=8);ax.xaxis.set_major_locator(MaxNLocator(4));ax.yaxis.set_major_locator(MaxNLocator(4))
        c=f.colorbar(im,cax=f.add_axes([left,.324,.258,.014]),orientation='horizontal')
        c.ax.tick_params(labelsize=8);c.locator=MaxNLocator(4);c.update_ticks()
        ax=f.add_axes([left,.153,.258,.091])
        if i==1:xx=x[300];zz=z[300];tag='E–W'
        else:xx=y[:,200];zz=z[:,200];tag='S–N'
        ax.plot(xx,zz,color='#00796f',lw=1.5);ax.invert_yaxis();ax.grid(alpha=.2)
        ax.set_xlim(0,xx[-1]);ax.tick_params(labelsize=8);ax.yaxis.set_major_locator(MaxNLocator(3));ax.xaxis.set_major_locator(MaxNLocator(4))
        text(left,.258,tag+'   /   Centre profile',8,True)
        for a in [ax,c.ax]:
            for spine in a.spines.values():spine.set_visible(False)
    text(.055,.077,'Ideal bed before errors. Local axes and depth in metres. Each panel uses its own colour range. Horizontal scales vary by axis.',9)
    text(.055,.043,ref[i]+'    •    See Methods for the model assumptions and sources.',9,True,'#00796f')
    pdf.savefig(f);plt.close(f)
