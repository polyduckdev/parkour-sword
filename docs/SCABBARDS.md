# Scabbards

One model per weapon: `assets/models/scabbard_<weapon>.glb`, built by `blender/scabbards.py` (`python3 scabbards.py <weapon>`).
Each has one 2048 texture set (colour, normal, ORM) baked from a high-poly version.

**In the game:** same origin and axes as the weapon. Attached without an offset to the `Sheath.L` bone, it sits exactly on its
sword. The shape starts from the real blade mesh: widest section that has to pass + 1.2-1.5 mm play + wall. The straps end in
loops at the knight's sword belt. He has no scabbard of his own any more (`blender/character.py`).

They only show with the setting *Sword carried: On the hip*. Floating weapons, the knife included, have no scabbard.
`PlayerVisual._hang_scabbard` lets the scabbard swing around its mouth: it gives way to the legs and stays above the floor, also in a
slide or roll. Drawing slides the sword out along the blade and then into the hand (0.10 s), putting it away is the same way back (0.32 s).

**Floating instead** (*Sword carried: Floating*, the default): `PlayerVisual._move_float` lets the sword hang behind his right shoulder, grip up,
point down and 16 degrees to his left (`FLOAT_SLANT`). It bobs, follows with a short lag and straightens in 0.10 s when he reaches for it. In low moves
(slide, crouch, roll) the point gives way backwards, so the blade stays 6 cm above the floor.

Both ways run after `Skeleton3D.skeleton_updated`, on the pose that is really shown. In `_process` the bones still have the raw clip without its soft
transitions; the sword would run ahead of the body at the start of a slide and miss the hand.

## What they are modelled on

| Weapon | Model | Why |
|---|---|---|
| sword | 14th-century knightly: red-brown tooled leather with raised bands, brass mouthpiece with enamel cross, band and long pierced chape, two rings with straps | Medieval scabbards were normally two wooden slats inside a calfskin cover, sometimes with extra layers [1]. The main metal parts sat at the mouth and the point [2]. Hanging from two short straps, one on each edge, goes with a metal mouthpiece [1]. |
| longsword | 15th-century: black leather with ribbed lower half, steel mounts with blind tracery, small knife and pricker in an outer pocket | Same wood and leather build [1]. Small side tools are our choice by analogy: a Swiss dagger sheath of about 1570 carries a by-knife and bodkin [3]. |
| falchion | 13th-century: plain heavy leather, blackened iron, belt laced around the scabbard, oblique strap between the two wraps | Early sword belts had no metal rings. Their ends were slit into thongs and laced around the scabbard, and a slanting strap joined the two places so that the sword hung steady [4]. |
| rapier | about 1600: slim black scabbard, velvet hanger with silver embroidery, five buckled straps, separate front strap | The V&A has an English hanger of 1600-1624 with five buckled scabbard straps [5] and one of 1615-18 embroidered in silver-gilt, which once had an extra strap to the girdle [6]. |
| katana | black lacquer, polished at the top and stone-textured below, horn mouth and cord knob, iron end cap, blue cord, leather waist plate with two loops | Magnolia wood under lacquer, with buffalo-horn mouth, knob (*kurigata*) and end cap (*kojiri*) [7]. A katana is normally worn edge up in the sash, but our bone carries every sword edge down. A leather *koshiate* made exactly that possible [8]. |
| gladius | Mainz type: red leather, tinned bronze frame, relief plate at the mouth, two bands with four rings, portrait medallion in a wreath, palmette chape, end knob | Follows the "Sword of Tiberius": wooden core, tinned bronze front, two ring bands, laurel-framed portrait medallion, chape and knob [9]. Mainz scabbards had leather-covered wooden laths under the plates [10]. |
| knife | stitched leather sheath with side seam, leaf scrolls on a dotted ground, small brass mounts, belt loop and thong | A knife sheath in the London Museum has engraved and stamped leaf scrolls on dots, and holes for a belt thong [11]. |

## Liberties

- The pictures on the gladius are new inventions, not copies of the original plates.
- The belt ends above the scabbard are short loops at the knight's belt, not a complete second sword belt.
- The riveted belt loop of the knife is practical rather than documented; the thong is the historical part.

## Sources

1. Age of Datini, *Swords and Sheaths*: https://www.ageofdatini.info/res/swords-and-sheaths.html
2. J. Harjula, *Sheaths, Scabbards and Grip Coverings* (Turku finds): https://www.skas.fi/wp-content/uploads/2020/03/Harjula_Seaths_scabbards.pdf
3. Metropolitan Museum, Swiss dagger with by-knife and bodkin: https://www.metmuseum.org/art/collection/search/25139
4. A. Hartshorne, *The Sword Belts of the Middle Ages* (1891): https://archive.org/details/hartshorne-1891-archaeologicaljo-48brit
5. V&A, sword hanger O318744: https://collections.vam.ac.uk/item/O318744
6. V&A, girdle and hangers O315259: https://collections.vam.ac.uk/item/O315259/sword-hanger-unknown
7. Kantei, *The saya*: https://kantei.eu/en/guide/saya
8. Wikipedia, *Tachi* (section on koshiate): https://en.wikipedia.org/wiki/Tachi
9. *The Sword of Tiberius*: https://rimskelegie.olw.cz/pages/articles/tiberius_sword/sword_of_tiberius.html
10. M. C. Bishop, *The Gladius*: https://x-legio.com/file/2/Bishop%20-%20Gladius.pdf
11. London Museum, knife sheath 318426: https://www.londonmuseum.org.uk/collections/v/object-318426/leather-scabbard

Read as search excerpts, not as complete works.
