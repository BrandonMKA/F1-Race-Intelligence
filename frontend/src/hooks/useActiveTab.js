import { useEffect } from 'react';

// Reveal a deep-linked tab without scrolling the surrounding document.
export function useActiveTab(nav, selector, selection, count) {
  useEffect(()=>{
    const bar=nav.current;
    const active=bar.querySelector(selector);
    if (!active) return;
    const align=()=>{
      if (bar.scrollWidth<=bar.clientWidth) return;
      const link=active.getBoundingClientRect();
      const box=bar.getBoundingClientRect();
      if (link.left<box.left || link.right>box.right)
        bar.scrollLeft+=link.left-box.left-(box.width-link.width)/2;
    };
    let frame;
    const observer=new ResizeObserver(()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(align);});
    observer.observe(bar);
    align();
    return ()=>{cancelAnimationFrame(frame);observer.disconnect();};
  },[nav,selector,selection,count]);
}
