#!/usr/bin/env python3
"""Compile self-contained, stroked Lucide-style SVGs into Cairo geometry.

No third-party dependencies. SVGs are build inputs, never parsed at runtime.
The fill analysis is deliberately conservative: it is not semantic recognition.
"""
import argparse
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
NUMBER = re.compile(r'[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?')
COMMANDS = 'MmZzLlHhVvCcSsQqTtAa'
EPS = 1e-6                 # endpoint equality in normalized units
FLAT_TOL = .0005            # geometric analysis only; render original curves
MAX_FILE = 256 * 1024
MAX_SEGMENTS = 2000
MAX_FLAT_POINTS = 5000


class GeometryError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise GeometryError(message)


def finite(value):
    v = float(value)
    require(math.isfinite(v) and abs(v) <= 1e6, 'coordinate out of range')
    return v


def near(a, b, eps=EPS):
    return math.dist(a, b) <= eps


def end(path):
    return path[0][1:] if path[-1][0] == 'Z' else path[-1][-2:]


def closed(path):
    return path[-1][0] == 'Z' or near(path[0][1:], end(path))


def close(path):
    return path if path[-1][0] == 'Z' else path + [('Z',)]


def arc_cubics(p, rx, ry, angle, large, sweep, q):
    """SVG endpoint-parameterized elliptical arc -> cubic Bezier segments."""
    if p == q:
        return []
    rx, ry = abs(rx), abs(ry)
    if not rx or not ry:
        return [('L', *q)]
    phi = math.radians(angle % 360)
    co, si = math.cos(phi), math.sin(phi)
    dx, dy = (p[0]-q[0])/2, (p[1]-q[1])/2
    xp, yp = co*dx+si*dy, -si*dx+co*dy
    scale = math.hypot(xp/rx, yp/ry)
    if scale > 1:
        rx *= scale; ry *= scale
    u, v = xp/rx, yp/ry
    d = u*u+v*v
    factor = (1 if large != sweep else -1)*math.sqrt(max(0, (1-d)/d))
    cxp, cyp = factor*rx*v, -factor*ry*u
    cx = co*cxp-si*cyp+(p[0]+q[0])/2
    cy = si*cxp+co*cyp+(p[1]+q[1])/2
    a = math.atan2((yp-cyp)/ry, (xp-cxp)/rx)
    b = math.atan2((-yp-cyp)/ry, (-xp-cxp)/rx)
    delta = (b-a) % (2*math.pi)
    if not sweep and delta > 0:
        delta -= 2*math.pi
    n = max(1, math.ceil(abs(delta)/(math.pi/2)))
    step = delta/n
    def point(x, y):
        return (cx+co*rx*x-si*ry*y, cy+si*rx*x+co*ry*y)
    result = []
    for i in range(n):
        t, s = a+i*step, a+(i+1)*step
        k = 4/3*math.tan((s-t)/4)
        c1 = point(math.cos(t)-k*math.sin(t), math.sin(t)+k*math.cos(t))
        c2 = point(math.cos(s)+k*math.sin(s), math.sin(s)-k*math.cos(s))
        dest = q if i == n-1 else point(math.cos(s), math.sin(s))
        result.append(('C', *c1, *c2, *dest))
    return result


class PathReader:
    """Scanner handles compact SVG arc flags (e.g. '0 0110 12')."""
    def __init__(self, text):
        self.text, self.i = text, 0

    def skip(self):
        while self.i < len(self.text) and self.text[self.i] in ' \t\r\n,':
            self.i += 1

    def peek(self):
        self.skip()
        return self.text[self.i:self.i+1]

    def num(self, flag=False):
        self.skip()
        if flag:
            require(self.peek() in ('0', '1'), 'arc flag must be 0 or 1')
            v = int(self.text[self.i]); self.i += 1; return v
        m = NUMBER.match(self.text, self.i)
        require(m is not None, f'expected number at offset {self.i}')
        self.i = m.end()
        return finite(m.group())


