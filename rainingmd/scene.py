"""The Nexus in three dimensions: glass drops on water, rain, and the cat.

Everything is drawn by the graphics card into a picture nobody sees, and the
window then paints that picture like any other. The window itself never turns
into an OpenGL surface, which is what makes frameless, rounded windows flicker
on some drivers. When a computer cannot do this, `Scene.open()` returns None and
the Nexus draws itself flat instead.

The shapes are the brand mark's own outline turned on a lathe, and match the
drop on the website. There are no lights: each shader paints with a few flat
tones of ink and cream, so it stays quick and looks drawn rather than rendered."""
from __future__ import annotations

import math
import os
import random
import re
from array import array

from ._qt import *  # noqa: F401,F403
from .theme import *  # noqa: F401,F403

try:  # a trimmed build or an odd platform may not have it; the flat picture needs none of this
    from PySide6.QtOpenGL import QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat, QOpenGLShader, QOpenGLShaderProgram, QOpenGLTexture
except ImportError:
    QOpenGLShaderProgram = None

BULB = 1.62                      # radius of the round part of the drop
TIP = 258 / 156                  # how far the tip is above its centre, in radii
HIGH = BULB * (1 + TIP)          # the whole drop
N_RIPPLES, N_SPRITES = 8, 48


def outline(y: float) -> float:
    """Half the drop's width at height y: the logo, as a formula."""
    v = y / BULB - 1
    if v <= 0:
        return BULB * math.sqrt(max(0.0, 1 - v * v))
    s = min(1.0, v / TIP)
    return BULB * (1 - s) * (1 + s * (1.0017 + s * (-0.7367 + s * (-0.4337 + s * 0.309))))


class Spring:
    """Everything soft in the scene is one of these."""

    __slots__ = ("x", "v", "k", "d")

    def __init__(self, x: float = 0.0, k: float = 90.0, d: float = 12.0):
        self.x, self.v, self.k, self.d = x, 0.0, k, d

    def step(self, to: float, dt: float) -> float:
        self.v += (self.k * (to - self.x) - self.d * self.v) * dt
        self.x += self.v * dt
        return self.x


# --------------------------------------------------------------------------- #
# The camera, shared by the 3D scene, the flat picture, the labels and the mouse
# --------------------------------------------------------------------------- #
class Camera:
    FOV = math.radians(30)
    PITCH = (math.radians(14), math.radians(78))

    def __init__(self):
        self.yaw, self.pitch, self.zoom = 0.0, math.radians(34), 1.0
        self.w = self.h = 1.0
        self.fit = 20.0              # distance at which everything fits
        self.ox = self.oy = 0.0      # where the middle of the water sits, off the middle of the view
        self.update()

    def update(self):
        self.dist = self.fit / self.zoom
        cy, sy, cp, sp = math.cos(self.yaw), math.sin(self.yaw), math.cos(self.pitch), math.sin(self.pitch)
        self.back = (sy * cp, sp, cy * cp)                 # from the water toward the eye
        self.right = (cy, 0.0, -sy)
        self.up = (-sy * sp, cp, -cy * sp)
        self.eye = tuple(c * self.dist for c in self.back)
        self.focal = self.h / 2 / math.tan(self.FOV / 2)   # pixels per unit at distance one

    def project(self, x: float, y: float, z: float) -> tuple[float, float, float]:
        """A place in the scene -> (pixel x, pixel y, pixels per unit there)."""
        r, u, b = self.right, self.up, self.back
        depth = self.dist - (x * b[0] + y * b[1] + z * b[2])
        s = self.focal / max(0.1, depth)
        return (self.w / 2 + self.ox + (x * r[0] + z * r[2]) * s,
                self.h / 2 + self.oy - (x * u[0] + y * u[1] + z * u[2]) * s, s)

    def place(self, px: float, py: float, depth: float) -> tuple[float, float, float]:
        """A pixel and a distance -> a place in the scene."""
        a = (px - self.w / 2 - self.ox) * depth / self.focal
        c = -(py - self.h / 2 - self.oy) * depth / self.focal
        k = self.dist - depth
        return tuple(self.right[i] * a + self.up[i] * c + self.back[i] * k for i in range(3))

    def frame(self, w: float, h: float, radius: float, tall: float, box: QRectF):
        """Stand just far enough away for the outer ring and the middle drop to fill `box`."""
        self.w, self.h = max(1.0, w), max(1.0, h)
        self.ox = self.oy = 0.0
        zoom, self.zoom = self.zoom, 1.0
        ring = [(radius * math.cos(a * math.tau / 20), 0.0, radius * math.sin(a * math.tau / 20)) for a in range(20)] + [(0.0, tall, 0.0)]
        near, far = radius * 1.05, 400.0
        for _ in range(26):
            self.fit = (near + far) / 2
            self.update()
            pts = [self.project(*p) for p in ring]
            x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
            y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
            if x1 - x0 > box.width() or y1 - y0 > box.height():
                near = self.fit
            else:
                far = self.fit
        self.ox, self.oy = box.center().x() - (x0 + x1) / 2, box.center().y() - (y0 + y1) / 2
        self.zoom = zoom
        self.update()

    def matrix(self) -> QMatrix4x4:
        m = QMatrix4x4()
        m.translate(2 * self.ox / self.w, -2 * self.oy / self.h)
        m.perspective(math.degrees(self.FOV), self.w / self.h, max(0.5, self.dist * 0.05), self.dist * 4 + 40)
        m.lookAt(QVector3D(*self.eye), QVector3D(0, 0, 0), QVector3D(*self.up))
        return m


