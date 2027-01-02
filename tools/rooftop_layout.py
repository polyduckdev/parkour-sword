"""Layout of the skyscraper level (scenes/rooftops.tscn): one table, read by blender/tower_arch.py (visible models) and by
tools/build_rooftops.py (collision, scene, checks, docs/MAP.md).

Godot metres: +X east, -Z north (view of the spawn), Y up, y = 0 is the roof the player starts on, the street is at STREET.
Solids are axis-parallel boxes given as x0, x1, z0, z1 and heights ABOVE THE ROOF of their tower.
"""
STREET = -160.0
PODIUM = (-50.0, 85.0, -46.0, 48.0, -142.0)      # x0 x1 z0 z1 top
SPAWN = (0.0, 0.0, 6.0)

T = 0.35      # thickness of a solid parapet
# parapet kinds: lo = 0.5 m solid with metal coping, gl = 1.1 m glass balustrade, -- = open roof edge with painted trim, xx = party wall
TOWERS = {
    "A": dict(rect=(-16, 16, -12, 14), y=0.0, facade="fins", base="tw_bitumen", patches=[(-1.5, 1.5, -11.6, 13.6, "tw_paver"), (-15.6, -1.5, -2, .5, "tw_paver"), (5.5, 15.6, -7.5, -5, "tw_gravel")],
              N=[(-16, -4, "lo"), (-4, 4, "--"), (4, 16, "gl")], E=[(-12, 0, "gl"), (0, 6, "--"), (6, 14, "lo")],
              S=[(-16, -6.2, "lo"), (-6.2, -5.8, "xx"), (-5.8, -3, "lo"), (-3, 3, "--"), (3, 16, "gl")], W=[(-12, -5, "lo"), (-5, 3, "--"), (3, 14, "gl")]),
    "B": dict(rect=(-14, 18, -38, -15), y=-1.0, facade="bands", base="tw_gravel",
              patches=[(-11.5, 17.6, -24.7, -21.3, "tw_paver"), (-13.6, 17.6, -35, -31, "tw_paver"), (-4, 4, -21.3, -15.3, "tw_paver")],
              N=[(-14, 18, "gl")], E=[(-38, -27, "gl"), (-27, -19, "--"), (-19, -15, "lo")],
              S=[(-14, -4, "lo"), (-4, 4, "--"), (4, 18, "lo")], W=[(-38, -15, "xx")]),
    "C": dict(rect=(20.5, 45, -36, -10.5), y=1.5, facade="curtain", base="tw_bitumen", patches=[(20.9, 44.6, -26, -20, "tw_paver")],
              N=[(20.5, 45, "gl")], E=[(-36, -24.5, "gl"), (-24.5, -21.5, "xx"), (-21.5, -10.5, "gl")],
              S=[(20.5, 28.5, "lo"), (28.5, 35, "--"), (35, 45, "gl")], W=[(-36, -27, "gl"), (-27, -19, "--"), (-19, -10.5, "lo")]),
    "D": dict(rect=(20, 42, -6, 30), y=-1.5, facade="fins_dark", base="tw_bitumen", patches=[(23, 27, 0, 24.5, "tw_paver"), (27, 41.7, 9.5, 12.5, "tw_paver"), (28.5, 41.7, 18.5, 29.6, "tw_gravel")],
              N=[(20, 29, "lo"), (29, 34, "xx"), (34, 42, "gl")], E=[(-6, 8, "gl"), (8, 14, "--"), (14, 30, "gl")],
              S=[(20, 42, "gl")], W=[(-6, 0, "lo"), (0, 6, "--"), (6, 20, "lo"), (20, 28, "--"), (28, 30, "lo")]),
    "E": dict(rect=(-12, 18, 17.5, 40), y=0.5, facade="bands", base="tw_paver", patches=[(-11.6, 3.4, 29.2, 32.6, "tw_gravel"), (3.6, 17.6, 28.4, 29.4, "tw_gravel")],
              N=[(-12, -7.5, "lo"), (-7.5, 3, "--"), (3, 18, "gl")], E=[(17.5, 20, "lo"), (20, 28, "--"), (28, 40, "gl")],
              S=[(-12, 18, "gl")], W=[(17.5, 19, "lo"), (19, 24, "xx"), (24, 28.5, "--"), (28.5, 33, "xx"), (33, 40, "gl")]),
    "F2": dict(rect=(-42, -20, 15, 36), y=1.0, facade="fins_dark", base="tw_bitumen", patches=[(-34, -20.3, 25, 27.5, "tw_paver"), (-30, -27, 15.3, 25, "tw_paver")],
              N=[(-42, -34, "lo"), (-34, -24, "--"), (-24, -20, "lo")], E=[(15, 19, "lo"), (19, 24, "xx"), (24, 28.5, "--"), (28.5, 33, "xx"), (33, 36, "gl")],
              S=[(-42, -20, "gl")], W=[(15, 36, "gl")]),
    "F1": dict(rect=(-42, -20, -12, 10), y=1.0, facade="fins_dark", base="tw_gravel", patches=[(-31, -27, -12, 9.7, "tw_paver"), (-27, -20.3, -2.5, .5, "tw_paver"), (-41.6, -31, -6.5, -3, "tw_paver")],
              N=[(-42, -20, "xx")], E=[(-12, -5, "gl"), (-5, 3, "--"), (3, 10, "lo")],
              S=[(-42, -34, "lo"), (-34, -24, "--"), (-24, -20, "lo")], W=[(-12, 10, "gl")]),
    "G": dict(windows={"E": -1.35, "S": .65}, rect=(-42, -14, -38, -12), y=5.0, facade="core", base="tw_bitumen", patches=[(-29.5, -26.5, -28.2, -12.3, "tw_paver"), (-26.5, -14.3, -28.2, -26, "tw_paver")],
              N=[(-42, -14, "gl")], E=[(-38, -37.4, "gl"), (-37.4, -35.6, "--"), (-35.6, -28.2, "gl"), (-28.2, -26.2, "--"), (-26.2, -12, "gl")],
              S=[(-42, -34, "gl"), (-34, -22, "--"), (-22, -14, "gl")], W=[(-38, -12, "gl")]),
    "J": dict(rect=(57, 77, -28, 14), y=1.5, facade="curtain", base="tw_bitumen", patches=[(57.3, 69, 9.5, 12.5, "tw_paver"), (65.5, 68.5, -2.5, 9.5, "tw_paver")],
              N=[(57, 77, "gl")], E=[(-28, 14, "gl")], S=[(57, 77, "gl")], W=[(-28, -24.5, "gl"), (-24.5, -21.5, "xx"), (-21.5, 8, "gl"), (8, 14, "--")]),
    "H1": dict(rect=(-20, -12, 19, 24), y=5.5, facade="core", base="tw_gravel", patches=[], N=[(-20, -12, "lo")], S=[(-20, -12, "--")], W=[(19, 24, "lo")], E=[(19, 24, "lo")]),
    "H2": dict(rect=(-20, -12, 28.5, 33), y=5.0, facade="core", base="tw_gravel", patches=[], N=[(-20, -12, "--")], S=[(-20, -12, "--")], W=[(28.5, 33, "--")], E=[(28.5, 33, "xx")]),
}