def parse_path(text):
    r = PathReader(text)
    paths, path = [], []
    p, start, last, control = (0., 0.), (0., 0.), '', None
    cmd = None
    def flush():
        nonlocal path
        if len(path) > 1:
            paths.append(path)
        path = []
    while r.peek():
        char = r.peek()
        if char in COMMANDS:
            cmd = char; r.i += 1
        else:
            require(cmd is not None, f'expected path command at offset {r.i}')
        kind, relative = cmd.upper(), cmd.islower()
        require(path or kind == 'M' or (last == 'Z' and kind != 'Z'), 'path must start with M')
        if kind == 'Z':
            require(len(path)>1, 'close without drawable subpath')
            path.append(('Z',)); p = start; flush(); cmd = None; last = 'Z'; control = None
            continue
        if not path and kind != 'M':
            path = [('M', *p)]; start = p
        def point():
            x, y = r.num(), r.num()
            return (x+p[0], y+p[1]) if relative else (x, y)
        if kind == 'M':
            q = point(); flush(); start = q; path = [('M', *q)]; p = q
            cmd = 'l' if relative else 'L'
        elif kind == 'L':
            q = point(); path.append(('L', *q)); p = q
        elif kind in ('H', 'V'):
            v = r.num(); j = 0 if kind == 'H' else 1
            q = list(p); q[j] = v+(p[j] if relative else 0); p = tuple(q); path.append(('L', *p))
        elif kind in ('C', 'S'):
            c1 = point() if kind == 'C' else ((2*p[0]-control[0], 2*p[1]-control[1]) if last in ('C','S') else p)
            c2, q = point(), point(); path.append(('C', *c1, *c2, *q)); p, control = q, c2
        elif kind in ('Q', 'T'):
            c1 = point() if kind == 'Q' else ((2*p[0]-control[0], 2*p[1]-control[1]) if last in ('Q','T') else p)
            q = point(); c2 = (q[0]+2/3*(c1[0]-q[0]),q[1]+2/3*(c1[1]-q[1]))
            path.append(('C', p[0]+2/3*(c1[0]-p[0]),p[1]+2/3*(c1[1]-p[1]),*c2,*q)); p, control = q, c1
        elif kind == 'A':
            rx, ry, angle = r.num(), r.num(), r.num(); large, sweep = r.num(True), r.num(True)
            require(rx >= 0 and ry >= 0, 'negative arc radius')
            q = point(); path.extend(arc_cubics(p,rx,ry,angle,large,sweep,q)); p = q
        last = kind
        if kind not in ('C','S','Q','T'): control = None
        require(len(path)+sum(map(len,paths))<=MAX_SEGMENTS, 'too many path segments')
    flush()
    return paths


def numbers(text):
    r = PathReader(text); values = []
    while r.peek(): values.append(r.num())
    return values


def ellipse(cx,cy,rx,ry):
    require(rx>0 and ry>0, 'ellipse radii must be positive')
    p,q = (cx+rx,cy),(cx-rx,cy)
    return [('M',*p), *arc_cubics(p,rx,ry,0,0,1,q), *arc_cubics(q,rx,ry,0,0,1,p), ('Z',)]


