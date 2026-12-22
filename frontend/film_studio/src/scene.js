import * as T from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { pose, cameraAt } from "../../../packages/film-engine/index.js";
export function stage(canvas, human, getBody) {
  const scene = new T.Scene(),
    camera = new T.PerspectiveCamera(40, 16 / 9, 0.01, 80);
  const renderer = new T.WebGLRenderer({
    canvas,
    antialias: true,
    preserveDrawingBuffer: true,
  });
  renderer.setSize(960, 540, false);
  renderer.shadowMap.enabled = true;
  scene.background = new T.Color(0x243441);
  scene.add(new T.HemisphereLight(0xffeed5, 0x709ec9, 1.35));
  const sun = new T.DirectionalLight(0xffd6a0, 3.2);
  sun.position.set(-4, 6, 3);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  scene.add(sun);
  const rim = new T.DirectionalLight(0x8cdfff, 2);
  rim.position.set(2, 2, -3);
  scene.add(rim);
  function mesh(parent, shape, color, x, y, z) {
    const m = new T.Mesh(shape, new T.MeshStandardMaterial({ color }));
    m.position.set(x, y, z);
    m.castShadow = m.receiveShadow = true;
    parent.add(m);
    return m;
  }
  const box = (parent, x, y, z, w, h, d, c) =>
    mesh(parent, new T.BoxGeometry(w, h, d), c, x, y, z);
  const ball = (p, x, y, z, r, c) =>
    mesh(p, new T.SphereGeometry(r, 28, 20), c, x, y, z);
  const group = (p, x, y, z) => {
    const g = new T.Group();
    g.position.set(x, y, z);
    p.add(g);
    return g;
  };
  for (let i = -9; i <= 9; i++)
    box(
      scene,
      i * 0.55,
      -0.055,
      0,
      0.546,
      0.1,
      12,
      i % 2 ? 0x53423b : 0x493d39,
    );
  box(scene, 0, 2, -2.8, 12, 4, 0.1, 0x35505a);
  for (let i = 0; i < 4; i++)
    box(scene, -3 + i * 0.7, 2, -2.7, 0.62, 2.6, 0.08, 0xffe2b9);
  box(scene, 1, 0.78, 1, 1.65, 0.12, 0.85, 0x813d24);
  for (const x of [0.32, 1.68])
    for (const z of [0.7, 1.3])
      box(scene, x, 0.38, z, 0.08, 0.76, 0.08, 0x392824);
  const ring = mesh(
    scene,
    new T.TorusGeometry(0.065, 0.013, 20, 64),
    0xffbb33,
    1,
    0.854,
    1,
  );
  box(scene, 1.4, 1.025, 1.65, 0.52, 0.47, 0.12, 0x3c2820);
  ring.rotation.x = Math.PI / 2;
  ring.material.roughness = 0.18;
  ball(scene, 1, 0.873, 1.064, 0.019, 0xf4ffff);
  const actor = group(scene,0,0,0), partner = group(scene,0,0,0);
  const lead = human(actor,0x8ebcc6), other = human(partner,0xe7aa75);
  const { arms, legs, face, joints } = lead;
  // Inspection cameras see one actor and the shared lights. Production cameras
  // always stay on layer zero, including depth, thumbnails and export.
  actor.traverse(o=>o.layers.enable(1));
  partner.traverse(o=>o.layers.enable(2));
  scene.children.filter(o=>o.isLight).forEach(o=>o.layers.enableAll());
  const observer = camera.clone();
  observer.position.set(4, 4, 5);
  const orbit = new OrbitControls(observer, canvas);
  orbit.target.set(0, 1, 0);
  orbit.update();
  orbit.enabled = false;
  orbit.addEventListener("change", () => {
    if (orbit.enabled) renderer.render(scene, observer);
  });
  let last;
  function draw(project, f, id) {
    last = [project, f, id];
    const p = pose(project.poses, f);
    const body = getBody("lead");
    lead.fit(body);
    partner.visible = !!project.partner;
    if (partner.visible) {
      other.fit(getBody("partner"));
      other.arms.forEach((arm,i)=>arm.rotation.z=i ? .2 : -.2);
      other.apply();
      partner.position.set(project.partner[0], 0, project.partner[1]);
      partner.lookAt(p.x, 0, 0);
    }
    actor.position.set(p.x, 0, 0);
    actor.rotation.y = f < 48 ? 1.35 * (1 - Math.pow(f / 48, 5)) : 0.24;
    face.rotation.set(p.head,p.head,0);
    legs.forEach((l, i) => {
      l.rotation.set(
        f < 48 ? Math.sin((f * Math.PI) / 12) * 0.38 * (i ? 1 : -1) : 0,
        0,
        0,
      );
      l.userData.knee.rotation.set(0, 0, 0);
      arms[i].rotation.set(-l.rotation.x - (i ? p.arm : 0), 0, i ? .2 : -.2);
      arms[i].userData.elbow.rotation.set(0, 0, 0);
    });
    for (const layer of project.motionLayers || []) {
      const frame = layer.frames[f - layer.start];
      if (!frame || layer.muted) continue;
      const w = layer.weight;
      const align = (bone, axis, direction) => {
        const q = new T.Quaternion().setFromUnitVectors(
          axis,
          new T.Vector3(...direction).normalize(),
        );
        const local = bone.parent
          .getWorldQuaternion(new T.Quaternion())
          .invert()
          .multiply(q);
        bone.quaternion.slerp(local, w);
      };
      const down = new T.Vector3(0, -1, 0);
      if (layer.region !== "upper")
        actor.position.addScaledVector(new T.Vector3(...frame.root), w);
      if (layer.region !== "lower")
        align(face, new T.Vector3(0, 1, 0), frame.head);
      for (const [i, side] of ["Left", "Right"].entries()) {
        if (layer.region !== "upper") {
          align(legs[i], down, frame[side + "UpLeg"]);
          align(legs[i].userData.knee, down, frame[side + "Leg"]);
        }
        if (layer.region !== "lower") {
          align(arms[i], down, frame[side + "Arm"]);
          align(arms[i].userData.elbow, down, frame[side + "ForeArm"]);
        }
      }
    }
    let residual = null;
    const goal = project.reach;
    if (goal && f >= goal.start && f < goal.end) {
      const arm = arms[1];
      const direction = actor
        .worldToLocal(new T.Vector3(...goal.xyz))
        .sub(arm.position);
      const distance = direction.length();
      const [u,v] = arm.userData.lengths;
      const reach = T.MathUtils.clamp(distance,Math.abs(u-v),u+v);
      residual = Math.abs(distance-reach);
      const acos = x => Math.acos(T.MathUtils.clamp(x,-1,1));
      const bend = reach ? acos((reach*reach+u*u-v*v)/(2*reach*u)) : Math.PI/2;
      arm.quaternion.setFromUnitVectors(
        new T.Vector3(0, -1, 0),
        distance ? direction.normalize() : new T.Vector3(0, -1, 0),
      );
      arm.rotateX(bend);
      arm.userData.elbow.rotation.x = -acos((reach*reach-u*u-v*v)/(2*u*v));
    }
    lead.apply();
    const height = body.height/100;
    const [x, y, z, a, b, c, mm] = cameraAt(project, id, f);
    const follow = project.follow?.[id] ? actor.position.x : 0;
    camera.position.set(x + follow, y, z);
    camera.lookAt(a + follow, b, c);
    camera.setFocalLength(mm);
    camera.clearViewOffset();
    const target = project.targets?.[id];
    draw.warning = "";
    if (target) {
      const point = new T.Vector3(p.x, height/2, 0);
      if (!project.cameraLocks?.[id]) {
        camera.lookAt(point);
        camera.fov = T.MathUtils.clamp(
          T.MathUtils.radToDeg(
            2 *
              Math.atan(height/2 / (target[2] * camera.position.distanceTo(point))),
          ),
          5,
          115,
        );
        camera.setViewOffset(
          960,
          540,
          (0.5 - target[0]) * 960,
          (0.5 - target[1]) * 540,
          960,
          540,
        );
      }
      camera.updateMatrixWorld();
      const top = new T.Vector3(p.x, height, 0).project(camera);
      const bottom = new T.Vector3(p.x, 0, 0).project(camera);
      const center = point.project(camera);
      const error = Math.max(
        Math.abs((center.x + 1) / 2 - target[0]),
        Math.abs((1 - center.y) / 2 - target[1]),
        Math.abs((top.y - bottom.y) / 2 - target[2]),
      );
      if (error > 0.03)
        draw.warning = "构图偏差 " + (error * 100).toFixed(1) + "%";
    }
    renderer.render(scene, orbit.enabled ? observer : camera);
    return residual;
  }
  draw.inspect = (role, side) => {
    const subject=role==="lead" ? actor : partner;
    if (!subject.visible) throw Error("先在表演面板添加对话演员");
    observer.layers.set(role==='lead' ? 1 : 2);
    const height=getBody(role).height/100;
    orbit.target.copy(subject.position);
    orbit.target.y=height/2;
    const offset=new T.Vector3(side ? 1 : 0,0,side ? 0 : 1);
    offset.applyQuaternion(subject.quaternion).multiplyScalar(height*.6/Math.tan(observer.fov*Math.PI/360));
    observer.position.copy(orbit.target).add(offset);
    orbit.update();
  };
  draw.observe = (enabled) => {
    if(!enabled) observer.layers.set(0);
    orbit.enabled = enabled;
  };
  const depth = new T.ShaderMaterial({
    uniforms: { focus: { value: 1 } },
    vertexShader: `varying float distanceZ;
      #include <common>
      #include <skinning_pars_vertex>
      void main() {
        #include <begin_vertex>
        #include <skinbase_vertex>
        #include <skinning_vertex>
        vec4 eye = modelViewMatrix * vec4(transformed,1.);
        distanceZ = -eye.z;
        gl_Position = projectionMatrix * eye;
      }`,
    fragmentShader: `varying float distanceZ;
      uniform float focus;
      void main() {
        float v = 1.0 - smoothstep(0.12, 1.95, distanceZ / focus);
        gl_FragColor = vec4(vec3(v), 1.);
      }`,
  });
  draw.capture = (project, f, id, channel, focus) => {
    draw(project, f, id);
    camera.updateMatrixWorld();
    const projectJoint = (node) => {
      const world = node.getWorldPosition(new T.Vector3());
      const q = world.clone().project(camera);
      return {
        xyz: world.toArray(),
        uv: q.z < -1 || q.z > 1 ? null : [(1 + q.x) * 480, (1 - q.y) * 270],
      };
    };
    const actors = [joints.map(projectJoint)];
    if (partner.visible)
      actors.push(
        other.joints.map(projectJoint),
      );
    const bg = scene.background;
    try {
      if (channel === "depth") {
        scene.background = new T.Color(0);
        scene.overrideMaterial = depth;
        depth.uniforms.focus.value = focus;
      }
      renderer.render(scene, camera);
      return {
        image: canvas.toDataURL("image/png").split(",")[1],
        sample: {
          frame: f,
          actors,
          world: camera.matrixWorld.toArray(),
          projection: camera.projectionMatrix.toArray(),
        },
      };
    } finally {
      scene.background = bg;
      scene.overrideMaterial = null;
    }
  };
  draw.still = (project, f, id, copy) => {
    const saved = last;
    draw(project, f, id);
    renderer.render(scene, camera);
    const image = copy(canvas);
    if (saved) draw(...saved);
    return image;
  };
  return draw;
}
