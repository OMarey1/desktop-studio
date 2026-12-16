// SPDX-License-Identifier: GPL-3.0-or-later
import Clutter from 'gi://Clutter';
import Cogl from 'gi://Cogl';
import Mtk from 'gi://Mtk';
import GObject from 'gi://GObject';

// Coordinates are local to the dock. The rounded-box distance and its gradient
// give the direction and thickness of the refracting lip, including the corners.
const uniforms = 'uniform float aw, ah, ar, insetX, bend, tintAmount, shine, lightMode, focusX, intensity, cropX, cropY, visibleY;';
const fragment = `
vec2 crop = vec2(cropX,cropY);
vec2 size = vec2(aw, ah);
vec2 upper = vec2(cropX,visibleY)-0.5/size;
vec2 p = (cogl_tex_coord.st - 0.5) * size;
vec2 q = abs(p) - size * 0.5 + ar + vec2(insetX,0.0);
vec2 k = max(q, vec2(0.0));
float distanceInside = ar - length(k) - min(max(q.x,q.y),0.0);
vec2 normal = sign(p) * k / max(length(k),0.001);
float bevel = 1.0-smoothstep(0.0,ar*0.85,distanceInside);
vec2 offset = normal * (bend * ar * 0.48 * bevel * bevel);
vec2 uv = clamp(cogl_tex_coord.st - offset / size, vec2(0.0), vec2(1.0));
vec2 d = vec2(2.6) / size;
vec3 base = texture2D(cogl_sampler,clamp((uv)*crop,0.5/size,upper)).rgb;
vec3 soft = (texture2D(cogl_sampler,clamp((uv+d)*crop,0.5/size,upper)).rgb + texture2D(cogl_sampler,clamp((uv-d)*crop,0.5/size,upper)).rgb
    + texture2D(cogl_sampler,clamp((uv+vec2(d.x,-d.y))*crop,0.5/size,upper)).rgb
    + texture2D(cogl_sampler,clamp((uv+vec2(-d.x,d.y))*crop,0.5/size,upper)).rgb) * 0.25;
float busy = smoothstep(0.04,0.46,length(base-soft));
vec3 surface = mix(base,soft,0.42+busy*0.45);
vec3 veil = mix(vec3(0.045,0.06,0.105),vec3(0.95,0.968,1.0),lightMode);
float lum = dot(surface,vec3(0.213,0.715,0.072));
surface = mix(surface,veil,clamp(0.10+tintAmount+0.21*busy+0.20*abs(lum-lightMode),0.0,0.92));
float edge = 1.0-smoothstep(0.2,1.8,distanceInside);
float spec = pow(abs(dot(normal,vec2(-0.48,-0.877))),5.0);
float along = (p.x - focusX) / max(ah*1.6,1.0);
float glint = intensity * exp(-along*along) * max(-normal.y,0.0);
surface += shine * (edge*(1.5+2.6*spec+glint*1.65)+bevel*(spec*0.86+glint*0.5));
surface *= 1.0-0.14*exp(-abs(distanceInside-2.2));
float coverage = smoothstep(-0.25,0.9,distanceInside);
cogl_texel = vec4(clamp(surface,0.0,1.0)*coverage,coverage);
`;

