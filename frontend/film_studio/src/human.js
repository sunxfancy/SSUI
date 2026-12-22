import * as T from "three";

export const controls = {
  height: ["身高", 145, 205, 175],
  gender: ["体型 · 女 → 男", 0, 100, 60],
  weight: ["体重", 0, 100, 50],
  muscle: ["肌肉", 0, 100, 50],
  torso: ["躯干宽度"], waist: ["腰围"], hips: ["胯宽"],
  arm: ["手臂长度"], leg: ["腿长"],
  head: ["头宽"], jaw: ["下颌宽度"], nose: ["鼻部深度"],
};

export async function loadHuman() {
  const response = await fetch(import.meta.env.BASE_URL + "anny/adult.bin");
  if (!response.ok) throw Error("Anny 人体资源读取失败");
  return decodeHuman(await response.arrayBuffer());
}

export function decodeHuman(data) {
  let offset = 4;
  function take(Type, n) {
    const array = new Type(data, offset, n);
    offset += array.byteLength;
    return array;
  }
  const meta = JSON.parse(new TextDecoder().decode(take(Uint8Array, new DataView(data).getUint32(0,true))));
  const {vertices:n, bones, parents, local} = meta;
  const ids = take(Uint8Array, n*4);
  const weights = take(Float32Array, n*4);
  const indices = take(Uint16Array, meta.indices);
  const shapes = Array.from({length:18+local.length*2}, () => take(Int16Array, 3*(n+bones.length)));
  if (meta.version !== 1 || offset !== data.byteLength) throw Error("Anny 人体资源版本不匹配");

  // Trilinear interpolation of the adult phenotype grid. Local changes are
  // signed displacements from the same neutral rest pose, including pivots.
  function shape(params) {
    const xyz = new Float32Array(shapes[0].length);
    function add(i, amount) {
      if (!amount) return;
      const src = shapes[i];
      for (let j=0; j<xyz.length; j++) xyz[j] += src[j]*amount;
    }
    for (let i=0;i<18;i++) {
      const g = Math.floor(i/9), m = Math.floor(i/3)%3, w = i%3;
      const mix = (v,k) => Math.max(0,1-Math.abs(v-k));
      add(i, mix(params.gender/100,g)*mix(params.muscle/50,m)*mix(params.weight/50,w));
    }
    local.forEach((key,i) => add(18+i*2+Number(params[key]>0),Math.abs(params[key])/100));
    let floor=Infinity, top=-Infinity;
    for(let j=1;j<3*n;j+=3) {
      floor=Math.min(floor,xyz[j]);
      top=Math.max(top,xyz[j]);
    }
    const scale=params.height/100/(top-floor);
    for(let j=0;j<xyz.length;j++) xyz[j]=(xyz[j]-(j%3===1?floor:0))*scale;
    return xyz;
  }

  return function human(root, color) {
    const geometry = new T.BufferGeometry();
    const attr = (a,k) => new T.BufferAttribute(a,k);
    geometry.setIndex(attr(indices,1));
    geometry.setAttribute("skinIndex",attr(ids,4));
    geometry.setAttribute("skinWeight",attr(weights,4));
    const pos = attr(new Float32Array(n*3),3);
    geometry.setAttribute("position",pos);
    const material = new T.MeshStandardMaterial({color,roughness:.78});
    const mesh = new T.SkinnedMesh(geometry,material);
    mesh.castShadow=mesh.receiveShadow=true;
    mesh.frustumCulled=false;
    const nodes = bones.map(name => Object.assign(new T.Bone(),{name}));
    nodes.forEach((node,i) => (nodes[parents[i]] || mesh).add(node));
    const bone = name => nodes[bones.indexOf(name)];
    const skeleton = new T.Skeleton(nodes);
    const face = bone("head");
    const nose = new T.Group();
    face.add(nose);
    const ears = [-1,1].map(() => new T.Group());
    face.add(...ears);
    const joints = [nose,bone("neck01")];
    const arms=[], legs=[], drivers=[];
    // Motion layers use vertical zero axes. Keep their controls separate
    // from Anny's A-pose so BVH, IK and manual keys use the same convention.
    for(const [kind, list] of [["arm",arms],["leg",legs]]) {
      for(const side of ["R","L"]) {
        const a=bone("upper"+kind+"01."+side);
        const b=bone("lower"+kind+"01."+side);
        const c=bone((kind==="arm"?"wrist.":"foot.")+side);
        joints.push(a,b,c);
        const driver=new T.Group(), child=new T.Group();
        root.add(driver);
        driver.add(child);
        driver.userData[kind==="arm"?"elbow":"knee"]=child;
        list.push(driver);
        drivers.push({a,b,c,driver,child});
      }
    }
    joints.push(bone("eye.R"),bone("eye.L"),...ears);
    const down=new T.Vector3(0,-1,0);
    const rest = (v) => new T.Quaternion().setFromUnitVectors(v.clone().normalize(),down);
    let previous;
    function fit(params) {
      const key=JSON.stringify(params);
      if(key===previous) return;
      const xyz=shape(params);
      pos.array.set(xyz.subarray(0,n*3));
      pos.needsUpdate=true;
      geometry.computeVertexNormals();
      const points=nodes.map((_,i)=>new T.Vector3().fromArray(xyz,3*(n+i)));
      const point=node=>points[nodes.indexOf(node)];
      nodes.forEach((node,i)=>{
        node.quaternion.identity();
        node.position.copy(points[i]);
        if(parents[i]>=0) node.position.sub(points[parents[i]]);
      });
      const eye=point(bone("eye.L")).clone().sub(point(face));
      nose.position.set(0,eye.y-.025,eye.z+.036+params.nose*.00008);
      ears.forEach((o,i)=>o.position.set((i?1:-1)*eye.x*2.5,eye.y-.015,0));
      for(const d of drivers) {
        const upper=point(d.b).clone().sub(point(d.a));
        const lower=point(d.c).clone().sub(point(d.b));
        d.driver.position.copy(point(d.a));
        d.child.position.set(0,-upper.length(),0);
        d.driver.userData.lengths=[upper.length(),lower.length()];
        d.upper=rest(upper);
        d.lower=rest(lower);
      }
      // Inverse binds remain in mesh space even when refitting a moving actor.
      root.remove(mesh);
      mesh.updateMatrixWorld(true);
      skeleton.calculateInverses();
      mesh.bind(skeleton,new T.Matrix4());
      root.add(mesh);
      previous=key;
    }
    function apply() {
      for(const d of drivers) {
        d.a.quaternion.copy(d.driver.quaternion).multiply(d.upper);
        d.b.quaternion.copy(d.upper).invert().multiply(d.child.quaternion).multiply(d.lower);
      }
    }
    root.add(mesh);
    return {arms,legs,face,joints,fit,apply};
  };
}
