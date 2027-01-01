"""Procedural Cycles materials (SI units, object space)."""
from swordkit import *

def scratches(n, freq=260, w=.010, along=14, seed=0, ang=.25):
    """thin scratch lines: iso-lines of stretched noise, masked into short segments. 0..1"""
    out = None
    for i in range(n):
        a = ang * ((-1) ** i) * (.35 + .65 * ((i * .618 + seed * .37) % 1)); sh = 1.3 * i + seed
        v = G_shift(pos(60, freq * (1 + .35 * i), along * (1 + .5 * i), rot=(a, 0, 0)), sh)
        q = ss(w, w * .25, M('ABSOLUTE', noise(v, 1, 0) - .5)) * ss(.55, .66, noise(G_shift(pos(40, 90, 26), sh * 3.1), 1, 1))
        out = q if out is None else mx(out, q)
    return out
def G_shift(v, d):
    n = G.nt.nodes.new('ShaderNodeVectorMath'); n.operation = 'ADD'; _in(n.inputs[0], v); n.inputs[1].default_value = (d * 7.1, d * 3.7, d * 5.3); return S(n.outputs[0])
from swordkit import _in

def blade_steel(base=(.58, .575, .56), r0=.25, stain=1., scr=1., grain=1.):
    lon = noise(pos(900, 2400, 7), 1, 3, .6); fine = noise(pos(2500, 6500, 30), 1, 2, .6); cloud = noise(pos(), 22, 4, .6); big = noise(pos(1, 1, .5), 9, 3)
    sc = scratches(5, seed=1) * scr; dirt = occ(.006); cav = attr('cav'); de = attr('de')
    pit_m = ss(.56, .70, noise(pos(), 45, 3)); pit = ss(.30, .10, voro(pos(), 620)) * pit_m * stain
    st = sat((ss(.50, .74, cloud) * .55 + cav * ss(.35, .7, cloud) * .55) * stain)
    c = cscale(base, .80 + lon * .25 + (big - .5) * .22); c = cmix(st * .55, c, (.235, .185, .135)); c = cmix(pit * .8, c, (.09, .06, .04))
    c = cmix(ss(.85, .35, dirt) * .75, c, (.06, .045, .032)); honed = ss(1.5, .7, de) * ss(-.5, -.1, de)
    c = cmix(honed * .55, c, (.72, .715, .70)); c = cmix(sc * .35, c, (.74, .73, .71))
    r = r0 + (lon - .5) * .16 * grain + (fine - .5) * .12 + st * .20 + pit * .35 + (cloud - .5) * .12 + sc * .10 - honed * .05 + ss(.85, .35, dirt) * .3
    h = (lon - .5) * 5e-6 * grain + (fine - .5) * 1.6e-6 * grain - sc * 7e-6 - pit * 3.5e-5
    return dict(c=c, r=r, m=1. - st * .25 - pit * .5 - ss(.85, .35, dirt) * .6, h=h)

def iron(base=(.20, .19, .18), r0=.42, bright=(.56, .55, .53), wear=1., rust=.5):
    n = noise(pos(), 260, 4, .6); cl = noise(pos(), 38, 4, .55); dirt = occ(.005); edge = ss(.93, .62, occ(.0014, inside=True))
    w = sat(edge * ss(.25, .55, n) * 1.15 * wear); ru = ss(.55, .72, noise(pos(), 70, 5, .65)) * rust; cv = sat(ss(.80, .35, dirt) + attr('cav') * .7); sc = scratches(3, freq=300, seed=4, ang=1.2, along=40)
    c = cscale(base, .72 + cl * .6); c = cmix(ru * .6, c, (.16, .075, .035)); c = cmix(sat(w + sc * .5), c, bright); c = cmix(cv * .85, c, (.030, .022, .016))
    pit = ss(.34, .1, voro(pos(), 900)) * ss(.5, .68, cl)
    return dict(c=c, r=r0 + (n - .5) * .22 + ru * .28 - w * .14 + cv * .3, m=1. - ru * .5 - cv * .65, h=(n - .5) * 1.5e-5 - pit * 5e-5 - sc * 1e-5)

def brass(base=(.72, .47, .19), r0=.30, pat=1.):
    n = noise(pos(), 320, 3, .6); cl = noise(pos(), 55, 4, .6); dirt = occ(.005); edge = ss(.93, .62, occ(.0014, inside=True)); cv = sat(ss(.85, .40, dirt) + attr('cav') * .8)
    sc = scratches(3, freq=320, seed=8, ang=1.3, along=45)
    c = cscale(base, .75 + cl * .45); c = cmix(ss(.48, .70, cl) * .6 * pat, c, (.30, .165, .065)); c = cmix(cv * ss(.35, .6, n) * .6, c, (.10, .12, .07)); c = cmix(cv * .75, c, (.07, .042, .02)); c = cmix(sat(edge * .8 + sc * .5), c, (.86, .62, .30))
    return dict(c=c, r=r0 + (n - .5) * .18 + ss(.48, .70, cl) * .18 * pat + cv * .3 - edge * .08, m=1. - cv * .6, h=(n - .5) * 7e-6 - sc * 1e-5)

