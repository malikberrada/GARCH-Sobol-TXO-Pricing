"""Editable vector comparison, using only the numerical tables of this run."""
import math
from xml.etree.ElementTree import Element, SubElement, ElementTree


def draw(path, fixed, times):
    blue,orange,ink,grey="#125678","#9F4B13","#152E3E","#445C6B"
    def points(rows,b):
        return {r["steps"]:r for r in rows if r["reference"]=="primary" and r["budget"]==b}
    panels=[(points(fixed,16384),blue,"16 384 trajectoires")]
    if times:
        ms=times[0]["budget"]
        panels.append((points(times,ms),orange,f"{ms} ms par méthode"))
    all_rows=[v for panel,_,_ in panels for v in panel.values()]
    lower=min(-20,20*math.floor(min(r["lo_pct"] for r in all_rows)/20))
    upper=max(20,20*math.ceil(max(r["hi_pct"] for r in all_rows)/20))
    step=20*max(1,math.ceil((upper-lower)/180))
    def x(n):
        return round(178+(n-lower)*626/(upper-lower),2)
    root=Element("svg",xmlns="http://www.w3.org/2000/svg",viewBox="0 0 1100 685",
                 width="1100",height="685",role="img")
    SubElement(root,"title").text="Réduction de l’erreur numérique selon l’échéance"
    SubElement(root,"desc").text="Gains de RMSE de la version 0.7 par rapport à la 0.6 et intervalles à 95 %."
    def tag(kind,**attrs):
        return SubElement(root,kind,{k.replace("_","-"):str(v) for k,v in attrs.items()})
    def label(xx,y,s,size=17,color=ink,bold=False,align="start"):
        t=tag("text",x=xx,y=y,fill=color,font_size=size,font_weight=700 if bold else 400,
              text_anchor=align,font_family="Arial, Helvetica, sans-serif")
        t.text=s
    def line(a,b,c,d,color,w=1):
        tag("line",x1=a,y1=b,x2=c,y2=d,stroke=color,stroke_width=w)
    def marker(xx,y,color,i):
        if i:
            tag("rect",x=xx-5,y=y-5,width=10,height=10,fill=color)
        else:
            tag("circle",cx=xx,cy=y,r=5.7,fill=color)
    tag("rect",x=0,y=0,width=1100,height=685,fill="white")
    label(29,41,"Réduction de la RMSE numérique par échéance",28,ink,True)
    label(30,72,"Better-GARCH 0.7 comparé à la 0.6 sur les nouveaux scénarios. Un gain positif favorise la 0.7.",17,grey)
    for i,(_,col,title) in enumerate(panels):
        marker(38+247*i,108,col,i)
        label(54+247*i,114,title,17,col,True)
    label(1070,114,"Intervalles conditionnels à 95 %",16,grey,False,"end")
    tag("rect",x=18,y=151,width=1065,height=68,fill="#EBF4F5")
    for n in range(math.ceil(lower/step)*step,upper+1,step):
        line(x(n),149,x(n),579,"#567180" if n==0 else "#D6E0E6",1.8 if n==0 else 1)
        label(x(n),603,str(n).replace("-","−")+" %",14,grey,False,"middle")
    used=["core","2","3","4","5","8"]
    for j,s in enumerate(used):
        y=185+j*70
        name={"core":"2 à 5 séances","8":"8 séances*"}.get(s,s+" séances")
        label(30,y+6,name,18,ink,s=="core")
        if s=="8":
            line(22,y-37,1080,y-37,"#92A3AF")
        for i,(panel,col,_) in enumerate(panels):
            v=panel[s]
            yy=y+(-12 if i==0 else 12) if len(panels)>1 else y
            a,b=x(v["lo_pct"]),x(v["hi_pct"])
            line(a,yy,b,yy,col,2.2)
            for xx in (a,b):
                line(xx,yy-5,xx,yy+5,col,1.7)
            marker(x(v["gain_pct"]),yy,col,i)
            def fmt(k):
                return f"{v[k]:+.1f}".replace(".",",").replace("-","−")
            label(906,yy+6,fmt("gain_pct")+" %",16,col,True,"end")
            label(1074,yy+6,f"[{fmt('lo_pct')} à {fmt('hi_pct')}]".replace("-","−"),15,grey,False,"end")
    label(30,641,"* L’échéance de huit séances est évaluée séparément. L’agrégat principal couvre 96 prix à deux, trois, quatre et cinq séances.",15,grey)
    label(30,664,"Bootstrap apparié sur les brouillages ou les tours de mesure. La référence numérique et les scénarios restent fixes.",15,grey)
    ElementTree(root).write(path,encoding="utf-8",xml_declaration=True)
