#!/usr/bin/env python3
import os, sys, json, hashlib, subprocess

def check(cmd):
    return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0

def main():
    repo=os.environ['REPO']; runid=os.environ['RUN_ID']; art=os.environ['ART']; tag=os.environ['TAG']
    part_size=int(os.environ.get('PART_MB','1900'))*1024*1024
    notes=os.environ.get('NOTES','Latest main build set (split artifact zip). Reassemble: cat artifact.zip.part-* > artifact.zip; unzip artifact.zip; zstd -d userdata-root.img.zst')
    arts=json.loads(subprocess.check_output(['gh','api',f'repos/{repo}/actions/runs/{runid}/artifacts']).decode())['artifacts']
    match=[a for a in arts if a['name']==art]
    if not match:
        print('artifact not found:', [a['name'] for a in arts]); sys.exit(1)
    aid=match[0]['id']; size=match[0]['size_in_bytes']
    print('artifact', art, 'id', aid, 'size', size, flush=True)
    if not check(['gh','release','view',tag,'--repo',repo]):
        subprocess.check_call(['gh','release','create',tag,'--repo',repo,'--title','sheng macOS 27 latest (16k/8gb)','--notes',notes])
    p=subprocess.Popen(['gh','api',f'repos/{repo}/actions/artifacts/{aid}/zip'],stdout=subprocess.PIPE)
    h=hashlib.sha256(); idx=0; cur=bytearray(); total=0
    def upload(path):
        subprocess.check_call(['gh','release','upload',tag,path,'--repo',repo,'--clobber'])
    while True:
        chunk=p.stdout.read(8*1024*1024)
        if not chunk: break
        h.update(chunk); total+=len(chunk); cur.extend(chunk)
        while len(cur)>=part_size:
            part=bytes(cur[:part_size]); del cur[:part_size]
            name=f'artifact.zip.part-{idx:02d}'
            with open(name,'wb') as f: f.write(part)
            upload(name); os.remove(name); print('uploaded',name,len(part),flush=True); idx+=1
    if cur:
        name=f'artifact.zip.part-{idx:02d}'
        with open(name,'wb') as f: f.write(bytes(cur))
        upload(name); os.remove(name); print('uploaded',name,len(cur),flush=True); idx+=1
    rc=p.wait(); sha=h.hexdigest()
    with open('artifact.zip.sha256','w') as f: f.write(sha+'  artifact.zip\n')
    upload('artifact.zip.sha256')
    print('DONE total',total,'parts',idx,'sha256',sha,'zip_exit',rc,flush=True)

if __name__=='__main__':
    main()
