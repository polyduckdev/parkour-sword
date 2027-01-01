# Cloth (scripts/player/cloth_sim.gd)
Scarf, sash and tabard tails are 135 particles, one per cloth bone; the detailed Blender mesh is skinned to them.
- Small steps: 5 substeps with one constraint pass each (Macklin et al., "Small Steps in Physics Simulation").
- Long range attachments: a particle can never be further from its seam than the cloth is long (Kim, Chentanez, Mueller-Fischer 2012).
- Body capsules are moved through the substeps, so a fast limb cannot skip past the cloth.
- The cloth feels 60 % of the character's motion, at most 9 m/s; teleports reset it. Same idea as the velocity scale in Unreal's Chaos Cloth.
- Air drag acts along the cloth normal, which makes it flutter and billow.
