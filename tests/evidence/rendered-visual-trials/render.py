#!/usr/bin/env python3
"""Build both seeded author figures and their minimal corrections at native size."""
import csv, math, os, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
os.environ.setdefault("MPLCONFIGDIR",str(Path(tempfile.gettempdir())/"scicomm-vis-mpl"))
os.environ["SOURCE_DATE_EPOCH"]="946684800"
os.environ.setdefault("XDG_CACHE_HOME",str(Path(tempfile.gettempdir())/"scicomm-vis-cache"))
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
import pymupdf

mpl.rcParams.update({"font.family":"DejaVu Sans","font.size":7.2,"svg.fonttype":"none",
    "svg.hashsalt":"scicomm-visual-proof-01","pdf.fonttype":42,"axes.linewidth":.6,
    "axes.labelsize":7.5,"xtick.labelsize":6.8,"ytick.labelsize":6.8,
    "xtick.major.width":.55,"ytick.major.width":.55,"xtick.major.size":2.3,"ytick.major.size":2.3,
    "axes.spines.right":False,"axes.spines.top":False,"axes.edgecolor":"#333333",
    "xtick.color":"#242424","ytick.color":"#242424","axes.labelcolor":"#242424",
    "text.color":"#242424","lines.solid_capstyle":"butt","path.simplify":False})

def read(name):
    with (ROOT/"source"/name).open() as f: return list(csv.DictReader(f))

def add_line(ax,x,y,gid,**kw):
    line,=ax.plot(x,y,**kw);line.set_gid(gid);return line

def export(fig,stem):
    out=ROOT/"artifacts";out.mkdir(exist_ok=True)
    for ext in ("pdf","svg"): fig.savefig(out/f"{stem}.{ext}",facecolor="white")
    plt.close(fig)
    with pymupdf.open(out/f"{stem}.pdf") as doc:
        for dpi in (96,300):
            doc[0].get_pixmap(dpi=dpi,alpha=False).save(out/f"{stem}-{dpi}.png")

def counts(revised):
    fig=plt.figure(figsize=(85/25.4,61/25.4))
    ax=fig.add_axes([.146,.265,.824,.565])
    ax.patch.set_gid("plot-box")
    styles={"Inlet":("#424242","o","-"),"Outlet":("#286080","s","-"),"Side port":("#787878","^","--")}
    data=read("filter-counts.csv")
    for name,(col,marker,style) in styles.items():
        rows=[r for r in data if r["series"]==name];xs=[int(r["visit_h"]) for r in rows]
        ys=[float(r["particles_per_field"] or "nan") for r in rows]
        if not revised:
            # Seeded before defect: remove missing rows prematurely; the renderer bridges them.
            valid=[(x,y) for x,y in zip(xs,ys) if math.isfinite(y)];xs,ys=zip(*valid)
        add_line(ax,xs,ys,"trace-"+name.replace(" ","-"),color=col,ls=style,marker=marker,
                 ms=3.4,mew=.75,mfc="white",lw=1,label=name)
    ax.set(xlim=(-.55,16.55),ylim=(-1,15),xticks=[0,2,5,8,12,16],
           yticks=[0,4,8,12],xlabel="Scheduled visit (h)",ylabel="Particles per field")
    ax.tick_params(pad=2)
    ax.legend(loc="lower center",bbox_to_anchor=(.5,1.02),ncol=3,borderaxespad=0,
              handlelength=1.55,handletextpad=.4,columnspacing=1.1,frameon=False,fontsize=6.8)
    fig.text(.146,.031,"Lines join adjacent scheduled visits.",fontsize=6.7,color="#444444")
    export(fig,"filter-"+("after" if revised else "before"))

def ratios(revised):
    fig=plt.figure(figsize=(85/25.4,48/25.4))
    ax=fig.add_axes([.195,.35,.625,.56]);ax.patch.set_gid("plot-box")
    ax.set_xscale("log",base=2); ax.set_xlim(.5,4); ax.set_ylim(-.6,2.6)
    ax.set_xticks([.5,1,2,4],labels=["0.5","1","2","4"])
    ax.set_yticks([2,1,0],labels=["Run A","Run B","Run C"])
    ax.tick_params(axis="y",length=0,pad=5);ax.tick_params(axis="x",pad=3)
    ax.spines["left"].set_visible(False)
    ax.axvline(1,color="#909090",lw=.65,ls=(0,(2.2,2.5)),zorder=0).set_gid("reference-one")
    d=read("signal-intervals.csv"); color="#373737"
    for i,row in enumerate(d):
        run=row["run"].replace(" ","-");est,lo,hi=map(float,(row["estimate"],row["low95"],row["high95"]))
        y=2-i;edge=min(4.,hi)
        add_line(ax,[lo,edge],[y,y],run+"-interval",color=color,lw=.95)
        add_line(ax,[lo,lo],[y-.115,y+.115],run+"-low-cap",color=color,lw=.85)
        if not revised or hi<=4.:
            # Seeded before defect: clamping and capping can impersonate a measured endpoint.
            add_line(ax,[edge,edge],[y-.115,y+.115],run+"-high-cap",color=color,lw=.85,clip_on=False)
        else:
            add_line(ax,[edge],[y],run+"-offscale",marker=5,ms=4.2,mew=.95,color=color,
                     linestyle="none",fillstyle="none",clip_on=False)
            note=ax.annotate(f"{hi:g}",(edge,y),xytext=(8,0),textcoords="offset points",
                        va="center",ha="left",fontsize=7.2,annotation_clip=False)
            note.set_gid(run+"-true-bound")
        add_line(ax,[est],[y],run+"-estimate",marker="s",ms=3.5,linestyle="none",color=color)
    ax.set_xlabel("Signal ratio (condition / reference)",labelpad=4)
    fig.text(.195,.045,"Squares: estimates; bars: 95% intervals.",fontsize=6.7,color="#444444")
    export(fig,"ratio-"+("after" if revised else "before"))

if __name__=="__main__":
    for rev in (False,True): counts(rev);ratios(rev)
