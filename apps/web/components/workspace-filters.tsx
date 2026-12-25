"use client";
import {useEffect,useRef,type ReactNode} from "react";
export function WorkspaceFilters({children}:{children:ReactNode}){
 const panel=useRef<HTMLDetailsElement>(null)
 useEffect(()=>{const mq=window.matchMedia("(min-width:48rem)");function update(){if(panel.current)panel.current.open=mq.matches}update();mq.addEventListener("change",update);return ()=>mq.removeEventListener("change",update)},[])
 return <details className="ws-panel ws-filters text-sm" ref={panel}><summary className="cursor-pointer font-semibold">Filters &amp; sorting</summary>{children}</details>
}
