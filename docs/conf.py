from documenteer.conf.guide import *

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