def leather(base=(.085, .038, .018), worn=(.30, .16, .08)):
    v = voro(pos(), 1500, 'DISTANCE_TO_EDGE'); gr = ss(.0, .22, v); n = noise(pos(), 420, 4, .6); cl = noise(pos(), 45, 4, .6); dirt = occ(.0025); edge = ss(.97, .70, occ(.0022, inside=True))
    w = sat(edge * ss(.3, .62, cl) * 1.2); cv = sat(ss(.9, .45, dirt) + attr('cav') * .8)
    cr = ss(.02, .004, M('ABSOLUTE', noise(pos(1, 1, 2.4), 260, 2) - .5)) * ss(.5, .65, cl)
    c = cscale(base, .55 + cl * .9); c = cmix(w * .7, c, worn); c = cmix(sat(cv * .85 + (1. - gr) * .35 + cr * .7), c, (.014, .008, .005))
    return dict(c=c, r=.60 + (n - .5) * .25 - w * .17 + cv * .2, m=0., h=gr * 4.5e-5 + (n - .5) * 3e-5 - cr * 9e-5)

def wood(a=(.115, .050, .022), b=(.030, .013, .007), f=1.):
    warp = noise(pos(1, 1, .12), 60, 3) * 4.0; ring = M('FRACT', noise(pos(1, 1, .05), 55 * f, 2) * 9. + warp * .15); gr = ss(.0, .5, ring) * ss(1., .75, ring)
    fib = noise(pos(2600, 2600, 70), 1, 3, .6); pore = ss(.66, .74, noise(pos(1900, 1900, 130), 1, 1)); cl = noise(pos(), 40, 4, .6); dirt = occ(.005); cv = sat(ss(.88, .4, dirt) + attr('cav') * .8)
    edge = ss(.95, .68, occ(.0018, inside=True)); c = cmix(gr * .75 + (fib - .5) * .5, b, a); c = cscale(c, .65 + cl * .7); c = cmix(edge * .35, c, cscale(a, 2.0)); c = cmix(sat(pore * .7 + cv * .8), c, (.010, .006, .004))
    return dict(c=c, r=.44 + (fib - .5) * .25 + pore * .25 + cv * .25 - edge * .08, m=0., h=(fib - .5) * 3.5e-5 + gr * 2.5e-5 - pore * 7e-5)

def bone():
    fib = noise(pos(1700, 1700, 60), 1, 3, .6); pore = ss(.69, .76, noise(pos(2100, 2100, 170), 1, 1)); cl = noise(pos(), 34, 4, .6); dirt = occ(.005); cv = sat(ss(.9, .45, dirt) + attr('cav') * .9)
    crack = ss(.006, .0012, M('ABSOLUTE', noise(pos(210, 210, 9), 1, 3, .55) - .5)) * ss(.52, .62, noise(pos(1, 1, .4), 42, 2))
    c = cmix(ss(.35, .75, cl), (.66, .56, .39), (.44, .29, .14)); c = cscale(c, .82 + fib * .32); c = cmix(cv * .75, c, (.11, .060, .026)); c = cmix(sat(pore * .6 + crack), c, (.07, .036, .016))
    return dict(c=c, r=.36 + (fib - .5) * .2 + cv * .3 + crack * .3 + (cl - .5) * .2, m=0., h=(fib - .5) * 2.2e-5 - pore * 6e-5 - crack * 1.6e-4)

def cord(base=(.022, .026, .040), worn=(.115, .115, .125)):
    n = noise(pos(), 2600, 3, .7); cl = noise(pos(), 50, 3); edge = ss(.97, .70, occ(.0011, inside=True)); dirt = occ(.0022); cv = ss(.9, .35, dirt)
    c = cscale(base, .6 + n * .8); c = cmix(edge * (.25 + cl * .7), c, worn); c = cmix(cv * .8, c, (.006, .006, .008))
    return dict(c=c, r=.78 + (n - .5) * .25 - edge * .08, m=0., h=(n - .5) * 5e-5)

def rayskin():
    cl = noise(pos(), 70, 3); dirt = occ(.0016); c = cmix(cl, (.62, .57, .46), (.50, .41, .27)); c = cmix(sat(attr('cav') * .85 + ss(.85, .35, dirt) * .6), c, (.085, .060, .035))
    return dict(c=c, r=.40 + attr('cav') * .3 + (cl - .5) * .15, m=0., h=noise(pos(), 1800, 2) * 1.2e-5)
