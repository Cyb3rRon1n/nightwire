import cv2,numpy as np,sys
D=sys.argv[1]+'/'
def masks(a):
    h=cv2.cvtColor(a,cv2.COLOR_BGR2HSV); H,S,V=[h[...,i].astype(int) for i in range(3)]
    return (H>=80)&(H<=105)&(S>45), (H<25)&(S>50)&(V>90), V
# --- tqb: warp the back view's carrier back into a clean rectangle, seam on the panel edge
b=cv2.imread(D+'back.png'); t=cv2.imread(D+'tqb.png')
src=np.float32([[930,960],[1790,960],[1790,1800],[930,1800]]); dst=np.float32([[1100,960],[1695,960],[1695,1800],[1100,1800]])
w=cv2.warpPerspective(b,cv2.getPerspectiveTransform(src,dst),(t.shape[1],t.shape[0]),flags=cv2.INTER_AREA)
teal,skin,V=masks(t)
m=np.zeros(t.shape[:2],np.uint8); cv2.fillPoly(m,[dst.astype(np.int32)],255); m[skin]=0
k=m>0; L1=cv2.cvtColor(w,cv2.COLOR_BGR2LAB).astype(np.float32); L2=cv2.cvtColor(t,cv2.COLOR_BGR2LAB).astype(np.float32)
for c in range(3): L1[...,c]=(L1[...,c]-L1[...,c][k].mean())/(L1[...,c][k].std()+1e-6)*L2[...,c][k].std()+L2[...,c][k].mean()
w=cv2.cvtColor(np.clip(L1,0,255).astype(np.uint8),cv2.COLOR_LAB2BGR)
mf=cv2.GaussianBlur(m.astype(np.float32)/255,(0,0),2)[...,None]; t=(t*(1-mf)+w*mf).astype(np.uint8)
# plain flat flank left of the panel (the back view's flanks are plain)
fl=np.zeros(t.shape[:2],np.uint8); fl[1440:1800,905:1100]=1; fl[teal|skin]=0
fl=cv2.morphologyEx(fl,cv2.MORPH_OPEN,np.ones((5,5),np.uint8)).astype(bool)
fill=np.zeros_like(t); fill[:]=(36,35,37); fill[1640:1800]=(27,26,28)
ff=cv2.GaussianBlur(fl.astype(np.float32),(0,0),1.5)[...,None]; t=(t*(1-ff)+fill*ff).astype(np.uint8)
cv2.line(t,(1100,960),(1100,1800),(14,14,16),4,cv2.LINE_AA)
# --- back: wire loop on the right shoulder strap, as in the main reference and tqb
cv2.ellipse(b,(1712,722),(34,30),0,190,350,(18,18,20),6,cv2.LINE_AA)
cv2.imwrite(D+'tqb.png',t); cv2.imwrite(D+'back.png',b)
# --- side: far lens reads clear
s=cv2.imread(sys.argv[2]); teal,skin,V=masks(s)
bgc=np.median(s[300:400,1700:1900].reshape(-1,3),axis=0); bv=int(cv2.cvtColor(np.uint8([[bgc]]),cv2.COLOR_BGR2HSV)[0,0,2])
box=np.zeros(V.shape,bool); box[415:512,1518:1562]=True; box&=~skin
s[box&(V>bv+10)]=(20,21,23)                    # light-blue tint -> frame black
s[box&(V<=bv+10)&(V>40)]=bgc                     # blue pane -> plain background
cv2.imwrite(sys.argv[3],s)