# --------------------------------------------------------------------------- #
# The cat, as moods and springs. No drawing in here.
# --------------------------------------------------------------------------- #
class Cat:
    def __init__(self):
        S = Spring
        self.t = 0.0
        self.squash, self.bob, self.hop = S(1, 150, 7.5), S(0, 38, 3.2), S(0, 120, 10)
        self.lean_x, self.lean_z = S(0, 70, 5), S(0, 70, 5)
        self.face = S(0, 16, 7)                               # turns to keep facing you
        self.yaw, self.pitch, self.roll = S(0, 42, 9), S(0, 42, 9), S(0, 40, 8)
        self.ears = (S(0, 190, 9), S(0, 190, 9))
        self.glow = S(1, 30, 6)
        self.wobble = self.stroke = self.joy = self.sleepy = self.bored = 0.0
        self.blink, self.blink_at, self.twitch_at, self.bob_at = 9.0, 2.0, 4.0, 1.5
        self.look = (0.0, 0.0)
        self.idle = 9.0

    def wake(self):
        if self.sleepy > 0.5:
            self.ears[0].v += 5
            self.ears[1].v += 5
        self.bored = 0.0

    def land(self, force: float = 1.0):
        self.squash.v -= 5.0 * force
        self.wobble = min(0.085, self.wobble + 0.08 * force)
        self.bob.v -= 2.0 * force
        self.hop.v += 2.2 * force
        self.glow.v += 1.4 * force
        self.blink = 0.0
        self.wake()

    def pet(self, distance: float):
        self.stroke += min(60.0, distance)
        if self.stroke > 210:
            self.joy = max(self.joy, 1.6)

    def step(self, dt: float, facing: float) -> bool:
        """Advance; True when the drop dips and should send out a ripple."""
        self.t += dt
        t, dip = self.t, False
        if t > self.bob_at:
            self.bob_at, dip = t + random.uniform(2.8, 4.2), True
            self.bob.v -= 0.4
        self.bob.step(0, dt)
        self.squash.x = min(1.3, max(0.72, self.squash.step(1, dt)))
        self.wobble *= 0.13 ** dt
        self.lean_x.step(math.sin(t * 0.8) * 0.035 + self.look[0] * 0.05, dt)
        self.lean_z.step(math.sin(t * 0.63) * 0.02, dt)
        self.hop.step(0, dt)
        self.face.step(facing, dt)
        # moods
        self.bored += dt
        self.idle += dt
        self.stroke *= 0.32 ** dt
        self.joy = max(0.0, self.joy - dt)
        self.sleepy += ((1 if self.bored > 24 else 0) - self.sleepy) * min(1.0, dt * (0.9 if self.bored > 24 else 7))
        sl, joy = self.sleepy, self.joy > 0.2
        if joy:
            self.wobble = max(self.wobble, 0.009)             # purring
        self.glow.step(1 + math.sin(t * 1.7) * 0.03 - 0.22 * sl, dt)
        lx, ly = (math.sin(t * 0.37) * 0.35, math.sin(t * 0.29) * 0.12) if self.idle > 5 else self.look
        self.yaw.step(lx * 0.6 * (1 - sl), dt)
        self.pitch.step(ly * 0.28 * (1 - sl) + 0.34 * sl - (0.10 if joy else 0), dt)
        self.roll.step((math.sin(t * 3.4) * 0.13 if joy else 0) + 0.12 * sl, dt)
        if t > self.twitch_at:
            self.twitch_at = t + random.uniform(2.5, 6)
            random.choice(self.ears).v += random.uniform(2.4, 4)
        for e in self.ears:
            e.step(0.10 * sl + (0.16 if joy else 0), dt)
        if t > self.blink_at:
            self.blink, self.blink_at = 0.0, t + random.uniform(2.2, 5.2)
        self.blink += dt
        return dip


