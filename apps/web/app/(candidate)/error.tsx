"use client";
import {Button} from "@/components/ui/button";
export default function WorkspaceError({reset}:{reset:()=>void}){return <section role="alert" className="ws-panel space-y-4"><h1 className="heading-sub">This workspace couldn’t load</h1><p>Check your connection and try again.</p><Button onClick={reset}>Try again</Button></section>}
