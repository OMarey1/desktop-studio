"""Original scalable bay print in two palettes."""
import math
import random

def landscape(night):
    sky, haze, sun, far, hills, ocean, shore, bridge = (
        ("#111434","#ad789f","#ffdbbb","#635384","#403d72","#172155","#121833","#dc7865")
        if night else
        ("#5798df","#ffe4be","#fff5d5","#bf9fb5","#8479ab","#477ccc","#24396c","#d75140"))
    rng = random.Random(27)
    out = [f'''<svg width="3840" height="2160" viewBox="0 0 1920 1080" xmlns="http://www.w3.org/2000/svg">
    <defs>
    <linearGradient id="sky" x2="0" y2="1"><stop stop-color="{sky}"/><stop offset="1" stop-color="{haze}"/></linearGradient>
    <linearGradient id="bay" x2=".15" y2="1"><stop stop-color="{haze}"/><stop offset=".45" stop-color="{ocean}"/><stop offset="1" stop-color="{shore}"/></linearGradient>
    <radialGradient id="glow"><stop stop-color="{sun}" stop-opacity=".5"/><stop offset="1" stop-color="{sun}" stop-opacity="0"/></radialGradient></defs>
    <path fill="url(#sky)" d="M0 0H1920V670H0Z"/>
    <circle cx="1160" cy="442" r="412" fill="url(#glow)"/><circle cx="1160" cy="442" r="76" fill="{sun}"/>
    <path fill="{far}" d="M0 393Q180 392 390 518T810 538Q949 468 1180 566T1580 458T1920 428V670H0Z"/>
    <path fill="{hills}" d="M0 436Q175 436 431 552T945 601Q1393 549 1539 514T1920 480V680H0Z"/>
    <path fill="url(#bay)" d="M0 611H1920V1080H0Z"/>''']
    if night:
        for _ in range(132):
            out.append(f'<circle cx="{rng.randrange(1920)}" cy="{rng.randrange(390)}" r="{rng.random()+.3}" fill="white" opacity=".5"/>')
    for i in range(295):
        y = rng.randrange(615,1060)
        x = rng.gauss(1160,50+(y-615)*.6)
        out.append(f'<path stroke="{sun}" opacity="{rng.random()*.36:.2f}" stroke-width="{1+(y-615)/130:.1f}" d="M{x:.1f} {y}h{rng.randrange(4,94)}"/>')
    out.append(f'<path fill="{shore}" d="M0 510Q260 530 570 700L0 757ZM1920 569Q1650 576 1470 644L1920 674Z"/>')
    for a,b,top,end,dip in [(205,630,555,233,104),(630,1430,233,381,187),(1430,1830,381,550,58)]:
        points=[]
        for i in range(41):
            t=i/40
            x=a+(b-a)*t
            y=top*(1-t)+end*t+4*dip*t*(1-t)
            points.append(f'{x:.1f},{y:.1f}')
            if i%2==0:
                out.append(f'<path stroke="{bridge}" stroke-width="1.6" d="M{x} {y}V{563-(x-205)*.009}"/>')
        out.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{bridge}" stroke-width="5"/>')
    for x,y,z in [(630,230,1),(1430,379,.63)]:
        out.append(f'<g transform="translate({x} {y}) scale({z})" fill="{bridge}"><path d="M-32 0h14v458h-20ZM18 0h14l6 458H18Z"/>')
        for h in (15,72,136,205,282,365,420):
            out.append(f'<rect x="-24" y="{h}" width="48" height="12"/>')
        out.append(f'<rect x="-48" y="450" width="96" height="16" fill="{shore}"/></g>')
    out.append(f'''<path fill="{bridge}" d="M175 558L1870 544V551L175 576Z"/>
    <path fill="{shore}" d="M0 641Q331 731 589 945T1112 1080H0ZM1920 685Q1640 750 1500 930T1170 1080H1920Z"/>
    <path fill="{hills}" opacity=".45" d="M0 733Q317 791 674 1080H0ZM1920 847Q1709 861 1470 1080H1920Z"/></svg>''')
    return "".join(out)
