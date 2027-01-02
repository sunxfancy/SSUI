import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import * as T from "three";
import {controls, decodeHuman} from "../src/human.js";
import {sample, validate} from "../../../packages/film-engine/index.js";

test("Anny skin, joint lengths, world-space rebind and independent roles",()=>{
  const data=readFileSync(new URL("../public/anny/adult.bin",import.meta.url));
  const human=decodeHuman(Uint8Array.from(data).buffer);
  const root=new T.Group(), actor=human(root,0xffffff);
  const body=Object.fromEntries(Object.entries(controls).map(([k,v])=>[k,v[3]??0]));
  root.position.set(3,0,-1);
  root.rotation.y=1;
  root.updateMatrixWorld();
  function fit(height,arm) {
    actor.fit({...body,height,arm});
    actor.apply();
    root.updateMatrixWorld(true);
    const mesh=root.children.find(o=>o.isSkinnedMesh);
    assert.equal(mesh.skeleton.bones.length,104);
    mesh.geometry.computeBoundingBox();
    const box=mesh.geometry.boundingBox;
    assert.ok(Math.abs(box.max.y-height/100)<1e-5 && Math.abs(box.min.y)<1e-5);
    assert.equal(actor.joints.length,18);
    for (let i=0;i<mesh.geometry.attributes.position.count;i+=31) {
      const v=mesh.getVertexPosition(i,new T.Vector3());
      assert.ok(v.length()<2.4);
    }
    const joint=i=>actor.joints[i].getWorldPosition(new T.Vector3());
    return joint(2).distanceTo(joint(4));
  }
  const short=fit(175,-65);
  assert.ok(fit(175,65)>short);
  assert.ok(fit(190,65)>short);
  const p=sample();
  p.bodies={lead:body,partner:{height:155}};
  validate(p);
  p.bodies.lead.height=-1;
  assert.throws(()=>validate(p));
});

test("SMPL-X joint positions resample and preserve anatomical side",async()=>{
  const {importSmplJoints}=await import("../src/motion.js");
  const joints=Array.from({length:2},(_,f)=>Array.from({length:22},(_,i)=>[f,i,0]));
  joints[0][18]=[1,16,0];
  const frames=importSmplJoints(JSON.stringify({fps:12,joints}));
  assert.equal(frames.length,4);
  assert.deepEqual(frames[0].RightArm,[1,0,0]);
  assert.deepEqual(frames[1].root,[.5,0,0]);
  assert.throws(()=>importSmplJoints('{"fps":24,"joints":[[]]}'));
});
