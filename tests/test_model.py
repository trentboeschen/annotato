import sys, unittest, math, io
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import cairo
from model import draw,bounds,transform
from shapes import NAMES
class ModelTests(unittest.TestCase):
    def obj(self,tool,**kw):
        return dict(dict(tool=tool,x=10,y=10,w=80,h=70,width=4,color=(1,0,0),opacity=1,style='Outline'),**kw)
    def test_shapes(self):
        for n in NAMES:
            for style in ['Outline','Filled','Translucent']:
                with self.subTest(shape=n,style=style):
                    s=cairo.ImageSurface(cairo.FORMAT_ARGB32,120,120); c=cairo.Context(s); draw(c,self.obj('Shape',shape=n,style=style)); s.flush(); self.assertTrue(any(s.get_data()))
    def test_tools(self):
        for t in ['Pen','Highlighter','Arrow','Line','Rectangle','Ellipse','Text','Redact']:
            with self.subTest(tool=t):
                s=cairo.ImageSurface(cairo.FORMAT_ARGB32,120,120); c=cairo.Context(s); draw(c,self.obj(t,points=[(10,10),(50,60),(80,30)],text='Test',font=20) if t in ['Pen','Highlighter','Arrow','Line'] else self.obj(t,text='Test',font=20)); s.flush(); self.assertTrue(any(s.get_data()))
    def test_transform(self):
        o=self.obj('Pen',points=[(10,20),(40,60)]); transform(o,5,8,2); self.assertEqual(bounds(o),(15,28,60,80))
    def test_redaction(self):
        s=cairo.ImageSurface(cairo.FORMAT_ARGB32,120,120); c=cairo.Context(s); c.set_source_rgb(1,1,1); c.paint(); draw(c,self.obj('Redact',opacity=.1)); s.flush(); i=30*s.get_stride()+30*4; self.assertEqual(bytes(s.get_data()[i:i+4]),bytes([0,0,0,255])); b=io.BytesIO(); s.write_to_png(b); self.assertTrue(b.getvalue().startswith(b'\x89PNG'))
if __name__=='__main__': unittest.main()
