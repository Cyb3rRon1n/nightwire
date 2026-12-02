# Final fix report

1. wardrobe_record stores `role_piece` on the look (None when off), keeps it in `owned`, no longer touches slots. Test: test_accessory_role_piece_survives_full_accessory_slots, test_wardrobe_record_keeps_the_worn_role_piece.
2. showForm computes `steps = STEPS.filter(...)` and uses it for progress, count and Next/submit. Test: test_form_steps_skip_empty_steps.
3. tag_check lists aliased tags in cast/catalog/creator reports ("use <target>") regardless of verdict; test_aliased_tags_are_listed_even_when_ok. tac_vest tags now "load bearing vest" (WD14 selected_tags lists load_bearing_vest, 1611; the hyphenated Danbooru spelling is altered by clean_text, so the space form is used). catalog/creator/cast re-run offline: catalog 214 ok, no alias tags remain in the catalog; cast.md regenerated.
4. _bad_tag splits comma lists. Test: test_bad_tag_checks_every_part_of_a_list.
5. test_tags_pass_the_creator_screening also calls ca._check_revealing.
6. Onepiece test now uses a fixture onepiece look and asserts the record is {"onepiece": "suit"}.
7. Page deep-copies stats on edit.
8. _clean_outfit refuses top/bottom swaps on a onepiece look or with a onepiece swap ("a one-piece replaces top and bottom"); tested.
9. answerList shows "<n> cm", attributes ("Body 12, ..."), outfit pick text, via el() textContent. Page test.
11. ready_looks needs only the look's own items; wardrobe_options role_pieces[r]["ready"]; page offers the checkbox (and defaults it on) only when ready; server refuses "that role piece isn't available yet". Tests on both sides.
12. Shipped-catalog test no longer asserts untested; no-ready-looks test uses a fixture catalog with no pass items.
13. Already present on main of the branch: start() catches an options failure and replaces "Loading..." with a visible error; added a page test pinning it.

Checks: node --check on the extracted script OK; focused files pass; full suite 2178 passed, 1 skipped; tools.character_creator import pulls no numpy/PIL/pydantic.
