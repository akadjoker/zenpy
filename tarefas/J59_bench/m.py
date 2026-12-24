import subprocess,resource,time,sys,shutil,os
Z="/media/projectos/projects/cpp/zenpy/build-release/bin/zen.45e63c1"
lua=next((shutil.which(x) for x in("lua5.4","lua","lua5.3") if shutil.which(x)),None)
jobs=[("zen objs",[Z,"objs.py"]),("zen same without new objects",[Z,"calls.py"]),("python objs",["python3","objs.py"])]
if lua: jobs.append((lua+" objs",[lua,"objs.lua"]))
best={}
for _ in range(7):
    for n,c in jobs:
        a=resource.getrusage(resource.RUSAGE_CHILDREN);o=subprocess.run(c,capture_output=True,text=True,timeout=30);b=resource.getrusage(resource.RUSAGE_CHILDREN)
        v=(b.ru_utime+b.ru_stime-a.ru_utime-a.ru_stime)*1000
        if n not in best or v<best[n][0]: best[n]=(v,o.stdout.strip(),o.stderr[:200])
for n,v in best.items(): print(n,"%.0f ms"%v[0],v[1:])
print("load",os.getloadavg())
