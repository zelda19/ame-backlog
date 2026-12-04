# Throwaway prototype lessons

- Use a domain-specific name such as `visible_game_ids` for row state; `Screen.visible` is Textual’s visibility property.
- Pass bracketed navigation labels as literal `Text`; Textual parses bracketed string labels as markup.
- Budget minimum-height layouts by list content height, excluding borders; at 80×24 a single-line hint and no feedback gap keep all eight initial rows visible.
- Reserve space for the longest marked tab label, and check both positive and empty filters against the fixture state left by earlier keyboard actions.