export const Lens = GObject.registerClass(class AuroraDockLens extends Clutter.Effect {
    _init(settings, light) {
        super._init();
        this.options = settings;
        this.light = light;
        this.box = new Clutter.ActorBox();
        this.frames = 0;
        this.inset = 0;
        this.focusX = 0;
        this.intensity = 0;
    }

    allocate(context, w, h, scale) {
        const texture = Cogl.Texture2D.new_with_size(context, w, h);
        texture.allocate();
        const buffer = Cogl.Offscreen.new_with_texture(texture);
        buffer.allocate();
        const pipe = Cogl.Pipeline.new(context);
        pipe.set_layer_texture(0, texture);
        pipe.set_layer_wrap_mode(0, Cogl.PipelineWrapMode.CLAMP_TO_EDGE);
        const shader = Cogl.Snippet.new(Cogl.SnippetHook.TEXTURE_LOOKUP, uniforms, null);
        shader.set_replace(fragment);
        pipe.add_layer_snippet(0, shader);
        const params = {aw:w, ah:h, ar:Math.min(h*0.42, 24*scale),
            bend:this.options.refraction, tintAmount:this.options.tint,
            shine:this.options.highlights, lightMode:this.light ? 1 : 0};
        for (const [key, value] of Object.entries(params))
            pipe.set_uniform_1f(pipe.get_uniform_location(key), value);
        const locations={};
        for (const key of ['cropX','cropY','visibleY','focusX','intensity','insetX'])
            locations[key]=pipe.get_uniform_location(key);
        this.tile = {buffer, pipe, w, h, scale, context, locations};
    }

    vfunc_paint_node(node, context) {
        const actor = this.get_actor();
        const fallback = () => node.add_child(new Clutter.ActorNode(actor, -1));
        if (this.failed || actor.is_in_clone_paint())
            return fallback();
        try {
            const fb = context.get_framebuffer();
            const onStage = this.view && fb === this.view.get_framebuffer();
            const [sx, sy] = actor.get_transformed_position();
            // An area screenshot has its own framebuffer and shifted viewport.
            // Never sample the live display into an independent render target.
            if (!onStage && (fb.get_viewport_width()!==global.stage.width ||
                    fb.get_viewport_height()!==global.stage.height))
                return fallback();
            const layout = onStage ? this.view.layout : {
                x:-fb.get_viewport_x(), y:-fb.get_viewport_y(),
                width:fb.get_width(), height:fb.get_height(),
            };
            const scale = onStage ? this.view.get_scale() : 1;
            const x = Math.round((sx-layout.x)*scale);
            const y = Math.round((sy-layout.y)*scale);
            // Reuse one full-size texture throughout a gesture. Sample only
            // the physical rectangle occupied by the scaled dock.
            const tw = Math.round(actor.width*scale);
            const th = Math.round(actor.height*scale);
            const [width,height] = actor.get_transformed_size();
            const w = Math.min(tw,Math.round(width*scale));
            const h = Math.min(th,Math.round(height*scale));
            // During reveal, copy only onscreen rows. Keep full-height UVs
            // for the lens geometry and clamp reads to initialized texels.
            const visibleH=Math.min(h,fb.get_height()-y);
            if (w<1 || visibleH<1 || x<0 || y<0 || x+w>fb.get_width())
                return fallback();
            const gpu = fb.get_context();
            if (!onStage || this.tile?.w !== tw || this.tile.h !== th || this.tile.context !== gpu ||
                this.tile.scale !== scale)
                this.allocate(gpu,tw,th,scale);

            // Only read the freshly painted part. Pixels outside damage may
            // still contain our own icons from an earlier compositor frame.
            const damage = onStage ? context.get_redraw_clip() : null;
            const iter = damage ? new Mtk.RegionIterator() : null;
            if (iter) iter.init(damage);
            for (; !iter || !iter.at_end(); iter.next()) {
                const r = iter ? iter.rectangle : layout;
                const l = Math.max(x, Math.ceil((r.x-layout.x)*scale));
                const t = Math.max(y, Math.ceil((r.y-layout.y)*scale));
                const right = Math.min(x+w, Math.floor((r.x+r.width-layout.x)*scale));
                const bottom = Math.min(y+visibleH, Math.floor((r.y+r.height-layout.y)*scale));
                if (l>=right || t>=bottom) {
                    if (!iter) break;
                    continue;
                }
                if (fb.blit(this.tile.buffer,l,t,l-x,t-y,right-l,bottom-t) === false)
                    throw new Error('Backdrop blit failed');
                this.tile.valid ||= right-l===w && bottom-t===visibleH;
                if (!iter) break;
            }
            if (!this.tile.valid)
                return fallback();
            const {pipe,locations}=this.tile;
            pipe.set_uniform_1f(locations.cropX,w/tw);
            pipe.set_uniform_1f(locations.cropY,h/th);
            pipe.set_uniform_1f(locations.visibleY,visibleH/th);
            pipe.set_uniform_1f(locations.focusX,this.focusX*scale);
            pipe.set_uniform_1f(locations.intensity,this.intensity);
            pipe.set_uniform_1f(locations.insetX,this.inset*scale);
            const surface = new Clutter.PipelineNode(this.tile.pipe);
            this.box.init(0,0,actor.width,actor.height);
            surface.add_texture_rectangle(this.box,0,0,1,1);
            node.add_child(surface);
            if (!onStage) this.tile=null;
            else this.frames++;
        } catch (error) {
            this.failed = true;
            console.warn('Aurora using opaque dock', error);
            fallback();
        }
    }
});
