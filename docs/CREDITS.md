# Credits and licences

Third-party files in this project.

## Sky (assets/sky/rooftop_sky.hdr)
- Work: "Kloofendal 48d Partly Cloudy (Pure Sky)", HDRI
- Authors: Greg Zaal (original photographs), Jarod Guest (sky edits), published by Poly Haven on 2022-11-19
- Source: https://polyhaven.com/a/kloofendal_48d_partly_cloudy_puresky (8k .hdr, MD5 28091ec4839b564f57f780c316d6e9fd)
- Licence: CC0 1.0 Universal (public domain), https://polyhaven.com/license, which states that all assets including HDRIs are CC0 (checked 2027-01-01)
- Changes (blender/roof_sky.py): reduced to 6144 x 3072, sun disc removed and highlights limited, horizon brightened with haze, lower half replaced with horizon haze

## Rooftop props, skyline and street (assets/models/roof/)
- Own work, modelled and textured by script in Blender (blender/roof_*.py). No third-party files, no real brands.

## Sounds (assets/audio/)
- Recordings: 121 single recordings by 50 people from Freesound, each one published by its author under CC0 1.0 (public domain, http://creativecommons.org/publicdomain/zero/1.0/).
- Fetched from a public copy of the FSD50K dataset (https://huggingface.co/datasets/Fhrozen/FSD50k). Licence, author and title of every
  recording were checked against the metadata of the dataset (dev/eval_clips_info_FSD50K.json), not against each Freesound page.
- FSD50K: E. Fonseca, X. Favory, J. Pons, F. Font, X. Serra, "FSD50K: an Open Dataset of Human-Labeled Sound Events". The collection as a whole is
  CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/); only its CC0 recordings are used here.
- Changes (tools/make_sounds.py): cut, cleaned, lines that ring removed, layered, levelled.
- Own work: the key tones of the phone (phone_move ... phone_off) are made by the same script, no known tune.
- Page of a recording: https://freesound.org/s/NUMBER/. CC0 does not ask for credit; thanks to:

  - 000600: 187136 (BodyFall.wav)
  - 13FPanska_Prochazkova_Lucie: 381656 (oblékání a svlékání bundy - dressing and undressing jackets.wav)
  - 14F_Panska_Dittrichova_Diana: 420117 (14_sand_paper.wav)
  - 14FPanskaPavlik_Filip: 420061 (sand paper.wav)
  - _stubb: 406233 (Heavy Phone Up and Down_near_mono.wav)
  - AbuNijmeh: 319104 (Grunts.wav)
  - Adam_N: 144890 (Crack_of_branch.wav), 144945 (Crack_of_branch_2.wav), 164472 (Crack of branch 3.wav), 346692 (Body fall_04.wav), 346693 (Body fall_03.wav), 346694 (Body fall_02.wav), 346695 (Body fall_01.wav), 349263 (Clatter wood_04.wav), 349264 (Clatter wood_03.wav), 349265 (Clatter wood_02.wav), 349266 (Clatter wood_01.wav)
  - adcbicycle: 14186 (38.wav)
  - Aeonemi: 180328 (Soft Wind Blowing.mp3)
  - akennedybrewer: 389170 (Fabric Flap.wav)
  - Anthousai: 398778 (footsteps - gravel 01.wav)
  - apinasaundi: 405705 (found matress hit.wav)
  - Artmasterrich: 345464 (Male_Medium_Breathing_01)
  - blaukreuz: 212146 (120307_ManhattanWide01.wav)
  - d00121058: 390769 (FX_022_breath_landing.wav)
  - deleted_user_6479820: 394877 (Single Clean Light Sword Whoosh), 395264 (Sword Movement Single 3), 395265 (Sword Movement Single 2), 395266 (Sword Movement Single 1)
  - Denys: 394338 (Drawing a sword)
  - Drillfire414: 166171 (City Ambience)
  - editor_adp: 269484 (Chopping)
  - Equality_X12: 350578 (Calm Wind)
  - GiocoSound: 401346 (SFX_Steps_Gravel_Run.wav), 421134 (Footstep_Metal_1.wav), 421141 (Jump_Metal_1.wav), 421147 (Footstep_Metal_Crouch_1.wav)
  - ihitokage: 395336 (Woosh 10), 395339 (Woosh 4), 395341 (Woosh 6), 395353 (Woosh 9)
  - jesusXXX: 259697 (footsteps over dry leaves .WAV)
  - JohnBuhr: 326782 (Sword_Clash (12).wav), 326795 (Sword_Clash (46).wav), 326800 (Sword_Clash (50).wav), 326802 (Sword_Clash (52).wav), 326838 (Sword_Clash (22).wav), 326841 (Sword_Clash (2).wav), 326848 (Sword_Clash (40).wav), 326850 (Sword_Clash (39).wav), 326851 (Sword_Clash (38).wav)
  - KFerentchak: 235929 (dogfall01.wav)
  - KieranKeegan: 422743 (Footsteps_Gravel_1.wav)
  - ldezem: 386222 (Wood - Chopping 4)
  - Mafon2: 245204 (Machette drawn from a sheath)
  - Marissrar: 366897 (Flashlight clicking.wav)
  - memuse: 280205 (flapping cloth.wav)
  - Michael Klier: 264653 (Bundeswehr Bag, Light, Heavy Movement, PROCESSED, 24bit96kHz_003.wav)
  - mickyman5000: 340510 (Steel_Disk_Scraping_Concrete_Fast_2.wav), 340522 (Metallic_Scraping_Broad_Strokes.wav)
  - morganveilleux: 389990 (hand slaps wall- clap)
  - mr101986: 94714 (Rubbing.wav)
  - neilsher: 411743 (Knife Stab.wav)
  - newagesoup: 348243 (PUNCH-BOXING-02.wav), 348244 (PUNCH-BOXING-01.wav), 369079 (VSH-06-fist-slam-concrete wall-dry.wav), 369081 (VSH-10-fist-thump-metal pipe-short.wav), 369084 (VSH-43-fist-kick-short.wav), 369088 (VSH-30-hand-slap-metal pipe-short.wav), 369104 (VSH-44-fist-kick-short.wav), 369111 (VSH-12-fist-thump-metal pipe-short.wav), 369114 (VSH-18-hand-slam-concrete wall-med.wav), 369115 (VSH-17-hand-slam-concrete wall-short.wav), 369116 (VSH-16-hand-slap-concrete wall-long.wav), 369117 (VSH-15-hand-slap-concrete wall-short.wav), 369119 (VSH-20-fist-thump-metal pipe-short.wav), 369132 (VSH-32-hand-slap-metal pipe-short.wav)
  - nicktermer: 259559 (knife stabs.wav)
  - opriema: 400188 (thud_me.wav)
  - Ownederd: 208689 (jacket zipping and rustling)
  - PapercutterJohn: 320733 (Chopping Kindling.wav)
  - Phil25: 202909 (Flat Button Clicks)
  - qubodup: 59992 (Swosh Sword Swing), 59994 (swosh-07.flac), 59995 (swosh-08.flac - "stick cutting air"), 60001 (Air Cutting 14), 60002 (Swoosh 15 Windy), 60003 (Loud Swosh 16), 60004 (Fast Sword Swing Sound), 60005 (Sharp Swosh 18), 60007 (Swipe Whoosh), 60009 (swosh-22.flac), 60011 (whoosh 24), 60013 (Clean Whoosh Sound), 60016 (windy movement 29), 60017 (swosh-30.flac), 60022 (swosh-35.flac), 60023 (swosh windy 36.flac), 60024 (swosh swinging sword 37.flac), 60027 (Slow Swosh 40), 60029 (swosh-42.flac), 60030 (Swosh / Whoosh / Air Cut)
  - ra_gun: 75536 (swish Bamboo pole w insect net 04.wav), 75540 (swish Bamboo pole w insect net 08.wav), 75541 (swish Bamboo pole w insect net 09.wav), 75543 (swish Bamboo pole w insect net 11.wav)
  - romulofs: 127555 (Leather.wav)
  - RutgerMuller: 50724 (Footsteps Metallic Muffled Louder.wav)
  - sarah_orio: 250842 (Leaves_Sarah Orio.wav)
  - shnur_: 336982 (Blade-12.wav), 336983 (Blade-11.wav)
  - sturmankin: 273108 (paving_12c_squeakysportshoes_run.wav), 273113 (paving_10c_startassneakers_run.wav), 273115 (paving_11c_sneakers_run.wav), 273384 (wood_10b_startassneakers_shuffle.wav), 273401 (wood_13c_sportshoes_run.wav), 273406 (wood_11c_sneakers_run.wav), 273407 (wood_10c_startassneakers_run.wav)
  - Timmeh515: 413292 (Fist Hitting Hand)
  - trullilulli: 422649 (SFX Player Action: Phone Put Down), 422651 (SFX Player Action: Phone Pick Up)

## Main character (assets/models/player_hoodie.glb)
- Base anatomy of head, neck and hands: MakeHuman base mesh, morph targets and default rig weights
- Copyright holders at the time of release: Data Collection AB, Joel Palmius, Jonas Hauquier (2020)
- Source: https://github.com/makehumancommunity/makehuman
- Licence of these assets: CC0 1.0 Universal (stated in the files themselves, released September 2020)
- Changes (blender/character_hoodie.py): reshaped with morph targets, fitted to the game rig, fingers posed, own UVs
- Own work, made by script: all textures, eyes, hair, beard, hoodie, camouflage pattern, cargo trousers, sneakers, bandana
  (blender/outfit_hoodie.py, cargo_hoodie.py, texkit_hoodie.py). Fictional person, no real brands.
