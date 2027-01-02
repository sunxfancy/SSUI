local camera, chair, key, model;
local frame = 0;
eve_init = function() {
    gfx.setBackgroundColor(0.065, 0.09, 0.13, 1.0);
    model = model3d.newModelDataFromFile("mesh.glb");
    print("meshes=" + model.getMeshCount() + " faces=" + model.getFaceCount(0) + "\n");
    local lo = [100.0,100.0,100.0], hi = [-100.0,-100.0,-100.0];
    for (local i = 0; i < model.getVertexCount(0); i++) {
        for (local j = 0; j < 3; j++) {
            local v = model.getVertexPosition(0,i,j);
            if (v < lo[j]) lo[j] = v;
            if (v > hi[j]) hi[j] = v;
        }
    }
    for (local j = 0; j < 3; j++) print("extent " + j + " = " + (hi[j]-lo[j]) + "\n");
    camera = eve.Camera3D();
    camera.setEye(2.3, 1.2, 3.2);
    camera.setTarget(0.0, 0.0, 0.0);
    camera.setUp(0.0, 1.0, 0.0);
    camera.setFov(38.0);
    camera.setAmbient(0.35,0.36,0.42);
    camera.setActive(true);
    key = eve.Light3D();
    key.setType("directional");
    key.setDirection(-0.6,-1.0,-0.4);
    key.setColor(1.0,0.93,0.85,2.0);
    key.setEnabled(true);
    chair = model3d.createRenderable(gfx,model,0);
    chair.setTint(0.82,0.55,0.30,1.0);
};
eve_update = function(dt) {
    frame++;
    if (frame == 2) gfx.saveFramePng("warmup.png");
    if (frame == 8) {
        print("capture=" + gfx.saveFramePng("chair.png") + "\n");
        print("BVHMESH_CAPTURE_COMPLETE\n");
    }
};
eve_render = function() {
    gfx.clear();
    gfx.render3D();
};
