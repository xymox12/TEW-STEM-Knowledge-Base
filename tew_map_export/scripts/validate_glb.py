import os
import json,struct,sys,random,numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lmb_parse
import tew_lights
def load(p):
    d=open(p,'rb').read()
    m,v,l=struct.unpack_from('<4sII',d,0); assert m==b'glTF' and v==2 and l==len(d)
    jl,jt=struct.unpack_from('<I4s',d,12); assert jt==b'JSON' and jl%4==0
    j=json.loads(d[20:20+jl]); o=20+jl
    bl,bt=struct.unpack_from('<I4s',d,o); assert bt==b'BIN\0' and bl%4==0
    return j,d[o+8:o+8+bl]
CT={5126:('<f4',4),5123:('<u2',2),5125:('<u4',4)}; NC={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}
def acc(j,b,i):
    a=j['accessors'][i]; bv=j['bufferViews'][a['bufferView']]
    dt,sz=CT[a['componentType']]; n=NC[a['type']]
    assert bv['byteOffset']%4==0 and bv['byteOffset']+bv['byteLength']<=len(b)
    assert a['count']*n*sz==bv['byteLength'],(a,bv)
    return np.frombuffer(b,dtype=dt,count=a['count']*n,offset=bv['byteOffset']).reshape(a['count'],n)
def validate(p):
    j,b=load(p); assert j['buffers'][0]['byteLength']==len(b)
    for m in j['meshes']:
        for pr in m['primitives']:
            P=acc(j,b,pr['attributes']['POSITION']); a=j['accessors'][pr['attributes']['POSITION']]
            assert np.isfinite(P).all()
            assert np.allclose(P.min(0),a['min']) and np.allclose(P.max(0),a['max'])
            for k,v in pr['attributes'].items(): assert j['accessors'][v]['count']==len(P),k
            if 'NORMAL' in pr['attributes']:
                N=acc(j,b,pr['attributes']['NORMAL']); assert np.abs(np.linalg.norm(N,axis=1)-1).max()<1e-4
            I=acc(j,b,pr['indices']); assert I.max()<len(P) and len(I)%3==0 and len(I)>0
            assert 0<=pr['material']<len(j['materials'])
            assert 'JOINTS_0' not in pr['attributes'] and 'WEIGHTS_0' not in pr['attributes'], 'skinned mesh'
    assert 'skins' not in j, 'skins are not exported (static bind pose only)'
    # ---- emissive materials (stage 8b)
    mat_ext=set()
    for m in j.get('materials',[]):
        mat_ext.update((m.get('extensions') or {}).keys())
        f=m.get('emissiveFactor')
        if f is not None:
            assert len(f)==3 and all(0<=x<=1 for x in f), 'bad emissiveFactor %r' % f
        t=m.get('emissiveTexture')
        if t is not None:
            assert 0<=t['index']<len(j.get('textures',[])), 'bad emissiveTexture index'
        s=(m.get('extensions') or {}).get('KHR_materials_emissive_strength')
        if s is not None:
            assert s.get('emissiveStrength',0)>0, 'bad emissive strength'
    for ext in ('KHR_materials_emissive_strength','KHR_materials_specular'):
        if ext in mat_ext:
            assert ext in (j.get('extensionsUsed') or []), ext+' missing from extensionsUsed'
    # ---- lights (stage 8b)
    light_probs=tew_lights.check_gltf_lights(j)
    assert not light_probs, 'lights: '+'; '.join(light_probs[:4])
    inst=0
    for n in j['nodes']:
        if 'mesh' in n:
            assert n['mesh']<len(j['meshes'])
            if 'matrix' in n:
                assert len(n['matrix'])==16
            else:
                ext=(n.get('extensions') or {}).get('EXT_mesh_gpu_instancing')
                assert ext, 'mesh node without matrix and without instancing: %r' % n.get('name')
                counts=None
                for att,ai in ext['attributes'].items():
                    a=acc(j,b,ai); assert len(a)>0 and np.isfinite(a).all(), att
                    counts=counts or len(a); assert len(a)==counts, att
                ncur=ext['attributes'].get('ROTATION')
                if ncur is not None:
                    q=acc(j,b,ncur); assert np.abs(np.linalg.norm(q,axis=1)-1).max()<1e-4
                inst+=1
    emissive=sum(1 for m in j.get('materials',[]) if m.get('emissiveFactor') or m.get('emissiveTexture'))
    lights=len((j.get('extensions') or {}).get('KHR_lights_punctual',{}).get('lights',[]))
    print(p,'OK',len(j['accessors']),'accessors',len(j['bufferViews']),'views',
          ('instanced nodes %d' % inst) if inst else '',
          ('emissive %d' % emissive) if emissive else '',
          ('lights %d' % lights) if lights else '')
    return j,b
if __name__=='__main__':
    # usage: validate_glb.py FILE.glb [...]  [--crosscheck PLACEMENTS.json LMB_DIR]
    args=sys.argv[1:]; cc=None
    if '--crosscheck' in args:
        k=args.index('--crosscheck'); cc=args[k+1:k+3]; args=args[:k]+args[k+3:]
    for p in args: j,b=validate(p)
    if not cc: sys.exit(0)
    pj=json.load(open(cc[0])); pl=pj['placements']
    rows_mode=pj.get('axis_mode','rows')=='rows'   # world = M.T@v (rows, id Tech) or M@v (cols)
    byname={}
    for p in pl: byname.setdefault(p['name'],[]).append(p)
    random.seed(5); nodes=[n for n in j['nodes'] if 'mesh' in n and 'matrix' in n]; mx=0
    for n in random.sample(nodes,20):
        p=byname[n['name']][0]
        if p.get('lmb_resource'):
            want=lmb_parse.cache_name(p['lmb_resource'])
            assert want==p['lmb'], 'mesh key mismatch: %r != %r (%s)'%(p['lmb'],want,p['lmb_resource'])
        M=np.array(p['axis']).reshape(3,3); o=np.array(p['origin_render'])
        if rows_mode: M=M.T
        mp=os.path.join(cc[1],p['lmb'])
        if mp.endswith('.md6mesh'):
            import md6mesh_parse
            subs=md6mesh_parse.parse(mp)[1]
            for sm in subs: sm.name=sm.material
        else:
            _,subs,_,_=lmb_parse.parse(mp)
        # drawable subs by material: compare against matching primitives by position sets
        Mn=np.array(n['matrix']).reshape(4,4).T
        Rinv=np.linalg.inv(np.array([[1,0,0,0],[0,0,1,0],[0,-1,0,0],[0,0,0,1]]))
        W=[]
        for pr in j['meshes'][n['mesh']]['primitives']:
            P=acc(j,b,pr['attributes']['POSITION']).astype(float)
            h=np.c_[P,np.ones(len(P))]@Mn.T@Rinv.T
            W.append(h[:,:3])
        W=np.vstack(W)
        R=[]
        for s in subs:
            nm=s.name.lower()
            decal = nm.startswith('materials/leaking/') or nm.startswith('materials/splatter/') or 'bloodshader' in nm
            if nm.startswith('textures/common/') or 'clip' in nm or 'occluder' in nm or 'heathaze' in nm or decal or not s.verts or not list(s.triangles()): continue
            v=np.array(s.verts)[:,:3]; R.append((M@v.T).T/128+o/128)
        R=np.vstack(R); assert R.shape==W.shape
        e=np.abs(R-W).max(); mx=max(mx,e); print("  err %.3e"%e, np.abs(R).max())
    print('max abs err over 20 placements',mx)
