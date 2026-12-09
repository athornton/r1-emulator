from documenteer.conf.guide import *

# The superpowers plans and specs are working notes, not part of the site.
exclude_patterns = [
    *globals().get("exclude_patterns", []),
    "superpowers/**",
    "history/**",
]

# Adam Thornton's history of the machine, copied as published (history/).
html_extra_path = [*globals().get("html_extra_path", []), "history"]
# Copied in as-is, so linkcheck cannot see it as a document.
linkcheck_ignore = [*globals().get("linkcheck_ignore", []), r"r1rpt/"]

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
