"""Toolbar pictograms on a common 24-unit drawing grid."""
from PIL import Image, ImageDraw, ImageTk

INK, BLUE, SKY = "#264768", "#2569c9", "#9edfff"
TEAL, GOLD, RED, VIOLET = "#078574", "#ffbb44", "#df493f", "#8053c9"


def glyph(name):
    scale = 5
    image = Image.new("RGBA", (120, 120))
    pen = ImageDraw.Draw(image)

    def coords(values):
        return tuple(round(v*scale) for v in values)

    def line(color, *xy, width=2):
        pen.line(coords(xy), color, round(width*scale), joint="curve")

    def shape(color, *xy):
        pen.polygon(coords(xy), color)

    def box(color, *xy):
        pen.rounded_rectangle(coords(xy), scale*1.5, color)

    def dot(color, x, y, r=2):
        pen.ellipse(coords((x-r, y-r, x+r, y+r)), color)

    def plus():
        dot(TEAL, 16.5, 16.5, 6)
        line("white", 13, 16.5, 20, 16.5)
        line("white", 16.5, 13, 16.5, 20)

    if name == "new":
        shape(BLUE, 4,2, 13,2, 19,8, 19,22, 4,22)
        shape(SKY, 13,2, 13,8, 19,8)
        plus()
    elif name == "open":
        box("#bf691f", 2,4, 10,12)
        box("#e69420", 2,7, 21,20)
        box("white", 4,9, 19,16)
        shape(GOLD, 2,20, 5,11, 23,11, 20,20)
    elif name == "save":
        shape(BLUE, 3,3, 17,3, 21,7, 21,21, 3,21)
        box(SKY, 7,3, 16,9)
        line(INK, 13,4, 13,8)
        box("white", 6,12, 18,21)
        line(TEAL, 8,16, 16,16)
    elif name in ("previous_model", "next_model"):
        dot(BLUE, 12, 12, 10)
        d = 1 if name == "next_model" else -1
        line("white", 12-3*d,6, 12+3*d,12, 12-3*d,18, width=3)
    elif name in ("batch", "create_product", "mosaic"):
        if name == "batch":
            box(VIOLET, 7,2, 22,17)
            box(SKY, 4,5, 19,20)
            box(BLUE, 1,8, 16,23)
            line("white", 4,13, 13,13)
            line("white", 4,18, 13,18)
        else:
            for (x,y), c in zip(((2,2),(13,2),(2,13),(13,13)), (BLUE,TEAL,GOLD,VIOLET)):
                box(c, x,y,x+9,y+9)
            if name == "create_product":
                dot("white",16.5,16.5,7)
                plus()
    elif name in ("import_model", "export"):
        line(BLUE, 3,12, 3,20, 21,20, 21,12, width=3)
        y, d = (15,-1) if name=="import_model" else (3,1)
        c = TEAL if d<0 else VIOLET
        line(c,12,y+12*d,12,y,width=3)
        line(c,6,y+6*d,12,y,18,y+6*d,width=3)
    elif name == "combine_products":
        box(BLUE, 2,3, 15,16)
        box(TEAL, 9,8, 22,21)
        box(GOLD, 9,8, 15,16)
    elif name == "ruler":
        shape(GOLD, 1,16, 16,1, 23,8, 8,23)
        for i in range(5):
            x,y = 4+i*2.5,13-i*2.5
            n = 4 if i%2==0 else 2
            line(INK,x,y,x+n,y+n,width=1.4)
    elif name == "extract_profiles":
        shape(SKY, 2,20, 2,14, 8,6, 14,13, 21,5, 21,20)
        line(BLUE, 2,14, 8,6, 14,13, 21,5)
        dot(RED,12,11,2.5)
    elif name == "digitize":
        pen.ellipse(coords((4,4,20,20)), outline=BLUE, width=2*scale)
        for a,b in ((1,8),(16,23)):
            line(INK, a,12, b,12)
            line(INK, 12,a, 12,b)
        dot(RED,12,12,2.2)
    elif name == "grid_math":
        box(VIOLET, 3,1, 21,23)
        box("white", 6,4, 18,9)
        for x in (7,12,17):
            for y in (13,18):
                dot(GOLD if x==17 else "white",x,y,1.6)
    elif name == "stage_curve":
        line(INK, 3,2, 3,21, 22,21)
        line(TEAL, 6,17, 11,15, 16,10, 20,3, width=2.6)
        dot(RED,16,10,2.5)
    elif name == "calculate_volume":
        shape(SKY, 2,7, 12,2, 22,7, 12,12)
        shape(BLUE, 2,7, 12,12, 12,23, 2,17)
        shape(TEAL, 12,12, 22,7, 22,17, 12,23)
    elif name == "transform":
        for i,c in ((0,BLUE),(90,TEAL)):
            line(c, 2,12,22,12)
            line(c,6,8,2,12,6,16)
            line(c,18,8,22,12,18,16)
            if not i:
                image = image.transpose(Image.Transpose.ROTATE_90)
                pen = ImageDraw.Draw(image)
    elif name == "assign_nodata":
        box(TEAL, 2,3, 21,21)
        shape("white", 10,7, 23,13, 16,23, 6,16)
        line(RED, 10,7, 22,13, 16,22, 6,16, 10,7)
    else:
        raise ValueError(f"Unknown toolbar icon: {name}")
    return image.resize((22,22), Image.Resampling.LANCZOS)


def toolbar_images(master, name):
    normal = glyph(name)
    selected = normal.copy()
    ImageDraw.Draw(selected).line((1,21,20,21), fill=BLUE, width=2)
    disabled = Image.new("RGBA", normal.size, "#9ca5af")
    disabled.putalpha(normal.getchannel("A"))
    return tuple(ImageTk.PhotoImage(img, master=master) for img in (normal, selected, disabled))
