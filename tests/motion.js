import {layout, step} from '../desktop_studio/motion.js';

function check(ok, label) {
    if (!ok) throw new Error(label);
}
for (const count of [1,7,8,18]) {
    for (const room of [0,25,500]) {
        for (const position of [-200,-23,0,25,180,null]) {
            const target = layout(count,58,position,1.4,room);
            let right = -(count*58+room)/2;
            for (const [i,{scale,dx}] of target.entries()) {
                const center=(i-(count-1)/2)*58+dx;
                check(scale>=1 && scale<=1.4,'zoom range');
                check(center-29*scale >= right-1e-5,'buttons overlap');
                right = center+29*scale;
                if (position===null) check(dx===0 && scale===1,'rest');
            }
            check(right<=(count*58+room)/2+1e-5,'exceeds monitor');
        }
    }
}
for (const hz of [30,60,120,144]) {
    const state={value:1,velocity:0};
    for (let i=0; i<Math.round(hz/10); i++) step(state,1.4,1/hz,0.85);
    check(state.value>1.25 && state.value<1.4,'spring rise');
    for (let i=0; i<hz; i++) step(state,1,1/hz,0.85);
    check(state.value===1 && state.velocity===0,'spring stops after interruption');
}
print('PASS bounded dock geometry, interrupted springs and idle rest');
import {overlaps,favoriteIndex} from '../desktop_studio/motion.js';
const dock={x:100,y:700,width:500,height:65};
check(!overlaps(null,dock),'no window');
check(!overlaps(dock,{x:600,y:720,width:10,height:30}),'touching only');
check(overlaps(dock,{x:500,y:640,width:160,height:100}),'partial overlap');
check(overlaps(dock,{x:0,y:0,width:1280,height:800}),'maximized');
const favorites=['a','b','c'];
check(favoriteIndex(favorites,'a','c',true)===2,'move to end');
check(favoriteIndex(favorites,'c','a',false)===0,'move to beginning');
check(favoriteIndex(favorites,'a','b',false)===0,'no change');
check(favoriteIndex(favorites,'c','x',false)===-1,'outside favorites');

import {dockSize} from '../desktop_studio/motion.js';
for (const unit of [1,1.25,1.5,2]) {
    for (const width of [80,320,640,1280,1920]) {
        for (const count of [1,8,18,40]) {
            const sizing=dockSize(width,count,48,unit);
            if (!sizing) {
                check(Math.floor((width-40*unit)/count)<22*unit,'fallback only when too narrow');
                continue;
            }
            check(sizing.width<=width-24*unit,'scaled padding fits');
            check(sizing.room>=8*unit,'room stays positive');
            check(sizing.pitch>=22*unit,'minimum pitch');
            check(sizing.size>=16*unit,'minimum icon');
            check(sizing.width+ sizing.room+16*unit===width,'room budget');
        }
    }
}
check(dockSize(600,12,48,2)===null,'crowded primary fallback');
check(dockSize(1920,12,48,2)!==null,'secondary still fits');
print('PASS scaled sizing and crowded monitor fallback');
