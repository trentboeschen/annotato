#!/usr/bin/env python3
"""Generate paginated contact sheets of all compiled annotation shapes."""
import argparse
import math
from pathlib import Path
import sys
import cairo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'app'))
from model import draw
from shapes import NAMES, supports_fill


def text(c, s, x, y, size=15, center=False, bold=False):
    c.select_font_face('Sans', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    c.set_font_size(size)
    c.set_source_rgb(.13,.18,.25)
    ext = c.text_extents(s)
    c.move_to(x-ext.x_bearing-ext.width/2 if center else x,y)
    c.show_text(s)


def sheets(output):
    output.mkdir(parents=True,exist_ok=True)
    for old in output.glob('shape-preview-*.png'): old.unlink()
    per_page=24; columns=4; cell_w=282; cell_h=150; header=68; pad=20
    count=math.ceil(len(NAMES)/per_page)
    for page in range(count):
        names=NAMES[page*per_page:(page+1)*per_page]
        w=pad*2+cell_w*columns; h=header+cell_h*math.ceil(len(names)/columns)+pad
        surf=cairo.ImageSurface(cairo.FORMAT_ARGB32,w,h); c=cairo.Context(surf)
        c.set_source_rgb(.96,.97,.98); c.paint()
        text(c,'Annotato  /  compiled shape library',pad,29,22,bold=True)
        text(c,f'{len(NAMES)} shapes  |  Outline, Filled, Translucent  |  Page {page+1} of {count}',pad,51,13)
        for i,name in enumerate(names):
            x=pad+(i%columns)*cell_w; y=header+(i//columns)*cell_h
            c.set_source_rgb(1,1,1); c.rectangle(x+4,y+4,cell_w-8,cell_h-8); c.fill()
            label=name if supports_fill(name) else name+' (outline only)'
            # Fit long icon names rather than overflowing their cell.
            text(c,label,x+cell_w/2,y+23,min(15,15*31/max(31,len(label))),center=True,bold=True)
            for j,style in enumerate(('Outline','Filled','Translucent')):
                cx=x+cell_w*(j+.5)/3; sy=y+42; side=65
                for a in range(6):
                    for b in range(6):
                        val=.93 if (a+b)%2 else .99; c.set_source_rgb(val,val,val)
                        c.rectangle(cx-36+a*12,sy-4+b*12,12,12); c.fill()
                draw(c,dict(tool='Shape',shape=name,x=cx-side/2,y=sy,w=side,h=side,color=(.55,.16,.48),opacity=1,width=2.5,style=style))
                text(c,style if supports_fill(name) or j==0 else 'N/A',cx,y+131,11,center=True)
        surf.write_to_png(str(output/f'shape-preview-{page+1:02}.png'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'dist')
    sheets(parser.parse_args().output)
