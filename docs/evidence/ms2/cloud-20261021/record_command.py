import subprocess,sys,json,datetime,pathlib
name=sys.argv[1]; command=sys.argv[2:]
p=pathlib.Path('/workspace/AC215_FurCast/docs/evidence/ms2/cloud-20261021')
r=subprocess.run(command,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(p/(name+'.log')).write_text(r.stdout)
(p/(name+'.json')).write_text(json.dumps({'command':command,'exit_code':r.returncode,'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()},indent=2)+'\n')
print(name,'exit',r.returncode); print(r.stdout[-4500:])
