tools/ci/import.sh
tools/ci/test.sh menu_test game_test flip_grab_test zone_test move_test combo_test box_slide_test rooftop_test rooftop_fuzz fuzz_test:1 fuzz_test:3 | tee out/tests.txt; cp -r /tmp/logs out/; exit 0
