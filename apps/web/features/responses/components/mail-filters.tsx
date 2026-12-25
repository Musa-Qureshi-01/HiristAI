import {WorkspaceLinks} from "@/components/workspace";
import {changeQuery} from "@/lib/use-workspace-state";
export function MailNavigation({current}:{current:"inbox"|"responses"}){
return <WorkspaceLinks current={current} links={[["inbox","Email inbox"],["responses","Responses"],["integrations","Manage connections"]]}/>
}
const categories=["acknowledgement","recruiter_outreach","status_update","under_review","assessment_invite","shortlisted","assessment","interview_invite","interview_reschedule","document_request","rejection","offer","withdrawn","unrelated"];
export function MailCategory({value}:{value:string}){
return <select className="ws-field capitalize" aria-label="Filter by category" value={value} onChange={e=>changeQuery({category:e.target.value,message:""})}><option value="">All categories</option>{categories.map(c=><option value={c} key={c}>{c.replaceAll("_"," ")}</option>)}</select>
}
