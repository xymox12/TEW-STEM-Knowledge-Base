import json,struct,sys,io
from PIL import Image
src,dst=sys.argv[1],sys.argv[2]; dmax=int(sys.argv[3]); nmax=int(sys.argv[4])
d=open(src,'rb').read(); jl=struct.unpack('<I',d[12:16])[0]; j=json.loads(d[20:20+jl])
bo=20+jl; bl=struct.unpack('<I',d[bo:bo+4])[0]; B=d[bo+8:bo+8+bl]
role={}
for m in j.get('materials',[]):
    pbr=m.get('pbrMetallicRoughness',{})
    if 'baseColorTexture' in pbr: role[j['textures'][pbr['baseColorTexture']['index']]['source']]='d'
    if 'normalTexture' in m: role[j['textures'][m['normalTexture']['index']]['source']]='n'
    if 'emissiveTexture' in m: role[j['textures'][m['emissiveTexture']['index']]['source']]='e'
used=set(role)
newbin=bytearray(); newviews=[]
def add(b):
    while len(newbin)%4: newbin.append(0)
    off=len(newbin); newbin.extend(b); return off
imgview={i['bufferView'] for i in j.get('images',[]) if 'bufferView' in i}
vmap={}
for vi,v in enumerate(j['bufferViews']):
    if vi in imgview: continue
    nv=dict(v); nv['byteOffset']=add(B[v.get('byteOffset',0):v.get('byteOffset',0)+v['byteLength']]); nv['buffer']=0
    vmap[vi]=len(newviews); newviews.append(nv)
for a in j['accessors']:
    a['bufferView']=vmap[a['bufferView']]
for ii,im in enumerate(j.get('images',[])):
    v=j['bufferViews'][im['bufferView']]; raw=B[v.get('byteOffset',0):v.get('byteOffset',0)+v['byteLength']]
    img=Image.open(io.BytesIO(raw)); r=role.get(ii,'s')
    out=io.BytesIO()
    if r=='d':
        img=img.convert('RGB'); img.thumbnail((dmax,dmax),Image.LANCZOS); img.save(out,'JPEG',quality=82); mime='image/jpeg'
    elif r=='e':
        img=img.convert('RGB'); img.thumbnail((nmax,nmax),Image.LANCZOS); img.save(out,'PNG',optimize=True); mime='image/png'
    else:
        img=img.convert('RGB' if r=='n' else 'L'); img.thumbnail((nmax,nmax),Image.LANCZOS); img.save(out,'PNG',optimize=True); mime='image/png'
    newviews.append({'buffer':0,'byteOffset':add(out.getvalue()),'byteLength':len(out.getvalue())})
    im['bufferView']=len(newviews)-1; im['mimeType']=mime
# drop spec extras images? keep (small L png)
j['bufferViews']=newviews
while len(newbin)%4: newbin.append(0)
j['buffers']=[{'byteLength':len(newbin)}]
js=json.dumps(j,separators=(',',':')).encode()
while len(js)%4: js+=b' '
total=12+8+len(js)+8+len(newbin)
with open(dst,'wb') as f:
    f.write(struct.pack('<III',0x46546C67,2,total)); f.write(struct.pack('<II',len(js),0x4E4F534A)); f.write(js)
    f.write(struct.pack('<II',len(newbin),0x004E4942)); f.write(newbin)
print('images',len(j.get('images',[])),'roles',{k:list(role.values()).count(k) for k in 'dne'},'size MB',round(total/1e6,2))
