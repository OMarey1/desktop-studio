"""Render original vector candidates with the system SVG loader."""
from pathlib import Path
import gi
gi.require_version("GdkPixbuf","2.0")
from gi.repository import GdkPixbuf
out = Path(__file__).parent
def svg(w,h,body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{body}</svg>'
def rect(x,y,w,h,r,c):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c}"/>'
def label(x,y,t,n=16,c="#ebeefe"):
    return f'<text x="{x}" y="{y}" font-family="DejaVu Sans" font-size="{n}" font-weight="bold" fill="{c}">{t}</text>'
def gradient(name,a,b):
    return f'<linearGradient id="{name}" x2="0.35" y2="1"><stop stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient>'
def icon(k,mode,n):
    flat=mode in ("symbolic","mono")
    fg="#111626" if mode in ("light","symbolic") else "#ffffff"
    a,b,c=[fg]*3 if flat else (["#1571bc","#733eea","#e23a68"] if mode=="light" else ["#52efff","#a792ff","#ff80bd"])
    body=gradient("tile","#ffffff","#c8ddff") if mode=="light" else gradient("tile","#303757","#090d22")
    body+=gradient("wave",a,b)+gradient("edge",b,c)
    if mode!="symbolic":
        body+=rect(4,5,120,119,29,"#31354b")+rect(4,3,120,118,29,"#171a2a" if flat else "url(#tile)")
    def line(d,color,w):
        return f'<path d="{d}" stroke="{color}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
    if k==0:
        body+=line("M24 43V31Q24 24 31 24H97Q104 24 104 31V43M24 79V90Q24 97 31 97H97Q104 97 104 90V86",fg,6)
        body+=line("M14 63H44L63 37L90 81H34L44 63",fg,6)
        for j,color in enumerate((a,b,c)):
            body+=line(f"M{73+j*5} {52+j*9}L113 {40+j*16}",color,6)
        body+=line("M51 108H77",fg,5)
    elif k==1:
        body+=line("M30 92V28H53C99 28 99 99 53 99H30",a,12)
        body+=line("M98 29H73C47 29 46 61 71 63L83 64C108 66 108 99 82 99H56",b if flat else "url(#edge)",12)
        body+=line("M70 92L78 82",a,10)
    else:
        body+=line("M20 79C43 76 37 30 63 30S76 82 104 74",a if flat else "url(#wave)",14)
        body+=line("M26 94C60 92 52 54 79 54S83 93 108 86",c if flat else "url(#edge)",11)
        body+=line("M92 21V35M85 28H99",fg,4)
    for key in ("tile","wave","edge"):
        body=body.replace(key, key+str(k)+mode+str(n))
    return f'<g transform="scale({n/128})">{body}</g>'
def render(name,w,h,body):
    file=out/(name+".svg")
    file.write_text(svg(w,h,body))
    GdkPixbuf.Pixbuf.new_from_file(str(file)).savev(str(file.with_suffix(".png")),"png",[],[])
names=["Prism Window","Studio Monogram","Aurora"]
sheet=rect(0,0,1260,1120,0,"#101321")+label(40,53,"DESKTOP STUDIO     /     IDENTITY STUDIES",22)
for k,name in enumerate(names):
    x=40+k*407
    sheet+=label(x,112,"0"+str(k+1)+"   "+name,23)
    def sample(mode,n,x,y):
        return f'<g transform="translate({x} {y})">'+icon(k,mode,n)+'</g>'
    sheet+=sample("dark",256,x+52,135)
    for j,mode in enumerate(["light","dark","mono","symbolic"]):
        if j==3: sheet+=rect(x+270,418,76,76,12,"#edefff")
        sheet+=sample(mode,76,x+90*j,418)+label(x+90*j,518,mode,12)
        (out/f"{name.split()[0].lower()}-{mode}.svg").write_text(svg(512,512,icon(k,mode,512)))
    for n,o in zip([16,32,48,128],[0,55,125,215]):
        sheet+=sample("dark",n,x+o,680-n)+label(x+o,705,str(n),12)
    sheet+=rect(x,755,351,83,25,"#373f5e")
    for j,col in enumerate(["#6eaaf8","#eb6f83",None,"#59c395","#efa161"]):
        xx=x+14+66*j
        sheet+=rect(xx,770,56,56,14,col)+label(xx+18,807,"A B C"[j] if j!=1 else "B",24) if col else sample("dark",62,xx-3,765)
    sheet+=rect(x,868,351,218,24,"#202843")
    for j,app in enumerate(["Mail","Files","Music","Notes","Studio","Calendar"]):
        xx=x+27+j%3*110
        yy=882+98*(j//3)
        if j==4:
            sheet+=sample("dark",66,xx,yy)
        else:
            sheet+=rect(xx+3,yy+3,60,60,14,["#3585ed","#2eb4dc","#d93469","#c89328","","#a14ed1"][j])+label(xx+21,yy+44,app[0],28)
        sheet+=label(xx+6,yy+82,app,13)
render("comparison",1260,1120,sheet)
for i in range(3):
    render("scale-"+str(i+1),512,512,icon(i,"dark",512))
body=gradient("sky","#14182f","#261954")+rect(0,0,1200,330,28,"url(#sky)")
for i in range(26):
    body+=f'<path d="M590 {370+i*6} Q 940 {260-i*14} 1260 {50+i*9}" fill="none" stroke="#89aaff" opacity=".44" stroke-width="2"/>'
body+=label(68,83,"GNOME   /   WAYLAND",18,"#a6c8ff")+label(64,172,"Desktop Studio",68)+label(69,236,"Shape your desktop. Keep a way back.",26)
body+=f'<g transform="translate(870 42)">{icon(2,"dark",240)}</g>'
render("hero",1200,330,body)
