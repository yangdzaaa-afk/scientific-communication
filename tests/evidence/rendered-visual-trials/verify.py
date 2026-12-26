#!/usr/bin/env python3
"""Audit exported SVG geometry against CSV and diff actual PDF-rendered pixels at two sizes."""
import csv,json,math,re,sys,xml.etree.ElementTree as ET
from pathlib import Path
import matplotlib, numpy as np, PIL, pymupdf
from PIL import Image
ROOT=Path(__file__).resolve().parent; ART=ROOT/"artifacts"
N={"s":"http://www.w3.org/2000/svg"}
def sel(node,path):return node.find(path,N)
def sels(node,path):return node.findall(path,N)
def gid(node,key): return node.find(f".//*[@id='{key}']")
def close(a,b,tol=2e-4): np.testing.assert_allclose(a,b,rtol=0,atol=tol)
def source(file):
    with (ROOT/"source"/file).open() as f:return list(csv.DictReader(f))
def svg(stem):return ET.parse(ART/(stem+".svg")).getroot()
def paths(node):
    path=sel(node,"s:path")
    return [(c,float(x),float(y)) for c,x,y in re.findall(r"([ML])\s+(-?[\d.]+)\s+(-?[\d.]+)",path.attrib["d"])]
def uses(node):return [(float(u.attrib["x"]),float(u.attrib["y"])) for u in sels(node,".//s:use")]
def ticks(root,kind):
    out={}
    for group in [g for g in root.iter() if g.attrib.get("id","").startswith(kind+"tick_")]:
        t=sel(group,".//s:text"); key=t.text;u=uses(group)
        out[key]=u[0][0 if kind=="x" else 1] if u else float(t.attrib[kind])
    return out
def numeric_ticks(root,kind,scale="linear"):
    data=ticks(root,kind);vals=sorted(float(x) for x in data)
    pos=np.array([data[f"{v:g}"] for v in vals]);tv=np.log2(vals) if scale=="log2" else np.array(vals)
    slope,intercept=np.polyfit(tv,pos,1);close(slope*tv+intercept,pos)
    return lambda value:slope*(math.log2(value) if scale=="log2" else value)+intercept
def read_pdf(stem,w,h):
    with pymupdf.open(ART/(stem+".pdf")) as doc:
        assert len(doc)==1
        close([doc[0].rect.width*25.4/72,doc[0].rect.height*25.4/72],[w,h],.00002)
        return doc[0].get_text().splitlines()
def pixdiff(stem,dpi):
    a,b=[np.asarray(Image.open(ART/f"{stem}-{v}-{dpi}.png").convert("RGB")) for v in ("before","after")]
    assert a.shape==b.shape
    y,x=np.where(np.any(a!=b,axis=2));assert len(y)
    return (x+.5)*72/dpi,(y+.5)*72/dpi,{
        "raster_pixels":[a.shape[1],a.shape[0]],"changed_pixels":int(len(y)),
        "bbox_px_exclusive_max":[int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)]}
