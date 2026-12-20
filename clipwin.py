"""Transfer a Windows device-independent bitmap directly to the clipboard."""
import io,sys

def dib(image):
    stream=io.BytesIO()
    image.convert('RGB').save(stream,format='BMP')
    return stream.getvalue()[14:]

def copy_image(image,owner):
    if sys.platform!='win32':raise OSError('Image clipboard requires Windows. Use PNG on this platform.')
    import ctypes as ct
    from ctypes import wintypes as w
    k,u=ct.windll.kernel32,ct.windll.user32
    for fn,args,restype in [(k.GlobalAlloc,[w.UINT,ct.c_size_t],w.HANDLE),
        (k.GlobalLock,[w.HANDLE],ct.c_void_p),(k.GlobalUnlock,[w.HANDLE],w.BOOL),
        (k.GlobalFree,[w.HANDLE],w.HANDLE),(u.OpenClipboard,[w.HWND],w.BOOL),
        (u.SetClipboardData,[w.UINT,w.HANDLE],w.HANDLE)]:
        fn.argtypes=args;fn.restype=restype
    data=dib(image)
    handle=k.GlobalAlloc(2,len(data))
    if not handle:raise MemoryError('Clipboard allocation failed.')
    try:
        ptr=k.GlobalLock(handle)
        if not ptr:raise ct.WinError()
        try:ct.memmove(ptr,data,len(data))
        finally:k.GlobalUnlock(handle)
        if not u.OpenClipboard(owner):raise OSError('Clipboard is busy. Please try again.')
        try:
            if not u.EmptyClipboard() or not u.SetClipboardData(8,handle):raise ct.WinError()
            handle=None
        finally:u.CloseClipboard()
    finally:
        if handle:k.GlobalFree(handle)
