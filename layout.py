"""Use outer window coordinates on Windows, including the native menu."""
import sys

def tiles(left,top,width,height,dual):
    w,h=width//2,height//2
    return [(left,top,w,h),(left+w,top,w,h),(left,top+h,w if dual else 2*w,h)]+([(left+w,top+h,w,h)] if dual else [])

def arrange(windows):
    root=windows[0]
    for win in windows:
        win.state('normal')
        win.deiconify()
    root.update_idletasks()
    if sys.platform=='win32':
        import ctypes as c
        from ctypes import wintypes as wt
        u=c.windll.user32
        u.GetAncestor.argtypes=[wt.HWND,wt.UINT]
        u.GetAncestor.restype=wt.HWND
        u.SetWindowPos.argtypes=[wt.HWND,wt.HWND,c.c_int,c.c_int,c.c_int,c.c_int,wt.UINT]
        rc=wt.RECT()
        if u.SystemParametersInfoW(48,0,c.byref(rc),0):
            grid=tiles(rc.left,rc.top,rc.right-rc.left,rc.bottom-rc.top,len(windows)==4)
            handles=[u.GetAncestor(win.winfo_id(),2) for win in windows]
            if all(handles) and all(u.SetWindowPos(hwnd,None,*pos,0x14) for hwnd,pos in zip(handles,grid)):
                return
    grid=tiles(0,0,root.winfo_screenwidth(),root.winfo_screenheight()-60,len(windows)==4)
    for win,(x,y,w,h) in zip(windows,grid):
        win.geometry(f'{max(1,w-18)}x{max(1,h-48-(25 if win is root else 0))}+{x}+{y}')

class Group:
    def __init__(self,app):
        self.app=app
        self.minimized=[]
        self.pending=False
        self.previous={}
        app.root.after(100,self.tick)
    def windows(self):
        return [self.app.root,self.app.ins.win]+[m.win for m in self.app.maps.values()]
    def tile(self):
        if self.minimized or self.app.root.state()=='iconic':
            self.pending=True
            return
        arrange(self.windows())
        self.app.redraw()
    def sync(self):
        states={w:w.state() for w in self.windows()}
        if self.minimized:
            if any(states.get(w) in ('normal','zoomed') for w in self.minimized):
                old,self.minimized=self.minimized,[]
                for w in old:
                    if states.get(w) in (None,'withdrawn'):continue
                    w.deiconify()
                    if self.previous.get(w)=='zoomed':w.state('zoomed')
                if self.pending:
                    self.pending=False
                    self.tile()
                    self.app.root.after(160,self.app.maps[0].fit)
                self.app.redraw()
        elif 'iconic' in states.values():
            self.minimized=[w for w,s in states.items() if s!='withdrawn']
            for w in self.minimized:
                if states[w]!='iconic':w.iconify()
        else:self.previous=states
    def tick(self):
        try:self.sync()
        finally:self.app.root.after(100,self.tick)