def main():
    frep={};rrep={}
    rows=source("filter-counts.csv"); expected_count=sum(r["particles_per_field"]!="" for r in rows)
    for phase in ["before","after"]:
        stem="filter-"+phase;root=svg(stem); x=numeric_ticks(root,"x");y=numeric_ticks(root,"y")
        assert list(ticks(root,"x"))==["0","2","5","8","12","16"]
        n=0
        for series in dict.fromkeys(q["series"] for q in rows):
            subset=[r for r in rows if r["series"]==series]
            group=gid(root,"trace-"+series.replace(" ","-"));assert group is not None
            expected=[];codes=[];move=True
            for r in subset:
                if r["particles_per_field"]=="":
                    if phase=="after":move=True
                else:
                    expected.append([x(int(r["visit_h"])),y(int(r["particles_per_field"]))])
                    codes.append("M" if move else "L");move=False
            marks=uses(group);close(marks,expected);n+=len(marks)
            segs=paths(group);assert [s[0] for s in segs]==codes
            close([s[1:] for s in segs],expected)
            if series=="Outlet":
                frep[phase]={"markers_match_source":len(marks),"path_subpaths":codes.count("M"),"marker_5h":False,"marker_8h":0}
        assert n==expected_count==17
        frep[phase]["all_series_markers"]=n
        assert "Lines join adjacent scheduled visits." in read_pdf(stem,85,61)
    for dpi in (96,300):
        px,py,info=pixdiff("filter",dpi);a=np.array([x(2),y(8)]);b=np.array([x(8),y(0)])
        P=np.column_stack([px,py]);v=b-a;u=np.clip(((P-a)@v)/(v@v),0,1)
        dist=np.sqrt(np.sum((P-a-u[:,None]*v)**2,axis=1))
        # One 1-pt stroke plus PDF antialiasing; fails for a changed label or other curve.
        hull=.5+math.sqrt(2)*72/dpi
        assert np.all(dist<hull)
        info.update(max_changed_pixel_distance_from_removed_segment_pt=round(float(dist.max()),4),
                    outside_stroke_plus_antialias_bound=0)
        frep[str(dpi)+"dpi"]=info
    srows=source("signal-intervals.csv")
    for phase in ["before","after"]:
        stem="ratio-"+phase;root=svg(stem);x=numeric_ticks(root,"x","log2");labels=ticks(root,"y")
        assert list(ticks(root,"x"))==["0.5","1","2","4"]
        unity=paths(gid(root,"reference-one"));close([p[1] for p in unity],[x(1),x(1)])
        estimates={};bounds={};dys=[];cy=None
        for r in srows:
            key=r["run"].replace(" ","-");lo=float(r["low95"]);hi=float(r["high95"]);est=float(r["estimate"])
            (mx,my),=uses(gid(root,key+"-estimate"));close(mx,x(est))
            dys.append(labels[r["run"]]-my);p=paths(gid(root,key+"-interval"))
            close([z[1:] for z in p],[[x(lo),my],[x(min(hi,4)),my]])
            def checkcap(name,val):
                cap=paths(gid(root,key+name));close([z[1] for z in cap],[x(val),x(val)])
                close(np.mean([z[2] for z in cap]),my);assert abs(cap[0][2]-cap[1][2])>2
            checkcap("-low-cap",lo)
            estimates[r["run"]]=est
            if hi<=4 or phase=="before":
                checkcap("-high-cap",min(hi,4));bounds[r["run"]]=f"cap at {min(hi,4):g}"
                assert gid(root,key+"-offscale") is None
            else:
                off=gid(root,key+"-offscale");use=sel(off,".//s:use"); m=gid(root,use.attrib["{http://www.w3.org/1999/xlink}href"][1:])
                # Check the referenced actual marker shape is an open rightward chevron, not another cap.
                cmds=[(c,float(a),float(b)) for c,a,b in re.findall(r"([ML])\s+(-?[\d.]+)\s+(-?[\d.]+)",m.attrib["d"])]
                assert [p[0] for p in cmds]==["M","L","L"] and cmds[1][1]>max(cmds[0][1],cmds[2][1]) and cmds[0][2]*cmds[2][2]<0
                close(uses(off),[[x(4),my]]);assert gid(root,key+"-high-cap") is None
                t=sel(gid(root,key+"-true-bound"),".//s:text")
                assert float(t.text)==hi and float(t.attrib["x"])>x(4)
                assert abs(float(t.attrib["y"])-my)<4
                bounds[r["run"]]=f"offscale at 4, labeled {hi:g}";cy=my
        assert len(dys)==3 and max(dys)-min(dys)<.01 and all(0<z<4 for z in dys)
        texts=read_pdf(stem,85,48)
        assert "Squares: estimates; bars: 95% intervals." in texts and ("7.5" in texts)==(phase=="after")
        rrep[phase]={"estimates_match_source":estimates,"visible_upper_bounds":bounds}
    for dpi in (96,300):
        px,py,info=pixdiff("ratio",dpi)
        # A narrow, row-specific box around B's upper mark and label. All other rendered pixels identical.
        assert np.all((px>x(4)-5)&(px<x(4)+22)&(abs(py-cy)<5))
        info.update(outside_B_upper_mark_and_label=0);rrep[str(dpi)+"dpi"]=info
    print(json.dumps({"study":"synthetic, seeded author figures; engineering checks, not human data",
        "versions":{"matplotlib":matplotlib.__version__,"pymupdf":pymupdf.VersionBind,"pillow":PIL.__version__,"numpy":np.__version__},
        "filter_counts":frep,"signal_ratios":rrep},indent=2))
if __name__=="__main__": main()
