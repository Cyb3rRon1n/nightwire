import cv2,numpy as np,sys
def fade(a,x0,x1,y0,y1,length=110,amt=0.55):
    reg=a[y0:y1,x0:x1].astype(np.float32); hsv=cv2.cvtColor(a[y0:y1,x0:x1],cv2.COLOR_BGR2HSV)
    V=hsv[...,2].astype(np.float32); teal=(hsv[...,0]>=80)&(hsv[...,0]<=105)&(hsv[...,1]>45)
    lit=((V>38)&(V<110)&~teal).astype(np.uint8); black=(V<=30)&~teal
    lock=np.median(reg[lit>0],axis=0) if lit.sum() else np.array([45,48,44],np.float32)
    out=reg.copy(); h,w=V.shape
    for x in range(w):
        ys=np.nonzero(lit[:,x])[0]
        if len(ys)==0: continue
        yb=ys.max()
        for y in range(yb+1,min(h,yb+length)):
            if not black[y,x]: break
            al=amt*(1-(y-yb)/length)**1.6
            out[y,x]=reg[y,x]*(1-al)+lock*al*0.75
    out=cv2.GaussianBlur(out,(0,0),1.5)*0.6+out*0.4
    m=(black|lit.astype(bool))[...,None]
    a[y0:y1,x0:x1]=np.where(m,out,reg).astype(np.uint8)
    return a
b=cv2.imread(sys.argv[1]+'/back.png'); t=cv2.imread(sys.argv[1]+'/tqb.png')
cv2.imwrite(sys.argv[2]+'/back.png',fade(b,1190,1550,180,560)); cv2.imwrite(sys.argv[2]+'/tqb.png',fade(t,1260,1600,180,560))
