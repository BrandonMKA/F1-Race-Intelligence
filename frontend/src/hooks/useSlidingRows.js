import {useLayoutEffect,useRef} from 'react';
// FLIP for the historical table; run only when the driver order changes.
export function useSlidingRows(codes){
  const body=useRef(null), previous=useRef(new Map()), animations=useRef(new Map());
  const order=codes.join('|');
  useLayoutEffect(()=>{
    const nodes=[...(body.current?.querySelectorAll('[data-driver]')??[])];
    const reduced=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const next=new Map();
    for(const node of nodes){
      const code=node.dataset.driver;
      const oldAnimation=animations.current.get(code);
      const transform=getComputedStyle(node).transform;
      const offset=oldAnimation&&transform!=='none'?new DOMMatrixReadOnly(transform).m42:0;
      oldAnimation?.cancel();
      const top=node.offsetTop;
      next.set(code,top);
      const prior=previous.current.get(code);
      const delta=prior===undefined?0:prior-top;
      // Repeated changes restart from the currently displayed displacement.
      const displacement=delta+offset;
      if(!reduced&&Math.abs(displacement)>1&&typeof node.animate==='function'){
        const animation=node.animate([{transform:`translateY(${displacement}px)`},{transform:'translateY(0px)'}],{duration:420,easing:'cubic-bezier(.22,1,.36,1)'});
        animations.current.set(code,animation);
        animation.onfinish=()=>{if(animations.current.get(code)===animation)animations.current.delete(code);};
      }else animations.current.delete(code);
    }
    previous.current=next;
  },[order]);
  useLayoutEffect(()=>{const active=animations.current;return()=>{for(const a of active.values())a.cancel();active.clear();};},[]);
  return body;
}