def element_paths(tag, el):
    def n(key, default=0): return finite(el.get(key, default))
    if tag == 'path':
        require(el.get('d'), 'path has no d attribute'); return parse_path(el.get('d'))
    if tag in ('circle','ellipse'):
        rx = n('r') if tag=='circle' else n('rx'); ry = rx if tag=='circle' else n('ry')
        return [ellipse(n('cx'),n('cy'),rx,ry)]
    if tag == 'line': return [[('M',n('x1'),n('y1')),('L',n('x2'),n('y2'))]]
    if tag in ('polyline','polygon'):
        pts = numbers(el.get('points','')); require(len(pts)>=4 and len(pts)%2==0, 'invalid points list')
        path = [('M',*pts[:2])]+[('L',*pts[i:i+2]) for i in range(2,len(pts),2)]
        return [close(path) if tag=='polygon' else path]
    if tag == 'rect':
        x,y,w,h = n('x'),n('y'),n('width'),n('height'); require(w>0 and h>0,'rectangle dimensions must be positive')
        rx,ry = n('rx',el.get('ry',0)),n('ry',el.get('rx',0)); require(rx>=0 and ry>=0,'negative rectangle radius')
        rx,ry = min(rx,w/2),min(ry,h/2)
        if not rx or not ry:
            return [[('M',x,y),('L',x+w,y),('L',x+w,y+h),('L',x,y+h),('Z',)]]
        corners=[((x+w-rx,y),(x+w,y+ry)),((x+w,y+h-ry),(x+w-rx,y+h)),((x+rx,y+h),(x,y+h-ry)),((x,y+ry),(x+rx,y))]
        result=[('M',x+rx,y)]
        for p,q in corners: result.extend([('L',*p),*arc_cubics(p,rx,ry,0,0,1,q)])
        return [close(result)]
    raise GeometryError(f'unsupported SVG element <{tag}>')


GEOM_ATTR = {'svg':{'width','height','viewBox','version','xmlns'},'g':set(),'path':{'d'},'circle':{'cx','cy','r'},'ellipse':{'cx','cy','rx','ry'},'line':{'x1','y1','x2','y2'},'polyline':{'points'},'polygon':{'points'},'rect':{'x','y','width','height','rx','ry'}}
STYLE_ATTR = {'fill','stroke','stroke-width','stroke-linecap','stroke-linejoin','stroke-miterlimit','fill-rule','class','id'}


def load_svg(file):
    data = file.read_bytes()
    require(len(data)<=MAX_FILE, 'SVG exceeds 256 KiB limit')
    try:
        text=data.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise GeometryError('expected UTF-8 SVG input') from exc
    require(not re.search(r'<!\s*(?:DOCTYPE|ENTITY)|<\?xml-stylesheet',text,re.I),'DTD, entity and stylesheet declarations are not supported')
    root = ET.fromstring(text)
    ns='{http://www.w3.org/2000/svg}'
    require(root.tag in ('svg',ns+'svg'),'expected SVG root')
    vb=numbers(root.get('viewBox',''))
    require(len(vb)==4 and vb[2]>0 and vb[3]>0,'positive four-number viewBox required')
    vx,vy,vw,vh=vb
    # Preserve aspect ratio in the normalized square (Lucide uses 24 x 24).
    scale=max(vw,vh); ox=(scale-vw)/2-vx; oy=(scale-vh)/2-vy
    def normalize(paths):
        return [[(cmd[0],*(round((v+(ox if i%2==0 else oy))/scale,10) for i,v in enumerate(cmd[1:]))) for cmd in path] for path in paths]
    paths=[]
    def walk(el,fill=None,stroke=None):
        tag=el.tag.removeprefix(ns)
        if tag in ('title','desc'): return
        require(tag in GEOM_ATTR,f'unsupported SVG element <{tag}>')
        require(tag!='svg' or el is root,'nested SVG viewport is not supported')
        extra=set(el.attrib)-GEOM_ATTR[tag]-STYLE_ATTR
        require(not extra,f'unsupported SVG attributes on <{tag}>: {", ".join(sorted(extra))}')
        fill=el.get('fill',fill); stroke=el.get('stroke',stroke)
        if tag in ('svg','g'):
            for child in el: walk(child,fill,stroke)
        else:
            require(fill=='none' and stroke not in (None,'none','transparent'),'expected stroke-only Lucide geometry (fill="none", visible stroke)')
            require(not re.search(r'url\s*\(|var\s*\(',stroke,re.I),'stroke paint references are not supported')
            require(not list(el),'nested drawable elements not supported')
            paths.extend(element_paths(tag,el))
    walk(root)
    require(paths and sum(map(len,paths))<=MAX_SEGMENTS,'SVG has no drawable geometry or too many segments')
    paths=normalize(paths)
    require(all(abs(v)<=100 for p in paths for cmd in p for v in cmd[1:]),'geometry far outside viewBox')
    return paths,normalize


