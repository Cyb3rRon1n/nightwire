import cv2,numpy as np,sys
B=sys.argv[1]+'/'; out=sys.argv[2]
b=cv2.imread(B+'back.png'); t=cv2.imread(B+'tqb.png')
src=np.float32([[930,960],[1790,960],[1790,1800],[930,1800]])
dst=np.float32([[1050,960],[1695,960],[1695,1800],[905,1800]])
M=cv2.getPerspectiveTransform(src,dst); w=cv2.warpPerspective(b,M,(t.shape[1],t.shape[0]),flags=cv2.INTER_AREA)
m=np.zeros(t.shape[:2],np.uint8); cv2.fillPoly(m,[dst.astype(np.int32)],255)
hsv=cv2.cvtColor(t,cv2.COLOR_BGR2HSV); skin=((hsv[...,0]<25)&(hsv[...,1]>60)&(hsv[...,2]>80))|((hsv[...,0]>=25)&(hsv[...,0]<=50)&(hsv[...,1]>90))
skin=cv2.dilate(skin.astype(np.uint8),np.ones((9,9),np.uint8)).astype(bool); m[skin]=0
m=cv2.erode(m,np.ones((5,5),np.uint8)); mf=cv2.GaussianBlur(m.astype(np.float32)/255,(0,0),5)[...,None]
k=m>0; L1=cv2.cvtColor(w,cv2.COLOR_BGR2LAB).astype(np.float32); L2=cv2.cvtColor(t,cv2.COLOR_BGR2LAB).astype(np.float32)
for c in range(3): L1[...,c]=(L1[...,c]-L1[...,c][k].mean())/(L1[...,c][k].std()+1e-6)*L2[...,c][k].std()+L2[...,c][k].mean()
w=cv2.cvtColor(np.clip(L1,0,255).astype(np.uint8),cv2.COLOR_LAB2BGR)
r=(t*(1-mf)+w*mf).astype(np.uint8); cv2.imwrite(out,r)