# --------------------------------------------------------------------------- #
# Meshes: position and normal, plain triangles
# --------------------------------------------------------------------------- #
def lathe(profile, seg: int, scale=(1.0, 1.0, 1.0)) -> array:
    """Turn (radius, height) points around the upright axis."""
    n, sx, sy, sz = len(profile), *scale
    normals = []
    for i in range(n):
        a, b = profile[max(0, i - 1)], profile[min(n - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy) or 1.0
        normals.append((dy / ln, -dx / ln))
    out = array("f")
    spin = [(math.cos(k * math.tau / seg), math.sin(k * math.tau / seg)) for k in range(seg + 1)]

    def vertex(i, k):
        (r, y), (nr, ny), (c, s) = profile[i], normals[i], spin[k]
        nx, my, nz = nr * c / sx, ny / sy, nr * s / sz
        ln = math.sqrt(nx * nx + my * my + nz * nz) or 1.0
        return (r * c * sx, y * sy, r * s * sz, nx / ln, my / ln, nz / ln)

    for i in range(n - 1):
        for k in range(seg):
            a, b, c, d = vertex(i, k), vertex(i + 1, k), vertex(i + 1, k + 1), vertex(i, k + 1)
            for v in (a, b, c, a, c, d):
                out.extend(v)
    return out


def ball(r: float, sx: float, sy: float, sz: float, seg: int = 24) -> array:
    m = max(6, seg // 2)
    return lathe([(max(1e-4, r * math.cos(a)), r * math.sin(a)) for a in (-math.pi / 2 + math.pi * i / m for i in range(m + 1))], seg, (sx, sy, sz))


def smooth(points, per: int = 5):
    """A curve through the points (Catmull-Rom)."""
    out, n = [], len(points)
    for i in range(n - 1):
        p = [points[max(0, i - 1)], points[i], points[i + 1], points[min(n - 1, i + 2)]]
        for j in range(per):
            t = j / per
            out.append(tuple(0.5 * (2 * p[1][c] + (p[2][c] - p[0][c]) * t + (2 * p[0][c] - 5 * p[1][c] + 4 * p[2][c] - p[3][c]) * t * t
                                    + (3 * p[1][c] - p[0][c] - 3 * p[2][c] + p[3][c]) * t ** 3) for c in (0, 1)))
    return [(max(1e-4, x), y) for x, y in out + [points[-1]]]


def tube(p0, p1, p2, r: float, steps: int = 12, seg: int = 6) -> array:
    """A thin round line along a quadratic curve: whiskers and closed eyes."""
    def at(t):
        u = 1 - t
        return [u * u * a + 2 * u * t * b + t * t * c for a, b, c in zip(p0, p1, p2)]

    rings = []
    for i in range(steps + 1):
        c, a, b = at(i / steps), at(max(0, i / steps - 0.01)), at(min(1, i / steps + 0.01))
        g = QVector3D(b[0] - a[0], b[1] - a[1], b[2] - a[2]).normalized()
        n = QVector3D.crossProduct(g, QVector3D(0, 0, 1) if abs(g.z()) < 0.95 else QVector3D(1, 0, 0)).normalized()
        m = QVector3D.crossProduct(n, g)
        rings.append([(c, n * math.cos(k * math.tau / seg) + m * math.sin(k * math.tau / seg)) for k in range(seg + 1)])
    out = array("f")
    for i in range(steps):
        for k in range(seg):
            for c, n in (rings[i][k], rings[i + 1][k], rings[i + 1][k + 1], rings[i][k], rings[i + 1][k + 1], rings[i][k + 1]):
                out.extend((c[0] + n.x() * r, c[1] + n.y() * r, c[2] + n.z() * r, n.x(), n.y(), n.z()))
    return out


def fan(points) -> array:
    """A flat shape facing the front."""
    out = array("f")
    for i in range(1, len(points) - 1):
        for x, y in (points[0], points[i], points[i + 1]):
            out.extend((x, y, 0.0, 0.0, 0.0, 1.0))
    return out


def drop_profile(low: int, high: int):
    pts = [(max(1e-3, math.cos(a) * BULB), BULB + math.sin(a) * BULB) for a in (-math.pi / 2 + math.pi / 2 * i / low for i in range(low + 1))]
    for i in range(1, high + 1):
        y = BULB + BULB * TIP * (1 - (1 - i / high) ** 1.35)
        pts.append((max(1e-3, outline(y)), y))
    return pts


# --------------------------------------------------------------------------- #
# Shaders. Old-fashioned GLSL on purpose: it runs everywhere, macOS included.
# --------------------------------------------------------------------------- #
HEAD_F = "#ifdef GL_ES\n#extension GL_OES_standard_derivatives : enable\nprecision highp float;\n#endif\n"
OUTLINE = f"""float outline(float y){{float v=y/{BULB:.3f}-1.0;if(v<=0.0)return {BULB:.3f}*sqrt(max(0.0,1.0-v*v));
float s=min(1.0,v/{TIP:.5f});return {BULB:.3f}*(1.0-s)*(1.0+s*(1.0017+s*(-.7367+s*(-.4337+s*.309))));}}
"""
DROP_V = f"""attribute vec3 aPos;attribute vec3 aNor;uniform mat4 uP;uniform mat4 uV;uniform mat4 uM;
uniform float uSq;uniform float uWob;uniform float uT;uniform vec2 uLean;varying vec3 vN;varying vec3 vE;varying vec3 vL;
vec3 jelly(vec3 p){{float v=p.y/{HIGH:.3f};p.xz*=mix(1.0/sqrt(uSq),1.0,v*v*.4);p.y*=uSq;
float a=atan(p.z,p.x+1e-5),r=sin(p.y*2.4-uT*11.0)*.6+sin(a*2.0+uT*8.0)*.5*(1.0-v);
p.xz*=1.0+uWob*r*smoothstep(0.0,.22,v)*(1.0-smoothstep(.7,1.0,v));p.xz+=uLean*v*v;return p;}}
void main(){{vec3 n=aNor,t=normalize(abs(n.y)<.99?cross(vec3(0.,1.,0.),n):vec3(1.,0.,0.)),b=cross(n,t);
vec3 p=jelly(aPos),q=jelly(aPos+t*.02)-p,w=jelly(aPos+b*.02)-p;
vN=(uV*uM*vec4(cross(q,w),0.0)).xyz;vL=aPos;vec4 e=uV*uM*vec4(p,1.0);vE=-e.xyz;gl_Position=uP*uM*vec4(p,1.0);}}"""
# the lit inside of the middle drop, behind the cat
PAPER_F = f"""varying vec3 vN;varying vec3 vE;varying vec3 vL;uniform vec3 uA;uniform vec3 uB;uniform vec3 uC;uniform vec3 uD;uniform float uGlow;
void main(){{float e=abs(dot(normalize(vN),normalize(vE))),y=vL.y/{HIGH:.3f};
float l=e*.75+smoothstep(0.0,.55,y)*.34+smoothstep(.55,1.0,y)*.8;
vec3 c=mix(uA,uB,smoothstep(.30,.36,l));c=mix(c,uC,smoothstep(.52,.60,l));c=mix(c,uD,smoothstep(.86,1.0,l)*.8);
gl_FragColor=vec4(c*(.93+.07*uGlow),1.0);}}"""
DAB = """float dab(vec3 n,float y){float g=atan(n.x,n.z);
vec2 q=vec2((g+.86+(y-1.55)*.10)/.13,(y-1.55)/.40);float w=1.0-smoothstep(.88,1.0,pow(pow(abs(q.x),2.6)+pow(abs(q.y),2.6),.385));
return max(w,1.0-smoothstep(.88,1.0,length(vec2((g+.90)/.115,(y-.93)/.10))));}
"""
GLASS_F = DAB + f"""varying vec3 vN;varying vec3 vE;varying vec3 vL;uniform vec3 uEdge;uniform vec3 uHi;uniform float uFull;
void main(){{vec3 n=normalize(vN),v=normalize(vE);float f=1.0-max(dot(n,v),0.0),y=vL.y/{BULB:.3f};
float edge=mix(smoothstep(.30,.95,f)*.85+.05,smoothstep(.60,.98,f)*.66,uFull)*(1.0-uFull*smoothstep(2.0,2.5,y));
float low=smoothstep(.70,.76,f)*(1.0-smoothstep(.86,.92,f))*smoothstep(.25,.6,dot(normalize(n.xy+1e-4),vec2(.751,-.660)));
float s=max(dab(n,y)*.95,low*.55),a=s+edge*(1.0-s);gl_FragColor=vec4((uHi*s+uEdge*edge*(1.0-s))/max(a,1e-3),a);}}"""
# a note: the same drop, small and solid; hollow while it is still unwritten
BEAD_F = DAB + f"""varying vec3 vN;varying vec3 vE;varying vec3 vL;uniform vec3 uA;uniform vec3 uB;uniform vec3 uC;uniform vec3 uD;uniform vec3 uHi;uniform vec3 uBg;
uniform float uDim;uniform float uHot;uniform float uHollow;uniform float uAlpha;
void main(){{vec3 n=normalize(vN),v=normalize(vE);float f=1.0-max(dot(n,v),0.0),y=vL.y/{BULB:.3f};
float l=dot(n,normalize(vec3(-.5,.62,.6)))*.5+.5+smoothstep(1.2,2.6,y)*.18+uHot*.12;
vec3 c=mix(uA,uB,smoothstep(.36,.44,l));c=mix(c,uC,smoothstep(.58,.68,l));c=mix(c,uD,uHot*.6);
c=mix(c,uA,smoothstep(.72,.98,f)*.55);float s=dab(n,y);c=mix(c,uHi,s*.9);
float rim=smoothstep(.42,.90,f);vec4 k=vec4(mix(c,uBg,uDim),1.0);
if(uHollow>.5)k=vec4(mix(mix(uB,uC,uHot),uBg,uDim),max(rim*.95,s*.85)+.05+.10*uHot);
gl_FragColor=vec4(k.rgb,k.a*uAlpha);}}"""
INK_V = """attribute vec3 aPos;attribute vec3 aNor;uniform mat4 uP;uniform mat4 uV;uniform mat4 uM;varying vec3 vN;varying vec3 vE;
#ifdef HOSE
uniform vec3 P0;uniform vec3 P1;uniform vec3 P2;uniform vec3 P3;uniform float r0;uniform float r1;
vec3 bz(float t){float u=1.0-t;return u*u*u*P0+3.0*u*u*t*P1+3.0*u*t*t*P2+t*t*t*P3;}
vec3 db(float t){float u=1.0-t;return 3.0*u*u*(P1-P0)+6.0*u*t*(P2-P1)+3.0*t*t*(P3-P2);}
#endif
void main(){vec3 p=aPos,n=aNor;
#ifdef HOSE
float t=clamp(aPos.y,0.0,1.0);vec3 g=normalize(db(t)+vec3(0.,1e-4,0.)),up=abs(g.z)<.95?vec3(0.,0.,1.):vec3(1.,0.,0.);
vec3 b=normalize(cross(g,up)),m=cross(b,g);n=b*aPos.x+m*aPos.z;p=bz(t)+n*mix(r0,r1,t);
#endif
vN=(uV*uM*vec4(n,0.0)).xyz;vec4 e=uV*uM*vec4(p,1.0);vE=-e.xyz;gl_Position=uP*uM*vec4(p,1.0);}"""
INK_F = """varying vec3 vN;varying vec3 vE;uniform vec3 uA;uniform vec3 uB;uniform vec3 uC;uniform float uFlat;
void main(){vec3 n=normalize(vN),v=normalize(vE);float d=dot(n,normalize(vec3(-.45,.8,.45))),f=1.0-max(dot(n,v),0.0);
vec3 c=mix(uA,uB,smoothstep(.42,.50,d));c=mix(c,uC,smoothstep(.70,.80,f)*(.35+.5*smoothstep(-.2,.6,n.y)));
gl_FragColor=vec4(mix(c,uA,uFlat),1.0);}"""
WATER_V = """attribute vec3 aPos;uniform mat4 uP;uniform float uSpan;varying vec3 vW;
void main(){vW=vec3(aPos.x*uSpan,0.0,aPos.y*uSpan);gl_Position=uP*vec4(vW,1.0);}"""
WATER_F = OUTLINE + f"""varying vec3 vW;uniform vec4 uR[{N_RIPPLES}];uniform vec4 uRings;uniform vec3 uEye;uniform vec3 uCream;uniform vec2 uYaw;
uniform float uT;uniform float uGlow;uniform float uSq;uniform float uK;uniform float uGrow;uniform float uHotRing;
uniform float uFar;uniform float uFull;uniform float uLift;uniform float uInk;
float H(vec2 p){{float h=0.0;for(int i=0;i<{N_RIPPLES};i++){{vec4 r=uR[i];float a=uT-r.z;if(a>4.5||a<0.0)continue;
float d=distance(p,r.xy)-a*3.2,w=.45+a*.3;h+=r.w*exp(-a*.95)*exp(-d*d/(w*w))*cos(d*4.6);}}return h;}}
float line(float x,float w){{return 1.0-smoothstep(w-.6,w+.6,abs(x)/fwidth(x));}}
void main(){{vec2 p=vW.xz;float r=length(p),h=H(p),e=.04;vec2 g=vec2(H(p+vec2(e,0.))-h,H(p+vec2(0.,e))-h)/e;
float lamp=exp(-r*r/(16.0*uK*uK))*uGlow,a=0.0;
// the wave lines from the corners of the page, kept faint under the threads
vec2 q=vec2(p.x*uYaw.x-p.y*uYaw.y,p.x*uYaw.y+p.y*uYaw.x);
float drift=sin(q.x*.9+q.y*.4+uT*.45)*.22+sin(q.x*.37-uT*.28+q.y*.8)*.30,v=(q.y+drift+h*1.2)/.95,fw=fwidth(v);
a+=(1.0-smoothstep(.5,1.5,abs(fract(v)-.5)/fw))*(1.0-smoothstep(.16,.42,fw))*(.045+.20*lamp);
// one ring for every step away from the note in the middle
for(int i=0;i<4;i++){{float R=i==0?uRings.x:i==1?uRings.y:i==2?uRings.z:uRings.w;if(R<=0.0)continue;
float hot=abs(float(i+1)-uHotRing)<.5?1.0:0.0,x=r-R*uGrow-h*.5;
a+=line(x,.55+hot*.5)*(.30-.03*float(i)+.45*hot)+exp(-x*x*9.0)*(.030+.07*hot);}}
a+=max(0.0,dot(-g,vec2(uYaw.y,uYaw.x))*.55)*(.35+.4*lamp)+abs(h)*.10+lamp*.07;
// the middle drop in the water: follow the mirrored ray and look at the logo there
vec3 E=vec3(0.0,uEye.y,length(uEye.xz)),W=vec3(q.x,0.0,q.y);vec2 gq=vec2(g.x*uYaw.x-g.y*uYaw.y,g.x*uYaw.y+g.y*uYaw.x);
vec3 d=reflect(normalize(W-E),normalize(vec3(-gq.x*.35+drift*.035,1.0,-gq.y*.35)));
if(uFull>.5&&q.y>0.0&&d.z<-.02){{vec3 w=W-d*(W.z/d.z);vec2 m=vec2(w.x,w.y-uLift)/uK;m.y/=uSq;
float in_=smoothstep(0.0,.07,outline(m.y)-abs(m.x))*step(0.0,m.y)*step(m.y,{HIGH:.3f});vec2 k=m-vec2(0.0,{BULB * 1.12:.3f});
float cat=max(1.0-length(k/vec2(.90,.76)),1.0-length((k+vec2(0.,1.05))/vec2(.66,.72)));
a=mix(a,mix(.42-.10*m.y,.03,smoothstep(-.02,.06,cat)),in_*uGrow);}}
gl_FragColor=vec4(uCream,clamp(a*uInk,0.0,1.0)*(1.0-smoothstep(uFar*.92,uFar*1.55,r)));}}"""
# threads carry both their old and their new ends, so a whole picture can glide
# from one arrangement to the next without being rebuilt
THREAD_V = """attribute vec4 a0;attribute vec4 a1;attribute vec4 b0;attribute vec4 b1;attribute vec4 aK;
uniform mat4 uP;uniform vec2 uView;uniform float uMix;uniform float uHot;uniform float uDim;uniform float uW;
varying float vU;varying float vS;varying float vA;varying float vDot;varying float vHot;varying float vWide;varying float vLen;varying float vDir;
void main(){vec2 A=mix(a0.xy,a1.xy,uMix),B=mix(b0.xy,b1.xy,uMix);float t=a0.z;
float pull=min(dot(A,A),dot(B,B))<.02?0.0:.34;vec2 c=(A+B)*.5*(1.0-pull);
vec2 p=mix(mix(A,c,t),mix(c,B,t),t),d=mix(c-A,B-c,t);if(dot(d,d)<1e-6)d=vec2(1.,0.);
vHot=(abs(aK.x-uHot)<.5||abs(aK.y-uHot)<.5)?1.0:0.0;
vec4 k=uP*vec4(p.x,.02,p.y,1.0),k2=uP*vec4(p.x+normalize(d).x*.05,.02,p.y+normalize(d).y*.05,1.0);
vec2 s=normalize((k2.xy/k2.w-k.xy/k.w)*uView+1e-6);
vDot=b0.z;vWide=(vDot>.5?1.7:mix(.8,1.6,vHot))*uW;float o=a0.w*(vWide+1.2);
k.xy+=vec2(-s.y,s.x)*o*2.0/uView*k.w;vS=o;vU=t;vLen=length(d);vDir=b0.w;
vA=aK.z*mix(aK.w,1.0,uMix)*mix(uDim,1.0,vHot);gl_Position=k;}"""
THREAD_F = """varying float vU;varying float vS;varying float vA;varying float vDot;varying float vHot;varying float vWide;varying float vLen;varying float vDir;
uniform vec3 uCream;uniform vec3 uHi;uniform float uT;uniform float uPx;
void main(){float a=1.0-smoothstep(vWide-.7,vWide+.7,abs(vS)),b=mix(vA,.95,vHot);
if(vDot>.5){float x=(fract(vU*vLen*2.0/.30)-.5)*.30*uPx;a=1.0-smoothstep(vWide-.7,vWide+.7,length(vec2(x,vS)));}
else if(vHot>.5&&vDir>.5){float w=fract(vU*vLen*2.0*.42-uT*.75);b=.42+.58*smoothstep(.45,1.0,w);}
gl_FragColor=vec4(mix(uCream,uHi,vHot),a*b);}"""
RAIN_V = """attribute vec4 aA;attribute vec2 aC;uniform mat4 uP;uniform vec3 uRight;uniform float uT;uniform float uTop;uniform float uSpan;uniform float uK;varying float vA;
void main(){float fall=mod(aA.y*uTop+uT*aA.w,uTop),y=uTop-fall;vec3 c=vec3(aA.x*uSpan,y,aA.z*uSpan);float r=length(c.xz)/uK;
float lit=exp(-(r*r+(y-2.0)*(y-2.0)*.25)/7.0);vA=smoothstep(0.0,.8,y)*(1.0-smoothstep(uTop*.8,uTop,y))*(.10+.16*fract(aA.w*7.13)+.45*lit);
if(r<1.66&&y<(4.3-r*1.7)*uK+.3)vA=0.0;
gl_Position=uP*vec4(c+uRight*aC.x*.016+vec3(0.,aC.y*(.22+aA.w*.045),0.)-uRight*aC.y*.05,1.0);}"""
RAIN_F = "varying float vA;uniform vec3 uCream;void main(){if(vA<.01)discard;gl_FragColor=vec4(uCream,vA*.62);}"
LAND_V = """attribute vec4 aA;attribute vec2 aC;uniform mat4 uP;uniform float uT;uniform float uSpan;varying vec2 u;varying float vL;
float h(float n){return fract(sin(n)*43758.5453);}
void main(){float c=(uT+aA.z*10.0)/aA.y,k=floor(c);vL=fract(c);float s=.10+vL*.55;u=aC;
vec2 p=vec2(h(aA.x*91.0+k*1.7),h(aA.x*283.0+k*2.3))*2.0-1.0;p*=uSpan*.62;if(length(p)<1.6)vL=1.0;
gl_Position=uP*vec4(p.x+aC.x*s,.01,p.y+aC.y*s,1.0);}"""
LAND_F = """varying vec2 u;varying float vL;uniform vec3 uCream;
void main(){float d=length(u),w=fwidth(d);float a=(1.-smoothstep(.6*w,1.8*w,abs(d-.80)))*(1.-smoothstep(.10,.22,w));
gl_FragColor=vec4(uCream,a*(1.-vL)*(1.-vL)*.5);}"""
SPRITE_V = """attribute vec2 aC;uniform mat4 uP;uniform vec3 uRight;uniform vec3 uUp;uniform vec4 uAt;uniform vec3 uCell;varying vec2 u;
void main(){float s=sin(uCell.y),c=cos(uCell.y);vec2 q=vec2(aC.x*c-aC.y*s,aC.x*s+aC.y*c)*uAt.w*.5;
u=(vec2(mod(uCell.x,4.0),floor(uCell.x/4.0))+vec2(aC.x,-aC.y)*.5+.5)/4.0;gl_Position=uP*vec4(uAt.xyz+uRight*q.x+uUp*q.y,1.0);}"""
SPRITE_F = "varying vec2 u;uniform sampler2D uTex;uniform vec3 uCream;uniform float uA;void main(){float a=texture2D(uTex,u).a*uA;if(a<.01)discard;gl_FragColor=vec4(uCream,a);}"
HALO_F = "varying vec2 u;uniform vec3 uCream;uniform float uA;void main(){float d=length(u);gl_FragColor=vec4(uCream,pow(max(0.,1.-d),2.2)*uA);}"
HALO_V = """attribute vec2 aC;uniform mat4 uP;uniform vec3 uRight;uniform vec3 uUp;uniform vec4 uAt;varying vec2 u;
void main(){u=aC;gl_Position=uP*vec4(uAt.xyz+(uRight*aC.x+uUp*aC.y)*uAt.w,1.0);}"""

GLYPHS = ("#", "*", ">", "-", "[[", "]]", "==", "`", "1.", "_")

# Two tones, turned inside out for the light theme: a cream lantern with an ink
# cat by night, an ink drop with a cream cat by day.
TONES = {
    "dark": {"paper": ((.722, .667, .486), (.878, .820, .635), (.973, .937, .800), (1, .976, .886)), "edge": (.24, .23, .17), "hi": (1, .992, .945),
             "cat": ((.051, .075, .067), (.112, .137, .122), (.545, .522, .416)), "face": (.973, .937, .800), "ear": (.196, .227, .200), "ink": 1.0},
    "light": {"paper": ((.045, .066, .058), (.078, .106, .096), (.112, .145, .131), (.160, .198, .181)), "edge": (.50, .49, .40), "hi": (.80, .79, .69),
              "cat": ((.800, .752, .585), (.973, .937, .800), (1, .985, .92)), "face": (.051, .075, .067), "ear": (.690, .630, .470), "ink": 1.5},
}


class _Program:
    """A shader program that remembers where its uniforms live."""

    def __init__(self, vertex: str, fragment: str):
        self.p = QOpenGLShaderProgram()
        ok = self.p.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, vertex)
        ok = ok and self.p.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, HEAD_F + fragment)
        if not ok or not self.p.link():
            raise RuntimeError(self.p.log())
        self._loc: dict[str, int] = {}

    def loc(self, name: str) -> int:
        if name not in self._loc:
            self._loc[name] = self.p.uniformLocation(name)
        return self._loc[name]

    def f(self, **values):
        for k, v in values.items():
            self.p.setUniformValue1f(self.loc(k), float(v))

    def v(self, **values):
        for k, v in values.items():
            self.p.setUniformValue(self.loc(k), *(float(x) for x in v))

    def m(self, **values):
        for k, v in values.items():
            self.p.setUniformValue(self.loc(k), v)