# name, tower, (x0, x1, z0, z1), (h0, h1), style
SOLIDS = [
    ("LiftPlant", "A", (6, 10, 8, 12.5), (0, 2.5), "plant"), ("LiftCore", "A", (10, 13.5, 8, 12.5), (0, 4.0), "core"),
    ("BeamStep", "A", (-6.6, -5.4, 12.5, 13.4), (0, 0.25), "plinth"), ("Upstand_075", "B", (-3.2, -2.3, -24.5, -21.5), (0, 0.75), "curb"), ("Upstand_120", "B", (5.3, 6.1, -24.5, -21.5), (0, 1.2), "curb"),
    ("LongSkylight", "B", (9, 13, -34.4, -31.6), (0, 0.9), "skylight"), ("FireWall", "B", (-1.25, -0.75, -37.9, -30), (0, 1.5), "wall"),
    ("PlantHouse", "B", (-5, 5, -30, -26.5), (0, 3.0), "core"),
    ("Step_10", "C", (24.4, 25.6, -24.5, -21.5), (0, 0.1), "plinth"), ("Step_20", "C", (27.4, 28.6, -24.5, -21.5), (0, 0.2), "plinth"),
    ("Step_35", "C", (30.4, 31.6, -24.5, -21.5), (0, 0.35), "plinth"), ("Step_50", "C", (33.4, 34.6, -24.5, -21.5), (0, 0.5), "plinth"),
    ("Step_70", "C", (36.4, 37.6, -24.5, -21.5), (0, 0.7), "plinth"), ("FlatSkylight", "C", (36.5, 43, -19, -13.5), (0, 0.4), "skylight"),
    ("Catwalk", "C", (30.3, 33.3, -20, -10.5), (0, 0.15), "grate"),
    ("DropHouse", "D", (29, 34, -6, -1), (0, 3.0), "plant"), ("BarLanding", "D", (23, 27, 25, 29), (0, 1.0), "curb"),
    ("DeckStep", "E", (4.4, 17, 29.4, 30), (0, 0.15), "deck"), ("Deck", "E", (4.4, 17, 30, 39.3), (0, 0.3), "deck"),
    ("RampTop", "E", (-11.5, -6.5, 33, 37.5), (0, 2.0), "plant"), ("StairCore", "E", (-12, -9, 28.5, 33), (0, 4.5), "core"),
    ("Climb_200", "F2", (-41, -35, 23.5, 28), (0, 2.0), "plant"), ("Climb_300", "F2", (-41, -35, 28, 33), (0, 3.0), "core"),
    ("CornerPlatform", "F1", (-41.5, -36.5, -12, -7.5), (0, 3.0), "plant"),
    ("Flue_L", "F1", (-41.5, -40, -6.2, -2.2), (0, 5.0), "flue"), ("Flue_R", "F1", (-38, -36.5, -6.2, -2.2), (0, 5.0), "flue"),
    ("Core", "G", (-40, -30, -36.5, -28.5), (0, 6.0), "core"), ("PlantG", "G", (-26, -19, -36, -30), (0, 2.2), "plant"),
    ("PlantJ", "J", (70, 76, 0, 6), (0, 2.0), "plant"),
]
# ramps: name, tower, rect, height, direction it rises to, style
RAMPS = [("ShedRoof", "C", (30, 42, -34, -29), 3.5, "N", "shed"), ("TerraceRamp", "E", (-6.5, 1.5, 34, 37), 2.0, "W", "ramp"), ("HelipadRamp", "J", (65.5, 68.5, -6.5, -2.5), 1.2, "N", "ramp")]
HELIPAD = dict(tower="J", c=(67.0, -15.0), r=8.5, h=1.2)
# steel stair on the party wall: rises toward -Z
STAIR = dict(x=(-13.98, -12.7), z0=-17.5, z1=-26.5, y0=-1.0, y1=5.0, landing=-28.2)
# the bridge is hollow: room between the floor slab and the roof slab, hole in the roof (hatch), missing pane in the south wall
BRIDGE = dict(x=(45, 57), z=(-24.5, -21.5), y=1.5, depth=3.4, roof=.30, floor=.25, hatch=(46.0, 47.2, -23.6, -22.4), gap=(55.5, 57.0))
# crane jib from its foot to its tip (top side 0.16 above this line), wide enough to balance on
JIB = ((36.6, 2.70, 17.35), (49.35, 5.30, 11.0))
# free hanging things: name, box in world metres (x0 x1 y0 y1 z0 z1), style
HOOP = dict(tower="A", x=8.0, wall=8.0, roof=2.5)   # basketball hoop on the roof of the plant room
BEAMS = [("PipeBeam", (-6.15, -5.85, 0.2, 0.5, 13.6, 17.5), "ibeam"), ("Gondola", (46.2, 52.5, -1.0, -0.8, 10.0, 12.0), "gondola"), ("Ledge", (56.1, 57.0, -1.80, -1.65, -21.5, 13.5), "ledge")]
# things modelled by the props script: node, model, tower, x, z, yaw (degrees), extra height
PROPS = [
    # vault line on B
    ("Duct_050", "duct_low_4", "B", -7.5, -23, 90, 0), ("Duct_100", "duct_high_4", "B", 1.9, -23, 90, 0), ("Kong_1", "duct_high_4", "B", 10.6, -23, 90, 0), ("Kong_2", "duct_high_4", "B", 12.6, -23, 90, 0),
    ("SlideDuct", "duct_slide_4", "B", 4.5, -34, 90, 0),
    ("B_hvac1", "hvac_m", "B", 10, -28.5, 0, 0), ("B_hvac2", "hvac_s", "B", 13, -28.5, 0, 0), ("B_vent1", "vent_turbine", "B", -9.5, -18, 0, 0), ("B_vent2", "vent_turbine", "B", -8, -18, 0, 0), ("B_vent3", "vent_mushroom", "B", 15.5, -17, 0, 0), ("B_cab", "elec_cabinet", "B", 8, -17.5, 180, 0),
    ("B_tray", "cable_tray_4", "B", 12, -18.3, 0, 0), ("B_mast", "antenna_mast", "B", 3.6, -28.2, 0, 3.0), ("B_dish", "sat_dish", "B", -3.6, -28.4, 200, 3.0), ("B_door", "roof_door", "B", -3.6, -26.42, 0, 0),
    # A: calm start roof
    ("A_door", "roof_door", "A", 11.7, 7.92, 180, 0), ("A_bench1", "bench_back", "A", -8.6, 12.6, 180, 0), ("A_bench2", "bench_back", "A", -10.9, -9.6, 0, 0), ("A_plant1", "planter", "A", -14.8, -10.8, 0, 0), ("A_plant2", "planter", "A", -8.3, -10.8, 30, 0), ("A_box1", "garden_box", "A", 10.2, 13.35, 0, 0), ("A_box2", "garden_box", "A", 13.4, 13.35, 0, 0),
    ("A_hvac", "hvac_s", "A", 12.2, -3.2, 90, 0), ("A_hvac2", "hvac_m", "A", 13.9, -6.2, 90, 0), ("A_chair1", "chair", "A", 14.9, -1.0, -70, 0), ("A_chair2", "chair", "A", 15.0, -1.9, -100, 0), ("A_crate", "crate_s", "A", 14.9, -2.9, 12, 0), ("A_pal", "pallet_stack", "A", -14.6, 12.4, 90, 0), ("A_bucket", "bucket", "A", 5.5, 13.4, 0, 0), ("A_pipe", "pipe_run_4", "A", 7.6, -8.5, 0, 0), ("A_vent2", "vent_pipe", "A", -4.9, -10.6, 0, 0), ("A_tray", "cable_tray_4", "A", -13.4, 4.2, 0, 0),
    ("A_pole", "ac_condenser", "A", 13.7, 10.5, 90, 0.9),
    ("A_Board", "billboard", "A", 8.6, -10.9, 0, 0), ("A_Tank", "water_tank", "A", 14.05, -10.1, 0, 0), ("A_Shelter", "tw_shelter", "A", -13.7, -7.3, 90, 0), ("A_Line", "tw_laundry", "A", -8.2, -7.7, 0, 0), ("A_Tvs", "tw_tvs", "A", -4.9, -6.0, 0, 0), ("A_Drum", "tw_drum", "A", -10.9, -5.9, 0, 0), ("A_Seat", "crate_s", "A", -9.9, -5.7, 25, 0), ("A_Seat2", "tyre_stack", "A", -11.9, -5.6, 0, 0),
    ("A_Trash", "tw_trash", "A", -6.2, -9.9, 0, 0), ("A_Trash2", "tw_trash", "A", 10.6, -7.4, 180, 0), ("A_Boxes", "tw_boxes", "A", -15.0, 8.6, 90, 0), ("A_Cart", "tw_cart", "A", 5.3, -5.6, 40, 0), ("A_Gym", "tw_gym", "A", -5.9, 5.0, 90, 0), ("A_Spool", "tw_spool", "A", 4.3, 13.1, 0, 0), ("A_Cable", "tw_cables", "A", 8.6, -3.9, 0, 0), ("A_Pigeons", "tw_pigeons", "A", -2.4, -8.6, 0, 0), ("A_Mattress", "mattress", "A", 5.5, 7.0, 90, 0),
    # C: glass tower
    ("C_tray", "pipe_run_4", "C", 24, -32, 0, 0), ("C_tray2", "pipe_run_4", "C", 24, -33.6, 0, 0), ("C_solar1", "solar_row_4", "C", 24.5, -16.5, 180, 0), ("C_solar2", "solar_row_4", "C", 24.5, -13.2, 180, 0), ("C_vent", "vent_mushroom", "C", 43.5, -28, 0, 0), ("C_vent2", "vent_mushroom", "C", 43.5, -31, 0, 0),
    # D: plant terrace
    ("D_solar1", "solar_row_4", "D", 37, 20, 180, 0), ("D_solar2", "solar_row_4", "D", 37, 23.3, 180, 0), ("D_solar3", "solar_row_4", "D", 37, 26.6, 180, 0), ("D_hvac", "hvac_l", "D", 38.5, 3, 90, 0), ("D_crates", "crate_l", "D", 31, 27.5, 0, 0), ("D_mat", "material_stack", "D", 32.5, 15.8, 90, 0), ("D_door", "roof_door", "D", 31.5, -0.92, 0, 0), ("D_cab", "elec_cabinet", "D", 24, -5.1, 0, 0),
    ("B_Trash", "tw_trash", "B", 7.4, -25.6, 0, 0), ("B_Boxes", "tw_boxes", "B", 15.6, -28.4, 0, 0), ("B_Pigeons", "tw_pigeons", "B", -9.0, -27.0, 90, 0), ("C_Cart", "tw_cart", "C", 28.9, -12.2, 150, 0), ("C_Tyres", "tyre_stack", "C", 34.3, -11.5, 0, 0), ("C_Boxes", "tw_boxes", "C", 26.6, -28.2, 0, 0), ("D_Spool", "tw_spool", "D", 32.6, 19.9, 0, 0), ("D_Trash", "tw_trash", "D", 35.2, -2.8, 90, 0), ("D_Tvs", "tw_tvs", "D", 41.0, 14.9, -90, 0), ("D_Cable", "tw_cables", "D", 35.2, 7.0, 0, 0),
    ("E_Line", "tw_laundry", "E", 11.5, 22.3, 0, 0), ("E_Pigeons", "tw_pigeons", "E", 15.5, 21.9, 0, 0), ("E_Trash", "tw_trash", "E", 2.2, 38.6, 0, 0), ("E_Drum", "tw_drum", "E", -2.6, 30.5, 0, 0), ("E_Crate", "crate_s", "E", -3.8, 31.0, 20, 0), ("E_Beer", "beer_crates", "E", -1.3, 31.2, 15, 0), ("E_Tyres", "tyre_stack", "E", -2.9, 32.1, 0, 0), ("F2_Cart", "tw_cart", "F2", -23.2, 21.6, 70, 0), ("F2_Trash", "tw_trash", "F2", -36.0, 21.4, 0, 0), ("F1_Shelter", "tw_shelter", "F1", -22.3, 5.0, -90, 0), ("F1_Trash", "tw_trash", "F1", -35.6, 8.6, 0, 0), ("F1_Gym", "tw_gym", "F1", -35.2, 4.7, 90, 0), ("F1_Pigeons", "tw_pigeons", "F1", -35.4, -1.4, 0, 0),
    ("G_Line", "tw_laundry", "G", -17.6, -23.3, 0, 0), ("G_Tvs", "tw_tvs", "G", -28.9, -29.6, 0, 0), ("G_Boxes", "tw_boxes", "G", -40.6, -27.4, 0, 0), ("J_Cart", "tw_cart", "J", 70.6, 12.6, 250, 0), ("J_Pigeons", "tw_pigeons", "J", 62.5, 0.5, 0, 0), ("J_Spool", "tw_spool", "J", 58.9, 6.2, 0, 0),
    # E: terrace
    ("E_table", "table", "E", 8, 34, 0, 0.3), ("E_chair1", "chair", "E", 7.6, 33, 0, 0.3), ("E_chair2", "chair", "E", 8.4, 35, 180, 0.3), ("E_table2", "table", "E", 13, 36, 0, 0.3), ("E_chair3", "chair", "E", 13, 35, 0, 0.3), ("E_pole1", "light_pole", "E", 6, 38.5, 0, 0.3), ("E_pole2", "light_pole", "E", 10, 38.5, 0, 0.3), ("E_pole3", "light_pole", "E", 14, 38.5, 0, 0.3), ("E_light1", "string_lights_4", "E", 8, 38.5, 0, 3.0), ("E_light2", "string_lights_4", "E", 12, 38.5, 0, 3.0),
    ("E_garden1", "garden_box", "E", 6, 28.9, 0, 0), ("E_garden2", "garden_box", "E", 10.5, 28.9, 0, 0), ("E_bench", "deck_bench", "E", 16, 31.5, 90, 0.3), ("E_plant", "planter", "E", 16.4, 38.6, 0, 0.3), ("E_dome1", "skylight_dome", "E", 7, 20, 0, 0), ("E_dome2", "skylight_dome", "E", 10, 20, 0, 0), ("E_dome3", "skylight_dome", "E", 13, 20, 0, 0),
    # F
    ("F2_hvac", "hvac_m", "F2", -40, 18, 90, 0), ("F2_vent", "vent_turbine", "F2", -37.5, 17, 0, 0), ("F2_vent2", "vent_turbine", "F2", -36.3, 17, 0, 0), ("F2_door", "roof_door", "F2", -38, 23.42, 180, 0),
    # the crew's corner: sofa at the painted wall, fire, boombox, skate stuff, lights
    ("Crew_Sofa", "tw_sofa", "F2", -20.6, 30.7, -90, 0), ("Crew_Pallet", "pallet", "F2", -22.3, 30.7, 90, 0), ("Crew_Pallet2", "pallet", "F2", -22.3, 30.7, 90, .145), ("Crew_Stack", "pallet_stack", "F2", -21.6, 33.4, 0, 0), ("Crew_Boombox", "tw_boombox", "F2", -21.6, 33.4, 200, .725), ("Crew_Drum", "tw_drum", "F2", -24.6, 32.4, 0, 0),
    ("Crew_Cans", "tw_cans", "F2", -20.6, 29.1, 20, 0), ("Crew_Paint", "paint_cans", "F2", -23.2, 35.2, 0, 0), ("Crew_Bucket", "bucket", "F2", -22.4, 35.3, 0, 0), ("Crew_Tarp", "tarp_pile", "F2", -25.8, 35.0, 0, 0), ("Crew_Grind", "tw_grindbox", "F2", -28.6, 31.8, 0, 0), ("Crew_Board", "tw_skateboard", "F2", -26.9, 32.8, 35, 0), ("Crew_Quarter", "tw_quarter", "F2", -34.4, 31.0, 90, 0),
    ("Crew_Pole1", "light_pole", "F2", -20.5, 34.6, 0, 0), ("Crew_Pole2", "light_pole", "F2", -24.5, 34.0, 0, 0), ("Crew_Pole3", "light_pole", "F2", -28.5, 34.6, 0, 0), ("Crew_Light1", "string_lights_4", "F2", -22.5, 34.3, 8.5, 2.7), ("Crew_Light2", "string_lights_4", "F2", -26.5, 34.3, -8.5, 2.7), ("Crew_Shoes", "tw_sneakers", "F2", -31.5, 34.6, 0, 2.7), ("Crew_Pole4", "light_pole", "F2", -34.5, 34.6, 0, 0),
    ("Crew_Fence1", "tw_fence", "F2", -31.0, 28.75, 0, 0), ("Crew_Fence2", "tw_fence", "F2", -28.6, 28.75, 0, 0), ("Crew_Bottles", "beer_crates", "F2", -25.3, 30.2, 20, 0), ("Crew_Tyres", "tyre_stack", "F2", -33.2, 33.6, 0, 0), ("Crew_Chair", "chair", "F2", -25.9, 31.0, 60, 0), ("Crew_Crate", "crate_s", "F2", -23.9, 30.0, 15, 0),
    # paint left where it was used
    ("B_cans", "tw_cans", "B", 4.2, -26.1, 0, 0), ("F1_cans", "tw_cans", "F1", -35.4, -11.4, 90, 0), ("A_cans", "tw_cans", "A", 5.5, 11.6, 180, 0), ("D_fence1", "tw_fence", "D", 30.2, 21.5, 90, 0), ("D_fence2", "tw_fence", "D", 30.2, 23.9, 90, 0), ("A_board", "tw_skateboard", "A", -8.4, 11.3, 12, 0),
    # secrets, see docs/EASTER_EGGS.md
    ("Gig_MicL", "tw_mic", "H1", -17.4, 23.2, 0, 0), ("Gig_MicM", "tw_mic", "H1", -16.0, 23.3, 0, 0), ("Gig_MicR", "tw_mic", "H1", -14.6, 23.2, 0, 0), ("Gig_Amp1", "tw_amp", "H1", -18.6, 20.3, 0, 0), ("Gig_Amp2", "tw_amp", "H1", -13.4, 20.3, 0, 0), ("Gig_Drums", "tw_drums", "H1", -16.0, 20.5, 0, 0), ("Gig_Coat", "tw_coatchair", "H1", -18.9, 22.2, 70, 0),
    ("Skip", "tw_skip", "B", -12.3, -36.55, 0, 0), ("Plank", "tw_plank", "G", -14.0, -36.5, 90, .05),
    ("Gallery_Can", "tw_goldcan", "C", 52.0, -23.0, 0, -3.15), ("Gallery_Sofa", "tw_sofa", "C", 49.6, -23.95, 0, -3.15), ("Gallery_Crate", "crate_l", "C", 46.6, -22.25, 0, -3.15), ("F2_mast", "antenna_mast", "F2", -40, 32, 0, 3.0), ("F2_dish", "sat_dish", "F2", -37.5, 29.2, 200, 3.0),
    ("F1_tank", "water_tank", "F1", -38, 5, 0, 0), ("F1_hvac", "hvac_s", "F1", -22, -9, 0, 0), ("F1_tray", "cable_tray_4", "F1", -38, 1.5, 0, 0), ("F1_vent", "vent_mushroom", "F1", -21.1, 8.9, 0, 0),
    # G, J
    ("G_hvac1", "hvac_l", "G", -17.5, -15.5, 90, 0), ("G_hvac2", "hvac_l", "G", -17.5, -20, 90, 0), ("G_vent", "vent_turbine", "G", -38, -25, 0, 0), ("G_vent2", "vent_turbine", "G", -38, -23, 0, 0), ("G_solar", "solar_row_4", "G", -38, -16, 180, 0), ("G_door", "roof_door", "G", -32, -28.42, 0, 0), ("G_dish", "sat_dish", "G", -20, -35, 120, 2.2),
    ("J_solar", "solar_row_4", "J", 73, 10.5, 180, 0), ("J_hvac", "hvac_m", "J", 74, -2.5, 0, 0), ("J_cab", "elec_cabinet", "J", 60, -1, 90, 0), ("J_box", "garden_box", "J", 64, 12.8, 0, 0),
]
BARS = [("Bar_1", "D", 25, 14), ("Bar_2", "D", 25, 17.8), ("Bar_3", "D", 25, 21.8)]
DUMMIES = [("Dummy_1", "A", -13, 6, 90), ("Dummy_2", "A", -9.5, 7.5, 90), ("Dummy_3", "A", -12.5, 10.5, 90),
           ("Drop_1", "D", 31.5, 1.6, 180), ("Drop_2", "D", 31.5, 4.8, 180), ("Drop_3", "D", 31.5, 8.0, 180), ("Dummy_4", "J", 62.5, 4, 270), ("Dummy_5", "G", -28, -21, 0)]
