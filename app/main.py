#!/usr/bin/python3
import gi, cairo, os, sys, io, copy, math, subprocess, json
from pathlib import Path
gi.require_version('Gtk','4.0'); gi.require_version('Adw','1'); gi.require_version('Gdk','4.0'); gi.require_version('GdkPixbuf','2.0')
from gi.repository import Gtk, Adw, Gdk, Gio, GLib, GdkPixbuf, Pango
from model import draw,bounds,transform
from shapes import NAMES, DEFAULT, supports_fill
APP = 'org.annotato.Editor'
STARTUP_CLIPBOARD_ATTEMPTS = 6
STARTUP_CLIPBOARD_RETRY_MS = 200
TOOLS = {
    'Select': 'mouse-pointer-2', 'Pen': 'pen', 'Highlighter': 'highlighter',
    'Arrow': 'arrow-up-right', 'Line': 'minus', 'Rectangle': 'square',
    'Ellipse': 'circle', 'Text': 'type', 'Shape': 'shapes', 'Crop': 'crop',
    'Redact': 'square-slash',
}

def icon_name(name):
    return 'annotato-lucide-outline-' + name + '-symbolic'

class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app,title='Annotato',default_width=1100,default_height=780)
        self.base=None; self.objects=[]; self.undo_stack=[]; self.redo_stack=[]; self.selected=None; self.draft=None; self.start=None; self.original=None; self.scale=1; self.offset=(0,0); self.zoom=1; self.tool='Pen'; self.shape=DEFAULT; self.color=(.9,.12,.19); self.width=5; self.opacity=1; self.style='Outline'; self.font=28; self.clip=self.get_display().get_clipboard(); self.load_serial=0
        self.startup_clipboard_pending=False
        self.startup_clipboard_attempts=0
        self.startup_clipboard_source=0
        self.startup_clipboard_handler=0
        self.startup_clipboard_cancellable=None
        self.config=Path(GLib.get_user_config_dir())/'annotato'/'settings.json'
        try:
            p=json.loads(self.config.read_text()); self.tool=p.get('tool','Pen'); self.color=tuple(p.get('color',self.color)); self.width=p.get('width',5); self.shape=p.get('shape',DEFAULT); self.opacity=p.get('opacity',1); self.style=p.get('style','Outline'); self.font=p.get('font',28); self.set_default_size(*p.get('size',[1100,780]))
        except (OSError,ValueError,TypeError): pass
        if self.tool not in TOOLS: self.tool='Pen'
        if self.shape not in NAMES: self.shape=DEFAULT
        if self.style not in ('Outline','Filled','Translucent'): self.style='Outline'
        theme=Gtk.IconTheme.get_for_display(self.get_display()); icon_root=Path(__file__).resolve().parent/'icons'
        if str(icon_root) not in theme.get_search_path(): theme.add_search_path(str(icon_root))
        # Search the private icon directory and its unthemed leaf directly.
        # Distinct outline names also avoid cached v1.1.0 symbolic assets.
        icon_leaf=str(icon_root/'hicolor'/'scalable'/'actions')
        if icon_leaf not in theme.get_search_path(): theme.add_search_path(icon_leaf)
        self.set_size_request(420,300)
        root=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.toast=Adw.ToastOverlay(); self.toast.set_child(root); self.set_content(self.toast)
        header=Adw.HeaderBar(); root.append(header)
        self.button(header,'Open image (Ctrl+O)','folder-open',self.open_file,pack='start')
        self.button(header,'Paste image (Ctrl+V)','clipboard-paste',self.paste,pack='start')
        b=self.button(header,'Copy & Close (Ctrl+Enter)','clipboard-check',lambda:self.copy_image(True),pack='end'); b.add_css_class('suggested-action')
        self.button(header,'Copy image (Ctrl+C)','copy',lambda:self.copy_image(False),pack='end')
        self.button(header,'Save PNG (Ctrl+S)','save',self.save,pack='end')

        toolbar=Gtk.Box(spacing=4)
        self.margins(toolbar,8,6)
        root.append(toolbar)
        self.tool_buttons={t:[] for t in TOOLS}; self.syncing_tools=False; self.shape_menus=[]; self.shape_icons=[]; self.shape_picker_grids=[]
        self.compact_layout=False; self.edit_text_buttons=[]
        wide=Gtk.Box(spacing=2); toolbar.append(wide)
        self.build_tools(wide)
        # A compact tools popover replaces the full tool and selection-edit groups.
        compact, compact_pop, compact_body=self.menu('Tools and editing','menu')
        compact.set_visible(False); toolbar.append(compact)
        self.compact_button=compact
        self.compact_current=Gtk.Image.new_from_icon_name(icon_name(TOOLS[self.tool])); self.compact_current.set_pixel_size(18)
        self.compact_display=Gtk.Stack()
        self.compact_display.add_named(self.compact_current,'tool')
        self.compact_display.add_named(self.make_shape_icon(18),'shape')
        compact_content=Gtk.Box(spacing=6); compact_content.append(self.image('menu')); compact_content.append(self.compact_display)
        compact.set_child(compact_content)
        compact_tools=Gtk.Grid(column_spacing=4,row_spacing=4); compact_body.append(compact_tools)
        self.build_tools(compact_tools,compact_pop)
        self.compact_edit=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
        self.compact_edit.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        edit_grid=Gtk.Grid(column_spacing=4,row_spacing=4); self.compact_edit.append(edit_grid)
        self.build_edit_controls(edit_grid,compact_pop)
        self.compact_edit.set_visible(False); compact_body.append(self.compact_edit)

        palette,palette_pop,palette_body=self.menu('Annotation color','palette'); toolbar.append(palette)
        rgba=Gdk.RGBA(); rgba.red,rgba.green,rgba.blue=self.color; rgba.alpha=1
        self.colorbtn=Gtk.ColorButton(); self.colorbtn.set_rgba(rgba); self.describe(self.colorbtn,'Choose a custom color'); self.colorbtn.connect('color-set',self.change_color); palette_body.append(self.colorbtn)
        swatches=Gtk.Grid(column_spacing=4,row_spacing=4); palette_body.append(swatches)
        for i,(name,color) in enumerate([('Red','#e53935'),('Yellow','#ffdc38'),('Pink','#ec4899'),('Green','#43a047'),('Blue','#2684ff'),('Purple','#a855f7'),('Black','#111111'),('White','#ffffff')]):
            b=Gtk.Button(); da=Gtk.DrawingArea(content_width=22,content_height=22); r=Gdk.RGBA(); r.parse(color)
            da.set_draw_func(lambda a,c,w,h,r=r:(c.set_source_rgb(r.red,r.green,r.blue),c.arc(w/2,h/2,8,0,2*math.pi),c.fill_preserve(),c.set_source_rgb(.45,.45,.45),c.set_line_width(1),c.stroke()))
            b.set_child(da); self.describe(b,name+' '+color); b.connect('clicked',lambda b,r=r:(self.colorbtn.set_rgba(r),self.change_color(self.colorbtn),palette_pop.popdown())); swatches.attach(b,i%4,i//4,1,1)
        # Use the existing symbolic outline itself as the color indicator.
        # A unique CSS selector lets separate editor windows have distinct colors.
        self.palette_button=palette; self.palette_icon=self.image('palette')
        self.palette_icon.set_name(f'annotato-palette-{id(self):x}')
        self.palette_css=Gtk.CssProvider()
        self.update_palette_icon()
        Gtk.StyleContext.add_provider_for_display(self.get_display(),self.palette_css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        palette.set_child(self.palette_icon)

        style_menu,style_pop,style_body=self.menu('Stroke, opacity, text and fill settings','sliders-horizontal'); toolbar.append(style_menu)
        settings=Gtk.Grid(column_spacing=12,row_spacing=8); style_body.append(settings)
        self.spin(settings,0,'Width',1,100,self.width,lambda v:self.change('width',v))
        self.spin(settings,1,'Opacity %',5,100,self.opacity*100,lambda v:self.change('opacity',v/100))
        self.spin(settings,2,'Text size',8,200,self.font,lambda v:self.change('font',v))
        self.build_fill_controls(settings)
        style_pop.connect('notify::visible',lambda p,*_:self.sync_fill_controls() if p.get_visible() else None)
        self.wide_edit=wide_edit=Gtk.Box(spacing=4)
        wide_edit.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        wide_edit_controls=Gtk.Box(spacing=2); wide_edit.append(wide_edit_controls)
        self.build_edit_controls(wide_edit_controls)
        wide_edit.set_visible(False); toolbar.append(wide_edit)
        self.sync_edit_controls()
        # No scrolling toolbar: below this width, use the mobile-style popover.
        # Use sp rather than px so the breakpoint respects GNOME text scaling.
        bp=Adw.Breakpoint.new(Adw.BreakpointCondition.parse('max-width: 980sp'))
        def narrow(*_):
            self.compact_layout=True
            wide.set_visible(False); compact.set_visible(True); self.sync_edit_controls()
        def expanded(*_):
            self.compact_layout=False
            compact_pop.popdown(); compact.set_visible(False); wide.set_visible(True); self.sync_edit_controls()
        bp.connect('apply',narrow); bp.connect('unapply',expanded); self.add_breakpoint(bp)

        self.stack=Gtk.Stack(); self.stack.set_vexpand(True); root.append(self.stack)
        empty=Adw.StatusPage(title='No image loaded',description='Paste an image, drop a file here, or open an image.',icon_name=icon_name('image'))
        eb=Gtk.Box(spacing=8,halign=Gtk.Align.CENTER); self.button(eb,'Paste image (Ctrl+V)','clipboard-paste',self.paste); self.button(eb,'Open image (Ctrl+O)','folder-open',self.open_file); empty.set_child(eb); self.stack.add_named(empty,'empty')
        self.area=Gtk.DrawingArea(); self.area.set_draw_func(self.paint); self.area.set_hexpand(True); self.area.set_vexpand(True); self.stack.add_named(self.area,'canvas'); self.stack.set_visible_child_name('empty')
        drag=Gtk.GestureDrag(); drag.set_button(1); drag.connect('drag-begin',self.begin); drag.connect('drag-update',self.update); drag.connect('drag-end',self.end); self.area.add_controller(drag)
        drop=Gtk.DropTarget.new(Gio.File,Gdk.DragAction.COPY); drop.connect('drop',lambda d,f,x,y:self.load_file(f)); self.stack.add_controller(drop)
        footer=Gtk.Box(spacing=4); self.margins(footer,8,5); root.append(footer)
        self.status=Gtk.Label(label='Ready',xalign=0,hexpand=True); self.status.set_ellipsize(Pango.EllipsizeMode.END); self.status.set_single_line_mode(True); footer.append(self.status)
        self.button(footer,'Zoom out','zoom-out',lambda:self.set_zoom(self.zoom/1.2)); self.button(footer,'Fit to window','maximize',lambda:self.set_zoom(1)); self.button(footer,'Zoom in','zoom-in',lambda:self.set_zoom(self.zoom*1.2))
        self.choose(self.tool); self.connect('close-request',self.on_close)
        for name,keys,fn in [('paste',['<Control>v'],self.paste),('copy',['<Control>c'],lambda:self.copy_image(False)),('copyclose',['<Control>Return'],lambda:self.copy_image(True)),('open',['<Control>o'],self.open_file),('save',['<Control>s'],self.save),('undo',['<Control>z'],self.undo),('redo',['<Control><Shift>z','<Control>y'],self.redo),('delete',['Delete'],self.delete)]:
            act=Gio.SimpleAction.new(name,None); act.connect('activate',lambda a,p,fn=fn:fn()); self.add_action(act); app.set_accels_for_action('win.'+name,keys)

    @staticmethod
    def margins(widget,x,y):
        widget.set_margin_start(x); widget.set_margin_end(x); widget.set_margin_top(y); widget.set_margin_bottom(y)
    @staticmethod
    def describe(widget,label):
        widget.set_tooltip_text(label)
        # Tooltips also serve as accessible names on older GTK releases; set it explicitly.
        widget.update_property([Gtk.AccessibleProperty.LABEL],[label])
    @staticmethod
    def image(name):
        im=Gtk.Image.new_from_icon_name(icon_name(name)); im.set_pixel_size(20); return im
    def button(self,box,label,icon,fn,pack=None,position=None,pop=None):
        b=Gtk.Button(); b.set_child(self.image(icon)); self.describe(b,label)
        def clicked(_):
            if pop: pop.popdown()
            fn()
        b.connect('clicked',clicked)
        if position is not None: box.attach(b,*position,1,1)
        elif pack: getattr(box,'pack_'+pack)(b)
        else: box.append(b)
        return b
    def menu(self,label,icon):
        b=Gtk.MenuButton(); b.set_child(self.image(icon)); self.describe(b,label)
        pop=Gtk.Popover(); body=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8); self.margins(body,10,10); pop.set_child(body); b.set_popover(pop)
        return b,pop,body
    def make_shape_icon(self,size=20):
        # Draw the exact annotation artwork at toolbar-icon size. The theme's
        # foreground (not the current annotation color or fill) keeps the
        # outline consistent with the other toolbar tools.
        icon=Gtk.DrawingArea(content_width=size,content_height=size)
        icon.set_halign(Gtk.Align.CENTER); icon.set_valign(Gtk.Align.CENTER)
        icon.set_can_target(False)
        icon.set_draw_func(self.draw_active_shape_icon)
        self.shape_icons.append(icon)
        return icon
    def draw_active_shape_icon(self,widget,c,w,h):
        if min(w,h)<=4: return
        rgba=widget.get_color()
        side=min(w,h)-4
        draw(c,dict(tool='Shape',shape=self.shape,x=(w-side)/2,y=(h-side)/2,w=side,h=side,
                    color=(rgba.red,rgba.green,rgba.blue),opacity=rgba.alpha,width=1.8,style='Outline'))
    def build_tools(self,container,pop=None):
        group=None
        for i,(t,icon) in enumerate(TOOLS.items()):
            b=Gtk.ToggleButton()
            if t=='Shape':
                b.set_child(self.make_shape_icon()); self.describe(b,'Shape: '+self.shape)
            else:
                b.set_child(self.image(icon)); self.describe(b,t)
            if group is not None: b.set_group(group)
            else: group=b
            widget=b
            if t=='Shape':
                widget=Gtk.Box(spacing=0); widget.add_css_class('linked'); widget.append(b)
                widget.append(self.build_shape_picker(pop))
            if pop: container.attach(widget,i%4,i//4,1,1)
            else: container.append(widget)
            self.tool_buttons[t].append(b)
            b.connect('toggled',lambda b,t=t:self.choose(t) if b.get_active() and not self.syncing_tools else None)
            if pop: b.connect('clicked',lambda b:pop.popdown())
    def build_shape_picker(self,parent_pop=None):
        # Native menu arrow, linked to the Shape toggle rather than a second tool.
        menu=Gtk.MenuButton(); menu.set_icon_name('pan-down-symbolic')
        self.describe(menu,'Choose shape: '+self.shape)
        shape_pop=Gtk.Popover(); shape_body=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
        self.margins(shape_body,10,10); shape_pop.set_child(shape_body); menu.set_popover(shape_pop)
        self.shape_menus.append(menu)
        grid=Gtk.Grid(column_spacing=4,row_spacing=4); shape_body.append(grid)
        self.shape_picker_grids.append(grid)
        def select_shape(n):
            self.set_shape(n); shape_pop.popdown()
            if parent_pop is not None: parent_pop.popdown()
        page_size=25; page_count=(len(NAMES)+page_size-1)//page_size; page=0
        navigation=Gtk.Box(spacing=6,halign=Gtk.Align.CENTER)
        previous=Gtk.Button(icon_name='pan-start-symbolic'); self.describe(previous,'Previous shapes')
        indicator=Gtk.Label(); following=Gtk.Button(icon_name='pan-end-symbolic'); self.describe(following,'Next shapes')
        navigation.append(previous); navigation.append(indicator); navigation.append(following)
        shape_body.append(navigation); navigation.set_visible(page_count>1)
        def show_page(index):
            nonlocal page
            page=max(0,min(page_count-1,index))
            while grid.get_first_child() is not None: grid.remove(grid.get_first_child())
            for i,n in enumerate(NAMES[page*page_size:(page+1)*page_size]):
                b=Gtk.Button(); d=Gtk.DrawingArea(content_width=34,content_height=34)
                d.set_draw_func(lambda a,c,w,h,n=n:self.draw_shape_picker_preview(a,c,w,h,n))
                b.set_child(d); self.describe(b,n+(' (outline only)' if not supports_fill(n) else ''))
                b.connect('clicked',lambda b,n=n:select_shape(n)); grid.attach(b,i%5,i//5,1,1)
            indicator.set_text(f'{page+1} / {page_count}')
            previous.set_sensitive(page>0); following.set_sensitive(page+1<page_count)
        previous.connect('clicked',lambda _:show_page(page-1)); following.connect('clicked',lambda _:show_page(page+1))
        shape_pop.connect('notify::visible',lambda p,*_:show_page(NAMES.index(self.shape)//page_size) if p.get_visible() else None)
        show_page(NAMES.index(self.shape)//page_size)
        return menu
    def draw_shape_picker_preview(self,widget,c,w,h,name):
        if min(w,h)<=8: return
        # Read the current color at draw time, not when the page was created.
        draw(c,dict(tool='Shape',shape=name,x=4,y=4,w=w-8,h=h-8,
                    color=self.color,opacity=1,width=2,style='Outline'))
    def refresh_shape_picker_colors(self):
        # Iterate only the current page of each picker, without retaining
        # drawing areas removed by pagination.
        for grid in self.shape_picker_grids:
            button=grid.get_first_child()
            while button is not None:
                button.get_child().queue_draw()
                button=button.get_next_sibling()
    def build_edit_controls(self,container,pop=None):
        actions=[('Smaller','shrink',lambda:self.modify(s=.85)),('Larger','expand',lambda:self.modify(s=1.18)),('Rotate 15 degrees','rotate-cw',lambda:self.modify(angle=math.pi/12)),('Delete selection (Delete)','trash-2',self.delete),('Edit text','file-pen',self.edit_text)]
        for i,(label,icon,fn) in enumerate(actions):
            b=self.button(container,label,icon,fn,position=(i%4,i//4) if pop else None,pop=pop)
            if icon=='file-pen': self.edit_text_buttons.append(b)
    def sync_edit_controls(self):
        # Keep the separators and controls together so no empty group occupies
        # space, including when switching between the two toolbar layouts.
        selected=self.selected is not None and 0<=self.selected<len(self.objects)
        is_text=selected and self.objects[self.selected]['tool']=='Text'
        for b in self.edit_text_buttons: b.set_visible(is_text)
        self.wide_edit.set_visible(selected and not self.compact_layout)
        self.compact_edit.set_visible(selected and self.compact_layout)
    def set_selection(self,index):
        self.selected=index
        self.sync_edit_controls()
        if hasattr(self,'fill_buttons'): self.sync_fill_controls()
    def build_fill_controls(self,settings):
        # Keep fill choices inside the existing popover; a Gtk.DropDown
        # opens a second modal popover and can leave the parent input grab stuck.
        label=Gtk.Label(label='Shape fill',xalign=0,valign=Gtk.Align.START)
        settings.attach(label,0,3,1,1)
        options=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2)
        settings.attach(options,1,3,1,1)
        group=None; buttons=[]
        for style in ('Outline','Filled','Translucent'):
            b=Gtk.CheckButton(label=style)
            if group is None: group=b
            else: b.set_group(group)
            self.describe(b,'Shape fill: '+style)
            options.append(b); buttons.append((b,style))
        # Initialize before connecting signals so restoring preferences does
        # not change the model or create an undo checkpoint.
        for b,style in buttons:
            if style==self.style: b.set_active(True)
        self.fill_buttons=dict((style,b) for b,style in buttons)
        self.syncing_fill=False
        for b,style in buttons:
            b.connect('toggled',lambda b,style=style:self.change('style',style) if b.get_active() and not self.syncing_fill else None)
    def fill_context(self):
        if self.selected is not None and 0<=self.selected<len(self.objects):
            obj=self.objects[self.selected]
            return obj['tool']!='Shape' or supports_fill(obj['shape']),obj.get('style',self.style)
        return self.tool!='Shape' or supports_fill(self.shape),self.style
    def sync_fill_controls(self):
        allowed,style=self.fill_context()
        self.syncing_fill=True
        try:
            for name,b in self.fill_buttons.items():
                b.set_sensitive(allowed or name=='Outline')
                self.describe(b,'Shape fill: '+name+(' (unavailable for this outline-only shape)' if not allowed and name!='Outline' else ''))
            self.fill_buttons[style if allowed else 'Outline'].set_active(True)
        finally: self.syncing_fill=False
    def spin(self,grid,row,label,lo,hi,value,fn):
        grid.attach(Gtk.Label(label=label,xalign=0),0,row,1,1); b=Gtk.SpinButton.new_with_range(lo,hi,1); b.set_value(value); self.describe(b,label); b.connect('value-changed',lambda b:fn(b.get_value())); grid.attach(b,1,row,1,1)
    def notify(self,msg): self.toast.add_toast(Adw.Toast.new(msg))
    def choose(self,t):
        changed=self.tool!=t; self.tool=t; self.syncing_tools=True
        try:
            for b in self.tool_buttons[t]: b.set_active(True)
        finally: self.syncing_tools=False
        if hasattr(self,'compact_current'):
            if t=='Shape':
                self.compact_display.set_visible_child_name('shape')
                label='Shape: '+self.shape
            else:
                self.compact_current.set_from_icon_name(icon_name(TOOLS[t]))
                self.compact_display.set_visible_child_name('tool')
                label=t
            self.describe(self.compact_button,'Tools and editing (current: '+label+')')
        if changed: self.set_selection(None)
        if hasattr(self,'fill_buttons'): self.sync_fill_controls()
        if hasattr(self,'area'): self.area.queue_draw()
    def set_shape(self,n):
        self.shape=n
        for icon in self.shape_icons: icon.queue_draw()
        for button in self.tool_buttons['Shape']: self.describe(button,'Shape: '+n)
        for menu in self.shape_menus: self.describe(menu,'Choose shape: '+n)
        self.choose('Shape')
    def update_palette_icon(self):
        # GTK symbolic foreground recolors the outline, not its empty interior.
        r,g,b=(max(0,min(255,round(c*255))) for c in self.color)
        color=f'#{r:02x}{g:02x}{b:02x}'
        brightness=(.2126*r+.7152*g+.0722*b)/255
        # Preserve the chosen foreground even for black/white, with a faint
        # opposing shadow to keep the icon legible against matching themes.
        shadow='none'
        if brightness<.20: shadow='0 0 1px rgba(255,255,255,0.85)'
        elif brightness>.85: shadow='0 0 1px rgba(0,0,0,0.85)'
        self.palette_css.load_from_string(f'image#{self.palette_icon.get_name()} {{ color: {color}; -gtk-icon-shadow: {shadow}; }}')
        self.describe(self.palette_button,'Annotation color: '+color.upper())
    def change_color(self,b):
        r=b.get_rgba(); self.change('color',(r.red,r.green,r.blue))
    def change(self,k,v):
        setattr(self,k,v)
        if k=='color':
            self.update_palette_icon()
            self.refresh_shape_picker_colors()
        if self.selected is not None: self.checkpoint(); self.objects[self.selected][k]=v; self.area.queue_draw()
    def on_close(self,*a):
        self.cancel_startup_clipboard()
        Gtk.StyleContext.remove_provider_for_display(self.get_display(),self.palette_css)
        try:
            self.config.parent.mkdir(parents=True,exist_ok=True); self.config.write_text(json.dumps(dict(tool=self.tool,color=self.color,width=self.width,opacity=self.opacity,style=self.style,font=self.font,shape=self.shape,size=[self.get_width(),self.get_height()])))
        except OSError: pass
        return False
    def arm_startup_clipboard(self):
        # A Wayland window may be presented before it has keyboard focus or a
        # clipboard selection offer. Arm before present(), then wait for the
        # first active toplevel notification, rather than guessing at launch.
        self.cancel_startup_clipboard()
        self.startup_clipboard_pending=True
        self.startup_clipboard_attempts=0
        self.startup_clipboard_cancellable=Gio.Cancellable()
        self.startup_clipboard_handler=self.connect('notify::is-active',self.startup_focus_changed)
        self.startup_focus_changed()
    def startup_focus_changed(self,*_):
        if not self.startup_clipboard_pending: return
        if self.is_active():
            if not self.startup_clipboard_attempts and not self.startup_clipboard_source:
                # Give GDK a main-loop turn to process the clipboard offer.
                self.startup_clipboard_source=GLib.idle_add(self.try_startup_clipboard)
        elif self.startup_clipboard_attempts or self.startup_clipboard_source:
            # Never read in the background or paste a later selection when the
            # user returns to an already-open editor.
            self.cancel_startup_clipboard()
    def try_startup_clipboard(self):
        self.startup_clipboard_source=0
        if not self.startup_clipboard_pending or not self.is_active() or self.base is not None:
            self.cancel_startup_clipboard()
            return GLib.SOURCE_REMOVE
        self.startup_clipboard_attempts+=1
        self.paste(quiet=True,startup=True)
        return GLib.SOURCE_REMOVE
    def cancel_startup_clipboard(self):
        # Clear the flag before cancellation, so even a late async completion
        # cannot replace an image selected by the user.
        self.startup_clipboard_pending=False
        if self.startup_clipboard_source:
            GLib.source_remove(self.startup_clipboard_source)
            self.startup_clipboard_source=0
        if self.startup_clipboard_handler:
            self.disconnect(self.startup_clipboard_handler)
            self.startup_clipboard_handler=0
        if self.startup_clipboard_cancellable is not None:
            self.startup_clipboard_cancellable.cancel()
            self.startup_clipboard_cancellable=None
    def paste(self,quiet=False,startup=False):
        if not startup: self.cancel_startup_clipboard()
        self.load_serial+=1; serial=self.load_serial
        def done(clip,res):
            if serial!=self.load_serial or (startup and not self.startup_clipboard_pending): return
            if startup and (not self.is_active() or self.base is not None):
                self.cancel_startup_clipboard()
                return
            try:
                t=clip.read_texture_finish(res)
                if t is None: raise ValueError('No image in clipboard')
                self.load_bytes(t.save_to_png_bytes().get_data())
            except (GLib.Error,ValueError) as e:
                if startup:
                    if self.startup_clipboard_pending and self.is_active() and self.base is None and self.startup_clipboard_attempts<STARTUP_CLIPBOARD_ATTEMPTS:
                        self.startup_clipboard_source=GLib.timeout_add(STARTUP_CLIPBOARD_RETRY_MS,self.try_startup_clipboard)
                    else: self.cancel_startup_clipboard()
                elif not quiet: self.notify('No readable image in clipboard')
            else:
                if startup: self.cancel_startup_clipboard()
        self.clip.read_texture_async(self.startup_clipboard_cancellable if startup else None,done)
    def load_bytes(self,data):
        p=GdkPixbuf.PixbufLoader.new(); p.write(data); p.close(); pix=p.get_pixbuf(); surf=cairo.ImageSurface(cairo.FORMAT_ARGB32,pix.get_width(),pix.get_height()); c=cairo.Context(surf); Gdk.cairo_set_source_pixbuf(c,pix,0,0); c.paint(); self.base=surf; self.objects=[]; self.undo_stack=[]; self.redo_stack=[]; self.set_selection(None); self.zoom=1; self.stack.set_visible_child_name('canvas'); self.refresh()
    def load_file(self,f):
        self.cancel_startup_clipboard()
        try: self.load_serial+=1; ok,data,_=f.load_contents(None); self.load_bytes(data); return True
        except (GLib.Error,ValueError,MemoryError) as e: self.notify('Cannot open image: '+str(e)); return False
    def open_file(self):
        self.cancel_startup_clipboard()
        d=Gtk.FileChooserNative.new('Open image',self,Gtk.FileChooserAction.OPEN,'Open','Cancel'); filt=Gtk.FileFilter(); filt.set_name('Images'); filt.add_pixbuf_formats(); d.add_filter(filt); d.connect('response',lambda d,r:(self.load_file(d.get_file()) if r==Gtk.ResponseType.ACCEPT else None,d.destroy())); d.show()
    def refresh(self):
        if self.base: self.status.set_text(f'{self.base.get_width()} × {self.base.get_height()} px   |   {len(self.objects)} annotations'); self.area.queue_draw()
    def checkpoint(self): self.undo_stack.append((self.base,copy.deepcopy(self.objects))); self.undo_stack=self.undo_stack[-40:]; self.redo_stack=[]
    def undo(self):
        if self.undo_stack: self.redo_stack.append((self.base,copy.deepcopy(self.objects))); self.base,self.objects=self.undo_stack.pop(); self.set_selection(None); self.refresh()
    def redo(self):
        if self.redo_stack: self.undo_stack.append((self.base,copy.deepcopy(self.objects))); self.base,self.objects=self.redo_stack.pop(); self.set_selection(None); self.refresh()
    def set_zoom(self,z): self.zoom=max(.25,min(4,z)); self.area.queue_draw()
    def paint(self,a,c,w,h):
        c.set_source_rgb(.23,.24,.26); c.paint()
        if not self.base:return
        iw,ih=self.base.get_width(),self.base.get_height(); self.scale=min(w/iw,h/ih)*self.zoom; self.offset=((w-iw*self.scale)/2,(h-ih*self.scale)/2); c.translate(*self.offset); c.scale(self.scale,self.scale); c.rectangle(0,0,iw,ih); c.clip(); c.set_source_surface(self.base); c.paint()
        for o in self.objects: draw(c,o)
        if self.draft:
            if self.draft['tool']=='Crop':
                x,y,w,h=bounds(self.draft); c.set_source_rgba(0,0,0,.5); c.rectangle(0,0,iw,ih); c.rectangle(x,y,w,h); c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD); c.fill(); c.set_fill_rule(cairo.FILL_RULE_WINDING); c.set_source_rgb(1,1,1); c.set_line_width(2/self.scale); c.rectangle(x,y,w,h); c.stroke()
            else: draw(c,self.draft)
        if self.selected is not None:
            x,y,w,h=bounds(self.objects[self.selected]); c.set_source_rgb(.15,.6,1); c.set_line_width(1.5/self.scale); c.set_dash([5/self.scale,3/self.scale]); c.rectangle(x-5/self.scale,y-5/self.scale,w+10/self.scale,h+10/self.scale); c.stroke()
    def coords(self,x,y): return ((x-self.offset[0])/self.scale,(y-self.offset[1])/self.scale)
    def begin(self,g,x,y):
        if not self.base:return
        self.start=self.coords(x,y); px,py=self.start; self.draft=None; self.original=None
        if not (0<=px<=self.base.get_width() and 0<=py<=self.base.get_height()):
            self.start=None
            if self.tool=='Select': self.set_selection(None); self.area.queue_draw()
            return
        if self.tool=='Select':
            index=None
            for i in reversed(range(len(self.objects))):
                bx,by,bw,bh=bounds(self.objects[i]); pad=max(8/self.scale,self.objects[i]['width']);
                if bx-pad<=px<=bx+bw+pad and by-pad<=py<=by+bh+pad: index=i; self.original=copy.deepcopy(self.objects[i]); break
            self.set_selection(index); self.area.queue_draw(); return
        if self.tool=='Text': return
        t=self.tool; self.draft=dict(tool=t,color=self.color,width=max(12,self.width*4) if t=='Highlighter' else self.width,opacity=min(.35,self.opacity) if t=='Highlighter' else self.opacity,shape=self.shape,style=(self.style if t!='Shape' or supports_fill(self.shape) else 'Outline'),x=px,y=py,w=0,h=0)
        if t in ('Pen','Highlighter','Arrow','Line'): self.draft['points']=[(px,py)]
    def update(self,g,dx,dy):
        if self.start is None:return
        x,y=self.start; dx/=self.scale; dy/=self.scale
        if self.original is not None:
            self.objects[self.selected]=transform(copy.deepcopy(self.original),dx,dy); self.area.queue_draw(); return
        if not self.draft:return
        t=self.draft['tool']
        if t in ('Pen','Highlighter'): self.draft['points'].append((x+dx,y+dy))
        elif t in ('Arrow','Line'): self.draft['points']=[(x,y),(x+dx,y+dy)]
        else: self.draft.update(x=min(x,x+dx),y=min(y,y+dy),w=abs(dx),h=abs(dy))
        self.area.queue_draw()
    def end(self,g,dx,dy):
        if self.start is None:return
        x,y=self.start
        if self.tool=='Text': self.text_dialog(x,y)
        elif self.original is not None:
            if dx or dy:
                changed=self.objects[self.selected]; self.objects[self.selected]=self.original; self.checkpoint(); self.objects[self.selected]=changed
        elif self.draft:
            o=self.draft; t=o['tool']
            if t=='Crop': self.crop(o)
            else:
                if t in ('Shape','Rectangle','Ellipse') and o['w']<3 and o['h']<3: o.update(x=x-35,y=y-35,w=70,h=70)
                if t!='Redact' or (o['w']>0 and o['h']>0): self.checkpoint(); self.objects.append(o)
        self.start=None; self.original=None; self.draft=None; self.refresh()
    def edit_text(self):
        if self.selected is not None and self.objects[self.selected]['tool']=='Text':
            o=self.objects[self.selected]; self.text_dialog(o['x'],o['y'],self.selected)
    def text_dialog(self,x,y,index=None):
        d=Gtk.Dialog(title='Edit text' if index is not None else 'Add text',transient_for=self,modal=True); cancel=Gtk.Button(); cancel.set_child(self.image('x')); self.describe(cancel,'Cancel'); d.add_action_widget(cancel,Gtk.ResponseType.CANCEL); accept=Gtk.Button(); accept.set_child(self.image('check')); self.describe(accept,'Apply text'); accept.add_css_class('suggested-action'); d.add_action_widget(accept,Gtk.ResponseType.OK); d.set_default_response(Gtk.ResponseType.OK); e=Gtk.Entry(activates_default=True,placeholder_text='Annotation text'); e.set_margin_top(12); e.set_margin_bottom(12); e.set_margin_start(12); e.set_margin_end(12); d.get_content_area().append(e)
        if index is not None: e.set_text(self.objects[index]['text'])
        def done(d,r):
            if r==Gtk.ResponseType.OK and e.get_text():
                text=e.get_text(); c=cairo.Context(self.base); c.select_font_face('Sans',cairo.FONT_SLANT_NORMAL,cairo.FONT_WEIGHT_BOLD); c.set_font_size(self.font); w=c.text_extents(text).x_advance; self.checkpoint(); 
                if index is None: self.objects.append(dict(tool='Text',text=text,font=self.font,x=x,y=y,w=w,h=self.font*1.2,color=self.color,opacity=self.opacity,width=self.width))
                else: self.objects[index].update(text=text,w=w,font=self.font,h=self.font*1.2)
                self.refresh()
            d.destroy()
        d.connect('response',done); d.present(); e.grab_focus()
    def modify(self,s=1,angle=0):
        if self.selected is not None: self.checkpoint(); o=self.objects[self.selected]; transform(o,s=s); o['angle']=o.get('angle',0)+angle; self.refresh()
    def delete(self):
        if self.selected is not None: self.checkpoint(); self.objects.pop(self.selected); self.set_selection(None); self.refresh()
    def crop(self,o):
        x,y,w,h=bounds(o); x1=max(0,int(x)); y1=max(0,int(y)); x2=min(self.base.get_width(),math.ceil(x+w)); y2=min(self.base.get_height(),math.ceil(y+h));
        if x2-x1<2 or y2-y1<2:return
        self.checkpoint(); new=cairo.ImageSurface(cairo.FORMAT_ARGB32,x2-x1,y2-y1); c=cairo.Context(new); c.set_source_surface(self.base,-x1,-y1); c.paint(); self.base=new; self.objects=[transform(o,-x1,-y1) for o in self.objects]; self.zoom=1
    def png(self):
        surf=cairo.ImageSurface(cairo.FORMAT_ARGB32,self.base.get_width(),self.base.get_height()); c=cairo.Context(surf); c.set_source_surface(self.base); c.paint();
        for o in self.objects: draw(c,o)
        b=io.BytesIO(); surf.write_to_png(b); return b.getvalue()
    def copy_image(self,close):
        if not self.base:return
        data=self.png()
        if close:
            cmd=['wl-copy','--type','image/png'] if 'Wayland' in self.get_display().__gtype__.name else ['xclip','-selection','clipboard','-t','image/png','-i']
            try:
                r=subprocess.run(cmd,input=data,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5,check=True); self.close(); return
            except (OSError,subprocess.SubprocessError): self.notify('Clipboard helper failed; window kept open. Use Copy or retry.')
        try: self.clip.set_content(Gdk.ContentProvider.new_for_value(Gdk.Texture.new_from_bytes(GLib.Bytes.new(data)))); self.notify('Image copied to clipboard')
        except GLib.Error as e: self.notify(str(e))
    def save(self):
        if not self.base:return
        d=Gtk.FileChooserNative.new('Save PNG',self,Gtk.FileChooserAction.SAVE,'Save','Cancel'); d.set_current_name('annotato.png')
        def done(d,r):
            if r==Gtk.ResponseType.ACCEPT:
                try: d.get_file().replace_contents(self.png(),None,False,Gio.FileCreateFlags.NONE,None); self.notify('PNG saved')
                except GLib.Error as e:self.notify(str(e))
            d.destroy()
        d.connect('response',done); d.show()
class App(Adw.Application):
    def __init__(self): super().__init__(application_id=APP,flags=Gio.ApplicationFlags.NON_UNIQUE | Gio.ApplicationFlags.HANDLES_OPEN)
    def do_activate(self):
        w=Window(self); w.arm_startup_clipboard(); w.present()
    def do_open(self,files,n_files,hint):
        # A file-manager/CLI launch must never be overwritten by clipboard auto-import.
        for f in files:
            w=Window(self); w.present(); w.load_file(f)
if __name__=='__main__': App().run(sys.argv)
