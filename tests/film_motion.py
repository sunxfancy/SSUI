"""Measure generated video with an independent COCO keypoint estimator."""
import hashlib
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np
import onnxruntime as ort

DIR = Path("output/film-real/cinema")
MODEL = Path("models/film-pose.onnx")
SHA = "04f6d2416266f2aba6c5ba8b26de33ed9eba3279f972ac02e33f9f1366547586"


def landmarks(session, frame):
    h,w = frame.shape[:2]
    size = 640
    scale = size/max(w,h)
    nw,nh = round(w*scale),round(h*scale)
    x,y = (size-nw)//2,(size-nh)//2
    canvas = np.full((size,size,3),114,dtype=np.uint8)
    canvas[y:y+nh,x:x+nw] = cv2.resize(frame,(nw,nh))
    rgb = np.ascontiguousarray(canvas[:,:,::-1].transpose(2,0,1)[None],dtype=np.float32)/255
    raw = session.run(None,{session.get_inputs()[0].name:rgb})[0][0]
    if raw.shape[0]==56:
        raw=raw.T
    assert raw.shape[1]==56,raw.shape
    best=raw[raw[:,4].argmax()]
    pose=best[5:].copy().reshape(17,3)
    pose[:,:2]=(pose[:,:2]-[x,y])/[nw,nh]
    return pose if best[4]>.4 else np.zeros_like(pose)


def field_motion(gray):
    """Estimate apparent pan and zoom outside the center. Not a 3D camera solve."""
    h,w = gray[0].shape
    mask = np.full((h,w),255,np.uint8)
    mask[h//6:,:] = 0
    mask[:,:w//5] = mask[:,4*w//5:] = 255
    dx, zoom, valid = 0., 1., 0
    for before,after in zip(gray,gray[1:]):
        src = cv2.goodFeaturesToTrack(before,300,.01,6,mask=mask)
        if src is None:
            continue
        dst, status, _ = cv2.calcOpticalFlowPyrLK(before,after,src,None)
        ok = status.ravel()==1
        if ok.sum()<8:
            continue
        m,inliers = cv2.estimateAffinePartial2D(src[ok],dst[ok],ransacReprojThreshold=2.)
        if m is None or inliers.sum()<max(8,.5*ok.sum()):
            continue
        dx += float(m[0]@[w/2,h/2,1]-w/2)/w
        zoom *= float(np.hypot(*m[0,:2]))
        valid += 1
    return dict(valid_pairs=valid, horizontal_widths=round(dx,3), scale=round(zoom,3))


def evaluate(name, session):
    cap=cv2.VideoCapture(str(DIR/f"{name}.mp4"))
    points=[]
    gray=[]
    while True:
        ok,image=cap.read()
        if not ok:
            break
        points.append(landmarks(session,image))
        gray.append(cv2.cvtColor(image,cv2.COLOR_BGR2GRAY))
    cap.release()
    with ZipFile(DIR/f"{name}.zip") as z:
        frames=json.loads(z.read("camera.json"))["samples"]
    assert len(frames)==len(points)
    points=np.array(points)
    results={"periphery":field_motion(gray)}
    widths=np.abs(points[:,5,0]-points[:,6,0])
    visible=(points[:,5,2]>.4)&(points[:,6,2]>.4)
    if visible[0] and visible[-1] and widths[0]>.01:
        def span(frame):
            a=frame["actors"][0]
            if a[5]["uv"] and a[2]["uv"]:
                return abs(a[5]["uv"][0]-a[2]["uv"][0])
        if span(frames[0]) and span(frames[-1]):
            results["shoulder_scale"]=dict(
                expected=round(span(frames[-1])/span(frames[0]),3),
                observed=round(float(widths[-1]/widths[0]),3))
    for title,detected,expected,axis in [
            ("nose_x",0,0,0),("nose_y",0,0,1),
            ("wrist_screen_right_y",9,7,1),("wrist_screen_left_y",10,4,1),
            ("shoulder_screen_right_x",5,5,0),("shoulder_screen_left_x",6,2,0)]:
        target=np.array([(f["actors"][0][expected]["uv"] or [np.nan]*2)[axis]
                         for f in frames])/[960,540][axis]
        observed=points[:,detected,axis]
        valid=(points[:,detected,2]>.4)&np.isfinite(target)
        row={"frames":int(valid.sum())}
        if valid.sum()>=3:
            x,y=target[valid],observed[valid]
            row.update(expected_delta=round(float(x[-1]-x[0]),3),
                       observed_delta=round(float(y[-1]-y[0]),3),
                       mean_abs_error=round(float(np.mean(abs(y-x))),3))
            if x.std()>.01 and y.std()>.01:
                row["correlation"]=round(float(np.corrcoef(x,y)[0,1]),3)
        results[title]=row
    print(name,results)
    (DIR/f"{name}-motion.json").write_text(json.dumps(dict(
        metrics=results,normalized_coco=points.tolist()),indent=2))


if __name__=="__main__":
    assert hashlib.sha256(MODEL.read_bytes()).hexdigest()==SHA
    options=ort.SessionOptions()
    options.intra_op_num_threads=2
    session=ort.InferenceSession(str(MODEL),options,providers=["CPUExecutionProvider"])
    for shot in sys.argv[1:] or ["wave-wide","pan","close-natural"]:
        evaluate(shot,session)
