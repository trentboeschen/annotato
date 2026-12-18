"""Runtime shape registry. Geometry is compiled at build time, not SVG-parsed."""
import cairo
from generated_shapes import SHAPES

NAMES = sorted(SHAPES, key=str.casefold)
DEFAULT = 'Heart' if 'Heart' in SHAPES else NAMES[0]


def supports_fill(name):
    return bool(SHAPES[name]['fill'])


def append_paths(c, paths, x, y, w, h):
    """Scale coordinates, not the stroke width; keep native cubic paths."""
    c.save()
    c.translate(x, y)
    c.scale(max(w, .01), max(h, .01))
    for path in paths:
        for cmd in path:
            if cmd[0] == 'M': c.move_to(*cmd[1:])
            elif cmd[0] == 'L': c.line_to(*cmd[1:])
            elif cmd[0] == 'C': c.curve_to(*cmd[1:])
            elif cmd[0] == 'Z': c.close_path()
    c.restore()


def contrast(color):
    def linear(v): return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
    lum = sum(weight * linear(v) for weight, v in zip((.2126, .7152, .0722), color))
    return (0, 0, 0) if lum > .179 else (1, 1, 1)


def draw_shape(c, name, x, y, w, h, color, opacity, width, style):
    shape = SHAPES[name]
    fill = shape['fill'] if style in ('Filled', 'Translucent') else []
    c.save()
    c.new_path()
    c.set_line_width(width)
    c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    # Composite one annotation as a unit. This avoids over-darkened overlapping
    # fill/stroke regions when the global opacity is below 100%.
    if opacity < 1:
        append_paths(c, shape['strokes'] + fill, x, y, w, h)
        x1, y1, x2, y2 = c.path_extents()
        c.new_path()
        pad = max(width, 2)
        c.rectangle(x1-pad, y1-pad, x2-x1+2*pad, y2-y1+2*pad)
        c.clip()
        c.push_group()
    if fill:
        append_paths(c, fill, x, y, w, h)
        c.set_source_rgba(*color, .25 if style == 'Translucent' else 1)
        c.fill()
    append_paths(c, shape['strokes'], x, y, w, h)
    c.set_source_rgb(*color)
    c.stroke()
    if fill and style == 'Filled' and shape['details']:
        # Detail strokes can extend outside the perimeter. Recolor only the
        # portion inside the filled area, not the exterior or explicit holes.
        c.save()
        append_paths(c, fill, x, y, w, h)
        c.clip()
        append_paths(c, shape['details'], x, y, w, h)
        c.set_source_rgb(*contrast(color))
        c.stroke()
        c.restore()
    if opacity < 1:
        c.pop_group_to_source()
        c.paint_with_alpha(opacity)
    c.restore()
