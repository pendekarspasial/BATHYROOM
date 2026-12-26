#define UNICODE
#include <windows.h>
static wchar_t dir[32768],path[32832],logpath[32768];
int WINAPI WinMain(HINSTANCE h, HINSTANCE prev, LPSTR args,int show){
 DWORD n=GetModuleFileNameW(NULL,dir,32768);
 while(n && dir[n-1]!=L'\\')n--;
 if(!n)return 1;
 dir[n]=0;
 SetCurrentDirectoryW(dir);
 #define ENV(var,sub) lstrcpyW(path,dir);lstrcatW(path,sub);SetEnvironmentVariableW(var,path)
 ENV(L"TCL_LIBRARY",L"runtime\\tcl\\tcl8.6");
 ENV(L"TK_LIBRARY",L"runtime\\tcl\\tk8.6");
 ENV(L"PROJ_DATA",L"runtime\\packages\\pyproj\\proj_dir\\share\\proj");
 ENV(L"GDAL_DATA",L"runtime\\packages\\rasterio\\gdal_data");
 lstrcpyW(path,dir);lstrcatW(path,L"runtime\\python.exe");
 STARTUPINFOW si={0};si.cb=sizeof(si);
 PROCESS_INFORMATION pi={0};
 wchar_t cmd[]=L"python.exe -B bathyroom.py";
 SECURITY_ATTRIBUTES sa={sizeof(sa),NULL,TRUE};
 GetTempPathW(32000,logpath);lstrcatW(logpath,L"Bathyroom-startup.log");
 HANDLE file=CreateFileW(logpath,GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE,&sa,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
 if(file!=INVALID_HANDLE_VALUE){
   si.dwFlags=STARTF_USESTDHANDLES;si.hStdOutput=si.hStdError=file;
   si.hStdInput=CreateFileW(L"NUL",GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE,&sa,OPEN_EXISTING,0,NULL);
 }
 if(!CreateProcessW(path,cmd,NULL,NULL,TRUE,CREATE_NO_WINDOW,NULL,dir,&si,&pi)){
   MessageBoxW(NULL,L"Extract the complete ZIP first. The portable runtime must be beside the launcher.",L"BATHYROOM 2.0.1",MB_ICONERROR);return 1;
 }
 WaitForSingleObject(pi.hProcess,INFINITE);DWORD code=0;GetExitCodeProcess(pi.hProcess,&code);
 if(code) MessageBoxW(NULL,L"Check %TEMP%\\Bathyroom-startup.log for details.",L"BATHYROOM 2.0.1",MB_ICONERROR);
 return code;
}