def mid(a,b): return ((a[0]+b[0])/2,(a[1]+b[1])/2)


def dist_line(p,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1]
    d=dx*dx+dy*dy
    if not d: return math.dist(p,a)
    t=max(0,min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/d))
    return math.dist(p,(a[0]+t*dx,a[1]+t*dy))


def flatten(path):
    pts=[]
    def add(p):
        if not pts or not near(pts[-1],p,1e-10): pts.append(p)
        require(len(pts)<=MAX_FLAT_POINTS,'geometry too complex for contour analysis')
    def cubic(a,b,c,d,depth=0):
        if max(dist_line(b,a,d),dist_line(c,a,d))<=FLAT_TOL or depth>=16:
            add(d); return
        ab,bc,cd=mid(a,b),mid(b,c),mid(c,d); abc,bcd=mid(ab,bc),mid(bc,cd); m=mid(abc,bcd)
        cubic(a,ab,abc,m,depth+1); cubic(m,bcd,cd,d,depth+1)
    for cmd in path:
        if cmd[0] in ('M','L'): add(cmd[1:])
        elif cmd[0]=='C': cubic(pts[-1],cmd[1:3],cmd[3:5],cmd[5:7])
        elif cmd[0]=='Z': add(pts[0])
    return pts


def reverse_path(path):
    segments=[]; p=path[0][1:]
    for cmd in path[1:]:
        if cmd[0]=='C': segments.append(('C',*cmd[3:5],*cmd[1:3],*p))
        elif cmd[0]=='L': segments.append(('L',*p))
        else: raise GeometryError('cannot reverse closed path in endpoint graph')
        p=cmd[-2:]
    return [('M',*p),*reversed(segments)]


def loops(paths):
    """Candidate closed subpaths plus exact endpoint-connected unbranched cycles."""
    found=[(close(p),[i]) for i,p in enumerate(paths) if closed(p)]
    nodes=[]; edges={}; adjacency={}
    def node(p):
        for j,q in enumerate(nodes):
            if near(p,q): return j
        nodes.append(p); adjacency[len(nodes)-1]=[]; return len(nodes)-1
    for i,p in enumerate(paths):
        if closed(p): continue
        a,b=node(p[0][1:]),node(end(p)); edges[i]=(a,b); adjacency[a].append(i); adjacency[b].append(i)
    pending=set(edges); ambiguous=False
    while pending:
        seed=min(pending); component=set(); vertices=set(); todo=[seed]
        while todo:
            i=todo.pop()
            if i in component: continue
            component.add(i); pending.discard(i)
            for v in edges[i]: vertices.add(v); todo.extend(j for j in adjacency[v] if j not in component)
        if not all(len(adjacency[v])==2 for v in vertices):
            if len(component)>=len(vertices): ambiguous=True
            continue
        i=seed; start=edges[i][0]; v=start; path=[]; used=[]
        while i not in used:
            a,b=edges[i]; part=paths[i] if a==v else reverse_path(paths[i]); v=b if a==v else a
            path.extend(part if not path else part[1:]); used.append(i)
            i=next(j for j in adjacency[v] if j!=i)
        if v==start and set(used)==component: found.append((close(path),used))
        else: ambiguous=True
    return found,ambiguous


def orient(a,b,c): return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def on_segment(p,a,b,tol=EPS): return dist_line(p,a,b)<=tol


def intersects(a,b,c,d,tol=EPS):
    if max(a[0],b[0])+tol<min(c[0],d[0]) or max(c[0],d[0])+tol<min(a[0],b[0]) or max(a[1],b[1])+tol<min(c[1],d[1]) or max(c[1],d[1])+tol<min(a[1],b[1]): return False
    o1,o2,o3,o4=orient(a,b,c),orient(a,b,d),orient(c,d,a),orient(c,d,b)
    if o1*o2<0 and o3*o4<0: return True
    return any(on_segment(p,u,v,tol) for p,u,v in ((a,c,d),(b,c,d),(c,a,b),(d,a,b)))


