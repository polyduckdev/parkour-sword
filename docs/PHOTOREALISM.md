# What makes games look real, and what this game takes from it

Research on Unrecord, Bodycam and general rendering practice (January 2027). Much of the fame of those two comes from
imitating a bad camera: fisheye, noise, colour fringes, shaking. That is deliberately **not** used here. What carries over:

1. **Light before detail** - one believable main light that fits the sky, soft fill, real contact shadows, muted colours.
2. **Exposure adapts** - darker in front of the bright sky, brighter in the shade, with a short delay (auto exposure).
3. **Highlights fade to white** - AgX tone mapping instead of a curve that turns bright colours into neon.
4. **Real albedo values** - nothing pure white or black (0.04 - 0.8), contrast comes from light and roughness.
5. **Imperfection in the world, not in the lens** - dirt, wear, clutter, asymmetry, things that are not quite straight.
6. **Motion** - light shutter blur in fast turns while the player stays sharp; weight and overlap in the animation.

Sources: creativebloq.com/news/unrecord-is-an-optical-illusion, innovecsgames.com/blog/bodycam-effect-games,
en.wikipedia.org/wiki/Bodycam_(video_game), dev.epicgames.com (post process effects), docs.godotengine.org (environment).