class _Mesh:
    def __init__(self, data: array, layout):
        """`layout`: (attribute name, floats) in order."""
        self.b = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        self.b.create()
        self.layout, self.stride = layout, sum(n for _, n in layout)
        self.count = 0
        self.fill(data)

    def fill(self, data: array):
        self.b.bind()
        raw = data.tobytes()
        self.b.allocate(raw, len(raw))
        self.b.release()
        self.count = len(data) // self.stride

    def draw(self, gl, prog: _Program, mode: int = 0x0004):
        if not self.count:
            return
        self.b.bind()
        at, on = 0, []
        for name, n in self.layout:
            loc = prog.p.attributeLocation(name)
            if loc >= 0:
                prog.p.enableAttributeArray(loc)
                prog.p.setAttributeBuffer(loc, 0x1406, at * 4, n, self.stride * 4)
                on.append(loc)
            at += n
        gl.glDrawArrays(mode, 0, self.count)
        for loc in on:
            prog.p.disableAttributeArray(loc)
        self.b.release()


class Bead:
    """One note, ready to draw."""

    __slots__ = ("x", "y", "z", "size", "dim", "hot", "hollow", "alpha")

    def __init__(self, x, y, z, size, dim, hot, hollow, alpha):
        self.x, self.y, self.z, self.size, self.dim, self.hot, self.hollow, self.alpha = x, y, z, size, dim, hot, hollow, alpha