# painted walls: node, picture, cell in the sheet (columns, rows, index) or None, tower, (x, height above the roof, z), side it faces, width, height, roll, wall surface
ART = [
    ("A_Court", "court", None, "A", (8.1, 0, 2.45), "U", 12.2, 10.6, 0, "bitumen"),
    ("Main_Oben", "piece_oben", None, "B", (1.3, 1.5, -26.5), "S", 5.8, 2.9, 0, "panel"), ("Main_Raccoon", "raccoon", None, "B", (-14, 3.0, -33.0), "E", 4.3, 5.73, 0, "panel"), ("B_Flyp", "throw_flyp", None, "B", (2.2, 1.45, -30.0), "N", 5.0, 2.5, 0, "panel"), ("B_Tag1", "tags", (4, 2, 4), "B", (5, 1.5, -28.2), "E", 2.0, 2.0, 0, "panel"), ("B_Tag2", "tags", (4, 2, 0), "B", (-5, 1.5, -28.2), "W", 2.1, 2.1, 0, "panel"),
    ("B_Tag3", "tags", (4, 2, 2), "B", (-0.75, .75, -33.5), "E", 1.5, 1.5, 0, "panel"), ("B_Tag4", "tags", (4, 2, 3), "B", (-1.25, .75, -35.6), "W", 1.5, 1.5, 0, "panel"), ("B_Fogged", "extinguisher", None, "B", (-14, 3.2, -18.6), "E", 5.2, 5.2, 0, "panel"),
    ("A_Snoz", "throw_snoz", None, "A", (6, 1.26, 10.2), "W", 4.3, 2.15, 0, "louver"), ("A_Mokk", "piece_mokk", None, "A", (8, 1.26, 8), "N", 3.9, 1.95, 0, "louver"), ("A_Tag", "tags", (4, 2, 1), "A", (12.9, 2.9, 8), "N", 1.4, 1.4, 6, "panel"), ("A_Tag2", "tags", (4, 2, 6), "A", (11.8, 1.9, 12.5), "S", 2.6, 2.6, 0, "panel"), ("A_Poster", "posters", (4, 2, 0), "A", (10.5, 1.45, 8), "N", .84, 1.19, 1.5, "panel"),
    ("A_Pigeon", "stencils", (2, 1, 0), "A", (-.2, 0, -6.6), "U", 1.5, 1.5, 0, "paver"), ("B_Cat", "stencils", (2, 1, 1), "B", (-2.6, 0, -16.9), "U", 1.5, 1.5, 0, "paver"),
    ("F1_Dachschaden", "roller_dach", None, "F1", (-28.2, 2.02, -12), "S", 14.6, 3.65, 0, "panel"), ("F1_Mokk", "piece_mokk", None, "F1", (-36.5, 1.5, -9.8), "E", 4.3, 2.15, 0, "louver"), ("F1_Flue", "tags", (4, 2, 5), "F1", (-40, 1.7, -4.75), "E", 1.3, 1.3, 0, "cassette"), ("F1_Flue2", "tags", (4, 2, 7), "F1", (-38, 1.5, -4.75), "W", 1.3, 1.3, 0, "cassette"), ("F1_Poster", "posters", (4, 2, 4), "F1", (-37.25, 1.5, -2.2), "S", .9, 1.27, -2, "cassette"),
    ("F2_Krux", "chrome_krux", None, "F2", (-35, 1.02, 25.75), "E", 3.9, 1.95, 0, "louver"), ("F2_Zepp", "piece_zepp", None, "F2", (-38, 1.5, 33), "S", 5.4, 2.7, 0, "panel"), ("F2_Oben", "throw_oben", None, "F2", (-36.9, 1.0, 23.5), "N", 1.0, .5, 0, "louver"), ("F2_Pink", "extinguisher", None, "F2", (-20, 2.0, 30.6), "W", 3.9, 3.9, 0, "panel"), ("F2_Poster1", "posters", (4, 2, 6), "F2", (-20, 1.75, 29.25), "W", 1.0, 1.41, 2, "panel"), ("F2_Poster2", "posters", (4, 2, 2), "F2", (-20, 1.9, 32.2), "W", 1.0, 1.41, -3, "panel"), ("F2_Tag", "tags", (4, 2, 5), "F2", (-20, 3.1, 30.9), "W", 1.7, 1.7, 0, "panel"),
    ("H2_Snoz", "throw_snoz", None, "H2", (-16, -2.2, 28.5), "N", 7.2, 3.6, 0, "panel"), ("H1_Krux", "chrome_krux", None, "H1", (-16, -2.7, 24), "S", 7.2, 3.6, 0, "panel"), ("H1_Poster", "posters", (4, 2, 5), "H1", (-18.6, .52, 20.47), "S", .40, .565, 2, "none"),
    ("E_Scrawl", "throw_flyp", None, "E", (-9, 2.3, 30.7), "E", 4.2, 2.1, 0, "panel"), ("E_Tag", "tags", (4, 2, 7), "E", (-10.4, 2.4, 28.5), "N", 2.2, 2.2, 0, "panel"), ("E_Snoz", "throw_oben", None, "E", (-9, 1.0, 37.5), "S", 3.8, 1.9, 0, "louver"),
    ("D_Flyp", "throw_flyp", None, "D", (29, 1.5, -3.5), "W", 4.7, 2.35, 0, "louver"), ("D_Poster1", "posters", (4, 2, 1), "D", (30.05, 1.5, -1), "S", 1.0, 1.41, 2, "louver"), ("D_Poster2", "posters", (4, 2, 3), "D", (33.1, 1.5, -1), "S", 1.0, 1.41, -2, "louver"), ("D_Tag", "tags", (4, 2, 0), "D", (23, .5, 27), "W", 1.0, 1.0, 0, "panel"),
    ("G_Angst", "roller_angst", None, "G", (-30, 4.4, -32.5), "E", 7.8, 1.95, 0, "panel"), ("G_Zepp", "piece_zepp", None, "G", (-30, 1.75, -32.5), "E", 5.8, 2.9, 0, "panel"), ("B_Oben2", "throw_oben", None, "B", (-14, 1.15, -29.1), "E", 3.2, 1.6, 0, "panel"), ("A_Floor", "throw_flyp", None, "A", (-7.4, 0, 2.0), "U", 4.6, 2.3, 8, "bitumen"), ("A_Parapet", "tags", (4, 2, 2), "A", (-9.9, .24, -11.65), "S", .46, .46, 0, "render"), ("G_Prism", "wallart_prism", None, "G", (-36.4, 2.9, -28.5), "S", 4.8, 4.8, 0, "panel"), ("G_Poster", "posters", (4, 2, 7), "G", (-33.3, 1.5, -28.5), "S", 1.0, 1.41, 2, "panel"), ("G_Oben", "throw_oben", None, "G", (-22.5, 1.1, -30), "S", 4.2, 2.1, 0, "louver"),
    ("J_Snoz", "throw_snoz", None, "J", (70, 1.02, 3), "W", 3.9, 1.95, 0, "louver"), ("J_Poster", "posters", (4, 2, 0), "J", (70.8, 1.05, 6), "S", .95, 1.34, -2, "louver"), ("C_Scrawl", "extinguisher", None, "C", (36, 1.8, -34), "N", 3.4, 3.4, 0, "louver"),
    ("Jib_Sticker", "stickers", (4, 4, 15), "C", (49.0, 3.967, 11.18), "U", .22, .22, -27, "none"),
    ("Gal_1", "piece_oben", None, "C", (49.2, -1.75, -24.38), "S", 4.4, 2.2, 0, "panel"), ("Gal_2", "raccoon", None, "C", (53.6, -1.85, -24.38), "S", 1.8, 2.4, 0, "panel"), ("Gal_3", "chrome_krux", None, "C", (48.2, -1.8, -21.62), "N", 4.0, 2.0, 0, "panel"), ("Gal_4", "piece_mokk", None, "C", (52.6, -1.8, -21.62), "N", 4.0, 2.0, 0, "panel"), ("Gal_5", "wallart_bird", None, "C", (51.3, -1.75, -24.38), "S", .01, .01, 0, "panel"), ("Gal_Poster", "posters", (4, 2, 6), "C", (45.02, -1.7, -23.0), "E", 1.1, 1.55, 0, "panel"),
]
# stickers on walls, doors frames and boxes: tower, side, x, height, z, cell
STICKERS = [("A", "N", 10.25, 2.1, 8, 0), ("A", "N", 10.4, 2.3, 8, 7), ("A", "N", 12.75, 1.3, 8, 3), ("A", "W", 6, 2.34, 8.5, 12), ("A", "S", -9.6, .24, -11.65, 1), ("A", "S", -6.2, .22, -11.65, 9), ("A", "N", -11, .24, 13.65, 4), ("A", "N", -13.1, .25, 13.65, 13), ("B", "S", -2.7, 1.7, -26.5, 15), ("B", "S", -2.85, 1.45, -26.5, 6), ("B", "S", -4.5, 1.9, -26.5, 10), ("B", "W", 5.3, .8, -22.4, 5), ("B", "W", 5.3, .65, -23.6, 2), ("B", "W", -3.2, .4, -22.2, 14), ("D", "S", 30.7, 2.1, -1, 8), ("D", "N", 24, .6, 25, 11), ("D", "N", 25.7, .5, 25, 0), ("F2", "W", -20, 1.2, 28.75, 12), ("F2", "W", -20, 1.45, 32.85, 1), ("F2", "E", -35, 2.4, 28.6, 9), ("F2", "N", -36.2, 1.5, 23.5, 7), ("F1", "E", -36.5, 2.1, -7.8, 3), ("G", "S", -32.9, .6, -28.5, 13), ("G", "S", -31.2, 1.7, -28.5, 2), ("J", "W", 70, 1.5, 5.6, 6), ("E", "E", -9, 1.2, 32.6, 10)]
LIGHTS = [("CrewWarm1", "F2", (-22.5, 2.3, 34.2), (1, .72, .42), 1.6, 6), ("CrewWarm2", "F2", (-26.5, 2.3, 34.2), (1, .72, .42), 1.3, 6), ("CrewFire", "F2", (-24.6, 1.25, 32.4), (1, .48, .16), 2.4, 6), ("Gallery1", "C", (48.5, -.5, -23), (1, .80, .55), 2.6, 6), ("Gallery2", "C", (53.5, -.5, -23), (1, .80, .55), 2.6, 6)]
OWN_PROPS = {n: dict(size_m=dict(x=x, y=y, z=z)) for n, x, y, z in (("tw_sofa", 2.1, .9, .9), ("tw_boombox", .68, .37, .18), ("tw_drum", .6, .89, .6), ("tw_grindbox", 2.4, .405, .61), ("tw_quarter", 3.0, 1.5, 2.76), ("tw_fence", 2.4, 2.02, .28), ("tw_cans", .5, .2, .5), ("tw_skateboard", .8, .14, .2), ("tw_skip", 2.74, 1.3, 2.34), ("tw_mic", .28, 1.53, .4), ("tw_amp", .68, 1.02, .34), ("tw_drums", 1.9, 1.2, 1.5), ("tw_coatchair", .68, 1.0, .6), ("tw_goldcan", .42, 1.3, .42), ("tw_plank", .38, .05, 3.2), ("tw_sneakers", 6, .1, .1))}
OWN_PROPS["tw_quarter"]["cz"] = .78
OWN_PROPS.update({n: dict(size_m=dict(x=x, y=y, z=z)) for n, x, y, z in (("tw_trash", 1.5, .62, 1.1), ("tw_boxes", 1.3, .79, .8), ("tw_laundry", 5.35, 2.25, .66), ("tw_cart", .56, 1.03, .98), ("tw_gym", 2.2, 1.27, 1.7), ("tw_spool", 1.04, .88, 1.04), ("tw_pigeons", 1.1, .07, .9), ("tw_shelter", 3.46, 2.25, 2.2), ("tw_tvs", .82, 1.9, .66), ("tw_cables", 3.5, .07, .75))}); OWN_PROPS["tw_gym"]["cz"] = -.25
# loose things on the ground, cells of assets/textures/decals/litter.png: 0 leaves, 1 paper, 2 crack with tar, 3 bottle caps and butts, 4 paint, 5 tyre marks, 6 rust, 7 chalk
LITTER = [("A", 5, -2.6, -4.2, 3.0, 20), ("A", 4, 3.3, -6.3, 1.9, 0), ("A", 0, -3.1, -10.6, 2.2, 0), ("A", 1, -6.9, -5.9, 1.7, 40), ("A", 7, -3.0, 1.6, 2.4, -8), ("A", 2, 2.9, -1.3, 2.9, 75), ("A", 1, 3.2, -9.4, 1.6, 200), ("A", 3, -11.0, -4.6, 1.5, 0), ("A", 2, -8.2, -3.5, 3.0, 10), ("A", 6, 13.2, -8.1, 1.6, 0), ("A", 0, 15.0, 10.0, 1.6, 120), ("A", 5, 1.2, 10.9, 3.0, 95), ("A", 3, 4.0, 11.9, 1.2, 0), ("A", 4, -3.2, 12.0, 1.5, 130), ("A", 0, -14.9, -3.4, 1.7, 220), ("A", 1, 4.2, 9.0, 1.5, 300),
          ("B", 4, 4.0, -25.4, 1.6, 30), ("B", 7, -.6, -17.8, 1.8, 0), ("F2", 4, -24.0, 29.6, 1.7, 0), ("F2", 3, -22.9, 32.0, 1.5, 0), ("F2", 5, -27.5, 19.5, 3.0, 80), ("F1", 5, -25.0, -7.4, 3.0, 10), ("D", 2, 21.6, 10.0, 3.0, 85), ("D", 5, 31.5, 11.0, 2.8, 5), ("G", 2, -24.5, -18.0, 3.0, 40), ("E", 4, -3.5, 26.2, 1.8, 0), ("E", 5, 6.5, 25.4, 3.0, 8), ("E", 3, -2.0, 29.9, 1.5, 0), ("E", 7, 1.5, 25.0, 2.2, 15), ("J", 5, 61.0, 10.4, 3.0, 10), ("C", 2, 26.0, -19.0, 3.0, 90)]
