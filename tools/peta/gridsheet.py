"""Potong ilustrasi jalur menjadi lembar bergaris koordinat peta, untuk menjiplak bentuk ke kode.

    python tools/peta/gridsheet.py ilustrasi.png awalan lebar_jalur [folder_keluar]

Garis tiap 10 px peta (magenta tiap 50), label koordinat tiap 20x40."""
import os
import sys
from PIL import Image,ImageDraw
src,pref,mw=sys.argv[1],sys.argv[2],int(sys.argv[3]);out=sys.argv[4] if len(sys.argv)>4 else 'grid'
os.makedirs(out,exist_ok=True)
im=Image.open(src).convert('RGB');k=im.width/mw
S=3.0
for t,(y0,y1) in enumerate([(0,170),(150,330),(310,490),(470,640)]):
  for u,(x0,x1) in enumerate([(0,mw)] if mw<=320 else [(0,230),(200,mw)]):
    c=im.crop((int(x0*k),int(y0*k),int(x1*k),int(y1*k))).resize((int((x1-x0)*S),int((y1-y0)*S)),Image.LANCZOS)
    d=ImageDraw.Draw(c)
    for x in range((x0//10)*10,x1+1,10):
      X=(x-x0)*S;d.line([(X,0),(X,c.height)],fill=(255,0,255) if x%50==0 else (255,255,0),width=1)
    for y in range((y0//10)*10,y1+1,10):
      Y=(y-y0)*S;d.line([(0,Y),(c.width,Y)],fill=(255,0,255) if y%50==0 else (255,255,0),width=1)
    for x in range((x0//20)*20,x1,20):
      for y in range((y0//40)*40,y1,40):
        d.text(((x-x0)*S+2,(y-y0)*S+2),f'{x},{y}',fill=(255,255,255),stroke_width=2,stroke_fill=(0,0,0))
    c.save(os.path.join(out,f'{pref}-{t}{u}.png'))
