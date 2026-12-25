import { Bell, BellRing, Bookmark, BriefcaseBusiness, CalendarDays, ChartNoAxesCombined, ClipboardList, FileText, Inbox, LayoutDashboard, Mail, MessagesSquare, PanelsTopLeft, Plug, Sparkles, UserRound, Video, type LucideIcon } from "lucide-react";

export const routes = {
 dashboard: "/dashboard", jobs: "/jobs", matches: "/jobs?view=matches", saved: "/jobs?view=saved", alerts: "/job-alerts",
 resumes: "/resumes", applications: "/applications", tracker: "/tracker",
 inbox: "/email-intelligence", responses: "/responses", interviews: "/interviews", calendar: "/calendar", followups: "/follow-ups",
 analytics: "/analytics", notifications: "/notifications", profile: "/profile-setup", integrations: "/settings/integrations", preferences: "/settings/notifications"
} as const;
export type Destination = keyof typeof routes;
type Entry = {id:Destination; label:string; icon:LucideIcon; group:string; href:string};
function group(group:string,...items:[Destination,string,LucideIcon][]):Entry[]{
 return items.map(([id,label,icon])=>({id,label,icon,group,href:routes[id]}));
}
export const navigation = [
 ...group("Overview",["dashboard","Dashboard",LayoutDashboard],["analytics","Analytics",ChartNoAxesCombined]),
 ...group("Find work",["jobs","Browse jobs",BriefcaseBusiness],["matches","Recommendations",Sparkles],["saved","Saved jobs",Bookmark],["alerts","Job alerts",BellRing]),
 ...group("Prepare",["resumes","Résumé studio",FileText],["applications","Applications",ClipboardList]),
 ...group("Track",["tracker","Application tracker",PanelsTopLeft],["inbox","Email inbox",Inbox],["responses","Responses",MessagesSquare]),
 ...group("Schedule",["interviews","Interviews",Video],["calendar","Calendar",CalendarDays],["followups","Follow-ups",Mail]),
 ...group("Account",["profile","Profile & preferences",UserRound],["integrations","Integrations",Plug],["notifications","Notifications",Bell],["preferences","Notification settings",BellRing])
];
export function activeWorkspace(path:string,view:string|null){
 const target=path===routes.jobs && (view==="matches"||view==="saved") ? routes[view] : path.startsWith(routes.tracker+"/") ? routes.tracker :path;
 return navigation.find(item=>item.href===target)??navigation[0]!;
}
export function workspaceLink(id:Destination,params:Record<string,string|undefined>={}){
 const url=new URL(routes[id],"https://workspace.invalid");
 for(const [key,value] of Object.entries(params))if(value)url.searchParams.set(key,value);
 return url.pathname+url.search;
}
export function trackerLink(id:string){return routes.tracker+"/"+encodeURIComponent(id)}
export function candidateReturn(path:string|null){
 if(!path?.startsWith("/")||path.startsWith("//")||/[\x00-\x1F\x7F]/.test(path)||path.includes("\\"))return routes.dashboard;
 const u=new URL(path,"https://workspace.invalid");
 return navigation.some(n=>n.href===u.pathname)||/^\/tracker\/[a-f\d-]+$/i.test(u.pathname)?u.pathname+u.search:routes.dashboard;
}
