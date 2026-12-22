import shutil
from pathlib import Path

from documenteer.conf.guide import *

# The superpowers plans and specs are working notes, not part of the site.
exclude_patterns = [
    *globals().get("exclude_patterns", []),
    "superpowers/**",
    "history/**",
]

# The GENIE guide's pages link to each other's sections by their heading
# anchors, as (index.md#source-spelling).
myst_heading_anchors = 3

# Adam Thornton's history of the machine, copied as published (history/).
html_extra_path = [*globals().get("html_extra_path", []), "history"]
# Copied in as-is, so linkcheck cannot see it as a document.
linkcheck_ignore = [*globals().get("linkcheck_ignore", []), r"r1rpt/"]

# The paper's two full-size photos are kept once, with the web panel, and
# copied next to the paper when the site is built.
R1RPT_SHARED_PHOTOS = ("cyprus.jpg", "r1folksg.jpg")
_PANEL_STATIC = Path(__file__).parent.parent / "src/r1_emulator/panel/static"


def _copy_shared_photos(app, exception):
    # linkcheck and other builders have no r1rpt output to copy into.
    if exception is not None or app.builder.format != "html":
        return
    paper = Path(app.outdir) / "r1rpt"
    paper.mkdir(parents=True, exist_ok=True)
    for name in R1RPT_SHARED_PHOTOS:
        shutil.copy2(_PANEL_STATIC / name, paper / name)


# documenteer.conf.guide defines no setup() to chain to.
def setup(app):
    app.connect("build-finished", _copy_shared_photos)

# This is not a Rubin Observatory project: replace documenteer's Rubin logo,
# favicon, colours, "Rubin docs" link and lsst.io analytics.
html_theme_options["logo"] = {
    "image_light": "rice-logo-light.png",
    "image_dark": "rice-logo-dark.png",
    "text": project,
    "alt_text": f"{project} home",
}
html_theme_options["external_links"] = []
html_theme_options.pop("analytics", None)
html_static_path = [
    p for p in html_static_path if "rubin-titlebar" not in p
    and "favicon" not in p
]
html_static_path.append("_static")
html_css_files.append("rice.css")
favicons = [{"href": "rice-logo-light.png", "rel": "icon", "type": "image/png"}]
