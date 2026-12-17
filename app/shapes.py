# Original normalized vector artwork; no third-party icon assets.
import math

def path(c, name):
    def line(points, close=False):
        c.move_to(*points[0]); [c.line_to(*p) for p in points[1:]]
        if close: c.close_path()
    def ellipse(x,y,rx,ry):
        c.save(); c.translate(x,y); c.scale(rx,ry); c.new_sub_path(); c.arc(0,0,1,0,2*math.pi); c.restore(); c.close_path()
    def star(n=5,inner=.22):
        line([(.5+(.45 if i%2==0 else inner)*math.cos(-math.pi/2+i*math.pi/n),.5+(.45 if i%2==0 else inner)*math.sin(-math.pi/2+i*math.pi/n)) for i in range(n*2)],True)
    if name=='Heart':
        c.move_to(.5,.94); c.curve_to(.34,.78,.04,.58,.04,.30); c.curve_to(.04,.02,.38,-.02,.5,.23); c.curve_to(.62,-.02,.96,.02,.96,.30); c.curve_to(.96,.58,.66,.78,.5,.94); c.close_path()
    elif name=='Brain':
        c.move_to(.5,.12); c.curve_to(.39,-.01,.22,.04,.18,.18); c.curve_to(.02,.19,-.01,.39,.09,.48); c.curve_to(-.02,.62,.09,.79,.22,.79); c.curve_to(.24,.98,.44,.99,.5,.86); c.curve_to(.56,.99,.76,.98,.78,.79); c.curve_to(.91,.79,1.02,.62,.91,.48); c.curve_to(1.01,.39,.98,.19,.82,.18); c.curve_to(.78,.04,.61,-.01,.5,.12); c.close_path()
    elif name=='Star': star()
    elif name=='Sparkle': star(4,.13)
    elif name=='Cloud':
        c.move_to(.24,.79); c.curve_to(-.04,.79,-.03,.42,.22,.39); c.curve_to(.18,.07,.62,.02,.72,.31); c.curve_to(1.03,.27,1.08,.79,.78,.79); c.close_path()
    elif name=='Lightning': line([(.55,.03),(.12,.57),(.44,.57),(.35,.97),(.88,.37),(.57,.37)],True)
    elif name=='Smile': ellipse(.5,.5,.45,.45)
    elif name=='Flower':
        pts=[(.5+(.31+.14*math.cos(6*t))*math.cos(t),.5+(.31+.14*math.cos(6*t))*math.sin(t)) for t in [i*2*math.pi/120 for i in range(120)]]; line(pts,True)
    elif name=='Ghost':
        c.move_to(.08,.91); c.line_to(.08,.43); c.curve_to(.08,-.07,.92,-.07,.92,.43); c.line_to(.92,.91); line([(.92,.91),(.76,.76),(.63,.91),(.5,.76),(.37,.91),(.24,.76),(.08,.91)]); c.close_path()
    elif name=='Speech':
        c.move_to(.22,.81); c.curve_to(-.13,.69,-.02,.06,.5,.06); c.curve_to(1.14,.06,1.1,.85,.42,.84); c.line_to(.12,.96); c.close_path()
    elif name=='Crown': line([(.06,.25),(.30,.53),(.50,.08),(.70,.53),(.94,.25),(.83,.88),(.17,.88)],True)
    elif name=='Flame':
        c.move_to(.51,.03); c.curve_to(.82,.31,.99,.55,.84,.78); c.curve_to(.63,1.12,.13,.99,.12,.63); c.curve_to(.10,.44,.29,.30,.33,.20); c.curve_to(.35,.40,.48,.45,.51,.03); c.close_path()
    elif name=='Lightbulb':
        c.move_to(.33,.76); c.curve_to(.33,.61,.10,.51,.14,.31); c.curve_to(.18,-.05,.82,-.05,.86,.31); c.curve_to(.90,.51,.67,.61,.67,.76); c.close_path()
    elif name=='Warning': line([(.5,.05),(.96,.90),(.04,.90)],True)
    elif name=='Check': line([(.08,.52),(.38,.84),(.93,.16)])
    elif name=='Cross': line([(.12,.12),(.88,.88)]); line([(.88,.12),(.12,.88)])
    elif name=='Question':
        c.move_to(.24,.27); c.curve_to(.23,-.02,.8,-.02,.76,.28); c.curve_to(.75,.48,.5,.44,.5,.68); ellipse(.5,.88,.035,.035)
    elif name=='Party': line([(.06,.94),(.28,.26),(.75,.73)],True); line([(.55,.36),(.83,.05)]); line([(.74,.49),(.96,.38)]); line([(.43,.24),(.42,.05)])

def details(c,name):
    def seg(*p):
        c.move_to(*p[0]); [c.line_to(*x) for x in p[1:]]
    if name=='Brain':
        seg((.5,.13),(.5,.86)); c.move_to(.18,.18); c.curve_to(.35,.16,.38,.38,.25,.45); c.move_to(.09,.48); c.curve_to(.25,.40,.39,.56,.30,.69); c.move_to(.82,.18); c.curve_to(.65,.16,.62,.38,.75,.45); c.move_to(.91,.48); c.curve_to(.75,.40,.61,.56,.70,.69)
    elif name in ('Smile','Ghost'):
        for x in (.34,.66): c.new_sub_path(); c.arc(x,.38,.035,0,2*math.pi)
        if name=='Smile': c.move_to(.29,.61); c.curve_to(.40,.80,.60,.80,.71,.61)
    elif name=='Flower': c.new_sub_path(); c.arc(.5,.5,.13,0,2*math.pi)
    elif name=='Lightbulb': seg((.34,.84),(.66,.84)); seg((.41,.94),(.59,.94))
    elif name=='Warning': seg((.5,.32),(.5,.61)); c.new_sub_path(); c.arc(.5,.76,.025,0,2*math.pi)

NAMES=['Heart','Brain','Star','Sparkle','Cloud','Lightning','Smile','Flower','Ghost','Speech','Crown','Flame','Lightbulb','Warning','Check','Cross','Question','Party']
