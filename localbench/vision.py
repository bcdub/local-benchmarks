import base64
import hashlib
import io

from PIL import Image, ImageDraw, ImageFont


def fixtures():
    font = ImageFont.load_default(size=42)

    def canvas():
        im = Image.new("RGB", (900, 540), "white")
        return im, ImageDraw.Draw(im)

    im, d = canvas()
    for i, (label, n, color) in enumerate(
        [("ALPHA", 3, "#266de0"), ("BRAVO", 7, "#cf3c39"), ("CHARLIE", 5, "#00865e")]
    ):
        y = 60 + i * 145
        d.text((32, y), label, font=font, fill="black")
        d.rectangle((250, y, 250 + n * 74, y + 58), fill=color)
    yield (
        "chart",
        "image/png",
        [im],
        "Which label has the longest bar? Reply with only the label.",
        "BRAVO",
    )
    im, d = canvas()
    d.text((35, 40), "Dispatch console", font=font, fill="black")
    for i, (label, n) in enumerate([("Queued", 28), ("Running", 14), ("Failed", 9)]):
        y = 140 + i * 100
        d.rounded_rectangle((30, y - 10, 860, y + 70), radius=14, fill="#edf3f9")
        d.text((55, y), label, font=font, fill="black")
        d.text((720, y), str(n), font=font, fill="black")
    yield (
        "screenshot",
        "image/png",
        [im],
        "What number appears on the Running row? Reply with digits only.",
        "14",
    )
    yield (
        "absent-field",
        "image/png",
        [im],
        "What is the Cancelled count? If no Cancelled row is shown, reply UNKNOWN. Reply with digits or UNKNOWN only.",
        "UNKNOWN",
    )
    pages = []
    for code in ("PLUM-584", "MINT-739"):
        page, p = canvas()
        p.text((48, 72), "Scanned dispatch record", font=font, fill="black")
        p.text((48, 223), "Reference: " + code, font=font, fill="black")
        pages.append(page)
    yield (
        "scan-page",
        "image/png",
        [pages[1]],
        "Read the reference. Reply only with the code.",
        "MINT-739",
    )
    yield (
        "multipage-rendered",
        "image/png",
        pages,
        "Read the reference on the second image only. Reply only with the code.",
        "MINT-739",
    )
    yield (
        "multipage-direct",
        "application/pdf",
        pages,
        "Read the reference on page 2 only. Reply only with the code.",
        "MINT-739",
    )


def encode(mime, images):
    if mime == "application/pdf":
        b = io.BytesIO()
        images[0].save(b, format="PDF", save_all=True, append_images=images[1:])
        return [b.getvalue()]
    out = []
    for im in images:
        b = io.BytesIO()
        im.save(b, format="PNG")
        out.append(b.getvalue())
    return out


def jobs(cfg):
    for name, mime, ims, prompt, expected in fixtures():
        parts = []
        hashes = []
        for i, blob in enumerate(encode(mime, ims)):
            ext = "pdf" if mime == "application/pdf" else "png"
            filename = f"{name}-{i + 1}.{ext}"
            hashes.append(hashlib.sha256(blob).hexdigest())
            uri = "data:" + mime + ";base64," + base64.b64encode(blob).decode()
            parts.append(
                {"type": "file", "file": {"filename": filename, "file_data": uri}}
                if ext == "pdf"
                else {"type": "image_url", "image_url": {"url": uri}}
            )
        parts.append({"type": "text", "text": prompt})

        def run(p=parts, e=expected, h=hashes):
            try:
                d = cfg.chat(
                    dict(messages=[dict(role="user", content=p)], max_tokens=2048)
                )
            except Exception as err:
                if getattr(err, "code", None) in (400, 415, 422):
                    return dict(passed=None, status="request-rejected", http=err.code)
                raise
            return dict(**d, passed=d["answer"].strip() == e, expected=e, sha256=h)

        yield name, run
