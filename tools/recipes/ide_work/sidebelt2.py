import cv2,numpy as np,sys
a=cv2.imread(sys.argv[1]); hsv=cv2.cvtColor(a,cv2.COLOR_BGR2HSV); H,S,V=[hsv[...,i].astype(int) for i in range(3)]
teal=(H>=80)&(H<=105)&(S>45); skin=(H<25)&(S>50)&(V>90)
y0,y1,x0,x1=1842,1914,1290,1600
o=a.astype(np.float32); band=np.zeros(a.shape[:2],np.float32); fill=np.zeros_like(o)
for x in range(x0,x1):
    d=int(round(7*np.sin(np.pi*(x-x0)/(x1-x0))))   # slight wrap round the waist
    t,b=y0+d,y1+d; band[t:b,x]=1
    fill[t:b,x]=(22,22,24); fill[t:(t+b)//2,x]=(34,34,37); fill[t+4:t+8,x]=(58,58,62)
    fill[t:t+3,x]=(12,12,14); fill[b-3:b,x]=(12,12,14)
    for kx in (1400,1500):
        if kx<=x<kx+22: fill[t+2:b-2,x]=(12,12,14) if (x<kx+3 or x>=kx+19) else (40,40,43)
band[teal|skin]=0
band=cv2.morphologyEx(band,cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
ramp=np.clip((np.arange(a.shape[1])-x0)/14,0,1)[None,:]   # soft end where it slips behind the arm
m=(cv2.GaussianBlur(band,(0,0),0.9)*ramp)[...,None]; o=o*(1-m)+fill*m
# tattoo-like marks above the glove cuff
box=np.zeros(a.shape[:2],np.uint8); box[1948:1992,1205:1275]=1
mk=((V<160)&box.astype(bool)&~teal).astype(np.uint8)*255
mk=cv2.dilate(mk,np.ones((5,5),np.uint8))
o=cv2.inpaint(np.clip(o,0,255).astype(np.uint8),mk,6,cv2.INPAINT_TELEA)
cv2.imwrite(sys.argv[2],o)
# duty-belt buckle at the front end, as in front/tqf
o=cv2.imread(sys.argv[2]); d=0
cv2.rectangle(o,(1548,1846),(1592,1910),(52,52,56),-1); cv2.rectangle(o,(1556,1856),(1584,1900),(30,30,33),-1)
cv2.line(o,(1552,1850),(1588,1850),(88,88,92),2,cv2.LINE_AA)
cv2.rectangle(o,(1548,1846),(1592,1910),(12,12,14),3,cv2.LINE_AA)
cv2.imwrite(sys.argv[2],o)
