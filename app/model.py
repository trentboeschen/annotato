import math, copy
import cairo
from shapes import path, details

def bounds(o):
    if o['tool'] in ('Pen','Highlighter','Arrow','Line'):
        xs,ys=zip(*o['points']); return min(xs),min(ys),max(xs)-min(xs),max(ys)-min(ys)
    return o['x'],o['y'],o['w'],o['h']

def draw(c,o):
    c.save(); t=o['tool']; x,y,w,h=bounds(o); color=o['color']; a=o['opacity']; lw=o['width']; c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND); c.set_line_width(lw); c.set_source_rgba(*color,a)
    angle=o.get('angle',0); c.translate(x+w/2,y+h/2); c.rotate(angle); c.translate(-x-w/2,-y-h/2)
    if t in ('Pen','Highlighter','Arrow','Line'):
        p=o['points']; c.move_to(*p[0]); [c.line_to(*pt) for pt in p[1:]]
        if len(p)==1: c.line_to(p[0][0]+.01,p[0][1])
        if t=='Arrow' and len(p)>1:
            x1,y1=p[0]; x2,y2=p[-1]; ang=math.atan2(y2-y1,x2-x1); s=max(lw*3,12); c.move_to(x2-s*math.cos(ang-.55),y2-s*math.sin(ang-.55)); c.line_to(x2,y2); c.line_to(x2-s*math.cos(ang+.55),y2-s*math.sin(ang+.55))
        c.stroke()
    elif t=='Text':
        c.select_font_face('Sans',cairo.FONT_SLANT_NORMAL,cairo.FONT_WEIGHT_BOLD); c.set_font_size(o['font']);
        for i,line in enumerate(o['text'].splitlines()): c.move_to(x,y+o['font']*(1+1.2*i)); c.show_text(line)
    elif t=='Redact': c.set_source_rgb(0,0,0); c.rectangle(x,y,w,h); c.fill()
    else:
        if t=='Rectangle': c.rectangle(x,y,w,h)
        else:
            c.save(); c.translate(x,y); c.scale(max(w,.01),max(h,.01))
            if t=='Ellipse': c.arc(.5,.5,.5,0,2*math.pi); c.close_path()
            else: path(c,o['shape'])
            c.restore()
        style=o.get('style','Outline')
        if style!='Outline':
            c.set_source_rgba(*color,a*(.25 if style=='Translucent' else 1)); c.fill_preserve(); c.set_source_rgba(*color,a)
        c.stroke()
        if t=='Shape':
            c.save(); c.translate(x,y); c.scale(max(w,.01),max(h,.01)); details(c,o['shape']); c.restore(); c.set_source_rgba(*( (1,1,1) if style=='Filled' else color),a); c.stroke()
    c.restore()

def transform(o,dx=0,dy=0,s=1):
    x,y,w,h=bounds(o)
    if 'points' in o: o['points']=[(x+(px-x)*s+dx,y+(py-y)*s+dy) for px,py in o['points']]
    else:
        o['x']+=dx; o['y']+=dy; o['w']*=s; o['h']*=s
        if 'font' in o: o['font']*=s
    return o
