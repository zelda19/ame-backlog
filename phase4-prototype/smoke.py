"""Prototype-only keyboard and rendered-cell smoke. No fixture or output files."""

import asyncio
from decimal import Decimal
from pathlib import Path
from runpy import run_path

from textual.color import Color

demo = run_path(str(Path(__file__).with_name("demo.py")))
Demo, BANNER, BANNER_WIDTH = (demo[k] for k in ("Demo", "BANNER", "BANNER_WIDTH"))


async def smoke(size):
    app = Demo()
    async with app.run_test(size=size) as pilot:
        def frame():
            return [row.text for row in app.screen._compositor.render_strips()]

        def see(*items):
            screen = "\n".join(frame())
            for item in items:
                assert item in screen, f"Missing {item!r}:\n{screen}"

        def focus(key):
            widget = app.screen.focused
            assert widget is not None and widget.id == key, (key, widget)

        async def press(*keys):
            await pilot.press(*keys)
            await pilot.pause()

        async def go(key):
            for _ in range(12):
                if app.screen.focused and app.screen.focused.id == key:
                    await press("enter")
                    return
                await press("tab")
            raise AssertionError(f"Tab did not reach {key}")

        def layout(wide):
            focus("games")
            see("[Backlog]", "Library", "Installed", "Actions", "Add game", "Filter", "Sort",
                "Aster Signal", "Winter Static")
            assert app.screen.query_one("#games").content_region.height >= 8
            x, y, width, height = app.screen.query_one("#wordmark").region
            grid = frame()
            heading = next(row for row in grid if "GAME" in row and "STATUS" in row)
            aster = next(row for row in grid if "Aster Signal" in row)
            assert heading.index("STATUS") == aster.index("In progress") == width - 25
            assert heading.index("INSTALL") == aster.index("Installed")
            active = app.screen.query_one(".active-view")
            assert active.id == "backlog" and active.styles.text_style.bold
            assert not active.styles.text_style.underline
            if wide:
                lines = BANNER.splitlines()
                assert width >= BANNER_WIDTH and height == len(lines) + 1
                assert [row[x:x + width].rstrip() for row in grid[y:y + len(lines)]] == lines
            else:
                assert height == 2
                assert grid[y][x:x + width].strip() == "ame-backlog"
                assert not any("|___/" in row for row in grid)

        wide = size[0] >= BANNER_WIDTH + 4 and size[1] >= 30
        layout(wide)
        for w, h, banner in ((140, 24, False), (80, 36, False), (BANNER_WIDTH + 3, 30, False),
                             (BANNER_WIDTH + 4, 30, True), (140, 36, True), (80, 24, False),
                             (*size, wide)):
            await pilot.resize_terminal(w, h)
            await pilot.pause()
            layout(banner)

        if wide:
            wordmark = app.screen.query_one("#wordmark")
            assert wordmark.styles.color == Color.parse("#6495ed")
            for theme in ("textual-light", "ansi-dark", "textual-dark"):
                app.theme = theme
                await pilot.pause()
                layout(True)
                assert (wordmark.styles.color == Color.parse("#6495ed")) == (theme == "textual-dark")

        await press("tab")
        focus("backlog")
        assert app.screen.focused.styles.text_style.underline
        assert app.screen.focused.styles.color == Color.parse("#6495ed")
        await press("shift+tab")
        focus("games")
        await go("library")
        see("Library  /  12 games")
        await press("home", "j", "j", "enter")
        see("Cloud Lantern", "Not in Backlog")
        await go("queue")
        see("Added to Backlog: Cloud Lantern.")
        await press("escape")
        focus("games")
        await go("backlog")
        assert app.games[2].backlog
        await press("home", "down", "down", "enter")
        await go("complete")
        see("Completed: Cloud Lantern. Still available in Library.")
        await press("escape")
        await go("library")
        see("Cloud Lantern", "Completed")
        await press("home", "down", "down", "enter", "enter")
        focus("title")
        await press("end", "x", "escape")
        see("Discard these changes?")
        await go("confirm")
        focus("edit")
        assert app.games[2].title == "Cloud Lantern"
        await press("escape", "slash", "z", "z", "z", "enter")
        see("No matches", "Clear filters")
        focus("clear")
        await press("enter")
        focus("games")
        await go("installed")
        see("Installed  /  2 games")
        await press("escape")

        await go("actions")
        focus("menu")
        await press("j", "enter")
        see("PHP 120.00")
        await press("escape")
        focus("menu")
        await press("escape")
        focus("actions")
        await press("f6")
        focus("paste")
        await go("preview")
        see("Paste at least one")
        await go("fixture")
        see("sample-purchases.txt", "1 ready", "1 need match", "1 already imported")
        await go("next")
        focus("purchase-rows")
        assert app.screen.focused.highlighted == 1
        await press("enter")
        focus("row")
        await press("home", "c")
        await go("save")
        see("1 need match")  # Changed draft is still ambiguous.
        await press("enter", "home", "delete")
        await go("unlinked")
        see("2 ready", "1 already imported")
        await press("escape")
        focus("actions")
        assert len(app.purchases) == 1
        await press("ctrl+t")
        see("PHP 120.00")
        await press("escape", "ctrl+r")
        see("No backup yet")
        await press("enter", "ctrl+b")
        focus("back")
        await go("confirm")
        see("Backup created")
        await press("enter", "f6")
        app.screen.query_one("#paste").load_text("Cloud Lantern - bad")
        await go("preview")
        see("Fix format")
        await press("enter")
        row = app.screen.query_one("#row")
        await press("end", "backspace", "backspace", "backspace", "1", "2")
        assert row.value == "Cloud Lantern - 12"
        await go("save")
        see("1 ready")
        await go("import")
        see("Confirm purchase import?")
        assert len(app.purchases) == 1
        await press("escape")
        focus("import")
        await go("import")
        await go("confirm")
        assert app.purchases[-1] == ("Cloud Lantern", Decimal("12"))
        await press("ctrl+t")
        see("PHP 132.00")
        await press("enter", "ctrl+r")
        await go("confirm")
        see("Backup restored")
        assert len(app.purchases) == 1
        await press("enter", "f7")
        await go("fail")
        see("Sync failed", "Nothing changed")
        await press("enter", "f7", "enter")
        see("Observed Comet Workshop")
        await press("enter", "f8")
        await go("fail")
        see("Drive unavailable")
        await press("enter", "f8", "enter")
        see("Confirmed 1 installed")
        await press("enter")
        await go("installed")
        see("Cloud Lantern", "Installed  /  3 games")

        await go("filter")
        see("Filter by status", "All  (current)")
        focus("choices")
        await press("end", "enter")
        see("[Installed]", "Status: Completed", "Installed  /  1 games", "Cloud Lantern",
            "Status filter: Completed.")
        focus("games")
        await press("tab")
        focus("backlog")
        assert app.screen.focused.styles.text_style.underline
        assert not app.screen.query_one("#installed").styles.text_style.underline
        await press("enter")
        see("[Backlog]", "Status: Completed", "Backlog  /  0 games", "No matches", "Clear filters")
        focus("clear")
        await press("enter")
        see("Filters cleared.", "Backlog  /  8 games")
        focus("games")

        await go("add")
        focus("title")
        await press("escape")
        focus("add")
        await press("enter")
        await go("save")
        see("Title is required.")
        focus("title")
        await press(*"cloud lantern")
        await go("save")
        see("That title is already in Library.")
        focus("title")
        title = "fictional moon orchard with a name long enough to exercise column resizing"
        await press("ctrl+shift+a", *title)
        await go("save")
        see("[Library]", "to Library.", "Library  /  14 games")
        focus("games")
        added = app.screen.focused.highlighted_option.id
        assert app.games[int(added)].title == title

        for w, h in ((80, 24), (140, 36), size):
            await pilot.resize_terminal(w, h)
            await pilot.pause()
            focus("games")
            assert app.screen.focused.highlighted_option.id == added
            result = next(row for row in frame() if "fictional moon orchard" in row and "Unplayed" in row)
            assert (title in result) == (w >= 140), result
            assert ("…" in result) == (w == 80), result
            assert "Unknown" in result

        await go("sort")
        see("Sort games", "Title A–Z  (current)")
        await press("down", "enter")
        see("Sorted by title z–a.", "Sort: Title Z–A")
        focus("games")
        assert app.screen.focused.highlighted_option.id == added
        await press("home")
        assert app.games[int(app.screen.focused.highlighted_option.id)].title == "Winter Static"
        await go("sort")
        await press("escape")
        focus("sort")
        see("Sort: Title Z–A")
    print(f"PASS {size[0]}x{size[1]}: rendered layout/resize and keyboard journeys")


async def main():
    for size in ((80, 24), (140, 36)):
        await smoke(size)


if __name__ == "__main__":
    asyncio.run(main())