def edges(poly): return list(zip(poly,poly[1:]))


def valid_polygon(poly):
    if len(poly)<4 or not near(poly[0],poly[-1]): return False
    if abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in edges(poly)))/2<1e-7: return False
    seg=edges(poly); n=len(seg)
    for i,(a,b) in enumerate(seg):
        for j in range(i+2,n):
            if i==0 and j==n-1: continue
            if intersects(a,b,*seg[j]): return False
    return True


def crossing(a,b): return any(intersects(p,q,r,s,2*FLAT_TOL) for p,q in edges(a) for r,s in edges(b))


def inside(p,poly):
    # Strict interior; boundary touch is ambiguous, not containment.
    x,y=p; hit=False
    for a,b in edges(poly):
        if on_segment(p,a,b): return False
        if (a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]: hit=not hit
    return hit


def checked_polygon(path):
    require(closed(path),'fill contour must be explicitly closed or return to its start')
    poly=flatten(close(path)); require(valid_polygon(poly),'degenerate or self-intersecting fill contour'); return poly


def classify(paths,override,normalize):
    candidates,ambiguous=loops(paths)
    report={'status':'STROKE ONLY','warnings':[],'subpaths':len(paths),'contours':[ids for _,ids in candidates],'fill_indices':[],'cutout_indices':[],'detail_indices':[]}
    fills=[]; cutouts=[]; boundary=set(); details=set()
    def result():
        report['detail_indices']=sorted(details)
        report['subpath_geometry']=[]
        for i,path in enumerate(paths):
            xy=flatten(path)
            report['subpath_geometry'].append({'index':i,'closed':closed(path),'bounds': [round(min(p[0] for p in xy),6),round(min(p[1] for p in xy),6),round(max(p[0] for p in xy),6),round(max(p[1] for p in xy),6)]})
        return {'strokes':paths,'fill':fills+cutouts,'details':[paths[i] for i in sorted(details)]}, report
    if override is not None:
        require(isinstance(override,dict),'override must be a JSON object')
        require(not set(override)-{'fill','cutouts','details','fill_path'},'unknown override key')
        require('fill' in override or 'fill_path' in override,'override must specify fill or fill_path (use fill: [] for stroke-only)')
        def indices(key):
            value=override.get(key,[])
            require(isinstance(value,list) and all(type(i) is int and 0<=i<len(paths) for i in value) and len(set(value))==len(value),f'{key} must contain unique zero-based subpath indices')
            return value
        fi,hi=indices('fill'),indices('cutouts')
        require(not set(fi)&set(hi),'fill and cutout indices overlap')
        # Separate perimeter for split/visually open artwork; does not add a visible stroke.
        custom=override.get('fill_path',[])
        if isinstance(custom,str): custom=[custom]
        require(isinstance(custom,list) and all(isinstance(x,str) for x in custom),'fill_path must be a string or list of SVG path strings')
        fills=[close(paths[i]) for i in fi if closed(paths[i])]
        require(len(fills)==len(fi),'fill index refers to an open stroke; use a closed fill_path instead')
        for d in custom: fills.extend(normalize(parse_path(d)))
        require(all(abs(v)<=100 for p in fills for cmd in p for v in cmd[1:]),'custom fill geometry far outside viewBox')
        fills=[close(p) if closed(p) else p for p in fills]
        cutouts=[paths[i] for i in hi]
        fp=[checked_polygon(p) for p in fills]; hp=[checked_polygon(p) for p in cutouts]
        for i,a in enumerate(fp):
            for b in fp[i+1:]: require(not crossing(a,b) and not inside(a[0],b) and not inside(b[0],a),'fill contours must be disjoint, non-nested')
        for i,a in enumerate(hp):
            require(sum(inside(a[0],b) and not crossing(a,b) for b in fp)==1,'cutout must lie strictly inside one fill contour')
            for b in hp[i+1:]: require(not crossing(a,b) and not inside(a[0],b) and not inside(b[0],a),'cutouts must be disjoint, non-nested')
        cutouts=[close(p) for p in cutouts]; boundary=set(fi+hi)
        details=set(indices('details')) if 'details' in override else set(range(len(paths)))-boundary
        require(not details&boundary,'details must not overlap fill/cutout indices')
        if not fills: details.clear()
        report.update(status='MANUAL FILL' if fills else 'MANUAL STROKE ONLY',fill_indices=fi,cutout_indices=hi,custom_fill_paths=len(custom))
        return result()
    polys=[]
    for p,ids in candidates:
        poly=flatten(p)
        if not valid_polygon(poly): ambiguous=True; report['warnings'].append(f'degenerate/self-intersecting closed contour {ids}')
        polys.append(poly)
    for i,a in enumerate(polys):
        for b in polys[i+1:]:
            if crossing(a,b): ambiguous=True; report['warnings'].append('closed contours intersect or touch')
    report['contours']=[ids for _,ids in candidates]
    if ambiguous:
        report['status']='AMBIGUOUS / STROKE ONLY'
        if not report['warnings']: report['warnings'].append('branched endpoint cycle; fill not inferred')
        return result()
    for i,(p,ids) in enumerate(candidates):
        if not any(inside(polys[i][0],other) for j,other in enumerate(polys) if i!=j):
            fills.append(p); boundary.update(ids)
        else:
            report['warnings'].append(f'nested contour {ids} treated as detail; use a cutout override if it is a hole')
    if fills:
        # All remaining strokes are contrast details *only within the fill clip*.
        # Exterior strokes remain in the active annotation color.
        details=set(range(len(paths)))-boundary
        report.update(status='AUTO FILL WITH DETAILS' if details else 'AUTO FILL',fill_indices=sorted(boundary))
    return result()