HANGING = ("tw_sneakers", "tw_plank"); FLAT = ("tw_pigeons", "tw_cables"); R_ = "res://assets/textures/roof/"; S_ = ("tw_sheet", 1, 1)
MORE_MATS = {"tw_fabric": (R_ + "rt_sack", 1, 1, (.62, .36, .22), dict(metallic=0)), "tw_red_cloth": (R_ + "rt_sack", .22, .22, (.95, .22, .18), dict(relief=.35)), "tw_darkcloth": (R_ + "rt_sack", .22, .22, (.14, .14, .16), dict(relief=.35)), "tw_cloth": (R_ + "rt_sack", .2, .2, (.13, .13, .14), dict(relief=.35)), "tw_fur": (R_ + "rt_sack", .45, .45, (.50, .33, .20)), "tw_cardboard": (R_ + "rt_plastic", 1, 1, (.74, .56, .36)), "tw_ply": (R_ + "rt_wood", 2, 1, (.95, .80, .58)), "tw_charwood": (R_ + "rt_wood", 2, 1, (.10, .09, .08)), "tw_rust": (R_ + "rt_rusty", 1, 1), "tw_rust_blue": (R_ + "rt_rusty", 2, 2, (.42, .66, .92)),
             "tw_tape": (*S_, (1.4, 1.32, 1.05), dict(metallic=0)), "tw_grey": (*S_, (.55, .56, .58), dict(metallic=0)), "tw_teal": (*S_, (.08, .85, .85), dict(metallic=0)), "tw_gold": (*S_, (1.7, 1.12, .30), dict(metallic=1, roughness=.28)), "tw_ember": (*S_, (.3, .08, .02), dict(emission=(1, .36, .06, 3.0))), "tw_cat": (*S_, (.045, .045, .05), dict(metallic=0)), "tw_cateye": (*S_, (.5, .9, .2), dict(emission=(.55, .95, .2, .7))), "tw_tubelight": (*S_, (1, 1, 1), dict(emission=(1, .86, .66, 2.2))), "tw_chain": ("tw_chain", .5, .5, (1, 1, 1), dict(scissor=1)),
             "tw_bag": (R_ + "rt_tarp", .6, .6, (.07, .07, .08), dict(metallic=0, roughness=.34)), "tw_bedsheet": (R_ + "rt_sack", .2, .2, (1.5, 1.45, 1.35), dict(relief=.25)), "tw_denim": (R_ + "rt_sack", .2, .2, (.16, .24, .42), dict(relief=.4)), "tw_tarp": (R_ + "rt_tarp", 1, 1, (.16, .38, .62)), "tw_bottle": (*S_, (.05, .16, .05), dict(metallic=0, roughness=.1)), "tw_screen": (*S_, (.05, .06, .06), dict(metallic=0, roughness=.12)),
             "tw_pigeon": (*S_, (.62, .66, .74), dict(metallic=0)), "tw_pigeonneck": (*S_, (.10, .26, .22), dict(metallic=0, roughness=.4))}


