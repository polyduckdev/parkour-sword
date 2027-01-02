# Menu design: what works in other games, and what this menu does with it

Code: `scripts/ui/phone_menu.gd` (pages, input, both layouts), `trick_book.gd`, `menu_preview.gd`, `phone_icon.gd`, `wallpapers.gd`.
Test and pictures of every page: `tests/menu_test.gd`.

## Findings

1. **An object in his hand makes the menu part of the world, if he looks at it, too.** Dead Space keeps its hero in the
   picture while the player reads. -> The camera goes to the phone over his shoulder; the phone is a real model with a lid.
   ([deep dive into Dead Space's UI](https://www.giantbomb.com/profile/gamer_152/blog/markers-i-a-deep-dive-into-dead-spaces-ui/249377/))
2. **The usual price is size.** Fallout 4's wrist computer is criticised as a small screen inside the screen with a lot of
   unused space around it. -> The phone screen fills 85 % of the window height, from the first frame on.
   ([Kotaku](https://kotaku.com/fallout-4s-user-interface-is-truly-terrible-1743826375))
3. **GTA IV's phone: too small and dark in its corner, and labels for keys the player does not have.** -> Large page, and the
   footer names the real button of the device in use ("Enter  Select", "B  Back").
   ([That Game's UX](https://thatgamesux.com/when-metaphors-go-bad-the-cell-phone-gta-iv))
4. **A hand-held screen holds little information at a time.** -> Few entries per page, details one level down; who wants
   everything at once has "Normal menu", the same pages across the window.
   ([why few games copy Dead Space](https://www.giantbomb.com/profile/gamer_152/blog/markers-ii-where-are-all-the-dead-space-uis/249557/))
5. **Immersion loses against function if only one is possible** - advice from a lecture on diegetic interfaces. -> In the air, on
   a ledge or in a strike he has no hand free: the page is shown flat in the window and the move goes on afterwards.
   ([lecture slides](https://www.slideshare.net/slideshow/game-design-2-lecture-7-immersion-through-ui-slideshare/27866402))
6. **Style comes after legibility, even at Atlus.** The first versions of Persona 5's menus could not be read and were reworked
   until they could. -> Tilted, moving or glowing text is not used; the phone itself is the style.
   ([PC Gamer](https://www.pcgamer.com/games/rpg/persona-series-director-says-atluss-flashy-menus-are-actually-really-annoying-to-design))
7. **Animations are paid for on every visit.** Advice for small studios: slow transitions annoy by the tenth time, about 150 ms is
   the limit. Below about 100 ms something counts as immediate. -> Pages slide for 110 ms and are usable in their first frame.
   ([Bugnet](https://bugnet.io/blog/menu-ux-mistakes-indie-games-make), [InformIT on response times](https://www.informit.com/articles/article.aspx?p=1272554))
8. **Trying again must cost nothing.** Session's marker takes the skater back at once after a fall; players of Thumper asked for
   Restart directly below Resume. -> Resume, then Marker / Start; the jump back has no camera flight.
   ([Session](https://goombastomp.com/?p=193086), [Thumper forum](https://steamcommunity.com/app/356400/discussions/0/350544272220670233))
9. **Text has a minimum size.** Xbox guidelines at 1080p: 26 px on a television, 18 px at a desk; contrast 4.5 : 1. -> Smallest text
   on the phone: 24 units of an 800 unit page = 27 px font size at 1080p, 18 px at 720p. Contrast on the plain background: text 14 : 1, grey text
   7 : 1, selected row 9 : 1. Own wallpapers get a dark layer that depends on their brightness.
   ([text](https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/101), [contrast](https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/102))
10. **Lists go round, grids do not; every input device reaches everything.** -> Exactly so; a held key or stick stops at the end.
    ([Xbox guideline 112](https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/112))
11. **Soft keys: one word per label, and the same key for the same kind of command.** -> Left = do something, right = back, on every page.
    ([label rules](https://msdn.microsoft.com/ko-kr/library/bb158552(v=msdn.10)), [same key, same job](https://learn.microsoft.com/en-us/previous-versions/ms854585(v=msdn.10)))

Read only as search excerpts, not as whole pages: 4, 5, 6, 7, 8, 11 and the numbers in 9.

## Order of importance

| # | What | How |
|---|---|---|
| 1 | Input from the first frame | The page takes input while the arm is still coming up (camera flight 0.28 s) |
| 2 | Leaving fast | Controls are back after 0.2 s on the phone, at once in the fullscreen menu; no flight after Marker / Restart |
| 3 | Readable | See 2 and 9; the selected row is bright, framed in white and has dark text and dark sliders |
| 4 | The camera has a free line | Over the left shoulder, checked against the real bones, so it fits every character |
| 5 | Order on the home page | Resume, Marker / Restart, then the six icons; number keys 1-9 are shortcuts |
| 6 | Selection never jumps | A resting cursor does not take it; going back returns to the same row |
| 7 | Tricks | All tricks with the buttons of the device in use and counts; left / right = next group; opens at the newest one |
| 8 | Settings in six short pages | No scrolling on the phone except Camera (preview); choices show one field per option |
| 9 | Live previews | Character, weapon and carrying turn on the page; Camera shows the real view; in the fullscreen menu Camera and Graphics clear the background |
| 10 | Stats | Saved in `user://tricks.cfg`, written to a second file first |
| 11 | Text stays sharp | While the phone is read the 3D picture has full resolution, whatever Render scale says (`Graphics.sharp`) |
| 12 | No spinning start | At game start the window stays dark for about 0.3 s, until the arm is up |
| 13 | Benchmark | Graphics > Benchmark: asks first, restarts the game with `--benchmark --benchmark-return`, and back again at the end |
| 14 | Small things | Lid, key clicks, clock and date, message for a new trick, wallpapers. None of them delays anything |

Left out on purpose: sounds of reward, real brands, start-up animations, a boot logo, menus that tilt.
