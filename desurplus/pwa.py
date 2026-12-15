"""Public installation assets. Never includes account or delivery data."""
from functools import lru_cache
from io import BytesIO
from PIL import Image, ImageDraw

@lru_cache(maxsize=3)
def icon(size):
 image=Image.new('RGB',(size,size),'#206b53');d=ImageDraw.Draw(image)
 def points(coords):return [(round(x*size),round(y*size)) for x,y in coords]
 d.ellipse((size*.25,size*.23,size*.75,size*.73),fill='#f4f6ec')
 d.polygon(points([(.43,.7),(.75,.23),(.73,.56),(.59,.72)]),fill='#f4f6ec')
 d.line(points([(.34,.77),(.63,.36)]),fill='#206b53',width=max(2,round(size*.035)))
 data=BytesIO();image.save(data,'PNG');return data.getvalue()
