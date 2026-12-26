"""x4u_ata: ATA's letterhead on ATA's company, from the git-ignored private/branding/:
  ata-letterhead.png   the paper at 300 dpi: pdftoppm -r 300 -png "<the letterhead>.pdf" ata-letterhead
  ata-logo.png         the logo on a transparent background
  ata-letterhead.json  {"name", "tagline", "name_ar", "tagline_ar", "phone", "email", "website", "street", "city"}
The top of the page, the brands and the watermark are cut from the paper. The empty "TRN :" of the paper is
taken out: the documents write the company's Tax ID there. The details of the company are filled only where
they are empty.

    docker compose run --rm -T -v "$PWD/private/branding:/tmp/x4u_branding:ro" web \
        odoo shell -d <database> --no-http < scripts/set_ata_letterhead.py
"""
import base64
import io
import json
import os

from PIL import Image, ImageChops, ImageMath

folder = os.environ.get("X4U_BRANDING") or "/tmp/x4u_branding"


def as_png(image, colors=None):
    out = io.BytesIO()
    if colors:
        image = image.quantize(colors, method=Image.Quantize.MEDIANCUT)
        # The paper stays pure white: a palette's near-white shows as a grey box on the page.
        palette = image.getpalette()
        for i in range(0, len(palette), 3):
            if min(palette[i : i + 3]) > 247:
                palette[i : i + 3] = [255, 255, 255]
        image.putpalette(palette)
    image.save(out, "PNG", optimize=True)
    return base64.b64encode(out.getvalue())


paper = Image.open(os.path.join(folder, "ata-letterhead.png")).convert("RGB")
if paper.size != (2482, 3510):
    raise SystemExit("ata-letterhead.png is not the A4 paper at 300 dpi: %s" % (paper.size,))

top = paper.crop((0, 20, 2482, 394))
top.paste((255, 255, 255), (470, 295, 580, 335))  # "TRN :" with nothing after it
brands = paper.crop((0, 3213, 2482, 3482))

# The watermark: white becomes transparent, the ink keeps its colour.
mark = paper.crop((330, 1440, 2160, 2100)).resize((915, 330), Image.LANCZOS)
r, g, b = mark.split()
alpha = ImageChops.invert(ImageChops.darker(ImageChops.darker(r, g), b))
ink = [ImageMath.eval("convert(255 - (255 - c) * 255 / max(a, 1), 'L')", c=c, a=alpha) for c in (r, g, b)]
mark = Image.merge("RGBA", (*ink, alpha))

texts = json.load(open(os.path.join(folder, "ata-letterhead.json"), encoding="utf-8"))
company = env.company
if "ATA" not in company.name:
    raise SystemExit("not ATA's database: %s" % company.name)
company.write(
    {
        "x4u_lh_header": as_png(top, 255),
        "x4u_lh_brands": as_png(brands, 255),
        "x4u_lh_watermark": as_png(mark),
        "x4u_lh_logo": base64.b64encode(open(os.path.join(folder, "ata-logo.png"), "rb").read()),
        "x4u_lh_name": texts["name"],
        "x4u_lh_tagline": texts["tagline"],
        "x4u_lh_name_ar": texts["name_ar"],
        "x4u_lh_tagline_ar": texts["tagline_ar"],
        "external_report_layout_id": env.ref("x4u_reports.report_layout_x4u").view_id.id,
        "paperformat_id": env.ref("x4u_ata.paperformat_letterhead").id,
        **{name: texts[name] for name in ("phone", "email", "website", "street", "city") if texts.get(name) and not company[name]},
    }
)
env.cr.commit()
env.registry.signal_changes()
print("LETTERHEAD set on", company.name)