def discover(source):
    require(source.is_dir(),f'missing shape source directory {source}')
    files=sorted(source.glob('*.svg')); require(files,'no SVG shapes found')
    require(len(files)<=1000,'shape library exceeds 1000 shapes')
    registry={}; reports={}
    for file in files:
        try:
            require(re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',file.stem),'use lowercase kebab-case filenames')
            name=file.stem.replace('-',' ').title()
            require(name not in registry,'duplicate shape name')
            paths,normalize=load_svg(file)
            override_file=file.with_suffix('.fill.json')
            override=json.loads(override_file.read_text()) if override_file.exists() else None
            require(not override_file.exists() or override is not None,'override cannot be null')
            registry[name],reports[name]=classify(paths,override,normalize)
            reports[name]['file']=file.name
        except (ValueError,ET.ParseError,OSError,ArithmeticError) as exc:
            raise GeometryError(f'{file.name}: {exc}') from exc
    for override in source.glob('*.fill.json'):
        require((source/(override.name.removesuffix('.fill.json')+'.svg')).is_file(),f'orphan override {override.name}')
    return registry,reports


def write_library(registry,output):
    import pprint
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text('# Generated by tools/generate_shapes.py; do not edit.\nSHAPES = '+pprint.pformat(registry,width=120,sort_dicts=True)+'\n')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=ROOT/'shapes-source')
    parser.add_argument('--output',type=Path,default=ROOT/'app/generated_shapes.py')
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    try:
        registry,reports=discover(args.source)
        write_library(registry,args.output)
        if args.report:
            args.report.parent.mkdir(parents=True,exist_ok=True)
            args.report.write_text(json.dumps(reports,indent=2,sort_keys=True)+'\n')
        for name,report in reports.items():
            print(f'{report["file"]:28} {report["status"]}')
            for warning in report['warnings']: print(f'  WARNING: {warning}',file=sys.stderr)
        print(f'Compiled {len(registry)} shapes into {args.output}')
    except (GeometryError,OSError) as exc:
        parser.exit(1,f'Shape generation failed: {exc}\n')


if __name__=='__main__': main()
