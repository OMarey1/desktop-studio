// SPDX-License-Identifier: GPL-3.0-or-later
// Stable rest centers prevent feedback when the magnified buttons move.
export function layout(count, pitch, position, zoom, room) {
    const sizes = [];
    let extra = 0;
    for (let i=0; i<count; i++) {
        const x = (i-(count-1)/2)*pitch;
        const distance = position === null ? 1 : Math.min(1,Math.abs(position-x)/(pitch*2.35));
        const grow = (zoom-1)*0.5*(1+Math.cos(Math.PI*distance));
        sizes.push(grow);
        extra += grow*pitch;
    }
    const fraction = extra > 0 ? Math.min(1,Math.max(0,room)/extra) : 0;
    let left = -extra*fraction/2;
    return sizes.map(grow => {
        const added = grow*fraction;
        const dx = left + pitch*added/2;
        left += pitch*added;
        return {dx, scale:1+added};
    });
}

// Analytic critically damped spring. Retain velocity during reversals.
export function step(state, target, seconds, duration) {
    const rate = 27/duration;
    const distance = state.value-target;
    const slope = state.velocity+rate*distance;
    const decay = Math.exp(-rate*seconds);
    state.value = target+(distance+slope*seconds)*decay;
    state.velocity = (state.velocity-rate*slope*seconds)*decay;
    if (Math.abs(state.value-target)<0.0005 && Math.abs(state.velocity)<0.01) {
        state.value = target;
        state.velocity = 0;
        return false;
    }
    return true;
}

// Intersect the resting footprint, never the animated position. Otherwise
// sliding the dock offscreen would immediately make it slide back again.
export function overlaps(a,b) {
    return Boolean(a && b && a.x < b.x+b.width && b.x < a.x+a.width &&
        a.y < b.y+b.height && b.y < a.y+a.height);
}

export function favoriteIndex(order, id, target, after) {
    if (id===target) return order.indexOf(id);
    const remaining=order.filter(entry=>entry!==id);
    const index=remaining.indexOf(target);
    return index<0 ? -1 : index+Number(after);
}

// Stage-unit sizing includes the plate padding and a scaled outer gutter.
export function dockSize(monitorWidth, count, iconSize, unit) {
    if (count <= 0 || unit <= 0) return null;
    const pitch = Math.min((iconSize+10)*unit, Math.floor((monitorWidth-40*unit)/count));
    if (pitch < 22*unit) return null;
    const size = Math.max(16*unit,pitch-10*unit);
    const width = count*pitch+16*unit;
    return {pitch,size,width,height:size+20*unit,room:monitorWidth-width-16*unit};
}
