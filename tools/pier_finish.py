"""Pier finish: thins interior ink lines and adds a teal rim light inside the silhouette, so a sheet view reads
closer to the pier artist (fine line, coloured rim). Background = teal pixels connected to the picture border.

  python -m tools.pier_finish IN.png OUT.png [THIN=1] [RIM=0.3]
Ide work sheet 15 used thin 2, rim 0.6 for front, tqf, back, tqb; thin 0, rim 0.6 for the side."""
import sys

import cv2
import numpy as np


def finish(a, thin=1, rim=0.30):
    hsv=cv2.cvtColor(a,cv2.COLOR_BGR2HSV); V=hsv[...,2]
    # saturation near the border's own: dark teal-navy cloth (sat 64-79) is not the background (sat ~122), 2026-12-27
    border=np.concatenate([hsv[0],hsv[-1],hsv[:,0],hsv[:,-1]]); smin=max(45,float(np.median(border[:,1]))-30)
    bg=((hsv[...,0]>=80)&(hsv[...,0]<=105)&(hsv[...,1]>smin)).astype(np.uint8)
    bg=cv2.morphologyEx(bg,cv2.MORPH_OPEN,np.ones((5,5),np.uint8))
    # only background connected to the picture border counts (blue-grey cloth islands are not background)
    n,l,st,_=cv2.connectedComponentsWithStats(bg); keep=np.zeros(n,bool)
    for lab in set(l[0,:])|set(l[-1,:])|set(l[:,0])|set(l[:,-1]): keep[lab]=lab!=0
    bg=keep[l].astype(np.uint8)
    out=a.copy()
    # thin ink lines: dark thin structures much darker than their surroundings lose their outer pixel ring
    for _ in range(thin):
        Vc=cv2.cvtColor(out,cv2.COLOR_BGR2HSV)[...,2]
        ink=(cv2.morphologyEx(Vc,cv2.MORPH_BLACKHAT,np.ones((11,11),np.uint8))>28)&(Vc<70)
        ring=ink&~cv2.erode(ink.astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)
        # keep the silhouette line against the background at full weight
        ring&=~cv2.dilate(bg,np.ones((7,7),np.uint8)).astype(bool)
        lift=cv2.dilate(out,np.ones((3,3),np.uint8))
        out[ring]=(0.5*out[ring].astype(np.float32)+0.5*lift[ring]).astype(np.uint8)
    # teal rim light just inside the silhouette, from the background
    fig=(1-bg).astype(np.uint8); d=cv2.distanceTransform(fig,cv2.DIST_L2,5)
    bgL=cv2.dilate(bg,np.ones((1,19),np.uint8),anchor=(18,0)).astype(bool)  # background within 18 px to the left
    r=np.where((d>2)&(d<14)&bgL,np.exp(-(d-2)/4.0),0).astype(np.float32)
    r=cv2.GaussianBlur(r,(0,0),1.2)[...,None]*rim
    teal=np.array([170,190,90],np.float32)  # BGR teal-cyan
    o=out.astype(np.float32); scr=255-(255-o)*(255-teal)/255
    return np.clip(o*(1-r)+scr*r,0,255).astype(np.uint8)
if __name__=='__main__':
    a=cv2.imread(sys.argv[1]); cv2.imwrite(sys.argv[2],finish(a,int(sys.argv[3]) if len(sys.argv)>3 else 1,float(sys.argv[4]) if len(sys.argv)>4 else 0.3))
