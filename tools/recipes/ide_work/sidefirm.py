import cv2,numpy as np,sys
a=cv2.imread(sys.argv[1]); hsv=cv2.cvtColor(a,cv2.COLOR_BGR2HSV); H,S,V=[hsv[...,i].astype(np.float32) for i in range(3)]
bg=((H>=80)&(H<=105)&(S>45)).astype(np.uint8)
n,l,_,_=cv2.connectedComponentsWithStats(bg); keep=np.zeros(n,bool)
for lab in set(l[0,:])|set(l[-1,:])|set(l[:,0])|set(l[:,-1]): keep[lab]=lab!=0
bg=keep[l]; fig=~cv2.dilate(bg.astype(np.uint8),np.ones((5,5),np.uint8)).astype(bool)
body=np.zeros_like(fig); body[800:,:]=True; body&=fig
skin=(H<25)&(S>50)&(V>90)
gear=body&~skin&(V<120)
# 1. cooler-than-front cast: pull dark cloth toward neutral charcoal
S2=np.where(gear,S*0.45,S)
# 2. near-black gear: compress dark values
V2=np.where(gear,V*float(sys.argv[3]),V)
o=cv2.cvtColor(np.dstack([H,S2,V2]).astype(np.uint8),cv2.COLOR_HSV2BGR).astype(np.float32)
# 3. firmer lines: deepen ink strokes on the body only
Vo=cv2.cvtColor(o.astype(np.uint8),cv2.COLOR_BGR2HSV)[...,2]
bh=cv2.morphologyEx(Vo,cv2.MORPH_BLACKHAT,np.ones((9,9),np.uint8)).astype(np.float32)
k=(np.clip((bh-6)/18,0,1)*(body&~skin))[...,None]*float(sys.argv[4])
o=o*(1-k)+np.array([18,16,16],np.float32)*k
cv2.imwrite(sys.argv[2],np.clip(o,0,255).astype(np.uint8))