class Frame:
    """What one picture shows. The view fills it in, the scene draws it."""

    def __init__(self):
        self.t = 0.0
        self.beads: list[Bead] = []
        self.middle: Bead | None = None
        self.cat: Cat | None = None
        self.rings: list[float] = []
        self.span = 10.0             # where the water ends
        self.grow = 1.0              # 0..1 while the picture opens
        self.mix = 1.0               # 0..1 while notes glide to new places
        self.hot = -1                # index of the note under the pointer
        self.hot_ring = 0
        self.dim_threads = 1.0
        self.sprites: list[tuple] = []


class Scene:
    """The graphics card's side. One is enough for the whole app."""

    _one: "Scene | None" = None
    _tried = False

    @classmethod
    def open(cls) -> "Scene | None":
        if not cls._tried:
            cls._tried = True
            if QOpenGLShaderProgram is not None and os.environ.get("RAINING_MD_FLAT") != "1":
                try:
                    cls._one = cls()
                except Exception:  # no 3D here: the flat picture takes over
                    cls._one = None
                    current = QOpenGLContext.currentContext()
                    if current is not None:
                        current.doneCurrent()
        return cls._one

    def __init__(self):
        self.ctx = QOpenGLContext()
        if not self.ctx.create():
            raise RuntimeError("no OpenGL")
        self.surface = QOffscreenSurface()
        self.surface.setFormat(self.ctx.format())
        self.surface.create()
        if not self.ctx.makeCurrent(self.surface):
            raise RuntimeError("no OpenGL surface")
        self.gl = self.ctx.functions()
        name = str(self.gl.glGetString(0x1F01) or "")
        # Drawn by the processor instead of a graphics card: works, but only move when asked to.
        self.slow = bool(re.search(r"llvmpipe|softpipe|swiftshader|basic render|gdi generic", name, re.IGNORECASE)) and os.environ.get("RAINING_MD_3D") != "1"
        self.fbo = None
        self.ripples = [(0.0, 0.0, -99.0, 0.0)] * N_RIPPLES
        self._rip = 0
        self._owner = None
        self._programs()
        self._meshes()
        self.ctx.doneCurrent()

    def _programs(self):
        P = _Program
        self.p_paper, self.p_glass, self.p_bead = P(DROP_V, PAPER_F), P(DROP_V, GLASS_F), P(DROP_V, BEAD_F)
        self.p_ink, self.p_hose = P(INK_V, INK_F), P("#define HOSE\n" + INK_V, INK_F)
        self.p_water, self.p_thread = P(WATER_V, WATER_F), P(THREAD_V, THREAD_F)
        self.p_rain, self.p_land = P(RAIN_V, RAIN_F), P(LAND_V, LAND_F)
        self.p_sprite, self.p_halo = P(SPRITE_V, SPRITE_F), P(HALO_V, HALO_F)

    def _meshes(self):
        solid = (("aPos", 3), ("aNor", 3))

        def M(data):
            return _Mesh(data, solid)

        self.m_drop, self.m_bead = M(lathe(drop_profile(18, 24), 56)), M(lathe(drop_profile(7, 9), 18))
        self.m_body = M(lathe(smooth([(0, 0), (.34, .015), (.5, .11), (.55, .27), (.5, .46), (.39, .64), (.25, .78), (0, .84)]), 32, (1, 1, .86)))
        self.m_head, self.m_paw, self.m_tip = M(ball(.64, 1.13, .96, .98, 34)), M(ball(.17, .95, .66, 1.25, 16)), M(ball(.083, 1, 1, 1, 12))
        ear = [(.355, -.2), (.335, -.06), (.25, .14), (.15, .33), (.065, .475), (.03, .515), (.001, .525)]
        self.m_ear, self.m_inner = M(lathe(ear, 28, (1, 1, .46))), M(lathe([(x * .6, y * .66) for x, y in ear], 20, (1, 1, .3)))
        self.m_eye, self.m_arc = M(ball(.098, 1, 1.52, .34, 20)), M(tube((-.105, 0, 0), (0, .15, 0), (.105, 0, 0), .021, 14, 8))
        self.m_nose = M(fan([(-.078, .036), (-.05, -.012), (0, -.052), (.05, -.012), (.078, .036), (.04, .047), (0, .049), (-.04, .047)]))
        self.m_whisker = [M(tube((s * .5, -.14 + k * .035, .36), (s * .78, -.10 + k * .075, .36), (s * 1.02, -.15 + k * .12, .28), .0095)) for s in (-1, 1) for k in (-1, 1)]
        self.m_hose = M(lathe([(1.0, i / 24) for i in range(25)], 12))
        self.m_seat = M(fan([(.6 * math.cos(a * math.tau / 28), .36 * math.sin(a * math.tau / 28)) for a in range(28)]))
        square = ((-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1))
        self.m_water = _Mesh(array("f", [c for x, y in square for c in (x, y, 0)]), (("aPos", 3),))
        self.m_quad = _Mesh(array("f", [c for q in square for c in q]), (("aC", 2),))
        rnd = random.Random(5)

        def scatter(n, speed):
            out = array("f")
            for _ in range(n):
                a = (rnd.uniform(-1, 1), rnd.uniform(*speed[0]), rnd.uniform(-1, 1), rnd.uniform(*speed[1]))
                for q in square:
                    out.extend(a + q)
            return _Mesh(out, (("aA", 4), ("aC", 2)))

        self.m_rain, self.m_land = scatter(230, ((0, 1), (6, 11))), scatter(26, ((.9, 2.1), (0, 1)))
        self.m_threads = _Mesh(array("f"), (("a0", 4), ("a1", 4), ("b0", 4), ("b1", 4), ("aK", 4)))
        img = QImage(256, 256, QImage.Format.Format_RGBA8888)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.GlobalColor.white)
        for i, g in enumerate(("",) + GLYPHS + ("z",)):
            box = QRectF(i % 4 * 64, i // 4 * 64, 64, 64)
            if not g:  # the first cell is a plain drop of spray
                p.setBrush(Qt.GlobalColor.white)
                p.drawEllipse(box.center(), 14, 17)
                continue
            p.setFont(make_font(WRITE_FONTS, 10, QFont.Weight.Bold))
            f = p.font()
            f.setPixelSize(30 if len(g) > 1 else 42)
            p.setFont(f)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, g)
        p.end()
        self.atlas = QOpenGLTexture(img, QOpenGLTexture.MipMapGeneration.DontGenerateMipMaps)
        self.atlas.setMinMagFilters(QOpenGLTexture.Filter.Linear, QOpenGLTexture.Filter.Linear)

    # ---- what the view tells it ----
    def ripple(self, x: float, z: float, strength: float, t: float):
        self.ripples[self._rip] = (x, z, t, strength)
        self._rip = (self._rip + 1) % N_RIPPLES

    def set_threads(self, owner, rows):
        """rows: (from-end, to-end, from-end, to-end, i, j, tone, dotted, one-way, fade-in)."""
        out = array("f")
        steps = 10 if len(rows) > 160 else 18
        ends = [(k / steps, s) for k in range(steps + 1) for s in (-1.0, 1.0)]
        ends = [ends[0]] + ends + [ends[-1]]  # doubled ends let one strip hold every thread
        for a0, a1, b0, b1, i, j, tone, dotted, one_way, start in rows:
            tail = (*b0, dotted, one_way, *b1, 0.0, 0.0, i, j, tone, start)
            for t, s in ends:
                out.extend((*a0, t, s, *a1, 0.0, 0.0))
                out.extend(tail)
        if not self.ctx.makeCurrent(self.surface):
            return
        self.m_threads.fill(out)
        self.ctx.doneCurrent()
        self._owner = owner

    def owns(self, owner) -> bool:
        return self._owner is owner

    # ---- one picture ----
    def render(self, w: int, h: int, cam: Camera, f: Frame, theme: Theme, scale: float) -> QImage | None:
        if w < 1 or h < 1 or not self.ctx.makeCurrent(self.surface):
            return None
        try:
            if self.fbo is None or self.fbo.width() != w or self.fbo.height() != h:
                fmt = QOpenGLFramebufferObjectFormat()
                fmt.setAttachment(QOpenGLFramebufferObject.Attachment.CombinedDepthStencil)
                fmt.setSamples(0 if self.slow else 4)
                self.fbo = QOpenGLFramebufferObject(w, h, fmt)
            if not self.fbo.isValid() or not self.fbo.bind():
                return None
            self._draw(w, h, cam, f, theme, scale)
            self.fbo.release()
            return self.fbo.toImage()
        finally:
            self.ctx.doneCurrent()

    def _draw(self, w, h, cam, f: Frame, theme: Theme, scale: float):
        gl, tone = self.gl, TONES["light" if theme is LIGHT else "dark"]
        cream = theme.fg.getRgbF()[:3]
        gl.glViewport(0, 0, w, h)
        gl.glClearColor(0, 0, 0, 0)
        gl.glClear(0x4000 | 0x0100)
        gl.glEnable(0x0BE2)
        gl.glBlendFuncSeparate(0x0302, 0x0303, 1, 0x0303)  # leaves a picture Qt can lay over the page
        VP, V = cam.matrix(), QMatrix4x4()
        V.lookAt(QVector3D(*cam.eye), QVector3D(0, 0, 0), QVector3D(*cam.up))
        mid, cat = f.middle, f.cat
        K = mid.size / HIGH
        lift = cat.bob.x * 0.30 * K

        def depth(test: bool, write: bool):
            (gl.glEnable if test else gl.glDisable)(0x0B71)
            gl.glDepthMask(write)

        def use(p: _Program, **colours) -> _Program:
            p.p.bind()
            p.m(uP=VP)
            p.v(**colours)
            return p

        # light in the wet air, then the reflections of the notes, then the water over them
        depth(False, False)
        p = use(self.p_halo, uCream=cream, uRight=cam.right, uUp=cam.up, uAt=(mid.x, mid.y + mid.size * 0.42, mid.z, mid.size * 1.75))
        p.f(uA=0.24 * cat.glow.x * f.grow * (0.45 if theme is LIGHT else 1.0) * mid.alpha)
        self.m_quad.draw(gl, p)
        p = self._bead_program(use, V, tone, theme, f)
        for b in f.beads:
            if b.y < 0.6 and b.size > 0.5 and not b.hollow:
                self._bead(gl, p, b, 0.17 * (1 - b.dim), -0.55)
        p = use(self.p_water, uCream=cream, uEye=cam.eye, uYaw=(math.cos(cam.yaw), math.sin(cam.yaw)), uRings=(f.rings + [0, 0, 0, 0])[:4])
        for i, r in enumerate(self.ripples):
            p.p.setUniformValue(p.loc(f"uR[{i}]"), *(float(c) for c in r))
        p.f(uT=f.t, uGlow=cat.glow.x, uSq=cat.squash.x, uK=K, uGrow=0.55 + 0.45 * f.grow, uHotRing=f.hot_ring, uFar=f.span, uSpan=f.span * 1.6,
            uFull=0 if mid.hollow or f.mix < 0.6 else 1, uLift=lift + mid.y, uInk=tone["ink"])
        self.m_water.draw(gl, p)
        p = use(self.p_land, uCream=cream)
        p.f(uT=f.t, uSpan=f.span)
        self.m_land.draw(gl, p)
        p = use(self.p_thread, uCream=cream, uHi=tone["paper"][3] if theme is not LIGHT else cream, uView=(w, h))
        p.f(uMix=f.mix, uHot=f.hot, uDim=f.dim_threads, uW=scale, uT=f.t, uPx=cam.focal / cam.dist * scale)
        self.m_threads.draw(gl, p, 0x0005)

        # the notes, then the middle drop: inside, cat, glass
        depth(True, True)
        p = self._bead_program(use, V, tone, theme, f)
        for b in f.beads:
            if not b.hollow and b.alpha > 0.99:
                self._bead(gl, p, b, 1.0)
        self._middle(gl, use, V, f, cam, tone, K, lift)
        p = self._bead_program(use, V, tone, theme, f)
        depth(True, False)
        gl.glEnable(0x0B44)  # see-through ones: only the wall that faces you
        gl.glCullFace(0x0405)
        for b in f.beads:
            if b.hollow or b.alpha <= 0.99:
                self._bead(gl, p, b, b.alpha)
        gl.glDisable(0x0B44)

        p = use(self.p_rain, uCream=cream, uRight=cam.right)
        p.f(uT=f.t, uTop=max(9.0, f.span * 0.95), uSpan=f.span * 1.15, uK=K)
        self.m_rain.draw(gl, p)
        if f.sprites:
            p = use(self.p_sprite, uCream=cream, uRight=cam.right, uUp=cam.up)
            self.atlas.bind(0)
            p.p.setUniformValue1i(p.loc("uTex"), 0)
            for x, y, z, size, cell, rot, alpha in f.sprites:
                p.v(uAt=(x, y, z, size), uCell=(cell, rot, 0))
                p.f(uA=alpha)
                self.m_quad.draw(gl, p)
            self.atlas.release()
        gl.glDepthMask(True)

    def _bead_program(self, use, V, tone, theme, f):
        paper = tone["paper"]
        p = use(self.p_bead, uA=paper[0], uB=paper[1], uC=paper[2], uD=paper[3], uHi=tone["hi"], uBg=theme.bg.getRgbF()[:3], uLean=(0, 0))
        p.m(uV=V)
        p.f(uSq=1, uWob=0, uT=f.t)
        return p

    def _bead(self, gl, p, b: Bead, alpha: float, flip: float = 1.0):
        m = QMatrix4x4()
        s = b.size / HIGH * (1 + 0.14 * b.hot)
        m.translate(b.x, b.y * flip + 0.10 * b.hot * (flip > 0), b.z)
        m.scale(s, s * flip, s)
        p.m(uM=m)
        p.f(uDim=b.dim, uHot=b.hot, uHollow=1 if b.hollow else 0, uAlpha=alpha)
        self.m_bead.draw(gl, p)

    def _middle(self, gl, use, V, f: Frame, cam, tone, K, lift):
        b, c = f.middle, f.cat
        base = QMatrix4x4()
        base.translate(b.x, b.y + lift, b.z)
        base.scale(K)
        # the drop leans in the direction you see, whichever way the water is turned
        lx, cy, sy = c.lean_x.x, math.cos(cam.yaw), math.sin(cam.yaw)
        lean = (lx * cy + c.lean_z.x * sy, -lx * sy + c.lean_z.x * cy)

        def shell(p):
            p.m(uV=V, uM=base)
            p.v(uLean=lean)
            p.f(uSq=c.squash.x, uWob=c.wobble, uT=f.t)
            self.m_drop.draw(gl, p)

        gl.glEnable(0x0B44)
        if not b.hollow:
            gl.glCullFace(0x0404)  # keep the far wall
            p = use(self.p_paper, uA=tone["paper"][0], uB=tone["paper"][1], uC=tone["paper"][2], uD=tone["paper"][3])
            p.f(uGlow=c.glow.x)
            shell(p)
            gl.glDisable(0x0B44)
            self._cat(gl, use, V, c, base, tone, f.t)
            gl.glEnable(0x0B44)
        gl.glCullFace(0x0405)
        gl.glDepthMask(False)
        p = use(self.p_glass, uEdge=tone["edge"] if not b.hollow else tone["paper"][1], uHi=tone["hi"])
        p.f(uFull=0 if b.hollow else 1)
        shell(p)
        gl.glDisable(0x0B44)
        gl.glDepthMask(True)

    def _cat(self, gl, use, V, c: Cat, base: QMatrix4x4, tone, t: float):
        deg, sl, joy = math.degrees, c.sleepy, c.joy > 0.2
        cat = QMatrix4x4(base)
        cat.translate(c.lean_x.x / HIGH ** 2 * 2.2, 0.26 * c.squash.x + max(0.0, c.hop.x) * 0.42, 0)
        cat.rotate(deg(c.face.x), 0, 1, 0)
        cat.translate(0, 0, -0.05)
        cat.rotate(deg(-c.lean_x.x * 0.16), 0, 0, 1)
        cat.scale(1.24)

        tail = use(self.p_hose, uA=tone["cat"][0], uB=tone["cat"][1], uC=tone["cat"][2])
        up, tw = 1 - 0.62 * sl, t * (1.5 - sl) + math.sin(t * 0.7) * 0.8
        amp = 0.20 - 0.13 * sl + (0.12 if joy else 0)
        end = (1.0 + math.sin(tw) * amp, 0.86 * up + 0.08 + math.cos(tw) * amp * 0.25, -0.10)
        tail.m(uV=V, uM=cat)
        tail.v(P0=(.22, .13, -.30), P1=(1.22, -.06, -.34), P2=(.56 + math.sin(tw + .9) * amp * .5, .62 * up + .04, -.24), P3=end)
        tail.f(r0=.115, r1=.082, uFlat=0)
        self.m_hose.draw(gl, tail)

        ink = use(self.p_ink, uA=tone["cat"][0], uB=tone["cat"][1], uC=tone["cat"][2])
        ink.m(uV=V)
        ink.f(uFlat=0)

        def part(mesh, m):
            ink.m(uM=m)
            mesh.draw(gl, ink)

        def moved(m, x, y, z):
            r = QMatrix4x4(m)
            r.translate(x, y, z)
            return r

        part(self.m_tip, moved(cat, *end))
        breath = math.sin(t * (2.1 - sl))
        body = QMatrix4x4(cat)
        body.scale(1 + breath * 0.008, 1 + breath * 0.014, 1 + breath * 0.008)
        part(self.m_body, body)
        for i, s in enumerate((-1, 1)):
            part(self.m_paw, moved(cat, s * .2, .09 + (max(0.0, math.sin(t * 3.4 + i * math.pi)) * .07 if joy else 0), .42))
        head = moved(body, 0, .66, 0)
        head.rotate(deg(c.pitch.x), 1, 0, 0)
        head.rotate(deg(c.yaw.x), 0, 1, 0)
        head.rotate(deg(c.roll.x), 0, 0, 1)
        head.translate(0, .36 + breath * .008, 0)
        part(self.m_head, head)
        ears = []
        for s, e in zip((-1, 1), c.ears):
            m = moved(head, s * .37, .33, 0)
            m.rotate(deg(-e.x * .25), 1, 0, 0)
            m.rotate(deg(-s * (.40 + e.x)), 0, 0, 1)
            part(self.m_ear, m)
            ears.append(m)
        # flat colours: inner ears, whiskers, eyes and nose
        ink.f(uFlat=1)
        for m in self.m_whisker:
            part(m, head)
        ink.v(uA=tone["ear"])
        for m in ears:
            part(self.m_inner, moved(m, 0, .06, .10))
        ink.v(uA=tone["face"])
        lid, shut = (abs(1 - c.blink / .085) if c.blink < .17 else 1.0), joy or sl > .55
        for s in (-1, 1):
            m = moved(head, s * .232 + c.yaw.x * .05, .055 - c.pitch.x * .10, .592)
            m.rotate(deg(s * .30), 0, 1, 0)
            if shut:
                m.translate(0, -.03 if joy else .03, .075)
                m.rotate(0 if joy else 180, 0, 0, 1)
                part(self.m_arc, m)
            else:
                m.scale(1, max(.07, lid), 1)
                part(self.m_eye, m)
        m = moved(head, 0, -.165, .640)
        m.rotate(deg(.2), 1, 0, 0)
        part(self.m_nose, m)
