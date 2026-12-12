"""All the 3D drawing, built for an OpenGL ES 2.0 / GL 2.1 GPU (the Pi 3).

Everything that does not move is baked once into vertex-coloured meshes:
lighting is folded into the colours, so there are no lights at run time, and
fog is computed per vertex in a tiny shader. The forest is split into chunks
and only the chunks near enough to see are drawn.
"""
import math

import numpy as np
import pyray as rl

from .flight import GROUND_Y
from .mathutil import damp
from .world import CROWN_APEX_Y, CROWN_BASE_Y, SPAN, TILE, TREE_BASE_OFFSET, TREE_COUNT

SKY_TOP = (0x2A, 0x6B, 0xC4)
FOG_RGB = (0xCB, 0xE8, 0xF7)
FOG_NEAR = 260.0
FOG_FAR = 720.0
VIEW_FAR = 760.0
FOV_NORMAL = 62
FOV_DIVE = 78

SUN = np.array([120.0, 220.0, 80.0])
SUN /= np.linalg.norm(SUN)

CHUNKS = 4  # the forest tile is cut into CHUNKS x CHUNKS pieces
CHUNK = SPAN / CHUNKS


def _shade(normal, rgb):
    """Bake the web game's sun + hemisphere light into a flat colour."""
    n = normal / (np.linalg.norm(normal) + 1e-9)
    diffuse = max(0.0, float(n @ SUN))
    sky = 0.5 + 0.5 * n[1]  # hemisphere: up-facing faces get the sky colour
    k = 0.42 + 0.25 * sky + 0.62 * diffuse
    return tuple(min(255, int(c * k * 255)) for c in rgb)


class MeshBuilder:
    def __init__(self):
        self.verts = []
        self.colors = []

    def tri(self, a, b, c, rgb, shade=True):
        a, b, c = np.asarray(a, float), np.asarray(b, float), np.asarray(c, float)
        col = _shade(np.cross(b - a, c - a), rgb) if shade else tuple(int(v * 255) for v in rgb)
        self.verts.extend((a, b, c))
        self.colors.extend((col, col, col))

    def quad(self, a, b, c, d, rgb, shade=True):
        self.tri(a, b, c, rgb, shade)
        self.tri(a, c, d, rgb, shade)

    def build(self, keep):
        if not self.verts:
            return None
        v = np.asarray(self.verts, dtype=np.float32).ravel()
        c = np.asarray([(*col, 255) for col in self.colors], dtype=np.uint8).ravel()
        mesh = rl.Mesh()
        mesh.vertexCount = len(self.verts)
        mesh.triangleCount = len(self.verts) // 3
        vbuf = rl.ffi.new("float[]", v.tolist())
        cbuf = rl.ffi.new("unsigned char[]", c.tolist())
        keep.extend((vbuf, cbuf))  # raylib only borrows these; never unloaded
        mesh.vertices = vbuf
        mesh.colors = cbuf
        rl.upload_mesh(mesh, False)
        return rl.load_model_from_mesh(mesh)


def _two_sided(mb, a, b, c, d, rgb):
    mb.quad(a, b, c, d, rgb)
    mb.quad(d, c, b, a, rgb)


FOG_VS = """
attribute vec3 vertexPosition;
attribute vec4 vertexColor;
uniform mat4 mvp;
uniform mat4 matModel;
uniform vec3 camPos;
uniform vec3 fogColor;
uniform vec2 fogRange;
varying vec4 fragColor;
void main() {
    vec3 world = (matModel * vec4(vertexPosition, 1.0)).xyz;
    float f = clamp((distance(world, camPos) - fogRange.x) / (fogRange.y - fogRange.x), 0.0, 1.0);
    fragColor = vec4(mix(vertexColor.rgb, fogColor, f), 1.0);
    gl_Position = mvp * vec4(vertexPosition, 1.0);
}
"""
FOG_FS = """
varying vec4 fragColor;
void main() { gl_FragColor = fragColor; }
"""


def _glsl(src, stage):
    """Adapt the GLSL 1.00-style source to whatever context raylib created."""
    version = rl.rl_get_version()
    if version == rl.RL_OPENGL_ES_20:
        head = "#version 100\nprecision mediump float;\n"
        return head + src
    if version in (rl.RL_OPENGL_21, rl.RL_OPENGL_11):
        return "#version 110\n" + src
    # Desktop GL 3.3+ (development machines).
    src = src.replace("gl_FragColor", "finalColor")
    if stage == "vs":
        src = src.replace("attribute", "in").replace("varying", "out")
        return "#version 330\n" + src
    src = src.replace("varying", "in")
    return "#version 330\nout vec4 finalColor;\n" + src


