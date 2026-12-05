"""Assemble one self-contained company card PNG from text and locally rendered charts."""
import argparse
import json
from pathlib import Path
import re
import sys
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "company-card-yiso" / "scripts"))
from yiso_typography import mixed_font, draw_mixed


def wrap(text, font, limit):
    line = ""
    for token in re.findall(r"[A-Za-z0-9][A-Za-z0-9.$,%/+’'–-]*|[^\S\n]+|.", text):
        if line and font.getlength(line+token)>limit:
            yield line.rstrip()
            line=""
        if font.getlength(token)>limit:
            for char in token:
                if line and font.getlength(line+char)>limit:
                    yield line
                    line=""
                line+=char
        else:
            line+=token if line else token.lstrip()
    if line.strip():
        yield line.rstrip()


def compose(spec, folder, target):
    title=spec["title"].strip()
    sections=spec["sections"]
    if not title or not sections:
        raise ValueError("A company title and card text are required")
    files=spec["figures"]
    slots=("sellside","sankey","snapshot")
    if set(files)!=set(slots):
        raise ValueError("Provide each figure slot; use null only for unavailable data")
    charts={}
    paths=set()
    for key,filename in files.items():
        if filename is None:
            continue
        p=(folder/filename).resolve(strict=True)
        if p in paths:
            raise ValueError("Each figure must be distinct")
        paths.add(p)
        with Image.open(p) as im:
            if im.format!="PNG": raise ValueError("Expected a PNG chart")
            charts[key]=im.convert("RGB")
    anchors=[i for i,s in enumerate(sections) if s.get("after")=="sellside"]
    if len(anchors)>1 or ("sellside" in charts and len(anchors)!=1):
        raise ValueError("Mark the sell-side forecast section once with after=sellside")
    page=2600
    margin=72
    inner=page-2*margin
    body=mixed_font(45)
    heading=mixed_font(53,True)
    large=mixed_font(68,True)
    flow=[]
    y=margin
    def text(value,face,indent=0):
        nonlocal y
        for para in value.splitlines():
            for s in wrap(para,face,inner-indent):
                flow.append(("text",margin+indent,y,s,face))
                y+=int(face.size*1.55)
    def figure(key):
        nonlocal y
        if key not in charts: return
        im=charts[key]
        width=min(inner,im.width)
        height=max(1,round(im.height*width/im.width))
        flow.append(("image",(page-width)//2,y,im,(width,height)))
        y+=height+30
    text(title,large)
    y+=16
    for section in sections:
        if section.get("heading"): text(section["heading"],heading)
        for para in section.get("paragraphs",[]): text(para,body)
        for item in section.get("bullets",[]): text("• "+item,body,18)
        if section.get("after")=="sellside": figure("sellside")
        y+=24
    figure("sankey")
    figure("snapshot")
    image=Image.new("RGB",(page,y+margin),"white")
    draw=ImageDraw.Draw(image)
    for kind,x,y,value,style in flow:
        if kind=="text":
            draw_mixed(draw,(x,y),value,font=style,fill="black")
        else:
            plot=value if value.size==style else value.resize(style,Image.Resampling.LANCZOS)
            image.paste(plot,(x,y))
    with target.open("xb") as f:
        image.save(f,format="PNG",dpi=(300,300))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    compose(json.loads(args.input.read_text(encoding="utf-8-sig")),args.input.resolve().parent,args.output)
