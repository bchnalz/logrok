"""Tempel ilustrasi acuan dan hasil render berdampingan.

    python tools/peta/banding.py acuan.png hasil.png keluar.png [x,y,w,h]

kotak dalam piksel peta (acuan dan hasil 2x piksel peta)."""
import sys
from PIL import Image
ref,got,out=sys.argv[1:4];box=[int(v) for v in sys.argv[4].split(',')] if len(sys.argv)>4 else None
a=Image.open(ref).convert('RGB');b=Image.open(got).convert('RGB').resize(a.size)
if box:a=a.crop([v*2 for v in box]);b=b.crop([v*2 for v in box])
o=Image.new('RGB',(a.width*2+10,a.height),'white');o.paste(a,(0,0));o.paste(b,(a.width+10,0))
f=min(1,1300/o.width);o.resize((int(o.width*f),int(o.height*f))).save(out)