def extra_nodes(N, S, E, packed, script, xf, tex):
    """The secrets (scripts/world/secrets.gd moves and lights them)."""
    N("Secrets", "Node3D", ".", f'script = {script("res://scripts/world/secrets.gd")}'); h = BRIDGE["hatch"]
    N("Hatch", None, "Secrets", f'transform = {xf((h[0] + h[1]) / 2, BRIDGE["y"], h[2])}', inst=packed("res://assets/models/towers/tw_hatch.glb")); N("Cat", None, "Secrets", f"transform = {xf(-15, .5, -11.83, 90)}", inst=packed("res://assets/models/towers/tw_cat.glb"))


# strips that must stay free so that every line can be run (tower, x0, x1, z0, z1)
CLEAR = [("A", -4, 4, -12, 8), ("A", 4, 16, 0, 6), ("A", -16, -4, -5, 3), ("A", -3, 3, 8, 14), ("A", -7.2, -4.8, 8, 11.0), ("B", -4, 4, -19.5, -15), ("B", 13.4, 18, -27, -19), ("B", -12.5, -2, -35, -31), ("C", 20.5, 24, -27, -19), ("C", 30.3, 33.3, -20, -10.5),
         ("D", 20, 28, 0, 6), ("D", 23.5, 26.5, 6, 24.9), ("D", 30, 33, 9, 14), ("D", 33, 42, 8.6, 13.4), ("D", 20, 22.9, 20, 28), ("E", -8.9, 17.8, 23.5, 28.0), ("E", -7.5, 3, 17.5, 23), ("F2", -34, -20, 24, 28.4), ("F2", -34, -24, 15, 24), ("F1", -34, -24, -12, 10), ("F1", -24, -20, -5, 3), ("G", -34, -22, -27, -12), ("G", -22, -14, -28.2, -26.2), ("J", 57, 69, 8, 12.3), ("J", 65, 69, -2, 0)]


def parapets(name):
    """(tower, side, a, b, kind, (x0, x1, z0, z1), height) for every piece of roof edge that is not open or a party wall."""
    t = TOWERS[name]; x0, x1, z0, z1 = t["rect"]; out = []
    for side in "NESW":
        for a, b, k in t[side]:
            if k not in ("lo", "gl"): continue
            th, h = (T, 0.5) if k == "lo" else (0.12, 1.1)
            if side == "N": r = (a, b, z0, z0 + th)
            elif side == "S": r = (a, b, z1 - th, z1)
            # corners belong to the N and S pieces
            elif side == "W": r = (x0, x0 + th, a, b)
            else: r = (x1 - th, x1, a, b)
            if side in "EW":
                for s2, zc in (("N", z0), ("S", z1)):
                    for a2, b2, k2 in t[s2]:
                        corner = x0 if side == "W" else x1
                        if k2 in ("lo", "gl") and corner in (a2, b2):
                            c = T if k2 == "lo" else 0.12
                            if r[2] == zc: r = (r[0], r[1], zc + c, r[3])
                            if r[3] == zc: r = (r[0], r[1], r[2], zc - c)
            out.append((name, side, a, b, k, r, h))
    return out
