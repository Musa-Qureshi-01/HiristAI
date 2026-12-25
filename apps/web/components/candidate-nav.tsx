"use client";
import {UserButton} from "@clerk/nextjs";
import Link from "next/link";
import {usePathname,useSearchParams} from "next/navigation";
import {useEffect,useState} from "react";
import {ChevronRight,Menu,PanelLeftClose,PanelLeftOpen,Search} from "lucide-react";
import {activeWorkspace,navigation,routes,workspaceLink} from "@/config/workspaces";
import {NotificationBell} from "@/features/notifications/components/notification-bell";
import {Sheet,SheetContent,SheetTitle,SheetTrigger,SheetDescription} from "./ui/sheet";
import {Button} from "./ui/button";

function Wordmark(){return <Link className="wordmark" href={routes.dashboard}>Hirist<i>AI</i></Link>}
function WorkspaceSearch(){
 const [open,setOpen]=useState(false);
 const [query,setQuery]=useState("");
 const term=query.trim();
 useEffect(()=>{function shortcut(e:KeyboardEvent){if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();setOpen(v=>!v)}}
 window.addEventListener("keydown",shortcut);return ()=>window.removeEventListener("keydown",shortcut)},[]);
 return <Sheet open={open} onOpenChange={v=>{setOpen(v);setQuery("")}}><SheetTrigger asChild>
 <button className="flex h-10 items-center gap-2 rounded-xl px-2.5 text-sm text-muted-foreground hover:bg-muted md:w-60 md:border md:border-border md:bg-card" aria-label="Search jobs and workspaces"><Search size={17}/><span className="hidden md:inline">Search</span><kbd className="ml-auto hidden text-xs md:inline">Ctrl K</kbd></button>
 </SheetTrigger><SheetContent closeLabel="Close search" className="fixed left-1/2 top-[10vh] z-50 max-h-[80dvh] w-[min(94%,32rem)] -translate-x-1/2 overflow-y-auto rounded-2xl bg-background p-6 shadow-xl">
 <SheetTitle className="heading-sub">Search</SheetTitle><SheetDescription className="my-3 text-sm text-muted-foreground">Jump to a workspace or search the job catalog.</SheetDescription>
 <form action={routes.jobs} onSubmit={()=>setOpen(false)}><input className="ws-field w-full" name="q" placeholder="Find jobs or workspaces" aria-label="Search jobs or workspaces" maxLength={200} value={query} onChange={e=>setQuery(e.target.value)}/></form>
 <div className="mt-3 space-y-1">{term&&<Link className="ws-nav bg-accent" onClick={()=>setOpen(false)} href={workspaceLink("jobs",{q:term})}>Search jobs for “{term}”</Link>}
 {navigation.filter(n=>(n.group+" "+n.label+" "+n.id).toLowerCase().includes(term.toLowerCase())).map(n=><Link prefetch={false} key={n.id} href={n.href} onClick={()=>setOpen(false)} className="ws-nav"><n.icon size={16}/>{n.label}</Link>)}</div>
 </SheetContent></Sheet>
}
export function CandidateShell({children}:{children:React.ReactNode}){
 const path=usePathname(), params=useSearchParams();
 const current=activeWorkspace(path,params.get("view"));
 const [small,setSmall]=useState(false),[open,setOpen]=useState(false);
 useEffect(()=>{try{setSmall(localStorage.getItem("hirist.sidebar")==="compact")}catch{}},[]);
 function toggle(){setSmall(!small);try{localStorage.setItem("hirist.sidebar",small?"wide":"compact")}catch{}}
 function links(compact:boolean){
 return <nav aria-label="Candidate navigation" className="space-y-0.5">{navigation.map((item,index)=><div key={item.id}>
 {item.group!==navigation[index-1]?.group&&<div className={compact?"my-2 border-t border-border":"mb-1 mt-4 px-3 text-[10px] font-bold uppercase tracking-[.14em] text-muted-foreground"}>{!compact&&item.group}</div>}
 <Link prefetch={false} className="ws-nav" title={item.label} aria-label={item.label} aria-current={item.id===current.id?"page":undefined} href={item.href} onClick={()=>setOpen(false)}><item.icon size={17} aria-hidden strokeWidth={1.7}/>{!compact&&item.label}</Link>
 </div>)}</nav>}
 return <div className="ws-shell" data-compact={small}>
 <a className="skip-link" href="#workspace">Skip to workspace</a>
 <aside className="sticky top-0 hidden h-dvh flex-col border-r border-border bg-surface-subtle lg:flex">
 <div className="flex h-16 shrink-0 items-center justify-between border-b border-border px-4">{!small&&<Wordmark/>}<Button size="icon" variant="ghost" onClick={toggle} aria-expanded={!small} aria-label={small?"Expand sidebar":"Collapse sidebar"}>{small?<PanelLeftOpen/>:<PanelLeftClose/>}</Button></div>
 <div className="min-h-0 flex-1 overflow-y-auto px-3 pb-5">{links(small)}</div></aside>
 <div className="min-w-0"><header className="sticky top-0 z-40 flex h-16 items-center gap-2 border-b border-border bg-background px-3 sm:px-6 lg:px-8">
 <Sheet open={open} onOpenChange={setOpen}><SheetTrigger asChild><Button size="icon" variant="ghost" className="lg:hidden" aria-label="Open navigation"><Menu/></Button></SheetTrigger><SheetContent className="fixed inset-y-0 left-0 z-50 w-[min(20rem,94%)] overflow-y-auto bg-background p-5 shadow-xl"><SheetTitle className="wordmark">Hirist<i>AI</i></SheetTitle><SheetDescription className="sr-only">Choose a workspace</SheetDescription>{links(false)}</SheetContent></Sheet>
 <div className="mr-auto min-w-0"><div className="sm:hidden"><Wordmark/></div>
 <nav aria-label="Breadcrumb" className="hidden items-center gap-2 text-sm sm:flex"><span className="text-muted-foreground">{current.group}</span><ChevronRight size={14}/>{path.startsWith(routes.tracker+"/")?<><Link href={routes.tracker}>{current.label}</Link><ChevronRight size={14}/>Details</>:<span className="font-semibold">{current.label}</span>}</nav></div>
 <WorkspaceSearch/><NotificationBell/><UserButton/></header>
 <main id="workspace" tabIndex={-1} className="ws-body mx-auto max-w-[1380px] px-4 py-6 sm:px-6 lg:px-8 lg:py-8">{children}</main>
 </div></div>
}
