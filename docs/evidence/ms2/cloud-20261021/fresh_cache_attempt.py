import pathlib,tempfile,subprocess,shutil,json
root=pathlib.Path('/workspace/AC215_FurCast'); dvc='/workspace/furcast-tools/bin/dvc'
pointers=['raw/pawpularity.zip.dvc','results/pawpularity/delivery.dvc','results/pawpularity/reference.dvc','results/pawpularity/experiments/baseline_v1.dvc','results/adoption_prediction/prepared.dvc','results/adoption_prediction/experiments.dvc']
dest=pathlib.Path(tempfile.mkdtemp(prefix='furcast-gcs-empty-',dir='/workspace'))
subprocess.run(['git','init','-q',str(dest)],check=True); subprocess.run([dvc,'init','-v'],cwd=dest,check=True)
shutil.copyfile(root/'.dvc/config',dest/'.dvc/config')
for p in pointers:
 target=dest/p;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/p,target)
print('Independent consumer:',dest,flush=True);print('Cache exists before pull:',(dest/'.dvc/cache').exists(),flush=True)
r=subprocess.run([dvc,'pull',*pointers],cwd=dest);raise SystemExit(r.returncode)
