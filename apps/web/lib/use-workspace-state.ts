"use client";
import { useEffect } from "react";

export function changeQuery(changes:Record<string,string>,replace=false){
 const url=new URL(window.location.href);
 for(const [name,value] of Object.entries(changes)){
 if(value)url.searchParams.set(name,value);else url.searchParams.delete(name)
 }
 if(replace)window.history.replaceState(null,"",url);else window.history.pushState(null,"",url)
}

export function useUnsavedChanges(dirty:boolean){
 useEffect(()=>{
 if(!dirty)return;
 function unload(e:BeforeUnloadEvent){e.preventDefault();e.returnValue=true}
 function navigate(e:MouseEvent){
 const link=e.target instanceof Element?e.target.closest("a[href]"):null;
 if(!(link instanceof HTMLAnchorElement)||link.target==="_blank"||link.hasAttribute("download")||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||link.href.split("#")[0]===location.href.split("#")[0])return;
 if(!window.confirm("Leave this page and discard your unsaved edits?")){e.preventDefault();e.stopPropagation()}
 }
 window.addEventListener("beforeunload",unload);
 document.addEventListener("click",navigate,true);
 return ()=>{window.removeEventListener("beforeunload",unload);document.removeEventListener("click",navigate,true)}
 },[dirty])
}