class Renderer:
    def __init__(self, game, render_w, render_h):
        self.game = game
        self.keep = []
        self.target = rl.load_render_texture(render_w, render_h)
        self.render_w, self.render_h = render_w, render_h
        if hasattr(rl, "rl_set_clip_planes"):
            rl.rl_set_clip_planes(0.5, VIEW_FAR)

        self.shader = rl.load_shader_from_memory(_glsl(FOG_VS, "vs"), _glsl(FOG_FS, "fs"))
        self.shader.locs[rl.SHADER_LOC_MATRIX_MODEL] = rl.get_shader_location(self.shader, "matModel")
        self.loc_cam = rl.get_shader_location(self.shader, "camPos")
        self.cam_buf = rl.ffi.new("float[3]")
        rl.set_shader_value(self.shader, rl.get_shader_location(self.shader, "fogColor"),
                            rl.ffi.new("float[3]", [c / 255 for c in FOG_RGB]), rl.SHADER_UNIFORM_VEC3)
        rl.set_shader_value(self.shader, rl.get_shader_location(self.shader, "fogRange"),
                            rl.ffi.new("float[2]", [FOG_NEAR, FOG_FAR]), rl.SHADER_UNIFORM_VEC2)

        self.chunks = self._build_forest(game.forest)
        self.ground = self._build_ground()
        self.star = self._build_star()
        self.burst = self._build_burst()
        self.bird_body, self.wing_l, self.wing_r = self._build_bird()

        self.camera = rl.Camera3D(rl.Vector3(0, 0, 0), rl.Vector3(0, 0, 1), rl.Vector3(0, 1, 0),
                                  FOV_NORMAL, rl.CAMERA_PERSPECTIVE)
        self.cam_look = [0.0, 0.0, 0.0]
        self.wing_phase = 0.0
        self.flap_boost = 0.0
        self.place_camera(snap=True)

    # ---------------------------------------------------------------- meshes

    def _fogged(self, model):
        if model is not None:
            model.materials[0].shader = self.shader
        return model

    def _build_forest(self, forest):
        """Each crown is drawn as a pyramid over a square skirt down to the
        ground, which follows the collision shape in Forest.hits_tree: a
        cone above the crown base and full width below it."""
        builders = [[MeshBuilder() for _ in range(CHUNKS)] for _ in range(CHUNKS)]
        dark = 0.62
        for i in range(TREE_COUNT):
            x, z = forest.x[i], forest.z[i]
            r = forest.radius[i]
            base = forest.crown_base[i]
            apex = forest.apex[i]
            rgb = forest.color[i]
            under = tuple(c * dark for c in rgb)
            ang = i * 1.7
            corners = []
            for k in range(4):
                a = ang + k * math.pi / 2
                corners.append((x + math.cos(a) * r, z + math.sin(a) * r))
            cx = min(CHUNKS - 1, int((x + TILE) // CHUNK))
            cz = min(CHUNKS - 1, int((z + TILE) // CHUNK))
            mb = builders[cx][cz]
            top = (x, apex, z)
            for k in range(4):
                (ax, az), (bx, bz) = corners[k], corners[(k + 1) % 4]
                # Wound so the face points outward (raylib culls back faces).
                mb.tri(top, (bx, base, bz), (ax, base, az), rgb)
                mb.quad((ax, base, az), (bx, base, bz), (bx, 0.0, bz), (ax, 0.0, az), under)
        chunks = []
        for cx in range(CHUNKS):
            for cz in range(CHUNKS):
                model = self._fogged(builders[cx][cz].build(self.keep))
                centre = (-TILE + (cx + 0.5) * CHUNK, -TILE + (cz + 0.5) * CHUNK)
                chunks.append((model, centre))
        return chunks

    def _build_ground(self):
        """A coarse grid that follows the bird, coloured like the web game's
        ground, so the fog fades it into the sky at the horizon."""
        mb = MeshBuilder()
        step = 80
        n = int(VIEW_FAR * 2 / step)
        half = n * step / 2
        green = (0x63 / 255, 0x9A / 255, 0x4E / 255)
        for i in range(n):
            for j in range(n):
                x0, z0 = -half + i * step, -half + j * step
                x1, z1 = x0 + step, z0 + step
                mb.quad((x0, 0, z0), (x0, 0, z1), (x1, 0, z1), (x1, 0, z0), green, shade=False)
        self.ground_step = step
        return self._fogged(mb.build(self.keep))

    def _build_star(self):
        mb = MeshBuilder()
        s = 2.4 * 1.25
        top, bot = (0, s, 0), (0, -s, 0)
        ring = [(s, 0, 0), (0, 0, s), (-s, 0, 0), (0, 0, -s)]
        gold = (1.0, 0.82, 0.34)
        for k in range(4):
            a, b = ring[k], ring[(k + 1) % 4]
            mb.tri(top, b, a, gold, shade=False)
            mb.tri(bot, a, b, (1.0, 0.68, 0.10), shade=False)
        return mb.build(self.keep)

    def _build_burst(self):
        mb = MeshBuilder()
        s = 2.2
        ring = [(s, 0, 0), (0, 0, s), (-s, 0, 0), (0, 0, -s)]
        pale = (1.0, 0.94, 0.72)
        for k in range(4):
            a, b = ring[k], ring[(k + 1) % 4]
            mb.tri((0, s, 0), b, a, pale, shade=False)
            mb.tri((0, -s, 0), a, b, pale, shade=False)
        return mb.build(self.keep)

    def _build_bird(self):
        """A rhinoceros hornbill in a few dozen triangles, facing +Z."""
        black = (0.12, 0.12, 0.13)
        white = (0.93, 0.92, 0.88)
        yellow = (0.98, 0.80, 0.22)
        orange = (0.93, 0.45, 0.12)

        body = MeshBuilder()

        def box(mb, x0, y0, z0, x1, y1, z1, rgb):
            p = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                 (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
            faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 4, 7, 3), (1, 2, 6, 5), (3, 7, 6, 2), (0, 1, 5, 4)]
            for a, b, c, d in faces:
                mb.quad(p[a], p[b], p[c], p[d], rgb)

        box(body, -1.1, -0.9, -2.6, 1.1, 0.9, 2.2, black)       # body
        box(body, -0.9, -0.95, -2.4, 0.9, -0.5, 1.6, white)      # belly
        box(body, -0.7, -0.2, 2.2, 0.7, 1.2, 3.4, black)         # head
        box(body, -0.35, -0.4, 3.4, 0.35, 0.5, 6.0, yellow)      # beak
        box(body, -0.3, 0.5, 3.0, 0.3, 1.3, 5.2, orange)         # casque
        box(body, -0.9, -0.3, -5.2, 0.9, 0.3, -2.6, white)       # tail
        box(body, -0.95, -0.32, -5.25, 0.95, 0.32, -4.4, black)  # tail band

        def wing(sign):
            mb = MeshBuilder()
            # Hinged at x=0 so it can be rotated about the shoulder.
            tip = 7.5 * sign
            _two_sided(mb, (0, 0, 1.4), (tip * 0.55, 0, 1.0), (tip * 0.55, 0, -1.6), (0, 0, -1.8), black)
            _two_sided(mb, (tip * 0.55, 0, 1.0), (tip, 0, 0.0), (tip, 0, -1.2), (tip * 0.55, 0, -1.6), white)
            return mb.build(self.keep)

        return body.build(self.keep), wing(1), wing(-1)

    # ---------------------------------------------------------------- camera

    def place_camera(self, snap=False, dt=0.0):
        f = self.game.flight
        p = f.position
        fx, fz = math.sin(f.heading), math.cos(f.heading)
        side_x, side_z = -math.cos(f.heading), math.sin(f.heading)
        dx = p.x - fx * 46 + side_x * f.steer * -7 - fx * f.dive * 10
        dy = p.y + 28 - f.dive * 14
        dz = p.z - fz * 46 + side_z * f.steer * -7 - fz * f.dive * 10
        tx, ty, tz = p.x + fx * 30, p.y - 7, p.z + fz * 30
        c = self.camera
        if snap:
            c.position = rl.Vector3(dx, dy, dz)
            self.cam_look = [tx, ty, tz]
        else:
            c.position = rl.Vector3(damp(c.position.x, dx, 6, dt), damp(c.position.y, dy, 4, dt),
                                    damp(c.position.z, dz, 6, dt))
            lk = self.cam_look
            lk[0], lk[1], lk[2] = damp(lk[0], tx, 7, dt), damp(lk[1], ty, 5, dt), damp(lk[2], tz, 7, dt)
        c.target = rl.Vector3(*self.cam_look)
        wanted = FOV_NORMAL + (FOV_DIVE - FOV_NORMAL) * f.dive
        c.fovy = damp(c.fovy, wanted, 6, dt) if not snap else wanted

    # ---------------------------------------------------------------- frame

    def draw_scene(self, dt, t):
        game = self.game
        f = game.flight
        if game.phase == "title" and dt == 0:
            self.place_camera(snap=True)
        self.place_camera(dt=dt)
        cam = self.camera

        # Wing animation: steady beat, a big sweep on each real flap, folded in a dive.
        if game.last_flap > 0:
            self.flap_boost = 1.0
        self.flap_boost = max(0.0, self.flap_boost - dt * 2.5)
        rate = 5.0 + 9.0 * self.flap_boost
        self.wing_phase += dt * rate * (0.35 if f.gliding and self.flap_boost == 0 else 1.0)
        amp = (0.25 + 0.55 * self.flap_boost) * (1 - f.dive)
        wing_angle = math.degrees(math.sin(self.wing_phase) * amp) - 55 * f.dive

        rl.begin_texture_mode(self.target)
        rl.clear_background(rl.Color(*FOG_RGB, 255))
        rl.draw_rectangle_gradient_v(0, 0, self.render_w, int(self.render_h * 0.45),
                                     rl.Color(*SKY_TOP, 255), rl.Color(*FOG_RGB, 255))
        rl.begin_mode_3d(cam)

        self.cam_buf[0], self.cam_buf[1], self.cam_buf[2] = cam.position.x, cam.position.y, cam.position.z
        rl.set_shader_value(self.shader, self.loc_cam, self.cam_buf, rl.SHADER_UNIFORM_VEC3)

        white = rl.WHITE
        # Ground, snapped to its own grid so it never visibly slides.
        gs = self.ground_step
        gx, gz = round(f.position.x / gs) * gs, round(f.position.z / gs) * gs
        rl.draw_model(self.ground, rl.Vector3(gx, -1.0, gz), 1.0, white)

        # Forest chunks: only those near enough and not behind the camera.
        fx, fz = math.sin(f.heading), math.cos(f.heading)
        px, pz = f.position.x, f.position.z
        reach = VIEW_FAR + CHUNK * 0.71
        ox0 = round(px / SPAN) * SPAN
        oz0 = round(pz / SPAN) * SPAN
        for ox in (ox0 - SPAN, ox0, ox0 + SPAN):
            for oz in (oz0 - SPAN, oz0, oz0 + SPAN):
                for model, (cx, cz) in self.chunks:
                    if model is None:
                        continue
                    wx, wz = cx + ox, cz + oz
                    ddx, ddz = wx - px, wz - pz
                    if ddx * ddx + ddz * ddz > reach * reach:
                        continue
                    if ddx * fx + ddz * fz < -CHUNK * 0.71 - 60:
                        continue
                    rl.draw_model(model, rl.Vector3(ox, 0, oz), 1.0, white)

        # Stars.
        for i, s in enumerate(game.stars.positions):
            rl.draw_model_ex(self.star, rl.Vector3(s.x, s.y, s.z), rl.Vector3(0, 1, 0),
                             math.degrees(game.stars.spin_at(i, t)) % 360, rl.Vector3(1, 1, 1), white)
        for b in game.stars.bursts:
            if b[3] > 0:
                g = 1 + (1 - b[3]) * 3.2
                rl.draw_model_wires_ex(self.burst, rl.Vector3(b[0], b[1], b[2]), rl.Vector3(0, 1, 0),
                                       (1 - b[3]) * 180, rl.Vector3(g, g, g), rl.Color(255, 240, 184, 255))

        # The bird.
        rl.rl_push_matrix()
        rl.rl_translatef(f.position.x, f.position.y, f.position.z)
        rl.rl_rotatef(math.degrees(f.heading), 0, 1, 0)
        rl.rl_rotatef(-math.degrees(f.pitch), 1, 0, 0)
        rl.rl_rotatef(math.degrees(f.bank), 0, 0, 1)
        rl.draw_model(self.bird_body, rl.Vector3(0, 0, 0), 1.0, white)
        for model, sign in ((self.wing_l, 1), (self.wing_r, -1)):
            rl.rl_push_matrix()
            rl.rl_translatef(0.9 * sign, 0.5, 0.2)
            rl.rl_rotatef(wing_angle * sign, 0, 0, 1)
            rl.draw_model(model, rl.Vector3(0, 0, 0), 1.0, white)
            rl.rl_pop_matrix()
        rl.rl_pop_matrix()

        rl.end_mode_3d()
        rl.end_texture_mode()

    def blit(self, screen_w, screen_h):
        src = rl.Rectangle(0, 0, self.render_w, -self.render_h)  # render textures are upside down
        rl.draw_texture_pro(self.target.texture, src, rl.Rectangle(0, 0, screen_w, screen_h),
                            rl.Vector2(0, 0), 0, rl.WHITE)

    def project(self, v, screen_w, screen_h):
        """Screen position of a world point, or None when it is behind the camera."""
        c = self.camera
        fx, fy, fz = c.target.x - c.position.x, c.target.y - c.position.y, c.target.z - c.position.z
        if (v.x - c.position.x) * fx + (v.y - c.position.y) * fy + (v.z - c.position.z) * fz <= 0:
            return None
        s = rl.get_world_to_screen_ex(rl.Vector3(v.x, v.y, v.z), c, screen_w, screen_h)
        return s.x, s.y
