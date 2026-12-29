import numpy as np, cv2, sys
from scipy.signal import medfilt
P=sys.argv[1]+'/'
f=cv2.imread(P+'front.png'); t=cv2.imread(P+'tqb.png'); b=cv2.imread(P+'back.png'); s=cv2.imread(P+'side.png')
# tqb crest from the front band
patch=cv2.resize(f[1238:1332,1898:1962],None,fx=0.85,fy=0.85)
m=np.zeros(patch.shape[:2],np.uint8); cv2.ellipse(m,(patch.shape[1]//2,patch.shape[0]//2),(patch.shape[1]//2-3,patch.shape[0]//2-3),0,0,360,255,-1)
t=cv2.seamlessClone(patch,t,m,(762,1262),cv2.NORMAL_CLONE)
# back band edge lines
h=cv2.cvtColor(b,cv2.COLOR_BGR2HSV).astype(int)
band=(h[...,0]>=24)&(h[...,0]<=48)&(h[...,1]>100)&(h[...,2]>70)
xs,tops,bots=[],[],[]
for x in range(675,945):
    ys=np.nonzero(band[1150:1430,x])[0]
    if len(ys)>80: xs.append(x); tops.append(1150+ys.min()); bots.append(1150+ys.max())
tops=medfilt(np.array(tops,float),21); bots=medfilt(np.array(bots,float),21)
m=np.zeros(b.shape[:2],np.float32)
for x,t0,b0 in zip(xs,tops,bots): m[int(t0+6):int(t0+11),x]=1; m[int(b0-11):int(b0-6),x]=1
m=cv2.GaussianBlur(m,(0,0),0.8)[...,None]
b=np.clip(b*(1-m)+np.array([22,28,24],np.float32)*m,0,255).astype(np.uint8)
# side goatee: soft brown tone under the lip + darker strokes
x0,x1,y0,y1=1440,1545,612,712; c=s[y0:y1,x0:x1].astype(np.float32)
Vc=cv2.cvtColor(s[y0:y1,x0:x1],cv2.COLOR_BGR2HSV)
skin=((Vc[...,0]<25)&(Vc[...,1]>50)&(Vc[...,2]>90)).astype(np.float32)
bh=cv2.morphologyEx(Vc[...,2],cv2.MORPH_BLACKHAT,np.ones((9,9),np.uint8)).astype(np.float32); k=np.clip((bh-4)/14,0,1)[...,None]
tone=np.zeros(c.shape[:2],np.float32); cv2.ellipse(tone,(int(sys.argv[2]) if len(sys.argv)>2 else 70,62),(38,34),0,0,360,1,-1)
tone=(cv2.GaussianBlur(tone,(0,0),7)*skin)[...,None]*0.45
c=c*(1-tone)+np.array([48,66,92],np.float32)*tone
c=c*(1-k)+(c*0.45+np.array([10,18,30],np.float32))*k
s[y0:y1,x0:x1]=np.clip(c,0,255).astype(np.uint8)
for n,a in (('tqb',t),('back',b),('side',s)): cv2.imwrite(P+n+'.png',a)
