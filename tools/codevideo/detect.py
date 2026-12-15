# Детекция и трекинг объектов в кадрах клипов: clips/sNN/%04d.jpg -> tracks.json
# YOLOX (машины, люди, мотоциклы...) + YuNet (лица), простое сопоставление по IoU + сглаживание.
import cv2, numpy as np, json, os, sys, glob
M = sys.argv[1]  # папка моделей
CL = sys.argv[2]  # папка clips
NAMES = {0: 'person', 1: 'bicycle', 2: 'car', 3: 'moto', 5: 'bus', 7: 'truck', 9: 'light'}
net = cv2.dnn.readNet(os.path.join(M, 'yolox.onnx'))
face = cv2.FaceDetectorYN.create(os.path.join(M, 'yunet.onnx'), '', (720, 1280), 0.7, 0.3, 50)
S = 640
grids, strides = [], []
for st in (8, 16, 32):
    hs, ws = S // st, S // st
    xv, yv = np.meshgrid(np.arange(ws), np.arange(hs))
    grids.append(np.stack((xv, yv), 2).reshape(1, -1, 2)); strides.append(np.full((1, hs * ws, 1), st))
grids = np.concatenate(grids, 1); strides = np.concatenate(strides, 1)

def yolox(img):
    h, w = img.shape[:2]; r = min(S / h, S / w)
    pad = np.full((S, S, 3), 114, np.uint8); pad[:int(h * r), :int(w * r)] = cv2.resize(img, (int(w * r), int(h * r)))
    blob = cv2.dnn.blobFromImage(pad, 1.0, (S, S), swapRB=False).astype(np.float32)
    net.setInput(blob); o = net.forward()[0]
    o[:, :2] = (o[:, :2] + grids[0]) * strides[0]; o[:, 2:4] = np.exp(o[:, 2:4]) * strides[0]
    sc = o[:, 4:5] * o[:, 5:]; cls = sc.argmax(1); conf = sc.max(1)
    keep = conf > 0.35
    b = o[keep, :4] / r; cls = cls[keep]; conf = conf[keep]
    boxes = [[float(x - bw / 2), float(y - bh / 2), float(bw), float(bh)] for x, y, bw, bh in b]
    idx = cv2.dnn.NMSBoxes(boxes, conf.tolist(), 0.35, 0.45)
    out = []
    for i in (idx.flatten() if len(idx) else []):
        c = int(cls[i])
        if c in NAMES: out.append(boxes[i] + [NAMES[c], float(conf[i])])
    return out

def faces(img):
    face.setInputSize((img.shape[1], img.shape[0])); _, f = face.detect(img)
    return [[float(a[0]), float(a[1]), float(a[2]), float(a[3]), 'face', float(a[-1])] for a in (f if f is not None else [])]

def iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1]); x2, y2 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    i = max(0, x2 - x1) * max(0, y2 - y1); return i / (a[2] * a[3] + b[2] * b[3] - i + 1e-6)

res = {}
for d in sorted(glob.glob(os.path.join(CL, 's[0-9][0-9]'))):
    name = os.path.basename(d); files = sorted(glob.glob(d + '/*.jpg'))
    tracks = []  # each: {id, cls, box, last, hist}
    frames = []; nid = 0
    for k, f in enumerate(files):
        img = cv2.imread(f)
        det = yolox(img) + faces(img)
        cur = []
        used = set()
        for dt in sorted(det, key=lambda x: -x[2] * x[3]):
            best, bi = 0.25, None
            for t in tracks:
                if t['id'] in used or k - t['last'] > 6: continue
                v = iou(t['box'], dt)
                if v > best: best, bi = v, t
            if bi is None:
                bi = {'id': nid, 'cls': dt[4], 'box': dt[:4], 'last': k, 'age': 0}; nid += 1; tracks.append(bi)
            else:  # сглаживание
                bi['box'] = [0.55 * p + 0.45 * q for p, q in zip(bi['box'], dt[:4])]; bi['last'] = k
            bi['age'] += 1; used.add(bi['id'])
            cur.append([bi['id']] + [round(v, 1) for v in bi['box']] + [bi['cls'], round(dt[5], 2)])
        frames.append(cur)
    # оставить только устойчивые треки (видны >= 10 кадров)
    ages = {}
    for fr in frames:
        for o in fr: ages[o[0]] = ages.get(o[0], 0) + 1
    frames = [[o for o in fr if ages[o[0]] >= 10] for fr in frames]
    res[name] = frames
    big = sorted(ages.items(), key=lambda x: -x[1])[:5]
    print(name, len(files), 'tracks', len([a for a in ages.values() if a >= 10]), [(i, next(o[5] for fr in frames for o in fr if o[0] == i) if a >= 10 else '-', a) for i, a in big], flush=True)
json.dump(res, open(os.path.join(CL, 'tracks.json'), 'w'))
